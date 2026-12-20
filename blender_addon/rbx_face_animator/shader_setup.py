import json
import math
import os
import bpy
import numpy as np
from mathutils import Vector

from . import face_library, i18n, rig_resolver

FRAME_NAME = "RBX_FaceAnimator_Frame"
NODE_PREFIX = "RBXFA_"

# Roblox front-face boundary in bone-local units (scaled by head size)
ROBLOX_LIMIT_X_FACTOR = 0.32
ROBLOX_LIMIT_Y_FACTOR = 0.28
# 360-degree soft limit (1 full wrap left/right, top-to-chin vertically, prevents X=10000!)
FREE360_LIMIT_X_FACTOR = 2.65
FREE360_LIMIT_Y_FACTOR = 0.52


def _resize_rgba_bilinear(src, out_h, out_w):
    in_h, in_w, _ = src.shape
    if in_h == out_h and in_w == out_w:
        return src.copy()

    y = np.linspace(0, in_h - 1, out_h, dtype=np.float32)
    x = np.linspace(0, in_w - 1, out_w, dtype=np.float32)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = np.minimum(x0 + 1, in_w - 1)
    y1 = np.minimum(y0 + 1, in_h - 1)

    wx = (x - x0)[None, :, None]
    wy = (y - y0)[:, None, None]

    top = src[y0][:, x0] * (1.0 - wx) + src[y0][:, x1] * wx
    bot = src[y1][:, x0] * (1.0 - wx) + src[y1][:, x1] * wx
    return (top * (1.0 - wy) + bot * wy).astype(np.float32)


def _image_to_rgba_array(img):
    w, h = img.size
    if w == 0 or h == 0:
        return np.zeros((64, 64, 4), dtype=np.float32)
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape((h, w, 4))


_png_rgba_cache = {}
_tile_cache = {}
_atlas_sig_cache = {}


def _load_png_rgba(filepath):
    try:
        st = os.stat(filepath)
        mtime_ns = st.st_mtime_ns
        fsize = st.st_size
    except OSError:
        mtime_ns = 0
        fsize = 0
    # Key by (filename, mtime_ns, size) so moving a PNG between folders keeps it cached in RAM!
    ckey = (os.path.basename(filepath), mtime_ns, fsize)
    cached = _png_rgba_cache.get(ckey)
    if cached is not None:
        return cached
    # Fast C++ imbuf path (bottom-up RGBA matches Blender image pixels directly — zero bpy.data.images churn!)
    try:
        import imbuf
        ib = imbuf.load(filepath)
        if ib is not None:
            try:
                w, h = ib.size
                ch = getattr(ib, "channels", 4)
                with ib.with_buffer() as buf:
                    raw = np.frombuffer(buf, dtype=np.uint8).reshape((h, w, ch))
                    if ch == 4:
                        arr = raw.astype(np.float32) * (1.0 / 255.0)
                    elif ch == 3:
                        rgb = raw.astype(np.float32) * (1.0 / 255.0)
                        arr = np.concatenate([rgb, np.ones((h, w, 1), dtype=np.float32)], axis=-1)
                    else:
                        g = raw[:, :, 0:1].astype(np.float32) * (1.0 / 255.0)
                        arr = np.concatenate([g, g, g, np.ones((h, w, 1), dtype=np.float32)], axis=-1)
                _png_rgba_cache[ckey] = arr
                return arr
            finally:
                try:
                    ib.free()
                except Exception:
                    pass
    except Exception:
        pass
    img = bpy.data.images.load(filepath, check_existing=False)
    try:
        arr = _image_to_rgba_array(img)
    finally:
        bpy.data.images.remove(img)
    _png_rgba_cache[ckey] = arr
    return arr


def _load_padded_tile_cached(filepath, cell_size, pad=2):
    """Fast C++ imbuf direct-resize + RAM tile cache (survives folder moves with zero re-decode!)."""
    try:
        st = os.stat(filepath)
        mtime_ns = st.st_mtime_ns
        fsize = st.st_size
    except OSError:
        mtime_ns = 0
        fsize = 0
    tkey = (os.path.basename(filepath), mtime_ns, fsize, cell_size, pad)
    cached = _tile_cache.get(tkey)
    if cached is not None:
        return cached
    inner = max(8, cell_size - pad * 2)
    try:
        import imbuf
        ib = imbuf.load(filepath)
        if ib is not None:
            try:
                ib.resize((inner, inner), method='BILINEAR')
                ch = getattr(ib, "channels", 4)
                with ib.with_buffer() as buf:
                    raw = np.frombuffer(buf, dtype=np.uint8).reshape((inner, inner, ch))
                    if ch == 4:
                        resized = raw.astype(np.float32) * (1.0 / 255.0)
                    elif ch == 3:
                        rgb = raw.astype(np.float32) * (1.0 / 255.0)
                        resized = np.concatenate([rgb, np.ones((inner, inner, 1), dtype=np.float32)], axis=-1)
                    else:
                        g = raw[:, :, 0:1].astype(np.float32) * (1.0 / 255.0)
                        resized = np.concatenate([g, g, g, np.ones((inner, inner, 1), dtype=np.float32)], axis=-1)
                tile = np.zeros((cell_size, cell_size, 4), dtype=np.float32)
                tile[pad:pad + inner, pad:pad + inner, :] = resized
                _tile_cache[tkey] = tile
                return tile
            finally:
                try:
                    ib.free()
                except Exception:
                    pass
    except Exception:
        pass
    tile = _make_padded_tile(_load_png_rgba(filepath), cell_size, pad=pad)
    _tile_cache[tkey] = tile
    return tile


def _make_padded_tile(src_rgba, cell_size, pad=2):
    inner = max(8, cell_size - pad * 2)
    resized = _resize_rgba_bilinear(src_rgba, inner, inner)
    tile = np.zeros((cell_size, cell_size, 4), dtype=np.float32)
    tile[pad:pad + inner, pad:pad + inner, :] = resized
    return tile


def ensure_original_face_captured(head_obj):
    orig_name = head_obj.get("rbx_face_orig_img", "")
    if orig_name and orig_name in bpy.data.images:
        return bpy.data.images[orig_name]

    img = face_library.find_original_face_image(head_obj)
    if img is not None:
        head_obj["rbx_face_orig_img"] = img.name
        if img.filepath:
            head_obj["rbx_face_orig_path"] = bpy.path.abspath(img.filepath)
        img.use_fake_user = True
        return img
    return None


def _build_atlas_image(atlas_name, entries, slot0_img=None):
    total = 1 + len(entries)
    cols = max(1, math.ceil(math.sqrt(total)))
    rows = max(1, math.ceil(total / cols))
    cell_size = 512 if total <= 25 else 256

    sig_items = []
    for e in entries:
        p = e["path"]
        try:
            mt = os.stat(p).st_mtime_ns
        except OSError:
            mt = 0
        sig_items.append((e["slot"], p, mt))
    sig = (slot0_img.name if slot0_img else "", tuple(sig_items), cols, rows, cell_size)
    old_img = bpy.data.images.get(atlas_name)
    if old_img is not None and _atlas_sig_cache.get(atlas_name) == sig:
        return old_img, cols, rows, total

    atlas_w = cols * cell_size
    atlas_h = rows * cell_size
    atlas_px = np.zeros((atlas_h, atlas_w, 4), dtype=np.float32)

    if slot0_img is not None:
        atlas_px[0:cell_size, 0:cell_size, :] = _make_padded_tile(_image_to_rgba_array(slot0_img), cell_size)

    for e in entries:
        idx = e["slot"]
        if not os.path.isfile(e["path"]):
            continue
        c = idx % cols
        r = idx // cols
        tile = _load_padded_tile_cached(e["path"], cell_size)
        atlas_px[r * cell_size:(r + 1) * cell_size, c * cell_size:(c + 1) * cell_size, :] = tile

    if old_img is not None:
        if old_img.size[0] == atlas_w and old_img.size[1] == atlas_h:
            # Update pixels IN-PLACE so EEVEE never dereferences a freed GPU texture (prevents image_acquire_ibuf crash!)
            old_img.pixels.foreach_set(atlas_px.ravel())
            old_img.pack()
            old_img.update()
            _atlas_sig_cache[atlas_name] = sig
            return old_img, cols, rows, total
        # Different size: rename old image instead of removing while materials still reference it
        old_img.use_fake_user = False
        old_img.name = f"_rbxfa_old_{atlas_name}"

    atlas_img = bpy.data.images.new(atlas_name, width=atlas_w, height=atlas_h, alpha=True)
    atlas_img.pixels.foreach_set(atlas_px.ravel())
    atlas_img.pack()
    _atlas_sig_cache[atlas_name] = sig
    return atlas_img, cols, rows, total


def _head_local_bounds(head_obj):
    return rig_resolver.head_local_bounds(head_obj)


def _detect_front_yaw(head_obj, main_arm):
    """
    Detect character front direction yaw (delegates to universal rig_resolver.compute_head_frame).
    """
    return rig_resolver.compute_head_frame(head_obj, main_arm).front_yaw


MAX_EXTRA_LAYERS = 8


def extra_bone_name(idx):
    return "Extra_Ctrl" if idx == 1 else f"Extra_Ctrl_{idx}"


def extra_prop_name(idx):
    return "rbx_extra_index" if idx == 1 else f"rbx_extra_index_{idx}"


def all_extra_bone_names():
    return tuple(extra_bone_name(i) for i in range(1, MAX_EXTRA_LAYERS + 1))


def apply_rig_bone_limits(rig_obj, head_obj, roblox_limit_enabled=False, driver_owner=None):
    """
    Apply LOCAL-space LIMIT_LOCATION constraints to Face/Eye/Pupil/Mouth/Extra control bones:
      - Z is ALWAYS locked to 0 so bones stay right on the face plane.
      - When driver_owner is provided, min/max X & Y are driven live by driver_owner.rbx_face_limit_enabled
        so keyframing Roblox Limits ON/OFF works dynamically during playback!
    """
    if rig_obj is None or rig_obj.type != 'ARMATURE':
        return
    head_scale = rig_resolver.compute_head_frame(head_obj, driver_owner).head_scale

    rbx_x = head_scale * ROBLOX_LIMIT_X_FACTOR
    rbx_y = head_scale * ROBLOX_LIMIT_Y_FACTOR
    free_x = head_scale * FREE360_LIMIT_X_FACTOR
    free_y = head_scale * FREE360_LIMIT_Y_FACTOR
    lim_x = rbx_x if roblox_limit_enabled else free_x
    lim_y = rbx_y if roblox_limit_enabled else free_y

    for bname in ("Face_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl") + all_extra_bone_names():
        pb = rig_obj.pose.bones.get(bname)
        if pb is None:
            continue
        c = pb.constraints.get("RBXFA_LimitLoc") or pb.constraints.new('LIMIT_LOCATION')
        c.name = "RBXFA_LimitLoc"
        c.owner_space = 'LOCAL'
        c.use_transform_limit = True
        c.use_min_x = True
        c.use_max_x = True
        c.min_x = -lim_x
        c.max_x = lim_x
        c.use_min_y = True
        c.use_max_y = True
        c.min_y = -lim_y
        c.max_y = lim_y
        c.use_min_z = True
        c.use_max_z = True
        c.min_z = 0.0
        c.max_z = 0.0

        # Attach keyframe-aware drivers to min_x/max_x/min_y/max_y so keyframing rbx_face_limit_enabled works live!
        if driver_owner is not None:
            for c_prop, expr in (
                ("min_x", f"-{rbx_x:.6f} if v >= 0.5 else -{free_x:.6f}"),
                ("max_x", f"{rbx_x:.6f} if v >= 0.5 else {free_x:.6f}"),
                ("min_y", f"-{rbx_y:.6f} if v >= 0.5 else -{free_y:.6f}"),
                ("max_y", f"{rbx_y:.6f} if v >= 0.5 else {free_y:.6f}"),
            ):
                try:
                    c.driver_remove(c_prop)
                except TypeError:
                    pass
                fc = c.driver_add(c_prop)
                drv = fc.driver
                drv.type = 'SCRIPTED'
                var = drv.variables.new()
                var.name = "v"
                var.type = 'SINGLE_PROP'
                var.targets[0].id_type = 'OBJECT'
                var.targets[0].id = driver_owner
                var.targets[0].data_path = "rbx_face_limit_enabled"
                drv.expression = expr

        # Also clamp current pose bone position immediately if switching limit ON
        if roblox_limit_enabled:
            pb.location.x = max(-lim_x, min(lim_x, pb.location.x))
            pb.location.y = max(-lim_y, min(lim_y, pb.location.y))
        pb.location.z = 0.0

        # Allow ONLY 2D in-plane roll (local Z) on control bones
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler.x = 0.0
        pb.rotation_euler.y = 0.0
        pb.lock_rotation = (True, True, False)
        pb.lock_rotation_w = True

    rig_obj.update_tag()


def set_bone_hidden(arm_obj, bone_name, hidden):
    """Hide/show a bone reliably in BOTH Blender 4.2-4.5 (Bone.hide) and Blender 5.0+ (PoseBone.hide)."""
    if arm_obj is None or arm_obj.type != 'ARMATURE':
        return
    flag = bool(hidden)
    pb = arm_obj.pose.bones.get(bone_name)
    if pb is not None and hasattr(pb, "hide"):
        pb.hide = flag
    db = arm_obj.data.bones.get(bone_name)
    if db is not None and hasattr(db, "hide"):
        db.hide = flag


def sync_face_rig_visibility(rig_obj, mode, main_arm=None, dual_eyes=False, layer_switch=None):
    """Show ONLY the active mode/layer's control bone(s) and ALWAYS hide inactive rigs & Studio Motor6D helper bones."""
    if rig_obj is not None and rig_obj.type == 'ARMATURE':
        show_set = set()
        pupil_on = bool(getattr(main_arm, "rbx_face_pupil_enabled", False)) if main_arm is not None else False
        extra_on = bool(getattr(main_arm, "rbx_face_extra_enabled", False)) if main_arm is not None else False

        if mode == 'FULL':
            show_set.add("Face_Ctrl")
        elif mode == 'PUPIL_EYE':
            show_set.update(("Eye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl"))
        elif mode == 'HYBRID':
            if layer_switch is None:
                sw = int(getattr(main_arm, "rbx_face_layer_switch", 0)) if main_arm is not None else 0
            else:
                sw = int(layer_switch)
            if sw == 0:
                show_set.add("Face_Ctrl")
            elif sw == 2:
                show_set.update(("Eye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl"))
            else:
                show_set.add("Mouth_Ctrl")
                if dual_eyes:
                    show_set.add("LeftEye_Ctrl")
                    show_set.add("RightEye_Ctrl")
                else:
                    show_set.add("Eye_Ctrl")
        else:  # SPLIT (Eyes & Mouth only — no Pupil bones!)
            show_set.add("Mouth_Ctrl")
            if dual_eyes:
                show_set.add("LeftEye_Ctrl")
                show_set.add("RightEye_Ctrl")
            else:
                show_set.add("Eye_Ctrl")

        extra_cnt = max(1, min(MAX_EXTRA_LAYERS, int(getattr(main_arm, "rbx_extra_layer_count", 1)))) if main_arm is not None else 1
        if extra_on:
            for ei in range(1, extra_cnt + 1):
                show_set.add(extra_bone_name(ei))

        rig_obj.hide_viewport = False
        for bn in ("Face_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl", "LookAt_Aim", "LookAt_Pitch") + all_extra_bone_names():
            set_bone_hidden(rig_obj, bn, bn not in show_set)
        rig_obj.update_tag()
    if main_arm is not None and main_arm.type == 'ARMATURE':
        extra_m_bones = tuple("RBXExtraPart" if i == 1 else f"RBXExtraPart_{i}" for i in range(1, MAX_EXTRA_LAYERS + 1))
        for m_bone in ("RBXFullFacePart", "RBXEyePart", "RBXLeftEyePart", "RBXRightEyePart", "RBXPupilPart", "RBXLeftPupilPart", "RBXRightPupilPart", "RBXMouthPart") + extra_m_bones:
            set_bone_hidden(main_arm, m_bone, True)
        main_arm.update_tag()


def ensure_face_control_rig(head_obj, main_arm, mode='SPLIT', roblox_limit_enabled=False, context=None, dual_eyes=False):
    """
    Create or refresh non-destructive RBX_FaceRig_<Head> with:
      - Face_Ctrl     (used in FULL / HYBRID mode)
      - Eye_Ctrl      (used in SPLIT / HYBRID mode when dual_eyes=False)
      - LeftEye_Ctrl  (used in SPLIT / HYBRID mode when dual_eyes=True)
      - RightEye_Ctrl (used in SPLIT / HYBRID mode when dual_eyes=True)
      - Mouth_Ctrl    (used in SPLIT / HYBRID mode)
    Automatically shows only the active mode's control bone(s) without losing any keyframes!
    """
    rig_name = f"RBX_FaceRig_{head_obj.name.replace('/', '_')}"
    rig_obj = face_library.get_face_rig_object(head_obj) or bpy.data.objects.get(rig_name)

    hf = rig_resolver.compute_head_frame(head_obj, main_arm)
    center = hf.rig_center
    size = hf.size
    head_radius = max(size.x, size.y, 0.5) * 0.5
    head_height = max(size.z, 0.5)
    front_y = center.y + head_radius * 1.45
    eye_sep_x = head_radius * 0.38

    prev_active = bpy.context.view_layer.objects.active
    prev_mode = prev_active.mode if prev_active else 'OBJECT'

    def _add_missing_ctrl_bones(eb):
        specs = {
            "Face_Ctrl":     ((center.x,             front_y, center.z - head_height * 0.16), (center.x,             front_y, center.z + head_height * 0.20)),
            "Eye_Ctrl":      ((center.x,             front_y, center.z + head_height * 0.14), (center.x,             front_y, center.z + head_height * 0.34)),
            "LeftEye_Ctrl":  ((center.x - eye_sep_x, front_y, center.z + head_height * 0.14), (center.x - eye_sep_x, front_y, center.z + head_height * 0.34)),
            "RightEye_Ctrl": ((center.x + eye_sep_x, front_y, center.z + head_height * 0.14), (center.x + eye_sep_x, front_y, center.z + head_height * 0.34)),
            "Pupil_Ctrl":      ((center.x,             front_y + head_radius * 0.14, center.z + head_height * 0.17), (center.x,             front_y + head_radius * 0.14, center.z + head_height * 0.29)),
            "LeftPupil_Ctrl":  ((center.x - eye_sep_x, front_y + head_radius * 0.14, center.z + head_height * 0.14), (center.x - eye_sep_x, front_y + head_radius * 0.14, center.z + head_height * 0.24)),
            "RightPupil_Ctrl": ((center.x + eye_sep_x, front_y + head_radius * 0.14, center.z + head_height * 0.14), (center.x + eye_sep_x, front_y + head_radius * 0.14, center.z + head_height * 0.24)),
            "Mouth_Ctrl":      ((center.x,             front_y,                      center.z - head_height * 0.24), (center.x,             front_y,                      center.z - head_height * 0.04)),
            "LookAt_Aim":      ((center.x,             center.y,                     center.z + head_height * 0.14), (center.x,             center.y + head_radius * 1.0, center.z + head_height * 0.14)),
            "LookAt_Pitch":    ((center.x,             center.y,                     center.z + head_height * 0.14), (center.x,             center.y + head_radius * 0.8, center.z + head_height * 0.14)),
        }
        for ei in range(1, MAX_EXTRA_LAYERS + 1):
            ex_x = center.x + eye_sep_x * (1.45 + 0.32 * ((ei - 1) % 4))
            ex_z = center.z + head_height * (0.02 - 0.16 * ((ei - 1) // 4))
            specs[extra_bone_name(ei)] = (
                (ex_x, front_y + head_radius * 0.10, ex_z),
                (ex_x, front_y + head_radius * 0.10, ex_z + head_height * 0.16),
            )
        for bname, (h_pt, t_pt) in specs.items():
            if bname not in eb:
                b = eb.new(bname)
                b.head = h_pt
                b.tail = t_pt
                b.roll = 0.0
        # Hierarchy: Eye_Ctrl -> Pupil_Ctrl (Master) -> LeftPupil_Ctrl & RightPupil_Ctrl (Individual)
        # Moving Eye_Ctrl moves everything; moving Pupil_Ctrl moves BOTH pupils together keeping individual offsets!
        for child_b, parent_b in (
            ("Pupil_Ctrl", "Eye_Ctrl"),
            ("LeftPupil_Ctrl", "Pupil_Ctrl"),
            ("RightPupil_Ctrl", "Pupil_Ctrl"),
            ("LookAt_Pitch", "LookAt_Aim"),
        ):
            if child_b in eb and parent_b in eb:
                eb[child_b].parent = eb[parent_b]
                eb[child_b].use_connect = False
                if child_b in ("Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl"):
                    eb[child_b].inherit_scale = 'NONE'

    if rig_obj is None:
        arm_data = bpy.data.armatures.new(f"{rig_name}_Data")
        arm_data.display_type = 'OCTAHEDRAL'
        arm_data.show_names = True
        rig_obj = bpy.data.objects.new(rig_name, arm_data)
        col = rig_resolver.resolve_safe_collection(head_obj, main_arm, context=context)
        col.objects.link(rig_obj)
        rig_obj.show_in_front = True

        if prev_active and prev_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        bpy.context.view_layer.objects.active = rig_obj
        bpy.ops.object.mode_set(mode='EDIT')
        _add_missing_ctrl_bones(arm_data.edit_bones)
        bpy.ops.object.mode_set(mode='OBJECT')
        rig_obj.matrix_world = hf.world_matrix

        c = rig_obj.constraints.new('CHILD_OF')
        c.name = "Follow_RBX_Head"
        drv_target, drv_bone = rig_resolver.resolve_head_driver_target(head_obj, main_arm)
        if drv_target is not None and drv_target.type == 'ARMATURE' and drv_bone and drv_bone in drv_target.data.bones:
            c.target = drv_target
            c.subtarget = drv_bone
            c.inverse_matrix = (drv_target.matrix_world @ drv_target.pose.bones[drv_bone].matrix).inverted()
        else:
            c.target = head_obj
            c.inverse_matrix = head_obj.matrix_world.inverted()
    else:
        rig_obj.hide_viewport = False
        rig_obj.data.show_names = True
        missing = [bn for bn in ("Face_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl", "LookAt_Aim", "LookAt_Pitch") + all_extra_bone_names() if bn not in rig_obj.data.bones]
        need_reparent = False
        lp_b = rig_obj.data.bones.get("LeftPupil_Ctrl")
        rp_b = rig_obj.data.bones.get("RightPupil_Ctrl")
        la_p = rig_obj.data.bones.get("LookAt_Pitch")
        if (lp_b and (lp_b.parent is None or lp_b.parent.name != "Pupil_Ctrl")) or (rp_b and (rp_b.parent is None or rp_b.parent.name != "Pupil_Ctrl")) or (la_p and (la_p.parent is None or la_p.parent.name != "LookAt_Aim")):
            need_reparent = True
        if missing or need_reparent:
            if prev_active and prev_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.context.view_layer.objects.active = rig_obj
            bpy.ops.object.mode_set(mode='EDIT')
            _add_missing_ctrl_bones(rig_obj.data.edit_bones)
            bpy.ops.object.mode_set(mode='OBJECT')

    # Restore previous active object & mode
    if prev_active and bpy.context.view_layer.objects.active != prev_active:
        bpy.context.view_layer.objects.active = prev_active
        try:
            if prev_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode=prev_mode)
        except Exception:
            pass

    # Show ONLY the active mode's control bone(s) cleanly (Blender 4.x + 5.0+ PoseBone.hide)!
    sync_face_rig_visibility(rig_obj, mode, main_arm, dual_eyes=dual_eyes)

    apply_rig_bone_limits(rig_obj, head_obj, roblox_limit_enabled=roblox_limit_enabled, driver_owner=(main_arm if main_arm is not None else head_obj))

    drv_target, drv_bone = rig_resolver.resolve_head_driver_target(head_obj, main_arm)
    rig_obj.rbx_ref_head = head_obj
    rig_obj.rbx_ref_owner = main_arm if main_arm is not None else head_obj
    head_obj.rbx_ref_facerig = rig_obj
    rig_obj["rbx_facerig_head"] = head_obj.name
    rig_obj["rbx_facerig_main_arm"] = main_arm.name if main_arm else ""
    rig_obj["rbx_facerig_driver_arm"] = drv_target.name if (drv_target and drv_target.type == 'ARMATURE') else ""
    rig_obj["rbx_facerig_driver_bone"] = drv_bone or ""
    head_obj["rbx_facerig_obj"] = rig_obj.name
    return rig_obj


def remove_face_control_rig(head_obj):
    rig_obj = face_library.get_face_rig_object(head_obj)
    if rig_obj is not None:
        arm_data = rig_obj.data
        bpy.data.objects.remove(rig_obj, do_unlink=True)
        if arm_data and arm_data.users == 0:
            bpy.data.armatures.remove(arm_data)
    head_obj.rbx_ref_facerig = None
    if "rbx_facerig_obj" in head_obj:
        del head_obj["rbx_facerig_obj"]


def _sample_head_skin_color(head_obj, tex_img, head_frame=None):
    """
    Sample the median RGB skin color from the back/sides/top of head_obj's UV island
    on a baked body texture atlas (e.g. MrXen0 R15texture.png, Aeresei R6rig1_diff.png),
    excluding the front face where a baked smiley/man face is painted.
    Returns (r, g, b, 1.0) in linear color space, or None if unavailable.
    """
    if head_obj is None or head_obj.type != 'MESH' or tex_img is None:
        return None
    me = head_obj.data
    if not me or not me.uv_layers or not me.uv_layers.active:
        return None
    w, h = int(tex_img.size[0]), int(tex_img.size[1])
    if w <= 0 or h <= 0:
        return None
    try:
        px = np.array(tex_img.pixels[:], dtype=np.float32)
        if px.size != w * h * 4:
            return None
        px = px.reshape(h, w, 4)
    except Exception:
        return None

    uv_data = me.uv_layers.active.data
    front_w = head_frame.front_world if head_frame is not None else Vector((0.0, 1.0, 0.0))
    # Use rest-pose rotation so pose-mode head rotation doesn't shift which faces count as "front"
    pose_delta = rig_resolver._compute_pose_delta(head_obj, None, None)
    try:
        rest_rot3 = (pose_delta.inverted() @ head_obj.matrix_world).to_3x3()
    except ValueError:
        rest_rot3 = head_obj.matrix_world.to_3x3()

    samples = []
    for poly in me.polygons:
        wn = rest_rot3 @ poly.normal
        if wn.length < 1e-5:
            continue
        wn.normalize()
        # Exclude front-facing polygons (where the painted original face lives)
        if wn.dot(front_w) < 0.15:
            for li in poly.loop_indices:
                u, v = uv_data[li].uv
                xi = int(max(0, min(w - 1, round((u % 1.0) * (w - 1)))))
                yi = int(max(0, min(h - 1, round((v % 1.0) * (h - 1)))))
                samples.append(px[yi, xi, :3])
    if not samples:
        return None
    med = np.median(np.array(samples, dtype=np.float32), axis=0)
    return (float(med[0]), float(med[1]), float(med[2]), 1.0)


def _hide_baked_head_face_texture(head_obj, mix_node, links, head_frame=None):
    """
    On rigs whose Head material uses a single baked body texture atlas (like MrXen0 R15 / Aeresei R6)
    with a smiley/man face painted directly onto the texture (no separate RBX TextureInstance node),
    replace mix_node.inputs['A'] with the sampled back-of-head skin color so the baked original face
    is cleanly hidden as soon as Setup runs (without touching Torso/Arms/Legs materials!).
    """
    if head_obj is None or mix_node is None:
        return False
    mat = head_obj.data.materials[0] if head_obj.data.materials else None
    if mat is None or not mat.use_nodes:
        return False
    # Standard rbxmonkey rigs separate decals with RBX TextureInstance — leave them untouched
    if mat.node_tree.nodes.get("RBX TextureInstance") is not None:
        return False
    a_in = mix_node.inputs.get("A")
    if a_in is None or not a_in.is_linked:
        return False
    src_node = a_in.links[0].from_node
    if src_node is None or src_node.type != 'TEX_IMAGE' or src_node.image is None:
        return False
    skin_rgba = _sample_head_skin_color(head_obj, src_node.image, head_frame=head_frame)
    if skin_rgba is None:
        return False
    for lk in list(a_in.links):
        links.remove(lk)
    a_in.default_value = skin_rgba
    head_obj["rbx_head_skin_rgb"] = [round(skin_rgba[0], 4), round(skin_rgba[1], 4), round(skin_rgba[2], 4)]
    return True


def _find_head_material_and_mix(head_obj):
    if not head_obj.data.materials:
        mat = bpy.data.materials.new(name=f"RBX_Head_{head_obj.name}")
        mat.use_nodes = True
        head_obj.data.materials.append(mat)

    mat = head_obj.data.materials[0]
    if mat.users > 1:
        mat = mat.copy()
        head_obj.data.materials[0] = mat

    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links

    bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        out_n = next((n for n in nodes if n.type == 'OUTPUT_MATERIAL'), None) or nodes.new("ShaderNodeOutputMaterial")
        links.new(bsdf.outputs[0], out_n.inputs[0])

    uv_node = nodes.get("RBX Surface UV")
    mix_node = nodes.get("RBX Overlay Mix")

    if mix_node is None:
        mix_node = nodes.new("ShaderNodeMix")
        mix_node.data_type = 'RGBA'
        mix_node.name = "RBX Overlay Mix"
        mix_node.location = (bsdf.location.x - 240, bsdf.location.y)
        bc_in = bsdf.inputs["Base Color"]
        if bc_in.is_linked:
            links.new(bc_in.links[0].from_socket, mix_node.inputs["A"])
        else:
            mix_node.inputs["A"].default_value = tuple(bc_in.default_value)
        links.new(mix_node.outputs["Result"], bc_in)

    return mat, mix_node, uv_node, bsdf


def _configure_driver_var(var, target_obj, data_path):
    """
    Configure a Blender driver variable.
    For PoseBone transform channels (location / rotation_euler / scale), uses
    TRANSFORMS + LOCAL_SPACE so Blender constraints (3D Look-At, Limit Location)
    are evaluated live in 2D Planes, Pupil shaders, and Cylindrical shaders!
    """
    import re
    m = re.match(r'^pose\.bones\["([^"]+)"\]\.(location|rotation_euler|scale)\[(\d+)\]$', data_path or "")
    if m and target_obj is not None and target_obj.type == 'ARMATURE':
        bone_name, prop_kind, idx_s = m.group(1), m.group(2), int(m.group(3))
        ttype_map = {
            ("location", 0): 'LOC_X',
            ("location", 1): 'LOC_Y',
            ("location", 2): 'LOC_Z',
            ("rotation_euler", 0): 'ROT_X',
            ("rotation_euler", 1): 'ROT_Y',
            ("rotation_euler", 2): 'ROT_Z',
            ("scale", 0): 'SCALE_X',
            ("scale", 1): 'SCALE_Y',
            ("scale", 2): 'SCALE_Z',
        }
        ttype = ttype_map.get((prop_kind, idx_s))
        if ttype is not None:
            var.type = 'TRANSFORMS'
            tgt = var.targets[0]
            tgt.id = target_obj
            tgt.bone_target = bone_name
            tgt.transform_type = ttype
            tgt.transform_space = 'LOCAL_SPACE'
            if prop_kind == "rotation_euler":
                tgt.rotation_mode = 'XYZ'
            return
    var.type = 'SINGLE_PROP'
    var.targets[0].id_type = 'OBJECT'
    var.targets[0].id = target_obj
    var.targets[0].data_path = data_path


def _upgrade_bone_drivers_to_transforms(head_obj, owner, rig_obj):
    """
    In-place upgrade of any legacy SINGLE_PROP pose.bones[...].(location|rotation_euler|scale)
    drivers on head_obj's 2D planes & materials to TRANSFORMS (LOCAL_SPACE) so existing rigs
    immediately respond to 3D Look-At constraints without needing a full re-setup!
    """
    if head_obj is None or rig_obj is None:
        return 0
    upgraded = 0
    objs = [head_obj] + _collect_character_planes(head_obj, owner)
    anim_holders = []
    for obj in objs:
        if obj.animation_data and obj.animation_data.drivers:
            anim_holders.append(obj.animation_data)
        for slot in obj.material_slots:
            mat = slot.material
            if mat and mat.use_nodes and mat.node_tree and mat.node_tree.animation_data and mat.node_tree.animation_data.drivers:
                anim_holders.append(mat.node_tree.animation_data)
    for anim in anim_holders:
        for fc in anim.drivers:
            drv = fc.driver
            if not drv:
                continue
            for var in drv.variables:
                if var.type != 'SINGLE_PROP' or not var.targets:
                    continue
                tgt = var.targets[0]
                dp = getattr(tgt, "data_path", "") or ""
                if tgt.id == rig_obj and dp.startswith('pose.bones["'):
                    _configure_driver_var(var, rig_obj, dp)
                    if var.type == 'TRANSFORMS':
                        upgraded += 1
    return upgraded


def _add_prop_driver(val_node, target_obj, data_path, expr="v"):
    val_node.outputs[0].driver_remove("default_value")
    fc = val_node.outputs[0].driver_add("default_value")
    drv = fc.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = "v"
    _configure_driver_var(var, target_obj, data_path)
    drv.expression = expr
    return fc


def _add_multi_prop_driver(val_node, target_obj, var_specs, expr):
    """Drive a ShaderNodeValue using multiple object properties: var_specs = [(var_name, data_path), ...]."""
    val_node.outputs[0].driver_remove("default_value")
    fc = val_node.outputs[0].driver_add("default_value")
    drv = fc.driver
    drv.type = 'SCRIPTED'
    for vname, dp in var_specs:
        var = drv.variables.new()
        var.name = vname
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT'
        var.targets[0].id = target_obj
        var.targets[0].data_path = dp
    drv.expression = expr
    return fc


def _build_cylindrical_coords(nodes, links, frame, bx, by, head_obj, front_yaw=0.0, rig_obj=None, head_frame=None):
    """
    Compute raw cylindrical angle theta in [-pi, +pi] (0 at character front) and vertical v_cyl in [0, 1].
    Using theta directly allows true 360° seamless WRAP(-pi, +pi) with ZERO back-of-head seam!
    Supports both Z-up standard heads and rotated (e.g. 90°-X OBJ) heads via rig_obj Object coordinates.
    """
    use_rig_coords = bool(head_frame is not None and head_frame.is_non_zup_head and rig_obj is not None)
    if use_rig_coords:
        center, size = head_frame.rig_center, head_frame.size
        front_yaw = 0.0
    else:
        center, size = _head_local_bounds(head_obj)
    head_h = max(size.z, 0.5)

    def mk(bl_id, name, dx, dy):
        n = nodes.new(bl_id)
        n.name = f"{NODE_PREFIX}CYL_{name}"
        n.parent = frame
        n.location = (bx + dx, by + dy)
        return n

    tc = mk("ShaderNodeTexCoord", "ObjCoord", -760, 0)
    if use_rig_coords:
        tc.object = rig_obj

    sub_c = mk("ShaderNodeVectorMath", "SubCenter", -580, 0)
    sub_c.operation = 'SUBTRACT'
    sub_c.inputs[1].default_value = (center.x, center.y, center.z)
    links.new(tc.outputs["Object"], sub_c.inputs[0])

    sep = mk("ShaderNodeSeparateXYZ", "SepP", -400, 0)
    links.new(sub_c.outputs["Vector"], sep.inputs["Vector"])

    neg_x = mk("ShaderNodeMath", "NegX", -220, 140)
    neg_x.operation = 'MULTIPLY'
    neg_x.inputs[1].default_value = -1.0
    links.new(sep.outputs["X"], neg_x.inputs[0])

    atan = mk("ShaderNodeMath", "Theta", -40, 140)
    atan.operation = 'ARCTAN2'
    links.new(neg_x.outputs[0], atan.inputs[0])
    links.new(sep.outputs["Y"], atan.inputs[1])

    theta_out = atan.outputs[0]
    if abs(front_yaw) > 1e-4:
        t_rot = mk("ShaderNodeMath", "ThetaYawSub", 80, 140)
        t_rot.operation = 'SUBTRACT'
        t_rot.inputs[1].default_value = float(front_yaw)
        links.new(theta_out, t_rot.inputs[0])

        t_wrap = mk("ShaderNodeMath", "ThetaYawWrap", 200, 140)
        t_wrap.operation = 'WRAP'
        t_wrap.inputs[1].default_value = -math.pi
        t_wrap.inputs[2].default_value = math.pi
        links.new(t_rot.outputs[0], t_wrap.inputs[0])
        theta_out = t_wrap.outputs[0]

    v_div = mk("ShaderNodeMath", "V_Scale", -220, -80)
    v_div.operation = 'DIVIDE'
    v_div.inputs[1].default_value = head_h * 0.85
    links.new(sep.outputs["Z"], v_div.inputs[0])

    v_cyl = mk("ShaderNodeMath", "V_Cyl", -40, -80)
    v_cyl.operation = 'ADD'
    v_cyl.inputs[1].default_value = 0.5
    links.new(v_div.outputs[0], v_cyl.inputs[0])

    return theta_out, v_cyl.outputs[0]


def _build_red_boundary_overlay(nodes, links, frame, bx, by, theta_sock, v_cyl_sock, driver_owner):
    """
    Draw a crisp RED rectangular boundary frame at the exact Roblox front-face zone
    when driver_owner.rbx_face_show_bounds is True!
    """
    def mk_math(op, name, dx, dy, v0=None, v1=None, v2=None):
        n = nodes.new("ShaderNodeMath")
        n.operation = op
        n.name = f"{NODE_PREFIX}BND_{name}"
        n.parent = frame
        n.location = (bx + dx, by + dy)
        if v0 is not None: n.inputs[0].default_value = v0
        if v1 is not None: n.inputs[1].default_value = v1
        if v2 is not None: n.inputs[2].default_value = v2
        return n

    # Roblox front boundary: |theta| <= 0.74 rad (~42° each side), |v - 0.5| <= 0.48
    abs_t = mk_math('ABSOLUTE', "AbsT", 0, 200)
    links.new(theta_sock, abs_t.inputs[0])

    v_c = mk_math('SUBTRACT', "VC", 0, 40, v1=0.5)
    links.new(v_cyl_sock, v_c.inputs[0])
    abs_v = mk_math('ABSOLUTE', "AbsV", 160, 40)
    links.new(v_c.outputs[0], abs_v.inputs[0])

    # Left/Right vertical red lines: | |theta| - 0.74 | < 0.025 AND |v-0.5| <= 0.49
    dt = mk_math('SUBTRACT', "DT", 180, 240, v1=0.74)
    links.new(abs_t.outputs[0], dt.inputs[0])
    adt = mk_math('ABSOLUTE', "ADT", 340, 240)
    links.new(dt.outputs[0], adt.inputs[0])
    on_t_edge = mk_math('LESS_THAN', "OnTEdge", 500, 240, v1=0.028)
    links.new(adt.outputs[0], on_t_edge.inputs[0])
    in_v = mk_math('LESS_THAN', "InV", 340, 120, v1=0.49)
    links.new(abs_v.outputs[0], in_v.inputs[0])
    v_bars = mk_math('MULTIPLY', "VBars", 660, 200)
    links.new(on_t_edge.outputs[0], v_bars.inputs[0])
    links.new(in_v.outputs[0], v_bars.inputs[1])

    # Top/Bottom horizontal red lines: | |v-0.5| - 0.48 | < 0.018 AND |theta| <= 0.76
    dv = mk_math('SUBTRACT', "DV", 340, -20, v1=0.48)
    links.new(abs_v.outputs[0], dv.inputs[0])
    adv = mk_math('ABSOLUTE', "ADV", 500, -20)
    links.new(dv.outputs[0], adv.inputs[0])
    on_v_edge = mk_math('LESS_THAN', "OnVEdge", 660, -20, v1=0.020)
    links.new(adv.outputs[0], on_v_edge.inputs[0])
    in_t = mk_math('LESS_THAN', "InT", 340, -140, v1=0.76)
    links.new(abs_t.outputs[0], in_t.inputs[0])
    h_bars = mk_math('MULTIPLY', "HBars", 820, -40)
    links.new(on_v_edge.outputs[0], h_bars.inputs[0])
    links.new(in_t.outputs[0], h_bars.inputs[1])

    border = mk_math('MAXIMUM', "Border", 980, 80)
    links.new(v_bars.outputs[0], border.inputs[0])
    links.new(h_bars.outputs[0], border.inputs[1])

    # Driven visibility toggle (driver_owner.rbx_face_show_bounds)
    val_show = nodes.new("ShaderNodeValue")
    val_show.name = f"{NODE_PREFIX}BND_Show"
    val_show.parent = frame
    val_show.location = (bx + 980, by - 120)
    _add_prop_driver(val_show, driver_owner, "rbx_face_show_bounds", "1.0 if v else 0.0")

    border_vis = mk_math('MULTIPLY', "BorderVis", 1160, 20)
    links.new(border.outputs[0], border_vis.inputs[0])
    links.new(val_show.outputs[0], border_vis.inputs[1])
    return border_vis.outputs[0]


def _build_atlas_sampler_chain(
    nodes, links, frame, prefix, bx, by,
    u_or_theta_sock, v_sock, atlas_img, cols, rows, total,
    idx_owner, idx_prop,
    is_cylindrical=False, rig_obj=None, ctrl_bone_name=None, head_scale=1.0,
    limit_owner=None, master_scale_bone=None
):
    """
    Build UV/360-Wrap + Scale + Bounds + Atlas lookup.
    When is_cylindrical=True:
      - Uses ShaderNodeMath('WRAP', -pi, +pi) on (theta - off_rad) so 360° wrap around the back
        of the head back to the front is 100% SEAMLESS with ZERO chopping!
      - When limit_owner.rbx_face_limit_enabled is True, clips strictly to the Roblox front zone
        (|theta| <= 0.74, |v - 0.5| <= 0.48) as well!
    """
    def mk(bl_id, name, dx, dy):
        n = nodes.new(bl_id)
        n.name = f"{NODE_PREFIX}{prefix}_{name}"
        n.parent = frame
        n.location = (bx + dx, by + dy)
        return n

    def mk_math(op, name, dx, dy, v0=None, v1=None, v2=None, clamp=False):
        n = mk("ShaderNodeMath", name, dx, dy)
        n.operation = op
        n.use_clamp = clamp
        if v0 is not None: n.inputs[0].default_value = v0
        if v1 is not None: n.inputs[1].default_value = v1
        if v2 is not None: n.inputs[2].default_value = v2
        return n

    front_clip_sock = None

    if is_cylindrical and rig_obj is not None and ctrl_bone_name:
        sens_rad = 1.48 / max(head_scale, 0.2)
        sens_v = 1.0 / max(head_scale, 0.2)

        vx = mk("ShaderNodeValue", "BoneX", 0, 200)
        _add_prop_driver(vx, rig_obj, f'pose.bones["{ctrl_bone_name}"].location[0]', f"-v * {sens_rad:.4f}")

        vy = mk("ShaderNodeValue", "BoneY", 0, 60)
        _add_prop_driver(vy, rig_obj, f'pose.bones["{ctrl_bone_name}"].location[1]', f"v * {sens_v:.4f}")

        vsx = mk("ShaderNodeValue", "BoneSX", 0, -80)
        if master_scale_bone:
            _add_multi_bone_val_driver(
                vsx, rig_obj,
                [("m", f'pose.bones["{master_scale_bone}"].scale[0]'), ("s", f'pose.bones["{ctrl_bone_name}"].scale[0]')],
                "max(0.15, m * s)",
            )
        else:
            _add_prop_driver(vsx, rig_obj, f'pose.bones["{ctrl_bone_name}"].scale[0]', "max(0.15, v)")

        vsy = mk("ShaderNodeValue", "BoneSY", 0, -200)
        if master_scale_bone:
            _add_multi_bone_val_driver(
                vsy, rig_obj,
                [("m", f'pose.bones["{master_scale_bone}"].scale[1]'), ("s", f'pose.bones["{ctrl_bone_name}"].scale[1]')],
                "max(0.15, m * s)",
            )
        else:
            _add_prop_driver(vsy, rig_obj, f'pose.bones["{ctrl_bone_name}"].scale[1]', "max(0.15, v)")

        vrot = mk("ShaderNodeValue", "BoneRot", 0, -320)
        _add_prop_driver(vrot, rig_obj, f'pose.bones["{ctrl_bone_name}"].rotation_euler[2]', "v")

        # Seamless 360° angular delta: WRAP(theta - off_rad, -pi, +pi)
        t_sub = mk_math('SUBTRACT', "T_Sub", 180, 200)
        links.new(u_or_theta_sock, t_sub.inputs[0])
        links.new(vx.outputs[0], t_sub.inputs[1])

        t_wrap = mk_math('WRAP', "T_Wrap", 340, 200, v1=-math.pi, v2=math.pi)
        links.new(t_sub.outputs[0], t_wrap.inputs[0])

        # Convert wrapped angle to centered local du in [-0.5, 0.5]: du = t_wrap / (1.48 * sx)
        sx_span = mk_math('MULTIPLY', "SX_Span", 340, 60, v1=1.48)
        links.new(vsx.outputs[0], sx_span.inputs[0])

        u_div = mk_math('DIVIDE', "U_Div", 500, 200)
        links.new(t_wrap.outputs[0], u_div.inputs[0])
        links.new(sx_span.outputs[0], u_div.inputs[1])

        # Vertical centered dv = (v_cyl - 0.5 - off_y) / sy
        v_sub1 = mk_math('SUBTRACT', "V_C0", 180, -40, v1=0.5)
        links.new(v_sock, v_sub1.inputs[0])
        v_sub2 = mk_math('SUBTRACT', "V_Off", 340, -40)
        links.new(v_sub1.outputs[0], v_sub2.inputs[0])
        links.new(vy.outputs[0], v_sub2.inputs[1])
        v_div = mk_math('DIVIDE', "V_DivS", 500, -40)
        links.new(v_sub2.outputs[0], v_div.inputs[0])
        links.new(vsy.outputs[0], v_div.inputs[1])

        # 2D in-plane roll around (0.5, 0.5)
        rcos = mk_math('COSINE', "RotCos", 340, -280)
        links.new(vrot.outputs[0], rcos.inputs[0])
        rsin = mk_math('SINE', "RotSin", 340, -400)
        links.new(vrot.outputs[0], rsin.inputs[0])

        duc = mk_math('MULTIPLY', "DU_Cos", 520, 120)
        links.new(u_div.outputs[0], duc.inputs[0])
        links.new(rcos.outputs[0], duc.inputs[1])
        dvs = mk_math('MULTIPLY', "DV_Sin", 520, 20)
        links.new(v_div.outputs[0], dvs.inputs[0])
        links.new(rsin.outputs[0], dvs.inputs[1])
        du_rot = mk_math('SUBTRACT', "DU_Rot", 600, 140)
        links.new(duc.outputs[0], du_rot.inputs[0])
        links.new(dvs.outputs[0], du_rot.inputs[1])

        dus = mk_math('MULTIPLY', "DU_Sin", 520, -140)
        links.new(u_div.outputs[0], dus.inputs[0])
        links.new(rsin.outputs[0], dus.inputs[1])
        dvc = mk_math('MULTIPLY', "DV_Cos", 520, -240)
        links.new(v_div.outputs[0], dvc.inputs[0])
        links.new(rcos.outputs[0], dvc.inputs[1])
        dv_rot = mk_math('ADD', "DV_Rot", 600, -160)
        links.new(dus.outputs[0], dv_rot.inputs[0])
        links.new(dvc.outputs[0], dv_rot.inputs[1])

        u_fin = mk_math('ADD', "U_Fin", 680, 200, v1=0.5)
        links.new(du_rot.outputs[0], u_fin.inputs[0])
        v_fin = mk_math('ADD', "V_Fin", 680, -40, v1=0.5)
        links.new(dv_rot.outputs[0], v_fin.inputs[0])

        u_use = u_fin.outputs[0]
        v_use = v_fin.outputs[0]

        # NOTE: Boundary limit locks the control bones (LIMIT_LOCATION) and export values,
        # without hard-clipping the PNG texture edges at the red guide line.
        front_clip_sock = None
    else:
        u_use = u_or_theta_sock
        v_use = v_sock

    # Strict [0, 1] UV bounds mask for the tile
    u_ge = mk_math('GREATER_THAN', "U_GE0", 820, 320, v1=-0.0001)
    u_le = mk_math('LESS_THAN',    "U_LE1", 820, 200, v1=1.0001)
    v_ge = mk_math('GREATER_THAN', "V_GE0", 820,  80, v1=-0.0001)
    v_le = mk_math('LESS_THAN',    "V_LE1", 820, -40, v1=1.0001)
    links.new(u_use, u_ge.inputs[0])
    links.new(u_use, u_le.inputs[0])
    links.new(v_use, v_ge.inputs[0])
    links.new(v_use, v_le.inputs[0])

    u_ok = mk_math('MULTIPLY', "U_OK", 1000, 260)
    v_ok = mk_math('MULTIPLY', "V_OK", 1000,  20)
    links.new(u_ge.outputs[0], u_ok.inputs[0])
    links.new(u_le.outputs[0], u_ok.inputs[1])
    links.new(v_ge.outputs[0], v_ok.inputs[0])
    links.new(v_le.outputs[0], v_ok.inputs[1])

    in_bounds = mk_math('MULTIPLY', "InBounds", 1180, 140)
    links.new(u_ok.outputs[0], in_bounds.inputs[0])
    links.new(v_ok.outputs[0], in_bounds.inputs[1])

    # Clamped local cell UV
    u_mr = mk("ShaderNodeMapRange", "U_Clamp", 820, -220)
    u_mr.clamp = True
    u_mr.inputs["From Min"].default_value = 0.0
    u_mr.inputs["From Max"].default_value = 1.0
    u_mr.inputs["To Min"].default_value = 0.004
    u_mr.inputs["To Max"].default_value = 0.996
    links.new(u_use, u_mr.inputs["Value"])

    v_mr = mk("ShaderNodeMapRange", "V_Clamp", 820, -440)
    v_mr.clamp = True
    v_mr.inputs["From Min"].default_value = 0.0
    v_mr.inputs["From Max"].default_value = 1.0
    v_mr.inputs["To Min"].default_value = 0.004
    v_mr.inputs["To Max"].default_value = 0.996
    links.new(v_use, v_mr.inputs["Value"])

    # Driven slot index
    val_idx = mk("ShaderNodeValue", "Index", 420, -600)
    _add_prop_driver(val_idx, idx_owner, idx_prop, f"max(0, min({total - 1}, int(round(v))))")

    idx_eps = mk_math('ADD', "IdxEps", 580, -600, v1=0.001)
    links.new(val_idx.outputs[0], idx_eps.inputs[0])
    idx_flr = mk_math('FLOOR', "IdxFloor", 740, -600)
    links.new(idx_eps.outputs[0], idx_flr.inputs[0])

    col_mod = mk_math('MODULO', "Col", 920, -560, v1=float(cols))
    links.new(idx_flr.outputs[0], col_mod.inputs[0])

    row_div = mk_math('DIVIDE', "RowDiv", 920, -700, v1=float(cols))
    links.new(idx_flr.outputs[0], row_div.inputs[0])
    row_flr = mk_math('FLOOR', "Row", 1080, -700)
    links.new(row_div.outputs[0], row_flr.inputs[0])

    u_add = mk_math('ADD', "U_Add", 1080, -220)
    links.new(u_mr.outputs["Result"], u_add.inputs[0])
    links.new(col_mod.outputs[0], u_add.inputs[1])
    u_atlas = mk_math('DIVIDE', "U_Atlas", 1240, -220, v1=float(cols))
    links.new(u_add.outputs[0], u_atlas.inputs[0])

    v_add = mk_math('ADD', "V_Add", 1080, -440)
    links.new(v_mr.outputs["Result"], v_add.inputs[0])
    links.new(row_flr.outputs[0], v_add.inputs[1])
    v_atlas = mk_math('DIVIDE', "V_Atlas", 1240, -440, v1=float(rows))
    links.new(v_add.outputs[0], v_atlas.inputs[0])

    comb_uv = mk("ShaderNodeCombineXYZ", "AtlasUV", 1400, -320)
    links.new(u_atlas.outputs[0], comb_uv.inputs["X"])
    links.new(v_atlas.outputs[0], comb_uv.inputs["Y"])

    atlas_tex = mk("ShaderNodeTexImage", "AtlasTex", 1580, -240)
    atlas_tex.image = atlas_img
    atlas_tex.extension = 'CLIP'
    links.new(comb_uv.outputs["Vector"], atlas_tex.inputs["Vector"])

    alpha_mask = mk_math('MULTIPLY', "AlphaMask", 1860, -60)
    links.new(atlas_tex.outputs["Alpha"], alpha_mask.inputs[0])
    links.new(in_bounds.outputs[0], alpha_mask.inputs[1])

    if front_clip_sock is not None:
        alpha_final = mk_math('MULTIPLY', "AlphaLim", 2020, -60)
        links.new(alpha_mask.outputs[0], alpha_final.inputs[0])
        links.new(front_clip_sock, alpha_final.inputs[1])
        return atlas_tex.outputs["Color"], alpha_final.outputs[0]

    return atlas_tex.outputs["Color"], alpha_mask.outputs[0]


def _hide_imported_studio_face_proxies(head_obj):
    """If the rig was exported from Studio via rbxmonkey AFTER running RBXFaceStudio setup,
    hide the empty RBXEyePart / RBXMouthPart / RBXFullFacePart proxy meshes in Blender so they don't cover the shader."""
    proxy_tokens = ("rbxeyepart", "rbxlefteyepart", "rbxrighteyepart", "rbxmouthpart", "rbxfullfacepart")
    for obj in bpy.data.objects:
        if obj == head_obj or obj.type != 'MESH':
            continue
        low = obj.name.lower()
        if any(tok in low for tok in proxy_tokens):
            obj.hide_viewport = True
            obj.hide_render = True


def _link_rbxmonkey_motor_bones(driver_owner, rig_obj, head_obj):
    """If the R6/R15 Armature was imported from Studio via rbxmonkey AFTER RBXFaceStudio setup,
    it contains native Motor6D bones: RBXFullFacePart, RBXEyePart, RBXMouthPart.
    Cleanly clear any legacy local-axis drivers, zero/lock their transforms, and hide them
    so rbxmonkey never exports wrong-axis face rotations/offsets into the body KeyframeSequence!
    Accurate face motion is exported via JSON and applied in Studio with computeOrbitCFrame."""
    if not driver_owner or driver_owner.type != 'ARMATURE':
        return

    for m_bone in ("RBXFullFacePart", "RBXEyePart", "RBXLeftEyePart", "RBXRightEyePart", "RBXMouthPart"):
        pb = driver_owner.pose.bones.get(m_bone)
        db = driver_owner.data.bones.get(m_bone)
        if pb is None or db is None:
            continue

        # Hide the helper bone reliably in Blender 4.x & 5.0+ so only Face_Ctrl / Eye_Ctrl / Mouth_Ctrl show
        set_bone_hidden(driver_owner, m_bone, True)

        # Remove any old drivers on this bone so rbxmonkey exports clean identity poses
        if driver_owner.animation_data and driver_owner.animation_data.drivers:
            for dp in (
                f'pose.bones["{m_bone}"].location',
                f'pose.bones["{m_bone}"].rotation_euler',
                f'pose.bones["{m_bone}"].rotation_quaternion',
            ):
                for idx in (0, 1, 2, 3):
                    try:
                        driver_owner.driver_remove(dp, idx)
                    except TypeError:
                        pass

        # Reset & lock transforms so accidental rotation/drift never occurs on these frames
        pb.rotation_mode = 'XYZ'
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.lock_location = (True, True, True)
        pb.lock_rotation = (True, True, True)
        pb.lock_rotation_w = True


def remove_face_planes(head_obj):
    """Remove any 2D Decal Plane preview objects created for head_obj."""
    if head_obj is None:
        return
    safe = head_obj.name.replace("/", "_")
    prefixes = [
        f"RBX_FullFacePlane_{safe}",
        f"RBX_EyePlane_{safe}",
        f"RBX_LeftEyePlane_{safe}",
        f"RBX_RightEyePlane_{safe}",
        f"RBX_MouthPlane_{safe}",
        f"RBX_ExtraPlane_{safe}",
    ] + [f"RBX_ExtraPlane_{i}_{safe}" for i in range(2, MAX_EXTRA_LAYERS + 1)]
    for name in prefixes:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            mesh_data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if mesh_data and mesh_data.users == 0:
                bpy.data.meshes.remove(mesh_data)
    for key in ["rbx_plane_full", "rbx_plane_eye", "rbx_plane_left_eye", "rbx_plane_right_eye", "rbx_plane_mouth", "rbx_plane_extra"] + [f"rbx_plane_extra_{i}" for i in range(2, MAX_EXTRA_LAYERS + 1)]:
        if key in head_obj:
            del head_obj[key]


def _add_obj_visibility_driver(plane_obj, prop_name, driver_owner, var_specs, hide_expr):
    """Drive plane_obj.hide_viewport / hide_render so inactive planes are 100% hidden in ALL shading modes."""
    try:
        plane_obj.driver_remove(prop_name)
    except TypeError:
        pass
    fc = plane_obj.driver_add(prop_name)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    for vname, dp in var_specs:
        var = drv.variables.new()
        var.name = vname
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT'
        var.targets[0].id = driver_owner
        var.targets[0].data_path = dp
    drv.expression = hide_expr
    return fc


def _add_obj_transform_driver(plane_obj, prop_name, index, rig_obj, bone_data_path, expr):
    """Attach a scripted driver from a FaceRig pose bone property to a plane object transform channel."""
    try:
        plane_obj.driver_remove(prop_name, index)
    except TypeError:
        pass
    fc = plane_obj.driver_add(prop_name, index)
    drv = fc.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = "v"
    _configure_driver_var(var, rig_obj, bone_data_path)
    drv.expression = expr
    return fc


def _add_bone_val_driver(val_node, rig_obj, bone_data_path, expr="v"):
    try:
        val_node.outputs[0].driver_remove("default_value")
    except TypeError:
        pass
    fc = val_node.outputs[0].driver_add("default_value")
    drv = fc.driver
    drv.type = 'SCRIPTED'
    var = drv.variables.new()
    var.name = "v"
    _configure_driver_var(var, rig_obj, bone_data_path)
    drv.expression = expr
    return fc


def _add_multi_bone_val_driver(val_node, rig_obj, var_specs, expr):
    try:
        val_node.outputs[0].driver_remove("default_value")
    except TypeError:
        pass
    fc = val_node.outputs[0].driver_add("default_value")
    drv = fc.driver
    drv.type = 'SCRIPTED'
    for vname, dp in var_specs:
        var = drv.variables.new()
        var.name = vname
        _configure_driver_var(var, rig_obj, dp)
    drv.expression = expr
    return fc


def _build_plane_atlas_material(mat_name, atlas_img, cols, rows, total, driver_owner, idx_prop, vis_expr=None, vis_prop=None, vis_vars=None, pupil_cfg=None):
    """Build a crisp transparent 2D Decal Plane material using the existing atlas sampler chain."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = 'BLEND'
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = 'BLENDED'

    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()

    frame = nodes.new("NodeFrame")
    frame.name = FRAME_NAME
    frame.label = f"RBX 2D Plane Decal ({idx_prop})"

    uv_node = nodes.new("ShaderNodeUVMap")
    uv_node.name = NODE_PREFIX + "PlaneUV"
    uv_node.parent = frame
    uv_node.location = (-1600, 0)
    uv_node.uv_map = "UVMap"

    sep = nodes.new("ShaderNodeSeparateXYZ")
    sep.name = NODE_PREFIX + "PlaneSepUV"
    sep.parent = frame
    sep.location = (-1400, 0)
    links.new(uv_node.outputs["UV"], sep.inputs["Vector"])

    col_sock, alpha_sock = _build_atlas_sampler_chain(
        nodes, links, frame, "PLANE", -1100, 0,
        sep.outputs["X"], sep.outputs["Y"],
        atlas_img, cols, rows, total,
        driver_owner, idx_prop,
        is_cylindrical=False,
    )

    final_col = col_sock
    if pupil_cfg is not None:
        # Composite one or more movable Pupil layers (Master Pupil + Individual Left/Right Pupils)
        # over the Eye PNG, with optional Eye-Alpha Masking (OFF = Roblox 1:1, ON = Blender Clipped).
        p_rig = pupil_cfg["rig_obj"]
        p_w = max(float(pupil_cfg["plane_w"]), 0.05)
        p_h = max(float(pupil_cfg["plane_h"]), 0.05)
        eye_base_alpha = alpha_sock

        p_en_val = nodes.new("ShaderNodeValue")
        p_en_val.name = NODE_PREFIX + "PupilEnable"
        p_en_val.parent = frame
        p_en_val.location = (620, -520)
        if pupil_cfg.get("enable_vars") and pupil_cfg.get("enable_expr"):
            _add_multi_prop_driver(p_en_val, driver_owner, pupil_cfg["enable_vars"], pupil_cfg["enable_expr"])
        elif pupil_cfg.get("enable_always"):
            p_en_val.outputs[0].default_value = 1.0
        else:
            _add_prop_driver(p_en_val, driver_owner, pupil_cfg.get("enable_prop", "rbx_face_pupil_enabled"), "1.0 if int(round(v)) >= 1 else 0.0")

        p_clip_val = nodes.new("ShaderNodeValue")
        p_clip_val.name = NODE_PREFIX + "PupilClip"
        p_clip_val.parent = frame
        p_clip_val.location = (760, -560)
        _add_prop_driver(p_clip_val, driver_owner, "rbx_face_pupil_clip", "1.0 if int(round(v)) >= 1 else 0.0")

        layers = pupil_cfg.get("layers")
        if not layers:
            layers = [{
                "tag": "PUPIL",
                "idx_prop": pupil_cfg["idx_prop"],
                "master_bone": pupil_cfg.get("ctrl_bone", "Pupil_Ctrl"),
                "sub_bone": None,
            }]

        def _shift_rot_scale_uv(u_in, v_in, shift_u, shift_v, scale_u, scale_v, rot_val, y_pos):
            # Center UV around (0.5, 0.5) + apply shift, then 2D in-plane roll, then scale, then re-center
            u_c = nodes.new("ShaderNodeMath")
            u_c.operation = 'SUBTRACT'
            u_c.inputs[1].default_value = 0.5
            u_c.parent = frame
            u_c.location = (-1460, y_pos)
            links.new(u_in, u_c.inputs[0])

            u_sh = nodes.new("ShaderNodeMath")
            u_sh.operation = 'ADD'
            u_sh.parent = frame
            u_sh.location = (-1380, y_pos)
            links.new(u_c.outputs[0], u_sh.inputs[0])
            links.new(shift_u, u_sh.inputs[1])

            v_c = nodes.new("ShaderNodeMath")
            v_c.operation = 'SUBTRACT'
            v_c.inputs[1].default_value = 0.5
            v_c.parent = frame
            v_c.location = (-1460, y_pos - 160)
            links.new(v_in, v_c.inputs[0])

            v_sh = nodes.new("ShaderNodeMath")
            v_sh.operation = 'ADD'
            v_sh.parent = frame
            v_sh.location = (-1380, y_pos - 160)
            links.new(v_c.outputs[0], v_sh.inputs[0])
            links.new(shift_v, v_sh.inputs[1])

            rcos = nodes.new("ShaderNodeMath")
            rcos.operation = 'COSINE'
            rcos.parent = frame
            rcos.location = (-1380, y_pos - 280)
            links.new(rot_val, rcos.inputs[0])

            rsin = nodes.new("ShaderNodeMath")
            rsin.operation = 'SINE'
            rsin.parent = frame
            rsin.location = (-1380, y_pos - 360)
            links.new(rot_val, rsin.inputs[0])

            # du_rot = u_sh * cos - v_sh * sin; dv_rot = u_sh * sin + v_sh * cos
            uc = nodes.new("ShaderNodeMath"); uc.operation = 'MULTIPLY'; uc.parent = frame; uc.location = (-1300, y_pos + 20)
            links.new(u_sh.outputs[0], uc.inputs[0]); links.new(rcos.outputs[0], uc.inputs[1])
            vs = nodes.new("ShaderNodeMath"); vs.operation = 'MULTIPLY'; vs.parent = frame; vs.location = (-1300, y_pos - 60)
            links.new(v_sh.outputs[0], vs.inputs[0]); links.new(rsin.outputs[0], vs.inputs[1])
            du_r = nodes.new("ShaderNodeMath"); du_r.operation = 'SUBTRACT'; du_r.parent = frame; du_r.location = (-1220, y_pos)
            links.new(uc.outputs[0], du_r.inputs[0]); links.new(vs.outputs[0], du_r.inputs[1])

            us = nodes.new("ShaderNodeMath"); us.operation = 'MULTIPLY'; us.parent = frame; us.location = (-1300, y_pos - 140)
            links.new(u_sh.outputs[0], us.inputs[0]); links.new(rsin.outputs[0], us.inputs[1])
            vc = nodes.new("ShaderNodeMath"); vc.operation = 'MULTIPLY'; vc.parent = frame; vc.location = (-1300, y_pos - 220)
            links.new(v_sh.outputs[0], vc.inputs[0]); links.new(rcos.outputs[0], vc.inputs[1])
            dv_r = nodes.new("ShaderNodeMath"); dv_r.operation = 'ADD'; dv_r.parent = frame; dv_r.location = (-1220, y_pos - 160)
            links.new(us.outputs[0], dv_r.inputs[0]); links.new(vc.outputs[0], dv_r.inputs[1])

            u_div = nodes.new("ShaderNodeMath"); u_div.operation = 'DIVIDE'; u_div.parent = frame; u_div.location = (-1140, y_pos)
            links.new(du_r.outputs[0], u_div.inputs[0]); links.new(scale_u, u_div.inputs[1])
            u_out = nodes.new("ShaderNodeMath"); u_out.operation = 'ADD'; u_out.inputs[1].default_value = 0.5; u_out.parent = frame; u_out.location = (-1080, y_pos)
            links.new(u_div.outputs[0], u_out.inputs[0])

            v_div = nodes.new("ShaderNodeMath"); v_div.operation = 'DIVIDE'; v_div.parent = frame; v_div.location = (-1140, y_pos - 160)
            links.new(dv_r.outputs[0], v_div.inputs[0]); links.new(scale_v, v_div.inputs[1])
            v_out = nodes.new("ShaderNodeMath"); v_out.operation = 'ADD'; v_out.inputs[1].default_value = 0.5; v_out.parent = frame; v_out.location = (-1080, y_pos - 160)
            links.new(v_div.outputs[0], v_out.inputs[0])
            return u_out.outputs[0], v_out.outputs[0]

        for li, lyr in enumerate(layers):
            l_tag = lyr["tag"]
            l_idx = lyr["idx_prop"]
            m_bone = lyr["master_bone"]
            s_bone = lyr.get("sub_bone")
            y_off = -420 - li * 520

            px_val = nodes.new("ShaderNodeValue")
            px_val.name = NODE_PREFIX + f"{l_tag}_ShiftU"
            px_val.parent = frame
            px_val.location = (-1600, y_off)

            py_val = nodes.new("ShaderNodeValue")
            py_val.name = NODE_PREFIX + f"{l_tag}_ShiftV"
            py_val.parent = frame
            py_val.location = (-1600, y_off - 100)

            psx_val = nodes.new("ShaderNodeValue")
            psx_val.name = NODE_PREFIX + f"{l_tag}_ScaleU"
            psx_val.parent = frame
            psx_val.location = (-1600, y_off - 200)

            psy_val = nodes.new("ShaderNodeValue")
            psy_val.name = NODE_PREFIX + f"{l_tag}_ScaleV"
            psy_val.parent = frame
            psy_val.location = (-1600, y_off - 300)

            prot_val = nodes.new("ShaderNodeValue")
            prot_val.name = NODE_PREFIX + f"{l_tag}_RotZ"
            prot_val.parent = frame
            prot_val.location = (-1600, y_off - 400)

            if s_bone:
                _add_multi_bone_val_driver(
                    px_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[0]'), ("m", f'pose.bones["{m_bone}"].location[0]'), ("s", f'pose.bones["{s_bone}"].location[0]')],
                    f"(m + s) / ({p_w:.6f} * max(0.15, e))",
                )
                _add_multi_bone_val_driver(
                    py_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[1]'), ("m", f'pose.bones["{m_bone}"].location[1]'), ("s", f'pose.bones["{s_bone}"].location[1]')],
                    f"-(m + s) / ({p_h:.6f} * max(0.15, e))",
                )
                _add_multi_bone_val_driver(
                    psx_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[0]'), ("m", f'pose.bones["{m_bone}"].scale[0]'), ("s", f'pose.bones["{s_bone}"].scale[0]')],
                    "max(0.15, m * s) / max(0.15, e)",
                )
                _add_multi_bone_val_driver(
                    psy_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[1]'), ("m", f'pose.bones["{m_bone}"].scale[1]'), ("s", f'pose.bones["{s_bone}"].scale[1]')],
                    "max(0.15, m * s) / max(0.15, e)",
                )
                _add_multi_bone_val_driver(
                    prot_val, p_rig,
                    [("m", f'pose.bones["{m_bone}"].rotation_euler[2]'), ("s", f'pose.bones["{s_bone}"].rotation_euler[2]')],
                    "m + s",
                )
            else:
                _add_multi_bone_val_driver(
                    px_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[0]'), ("m", f'pose.bones["{m_bone}"].location[0]')],
                    f"m / ({p_w:.6f} * max(0.15, e))",
                )
                _add_multi_bone_val_driver(
                    py_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[1]'), ("m", f'pose.bones["{m_bone}"].location[1]')],
                    f"-m / ({p_h:.6f} * max(0.15, e))",
                )
                _add_multi_bone_val_driver(
                    psx_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[0]'), ("m", f'pose.bones["{m_bone}"].scale[0]')],
                    "max(0.15, m) / max(0.15, e)",
                )
                _add_multi_bone_val_driver(
                    psy_val, p_rig,
                    [("e", 'pose.bones["Eye_Ctrl"].scale[1]'), ("m", f'pose.bones["{m_bone}"].scale[1]')],
                    "max(0.15, m) / max(0.15, e)",
                )
                _add_bone_val_driver(prot_val, p_rig, f'pose.bones["{m_bone}"].rotation_euler[2]', "v")

            p_u_sock, p_v_sock = _shift_rot_scale_uv(
                sep.outputs["X"], sep.outputs["Y"],
                px_val.outputs[0], py_val.outputs[0],
                psx_val.outputs[0], psy_val.outputs[0],
                prot_val.outputs[0], y_off - 40,
            )

            p_col_sock, p_alpha_sock = _build_atlas_sampler_chain(
                nodes, links, frame, l_tag, -1020, y_off - 140,
                p_u_sock, p_v_sock,
                atlas_img, cols, rows, total,
                driver_owner, l_idx,
                is_cylindrical=False,
            )

            p_en_mul = nodes.new("ShaderNodeMath")
            p_en_mul.operation = 'MULTIPLY'
            p_en_mul.use_clamp = True
            p_en_mul.parent = frame
            p_en_mul.location = (760, y_off - 20)
            links.new(p_alpha_sock, p_en_mul.inputs[0])
            links.new(p_en_val.outputs[0], p_en_mul.inputs[1])

            p_mask_mul = nodes.new("ShaderNodeMath")
            p_mask_mul.operation = 'MULTIPLY'
            p_mask_mul.use_clamp = True
            p_mask_mul.parent = frame
            p_mask_mul.location = (860, y_off + 80)
            links.new(p_en_mul.outputs[0], p_mask_mul.inputs[0])
            links.new(eye_base_alpha, p_mask_mul.inputs[1])

            p_eff_alpha = nodes.new("ShaderNodeMix")
            p_eff_alpha.data_type = 'FLOAT'
            p_eff_alpha.clamp_factor = True
            p_eff_alpha.clamp_result = True
            p_eff_alpha.parent = frame
            p_eff_alpha.location = (940, y_off - 20)
            links.new(p_clip_val.outputs[0], p_eff_alpha.inputs["Factor"])
            links.new(p_en_mul.outputs[0], p_eff_alpha.inputs["A"])
            links.new(p_mask_mul.outputs[0], p_eff_alpha.inputs["B"])

            p_mix_col = nodes.new("ShaderNodeMix")
            p_mix_col.data_type = 'RGBA'
            p_mix_col.blend_type = 'MIX'
            p_mix_col.clamp_factor = True
            p_mix_col.parent = frame
            p_mix_col.location = (1040 + li * 80, y_off + 140)
            links.new(p_eff_alpha.outputs["Result"], p_mix_col.inputs["Factor"])
            links.new(final_col, p_mix_col.inputs["A"])
            links.new(p_col_sock, p_mix_col.inputs["B"])
            final_col = p_mix_col.outputs["Result"]

            p_comb_alpha = nodes.new("ShaderNodeMath")
            p_comb_alpha.operation = 'MAXIMUM'
            p_comb_alpha.use_clamp = True
            p_comb_alpha.parent = frame
            p_comb_alpha.location = (1040 + li * 80, y_off - 20)
            links.new(alpha_sock, p_comb_alpha.inputs[0])
            links.new(p_eff_alpha.outputs["Result"], p_comb_alpha.inputs[1])
            alpha_sock = p_comb_alpha.outputs[0]

    final_alpha = alpha_sock
    if vis_expr and (vis_vars or vis_prop):
        vis_val = nodes.new("ShaderNodeValue")
        vis_val.name = NODE_PREFIX + "VisGate"
        vis_val.parent = frame
        vis_val.location = (820, -240)
        if vis_vars:
            _add_multi_prop_driver(vis_val, driver_owner, vis_vars, vis_expr)
        else:
            _add_prop_driver(vis_val, driver_owner, vis_prop, vis_expr)

        vis_mul = nodes.new("ShaderNodeMath")
        vis_mul.operation = 'MULTIPLY'
        vis_mul.use_clamp = True
        vis_mul.name = NODE_PREFIX + "VisMul"
        vis_mul.parent = frame
        vis_mul.location = (980, -80)
        links.new(alpha_sock, vis_mul.inputs[0])
        links.new(vis_val.outputs[0], vis_mul.inputs[1])
        final_alpha = vis_mul.outputs[0]

    transp = nodes.new("ShaderNodeBsdfTransparent")
    transp.name = NODE_PREFIX + "Transp"
    transp.parent = frame
    transp.location = (1140, 120)

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.name = NODE_PREFIX + "BSDF"
    bsdf.parent = frame
    bsdf.location = (1140, -140)
    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = 0.75
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.0
    links.new(final_col, bsdf.inputs["Base Color"])

    mix_sh = nodes.new("ShaderNodeMixShader")
    mix_sh.name = NODE_PREFIX + "MixShader"
    mix_sh.parent = frame
    mix_sh.location = (1460, 0)
    links.new(final_alpha, mix_sh.inputs["Fac"])
    links.new(transp.outputs["BSDF"], mix_sh.inputs[1])
    links.new(bsdf.outputs["BSDF"], mix_sh.inputs[2])

    out_n = nodes.new("ShaderNodeOutputMaterial")
    out_n.name = NODE_PREFIX + "Output"
    out_n.parent = frame
    out_n.location = (1680, 0)
    links.new(mix_sh.outputs["Shader"], out_n.inputs["Surface"])

    return mat


def _ensure_face_plane(
    head_obj, rig_obj, driver_owner, kind, ctrl_bone_name,
    atlas_img, cols, rows, total, idx_prop, z_extra_studs,
    vis_expr=None, vis_prop=None, vis_vars=None, mode='HYBRID'
):
    """
    Create or update a Roblox-1:1 2D Decal Plane in front of head_obj:
      - Exact 0.84x head size (matching Roblox RBXFullFacePart / RBXEyePart / RBXLeftEyePart / RBXRightEyePart / RBXMouthPart / RBXExtraPart)
      - Exact Roblox Studio head clearance
      - Driven by control bones using the exact same orbit math as Roblox Studio!
    """
    safe = head_obj.name.replace("/", "_")
    obj_name_map = {
        "FULL": f"RBX_FullFacePlane_{safe}",
        "EYE": f"RBX_EyePlane_{safe}",
        "LEFT_EYE": f"RBX_LeftEyePlane_{safe}",
        "RIGHT_EYE": f"RBX_RightEyePlane_{safe}",
        "MOUTH": f"RBX_MouthPlane_{safe}",
        "EXTRA": f"RBX_ExtraPlane_{safe}",
    }
    prop_key_map = {
        "FULL": "rbx_plane_full",
        "EYE": "rbx_plane_eye",
        "LEFT_EYE": "rbx_plane_left_eye",
        "RIGHT_EYE": "rbx_plane_right_eye",
        "MOUTH": "rbx_plane_mouth",
        "EXTRA": "rbx_plane_extra",
    }
    for ei in range(2, MAX_EXTRA_LAYERS + 1):
        obj_name_map[f"EXTRA_{ei}"] = f"RBX_ExtraPlane_{ei}_{safe}"
        prop_key_map[f"EXTRA_{ei}"] = f"rbx_plane_extra_{ei}"
    plane_name = obj_name_map[kind]

    hf = rig_resolver.compute_head_frame(head_obj, driver_owner)
    center, size = hf.rig_center, hf.size
    head_scale = hf.head_scale
    # Exact 0.84 factor matching Roblox Studio RBXFaceStudio v5.0
    w = max(size.x, 0.5) * 0.84
    h = max(size.z, 0.5) * 0.84
    # Extra micro-clearance in Blender viewport so rounded R6 Head mesh apex never clips through the 2D plane
    head_depth = max(size.y, 0.5)
    r_orbit = head_depth * 0.5 + max((0.012 + z_extra_studs * 2.5) * (head_depth / 1.2), 0.010)
    sens_rad = 1.48 / max(head_scale, 0.2)

    mesh_name = f"{plane_name}_Mesh"
    mesh = bpy.data.meshes.get(mesh_name)
    if mesh is None:
        mesh = bpy.data.meshes.new(mesh_name)
    mesh.clear_geometry()

    # For Eye planes that host the movable Pupil layer, pad the quad by 2.6x with extended UVs
    # so unclipped (Roblox 1:1) pupils can travel far outside the eye without being cut off at the plane edge!
    pad = 2.6 if kind in ("EYE", "LEFT_EYE", "RIGHT_EYE") else 1.0
    hw = w * 0.5 * pad
    hh = h * 0.5 * pad
    uv_lo = 0.5 - 0.5 * pad
    uv_hi = 0.5 + 0.5 * pad
    # Facing +Y (character FRONT in rig_obj local space); +X is viewer-left (U=0), -X is viewer-right (U=1)
    verts = [
        (hw, 0.0, -hh),
        (-hw, 0.0, -hh),
        (-hw, 0.0, hh),
        (hw, 0.0, hh),
    ]
    faces = [(0, 1, 2, 3)]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(uv_lo, uv_lo), (uv_hi, uv_lo), (uv_hi, uv_hi), (uv_lo, uv_hi)]
    for loop_idx, uv in enumerate(uvs):
        uv_layer.data[loop_idx].uv = uv
    mesh.update()

    plane_obj = bpy.data.objects.get(plane_name)
    if plane_obj is None:
        plane_obj = bpy.data.objects.new(plane_name, mesh)
        col = rig_resolver.resolve_safe_collection(head_obj, driver_owner)
        col.objects.link(plane_obj)
    else:
        plane_obj.data = mesh

    plane_obj.parent = rig_obj
    plane_obj.parent_type = 'OBJECT'
    plane_obj.matrix_parent_inverse.identity()
    plane_obj.rotation_mode = 'XYZ'
    plane_obj.location = (center.x, center.y + r_orbit, center.z)
    plane_obj.rotation_euler = (0.0, 0.0, 0.0)
    plane_obj.scale = (1.0, 1.0, 1.0)
    plane_obj.hide_viewport = False
    plane_obj.hide_render = False
    plane_obj.hide_select = True
    if hasattr(plane_obj, "visible_shadow"):
        plane_obj.visible_shadow = False

    pupil_cfg = None
    if kind == "EYE" and mode in ('PUPIL_EYE', 'HYBRID'):
        pupil_cfg = {
            "rig_obj": rig_obj,
            "plane_w": w,
            "plane_h": h,
            "layers": [
                {"tag": "PUPIL",  "idx_prop": "rbx_pupil_index",       "master_bone": "Pupil_Ctrl", "sub_bone": None},
                {"tag": "LPUPIL", "idx_prop": "rbx_left_pupil_index",  "master_bone": "Pupil_Ctrl", "sub_bone": "LeftPupil_Ctrl"},
                {"tag": "RPUPIL", "idx_prop": "rbx_right_pupil_index", "master_bone": "Pupil_Ctrl", "sub_bone": "RightPupil_Ctrl"},
            ],
        }
        if mode == 'PUPIL_EYE':
            pupil_cfg["enable_always"] = True
        else:
            pupil_cfg["enable_vars"] = [("sw", "rbx_face_layer_switch")]
            pupil_cfg["enable_expr"] = "1.0 if int(round(sw)) == 2 else 0.0"

    mat = _build_plane_atlas_material(
        f"RBX_PlaneMat_{kind}_{safe}",
        atlas_img, cols, rows, total,
        driver_owner, idx_prop,
        vis_expr=vis_expr,
        vis_prop=vis_prop,
        vis_vars=vis_vars,
        pupil_cfg=pupil_cfg,
    )
    plane_obj.data.materials.clear()
    plane_obj.data.materials.append(mat)

    # Exact Roblox Studio computeOrbitCFrame motion + 2D in-plane roll driven by control bone
    loc_x_dp = f'pose.bones["{ctrl_bone_name}"].location[0]'
    loc_y_dp = f'pose.bones["{ctrl_bone_name}"].location[1]'
    rot_z_dp = f'pose.bones["{ctrl_bone_name}"].rotation_euler[2]'
    scl_x_dp = f'pose.bones["{ctrl_bone_name}"].scale[0]'
    scl_y_dp = f'pose.bones["{ctrl_bone_name}"].scale[1]'

    _add_obj_transform_driver(
        plane_obj, "location", 0, rig_obj, loc_x_dp,
        f"{center.x:.6f} + {r_orbit:.6f} * sin(v * {sens_rad:.6f})",
    )
    _add_obj_transform_driver(
        plane_obj, "location", 1, rig_obj, loc_x_dp,
        f"{center.y:.6f} + {r_orbit:.6f} * cos(v * {sens_rad:.6f})",
    )
    _add_obj_transform_driver(
        plane_obj, "location", 2, rig_obj, loc_y_dp,
        f"{center.z:.6f} + v",
    )
    _add_obj_transform_driver(
        plane_obj, "rotation_euler", 1, rig_obj, rot_z_dp,
        "-v",
    )
    _add_obj_transform_driver(
        plane_obj, "rotation_euler", 2, rig_obj, loc_x_dp,
        f"-v * {sens_rad:.6f}",
    )
    _add_obj_transform_driver(
        plane_obj, "scale", 0, rig_obj, scl_x_dp,
        "max(0.15, v)",
    )
    _add_obj_transform_driver(
        plane_obj, "scale", 2, rig_obj, scl_y_dp,
        "max(0.15, v)",
    )

    # Also drive hide_viewport & hide_render so inactive mode/layer planes are 100% invisible in every shading mode!
    if vis_expr and (vis_vars or vis_prop):
        specs = vis_vars if vis_vars else [("v", vis_prop)]
        hide_expr = f"0 if ({vis_expr}) >= 0.5 else 1"
        _add_obj_visibility_driver(plane_obj, "hide_viewport", driver_owner, specs, hide_expr)
        _add_obj_visibility_driver(plane_obj, "hide_render", driver_owner, specs, hide_expr)
    else:
        for hprop in ("hide_viewport", "hide_render"):
            try:
                plane_obj.driver_remove(hprop)
            except TypeError:
                pass
        plane_obj.hide_viewport = False
        plane_obj.hide_render = False

    plane_obj.rbx_ref_head = head_obj
    plane_obj["rbx_plane_head"] = head_obj.name
    head_obj[prop_key_map[kind]] = plane_obj.name
    return plane_obj


def _composite_rgba_over(nodes, links, frame, prefix, bx, by, base_col, base_alpha, top_col, top_alpha):
    """Alpha-composite (top OVER base) in shader nodes."""
    mix_c = nodes.new("ShaderNodeMix")
    mix_c.data_type = 'RGBA'
    mix_c.name = f"{NODE_PREFIX}{prefix}_MixCol"
    mix_c.parent = frame
    mix_c.location = (bx, by)
    links.new(top_alpha, mix_c.inputs["Factor"])
    links.new(base_col, mix_c.inputs["A"])
    links.new(top_col, mix_c.inputs["B"])

    one_m = nodes.new("ShaderNodeMath")
    one_m.operation = 'SUBTRACT'
    one_m.name = f"{NODE_PREFIX}{prefix}_OneM"
    one_m.parent = frame
    one_m.location = (bx, by - 200)
    one_m.inputs[0].default_value = 1.0
    links.new(top_alpha, one_m.inputs[1])

    rem = nodes.new("ShaderNodeMath")
    rem.operation = 'MULTIPLY'
    rem.name = f"{NODE_PREFIX}{prefix}_Rem"
    rem.parent = frame
    rem.location = (bx + 160, by - 200)
    links.new(base_alpha, rem.inputs[0])
    links.new(one_m.outputs[0], rem.inputs[1])

    out_a = nodes.new("ShaderNodeMath")
    out_a.operation = 'ADD'
    out_a.use_clamp = True
    out_a.name = f"{NODE_PREFIX}{prefix}_OutA"
    out_a.parent = frame
    out_a.location = (bx + 320, by - 200)
    links.new(top_alpha, out_a.inputs[0])
    links.new(rem.outputs[0], out_a.inputs[1])
    return mix_c.outputs["Result"], out_a.outputs[0]


def _add_multi_zero_driver(val_node, driver_owner, prop_names):
    """Drive a ShaderNodeValue to 1.0 when ALL listed int properties are 0, else 0.0."""
    val_node.outputs[0].driver_remove("default_value")
    fc = val_node.outputs[0].driver_add("default_value")
    d = fc.driver
    d.type = 'SCRIPTED'
    conds = []
    for idx, prop in enumerate(prop_names):
        vn = f"p{idx}"
        var = d.variables.new()
        var.name = vn
        var.type = 'SINGLE_PROP'
        var.targets[0].id_type = 'OBJECT'
        var.targets[0].id = driver_owner
        var.targets[0].data_path = prop
        conds.append(f"int(round({vn})) == 0")
    d.expression = f"1.0 if ({' and '.join(conds)}) else 0.0"
    return fc


def setup_head_face_shader(head_obj, driver_owner, mode='FULL', keep_rig=True, context=None, display_mode=None, dual_eyes=None):
    """
    Build/refresh the native Face System on head_obj.
    Supports:
      - mode='FULL'   : Full Face + Face_Ctrl
      - mode='SPLIT'  : Eyes (Single or Dual Left+Right) + Mouth
      - mode='HYBRID' : Full Face + Eyes + Mouth simultaneously with instant Roblox-compatible transparency switch!
      - display_mode='PLANE'  : Roblox-1:1 2D Decal Planes in front of Head (exact 0.84 size & gap & orbit)
      - display_mode='SHADER' : 360° seamless cylindrical shader on Head material
    NEVER touches or clears any keyframes on R6 Armature or RBX_FaceRig!
    """
    if display_mode is None:
        if context and getattr(context, "scene", None) and hasattr(context.scene, "rbx_face_display_mode"):
            display_mode = context.scene.rbx_face_display_mode
        else:
            display_mode = head_obj.get("rbx_face_display_mode", 'PLANE')

    if dual_eyes is None:
        if hasattr(driver_owner, "rbx_face_dual_eyes"):
            dual_eyes = bool(getattr(driver_owner, "rbx_face_dual_eyes", False))
        elif context and getattr(context, "scene", None) and hasattr(context.scene, "rbx_face_dual_eyes"):
            dual_eyes = bool(context.scene.rbx_face_dual_eyes)
        else:
            dual_eyes = bool(head_obj.get("rbx_face_dual_eyes", False))

    _hide_imported_studio_face_proxies(head_obj)
    faces, eyes, mouths = face_library.reload_all_libraries(context)
    extras = face_library.scan_extra_library(context, force=True)
    orig_img = ensure_original_face_captured(head_obj)

    mat, mix_node, uv_node, bsdf = _find_head_material_and_mix(head_obj)
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links

    for n in list(nodes):
        if n.name.startswith(NODE_PREFIX) or n.name == FRAME_NAME:
            nodes.remove(n)

    links.new(mix_node.outputs["Result"], bsdf.inputs["Base Color"])

    frame = nodes.new("NodeFrame")
    frame.name = FRAME_NAME
    frame.label = f"RBX Face Animator v3.13 ({mode} / {display_mode}{' / 2-Eye' if dual_eyes else ''})"

    bx = mix_node.location.x - 2400
    by = mix_node.location.y - 400

    if uv_node is None:
        uv_node = nodes.new("ShaderNodeUVMap")
        uv_node.name = NODE_PREFIX + "UV"
        uv_node.parent = frame
        uv_node.location = (bx - 360, by)
        if head_obj.data.uv_layers:
            uv_node.uv_map = head_obj.data.uv_layers[0].name

    # Remove old 2D planes first; if display_mode == 'PLANE' we recreate only the active mode's planes cleanly
    remove_face_planes(head_obj)

    lim_on = bool(getattr(driver_owner, "rbx_face_limit_enabled", False))
    rig_obj = ensure_face_control_rig(
        head_obj,
        driver_owner if driver_owner.type == 'ARMATURE' else None,
        mode=mode,
        roblox_limit_enabled=lim_on,
        context=context,
        dual_eyes=dual_eyes,
    )
    _link_rbxmonkey_motor_bones(driver_owner, rig_obj, head_obj)
    hf = rig_resolver.compute_head_frame(head_obj, driver_owner if driver_owner.type == 'ARMATURE' else None)
    _hide_baked_head_face_texture(head_obj, mix_node, links, head_frame=hf)
    head_scale = hf.head_scale
    front_yaw = hf.front_yaw

    use_full = (mode in ('FULL', 'HYBRID'))
    use_split = (mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID'))

    face_img = eye_img = mouth_img = extra_img = None
    f_cols = f_rows = f_tot = 1
    e_cols = e_rows = e_tot = 1
    m_cols = m_rows = m_tot = 1
    x_cols = x_rows = x_tot = 1

    extra_img, x_cols, x_rows, x_tot = _build_atlas_image(
        f"RBX_ExtraAtlas_{head_obj.name}", extras, slot0_img=None
    )
    head_obj["rbx_extra_count"] = x_tot
    head_obj["rbx_extra_manifest"] = json.dumps([
        {"slot": 0, "name": "None", "filename": "", "asset_id": "", "catalog": ""}
    ] + [
        {"slot": x["slot"], "name": x["name"], "filename": x["filename"], "asset_id": x["asset_id"], "catalog": x["catalog"]}
        for x in extras
    ])
    if getattr(driver_owner, "rbx_extra_index", 0) >= x_tot:
        driver_owner.rbx_extra_index = 0

    if use_full:
        face_img, f_cols, f_rows, f_tot = _build_atlas_image(
            f"RBX_FaceAtlas_{head_obj.name}", faces, slot0_img=orig_img
        )
        head_obj["rbx_face_count"] = f_tot
        head_obj["rbx_face_manifest"] = json.dumps([
            {"slot": 0, "name": "Original", "filename": os.path.basename(head_obj.get("rbx_face_orig_path", "face.png")), "asset_id": "", "catalog": ""}
        ] + [
            {"slot": e["slot"], "name": e["name"], "filename": e["filename"], "asset_id": e["asset_id"], "catalog": e["catalog"]}
            for e in faces
        ])
        if driver_owner.rbx_face_index >= f_tot:
            driver_owner.rbx_face_index = 0

    if use_split:
        eye_img, e_cols, e_rows, e_tot = _build_atlas_image(
            f"RBX_EyeAtlas_{head_obj.name}", eyes, slot0_img=None
        )
        mouth_img, m_cols, m_rows, m_tot = _build_atlas_image(
            f"RBX_MouthAtlas_{head_obj.name}", mouths, slot0_img=None
        )
        head_obj["rbx_eye_count"] = e_tot
        head_obj["rbx_mouth_count"] = m_tot
        head_obj["rbx_eye_manifest"] = json.dumps([
            {"slot": 0, "name": "None", "filename": "", "asset_id": "", "catalog": ""}
        ] + [
            {"slot": e["slot"], "name": e["name"], "filename": e["filename"], "asset_id": e["asset_id"], "catalog": e["catalog"]}
            for e in eyes
        ])
        head_obj["rbx_mouth_manifest"] = json.dumps([
            {"slot": 0, "name": "None", "filename": "", "asset_id": "", "catalog": ""}
        ] + [
            {"slot": m["slot"], "name": m["name"], "filename": m["filename"], "asset_id": m["asset_id"], "catalog": m["catalog"]}
            for m in mouths
        ])
        if driver_owner.rbx_eye_index >= e_tot:
            driver_owner.rbx_eye_index = 0
        if getattr(driver_owner, "rbx_left_eye_index", 0) >= e_tot:
            driver_owner.rbx_left_eye_index = 0
        if getattr(driver_owner, "rbx_right_eye_index", 0) >= e_tot:
            driver_owner.rbx_right_eye_index = 0
        if driver_owner.rbx_mouth_index >= m_tot:
            driver_owner.rbx_mouth_index = 0

    theta_sock, v_cyl_sock = _build_cylindrical_coords(
        nodes, links, frame, bx - 100, by, head_obj,
        front_yaw=front_yaw, rig_obj=rig_obj, head_frame=hf
    )
    bnd_alpha = _build_red_boundary_overlay(
        nodes, links, frame, bx + 1400, by - 1150, theta_sock, v_cyl_sock, driver_owner
    )

    if display_mode == 'PLANE':
        # Instant 0/1 Layer Switch (HYBRID) + live keyframeable Single/Dual Eye switch!
        full_vis_expr = "1.0 if int(round(v)) == 0 else 0.0" if mode == 'HYBRID' else None
        split_vis_expr = "1.0 if int(round(v)) >= 1 else 0.0" if mode == 'HYBRID' else None
        vis_prop = "rbx_face_layer_switch" if mode == 'HYBRID' else None

        if mode == 'HYBRID':
            single_eye_vars = [("sw", "rbx_face_layer_switch"), ("de", "rbx_face_dual_eyes")]
            single_eye_expr = "1.0 if (int(round(sw)) == 2 or (int(round(sw)) == 1 and int(round(de)) == 0)) else 0.0"
            dual_eye_vars = [("sw", "rbx_face_layer_switch"), ("de", "rbx_face_dual_eyes")]
            dual_eye_expr = "1.0 if (int(round(sw)) == 1 and int(round(de)) >= 1) else 0.0"
        elif mode == 'PUPIL_EYE':
            single_eye_vars = None
            single_eye_expr = None
            dual_eye_vars = [("de", "rbx_face_dual_eyes")]
            dual_eye_expr = "0.0"
        else:
            single_eye_vars = [("de", "rbx_face_dual_eyes")]
            single_eye_expr = "1.0 if int(round(de)) == 0 else 0.0"
            dual_eye_vars = [("de", "rbx_face_dual_eyes")]
            dual_eye_expr = "1.0 if int(round(de)) >= 1 else 0.0"

        if use_full:
            _ensure_face_plane(
                head_obj, rig_obj, driver_owner, "FULL", "Face_Ctrl",
                face_img, f_cols, f_rows, f_tot, "rbx_face_index", z_extra_studs=0.002,
                vis_expr=full_vis_expr, vis_prop=vis_prop, mode=mode,
            )
        if use_split:
            # Build BOTH Single Eye (with Master+Left+Right Pupil) AND Dual Eye planes!
            _ensure_face_plane(
                head_obj, rig_obj, driver_owner, "EYE", "Eye_Ctrl",
                eye_img, e_cols, e_rows, e_tot, "rbx_eye_index", z_extra_studs=0.003,
                vis_expr=single_eye_expr, vis_vars=single_eye_vars, mode=mode,
            )
            if mode != 'PUPIL_EYE':
                _ensure_face_plane(
                    head_obj, rig_obj, driver_owner, "LEFT_EYE", "LeftEye_Ctrl",
                    eye_img, e_cols, e_rows, e_tot, "rbx_left_eye_index", z_extra_studs=0.0032,
                    vis_expr=dual_eye_expr, vis_vars=dual_eye_vars, mode=mode,
                )
                _ensure_face_plane(
                    head_obj, rig_obj, driver_owner, "RIGHT_EYE", "RightEye_Ctrl",
                    eye_img, e_cols, e_rows, e_tot, "rbx_right_eye_index", z_extra_studs=0.0036,
                    vis_expr=dual_eye_expr, vis_vars=dual_eye_vars, mode=mode,
                )
            _ensure_face_plane(
                head_obj, rig_obj, driver_owner, "MOUTH", "Mouth_Ctrl",
                mouth_img, m_cols, m_rows, m_tot, "rbx_mouth_index", z_extra_studs=0.0045,
                vis_expr=split_vis_expr, vis_prop=vis_prop, mode=mode,
            )
        # Pro Extra / FX Layer Planes (supports 1..N dynamic layers!)
        extra_cnt = max(1, min(MAX_EXTRA_LAYERS, int(getattr(driver_owner, "rbx_extra_layer_count", 1))))
        for ei in range(1, extra_cnt + 1):
            ekind = "EXTRA" if ei == 1 else f"EXTRA_{ei}"
            _ensure_face_plane(
                head_obj, rig_obj, driver_owner, ekind, extra_bone_name(ei),
                extra_img, x_cols, x_rows, x_tot, extra_prop_name(ei), z_extra_studs=0.0052 + (ei - 1) * 0.0004,
                vis_expr=f"1.0 if (int(round(ex)) >= 1 and int(round(cnt)) >= {ei}) else 0.0",
                vis_vars=[("ex", "rbx_face_extra_enabled"), ("cnt", "rbx_extra_layer_count")],
                mode=mode,
            )

        # Head material: show original face.png only when all active channels are 0 (in SPLIT/HYBRID);
        # in FULL mode, slot 0 is already drawn on RBX_FullFacePlane so Head only shows optional red bounds.
        if mode != 'FULL' and orig_img is not None:
            orig_tex = nodes.new("ShaderNodeTexImage")
            orig_tex.name = NODE_PREFIX + "OrigTex"
            orig_tex.parent = frame
            orig_tex.location = (bx + 400, by + 160)
            orig_tex.image = orig_img
            orig_tex.extension = 'CLIP'
            links.new(uv_node.outputs[0], orig_tex.inputs["Vector"])

            val_use_orig = nodes.new("ShaderNodeValue")
            val_use_orig.name = NODE_PREFIX + "UseOrig"
            val_use_orig.parent = frame
            val_use_orig.location = (bx + 400, by - 100)
            orig_vars = [
                ("de", "rbx_face_dual_eyes"),
                ("e", "rbx_eye_index"),
                ("le", "rbx_left_eye_index"),
                ("re", "rbx_right_eye_index"),
                ("m", "rbx_mouth_index"),
            ]
            eye_zero_expr = "((int(round(de)) == 0 and int(round(e)) == 0) or (int(round(de)) >= 1 and int(round(le)) == 0 and int(round(re)) == 0))"
            if mode == 'HYBRID':
                orig_vars.append(("sw", "rbx_face_layer_switch"))
                _add_multi_prop_driver(
                    val_use_orig, driver_owner, orig_vars,
                    f"1.0 if (int(round(sw)) >= 1 and int(round(m)) == 0 and {eye_zero_expr}) else 0.0",
                )
            else:
                _add_multi_prop_driver(
                    val_use_orig, driver_owner, orig_vars,
                    f"1.0 if (int(round(m)) == 0 and {eye_zero_expr}) else 0.0",
                )

            orig_a = nodes.new("ShaderNodeMath")
            orig_a.operation = 'MULTIPLY'
            orig_a.name = NODE_PREFIX + "OrigAlpha"
            orig_a.parent = frame
            orig_a.location = (bx + 760, by - 40)
            links.new(orig_tex.outputs["Alpha"], orig_a.inputs[0])
            links.new(val_use_orig.outputs[0], orig_a.inputs[1])

            col_with_bnd = nodes.new("ShaderNodeMix")
            col_with_bnd.data_type = 'RGBA'
            col_with_bnd.name = NODE_PREFIX + "ColWithBnd"
            col_with_bnd.parent = frame
            col_with_bnd.location = (bx + 1000, by + 100)
            col_with_bnd.inputs["B"].default_value = (1.0, 0.06, 0.06, 1.0)
            links.new(bnd_alpha, col_with_bnd.inputs["Factor"])
            links.new(orig_tex.outputs["Color"], col_with_bnd.inputs["A"])

            alpha_with_bnd = nodes.new("ShaderNodeMath")
            alpha_with_bnd.operation = 'MAXIMUM'
            alpha_with_bnd.use_clamp = True
            alpha_with_bnd.name = NODE_PREFIX + "AlphaWithBnd"
            alpha_with_bnd.parent = frame
            alpha_with_bnd.location = (bx + 1000, by - 140)
            links.new(orig_a.outputs[0], alpha_with_bnd.inputs[0])
            links.new(bnd_alpha, alpha_with_bnd.inputs[1])

            links.new(alpha_with_bnd.outputs[0], mix_node.inputs["Factor"])
            links.new(col_with_bnd.outputs["Result"], mix_node.inputs["B"])
        else:
            mix_node.inputs["B"].default_value = (1.0, 0.06, 0.06, 1.0)
            links.new(bnd_alpha, mix_node.inputs["Factor"])

        eye_lbl = i18n.t("eye_lbl_dual", context) if dual_eyes else i18n.t("eye_lbl_single", context)
        summary = f"2D Plane (1:1) {mode} ({eye_lbl}) + Rig ({rig_obj.name})"

    else:
        # SHADER mode (360° seamless cylindrical projection on Head material)
        face_col_out = None
        face_alpha_out = None

        if use_split:
            # Build BOTH single Eye (+ Pupils!) and Dual Eye chains, switched live via driver!
            se_col, se_alpha = _build_atlas_sampler_chain(
                nodes, links, frame, "EYE", bx + 200, by + 1200,
                theta_sock, v_cyl_sock, eye_img, e_cols, e_rows, e_tot,
                driver_owner, "rbx_eye_index",
                is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name="Eye_Ctrl",
                head_scale=head_scale, limit_owner=driver_owner,
            )
            # Composite Master + Left + Right Pupil layers onto Single Eye in Cylindrical (360° Shader) mode!
            eye_base_a_cyl = se_alpha
            p_en_cyl = nodes.new("ShaderNodeValue")
            p_en_cyl.name = NODE_PREFIX + "CylPupilEnable"
            p_en_cyl.parent = frame
            p_en_cyl.location = (bx + 1500, by + 1480)
            if mode == 'PUPIL_EYE':
                p_en_cyl.outputs[0].default_value = 1.0
            elif mode == 'HYBRID':
                _add_prop_driver(p_en_cyl, driver_owner, "rbx_face_layer_switch", "1.0 if int(round(v)) == 2 else 0.0")
            else:
                p_en_cyl.outputs[0].default_value = 0.0

            p_clip_cyl = nodes.new("ShaderNodeValue")
            p_clip_cyl.name = NODE_PREFIX + "CylPupilClip"
            p_clip_cyl.parent = frame
            p_clip_cyl.location = (bx + 1500, by + 1360)
            _add_prop_driver(p_clip_cyl, driver_owner, "rbx_face_pupil_clip", "1.0 if int(round(v)) >= 1 else 0.0")

            sens_cyl = 1.48 / max(head_scale, 0.2)
            for pli, (pl_tag, pl_idx, pl_sub) in enumerate((
                ("CPUPIL", "rbx_pupil_index", None),
                ("CLPUPIL", "rbx_left_pupil_index", "LeftPupil_Ctrl"),
                ("CRPUPIL", "rbx_right_pupil_index", "RightPupil_Ctrl"),
            )):
                py_base = by + 1750 + pli * 520
                # Pre-offset cylindrical (theta, v) by Eye_Ctrl (+ Pupil_Ctrl if sub-bone)
                d_th = nodes.new("ShaderNodeValue")
                d_th.name = NODE_PREFIX + f"{pl_tag}_PreTh"
                d_th.parent = frame
                d_th.location = (bx - 40, py_base)
                d_vv = nodes.new("ShaderNodeValue")
                d_vv.name = NODE_PREFIX + f"{pl_tag}_PreV"
                d_vv.parent = frame
                d_vv.location = (bx - 40, py_base - 100)
                if pl_sub:
                    _add_multi_bone_val_driver(
                        d_th, rig_obj,
                        [("e", 'pose.bones["Eye_Ctrl"].location[0]'), ("m", 'pose.bones["Pupil_Ctrl"].location[0]')],
                        f"-(e + m) * {sens_cyl:.6f}",
                    )
                    _add_multi_bone_val_driver(
                        d_vv, rig_obj,
                        [("e", 'pose.bones["Eye_Ctrl"].location[1]'), ("m", 'pose.bones["Pupil_Ctrl"].location[1]')],
                        f"(e + m) / {max(head_scale, 0.2):.6f}",
                    )
                    active_bn = pl_sub
                else:
                    _add_bone_val_driver(d_th, rig_obj, 'pose.bones["Eye_Ctrl"].location[0]', f"-v * {sens_cyl:.6f}")
                    _add_bone_val_driver(d_vv, rig_obj, 'pose.bones["Eye_Ctrl"].location[1]', f"v / {max(head_scale, 0.2):.6f}")
                    active_bn = "Pupil_Ctrl"

                th_sub = nodes.new("ShaderNodeMath")
                th_sub.operation = 'SUBTRACT'
                th_sub.parent = frame
                th_sub.location = (bx + 90, py_base)
                links.new(theta_sock, th_sub.inputs[0])
                links.new(d_th.outputs[0], th_sub.inputs[1])

                vv_sub = nodes.new("ShaderNodeMath")
                vv_sub.operation = 'SUBTRACT'
                vv_sub.parent = frame
                vv_sub.location = (bx + 90, py_base - 100)
                links.new(v_cyl_sock, vv_sub.inputs[0])
                links.new(d_vv.outputs[0], vv_sub.inputs[1])

                pc_col, pc_a = _build_atlas_sampler_chain(
                    nodes, links, frame, pl_tag, bx + 220, py_base,
                    th_sub.outputs[0], vv_sub.outputs[0], eye_img, e_cols, e_rows, e_tot,
                    driver_owner, pl_idx,
                    is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name=active_bn,
                    head_scale=head_scale, limit_owner=driver_owner,
                    master_scale_bone="Pupil_Ctrl" if pl_sub else None,
                )
                pc_en = nodes.new("ShaderNodeMath")
                pc_en.operation = 'MULTIPLY'
                pc_en.use_clamp = True
                pc_en.parent = frame
                pc_en.location = (bx + 1700, py_base)
                links.new(pc_a, pc_en.inputs[0])
                links.new(p_en_cyl.outputs[0], pc_en.inputs[1])

                pc_msk = nodes.new("ShaderNodeMath")
                pc_msk.operation = 'MULTIPLY'
                pc_msk.use_clamp = True
                pc_msk.parent = frame
                pc_msk.location = (bx + 1820, py_base + 80)
                links.new(pc_en.outputs[0], pc_msk.inputs[0])
                links.new(eye_base_a_cyl, pc_msk.inputs[1])

                pc_eff = nodes.new("ShaderNodeMix")
                pc_eff.data_type = 'FLOAT'
                pc_eff.clamp_factor = True
                pc_eff.clamp_result = True
                pc_eff.parent = frame
                pc_eff.location = (bx + 1940, py_base)
                links.new(p_clip_cyl.outputs[0], pc_eff.inputs["Factor"])
                links.new(pc_en.outputs[0], pc_eff.inputs["A"])
                links.new(pc_msk.outputs[0], pc_eff.inputs["B"])

                se_col, se_alpha = _composite_rgba_over(
                    nodes, links, frame, f"{pl_tag}Over", bx + 2060 + pli * 160, py_base,
                    se_col, se_alpha, pc_col, pc_eff.outputs["Result"],
                )

            le_col, le_alpha = _build_atlas_sampler_chain(
                nodes, links, frame, "LEYE", bx + 200, by + 640,
                theta_sock, v_cyl_sock, eye_img, e_cols, e_rows, e_tot,
                driver_owner, "rbx_left_eye_index",
                is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name="LeftEye_Ctrl",
                head_scale=head_scale, limit_owner=driver_owner,
            )
            re_col, re_alpha = _build_atlas_sampler_chain(
                nodes, links, frame, "REYE", bx + 200, by + 120,
                theta_sock, v_cyl_sock, eye_img, e_cols, e_rows, e_tot,
                driver_owner, "rbx_right_eye_index",
                is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name="RightEye_Ctrl",
                head_scale=head_scale, limit_owner=driver_owner,
            )
            de_col, de_alpha = _composite_rgba_over(
                nodes, links, frame, "LREye", bx + 1950, by + 340, le_col, le_alpha, re_col, re_alpha
            )

            val_dual = nodes.new("ShaderNodeValue")
            val_dual.name = NODE_PREFIX + "UseDualEyes"
            val_dual.parent = frame
            val_dual.location = (bx + 2050, by + 840)
            if mode == 'PUPIL_EYE':
                val_dual.outputs[0].default_value = 0.0
            elif mode == 'HYBRID':
                _add_multi_prop_driver(
                    val_dual, driver_owner,
                    [("sw", "rbx_face_layer_switch"), ("de", "rbx_face_dual_eyes")],
                    "1.0 if (int(round(sw)) == 1 and int(round(de)) >= 1) else 0.0",
                )
            else:
                _add_prop_driver(val_dual, driver_owner, "rbx_face_dual_eyes", "1.0 if int(round(v)) >= 1 else 0.0")

            eye_sw_col = nodes.new("ShaderNodeMix")
            eye_sw_col.data_type = 'RGBA'
            eye_sw_col.name = NODE_PREFIX + "EyeModeCol"
            eye_sw_col.parent = frame
            eye_sw_col.location = (bx + 2200, by + 680)
            links.new(val_dual.outputs[0], eye_sw_col.inputs["Factor"])
            links.new(se_col, eye_sw_col.inputs["A"])
            links.new(de_col, eye_sw_col.inputs["B"])

            eye_sw_a = nodes.new("ShaderNodeMix")
            eye_sw_a.data_type = 'FLOAT'
            eye_sw_a.name = NODE_PREFIX + "EyeModeAlpha"
            eye_sw_a.parent = frame
            eye_sw_a.location = (bx + 2200, by + 460)
            links.new(val_dual.outputs[0], eye_sw_a.inputs["Factor"])
            links.new(se_alpha, eye_sw_a.inputs["A"])
            links.new(de_alpha, eye_sw_a.inputs["B"])

            e_col, e_alpha = eye_sw_col.outputs["Result"], eye_sw_a.outputs["Result"]

            m_col, m_alpha = _build_atlas_sampler_chain(
                nodes, links, frame, "MOUTH", bx + 200, by - 560,
                theta_sock, v_cyl_sock, mouth_img, m_cols, m_rows, m_tot,
                driver_owner, "rbx_mouth_index",
                is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name="Mouth_Ctrl",
                head_scale=head_scale, limit_owner=driver_owner,
            )

            face_col_out, face_alpha_out = _composite_rgba_over(
                nodes, links, frame, "EyeMouth", bx + 2400, by, e_col, e_alpha, m_col, m_alpha
            )

        if use_full:
            f_col, f_alpha = _build_atlas_sampler_chain(
                nodes, links, frame, "FULL", bx + 200, by - 1200 if use_split else by,
                theta_sock, v_cyl_sock, face_img, f_cols, f_rows, f_tot,
                driver_owner, "rbx_face_index",
                is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name="Face_Ctrl",
                head_scale=head_scale, limit_owner=driver_owner,
            )
            if mode == 'HYBRID' and face_col_out is not None:
                val_use_full = nodes.new("ShaderNodeValue")
                val_use_full.name = NODE_PREFIX + "UseFull"
                val_use_full.parent = frame
                val_use_full.location = (bx + 2600, by - 460)
                _add_prop_driver(val_use_full, driver_owner, "rbx_face_layer_switch", "1.0 if int(round(v)) == 0 else 0.0")

                hyb_col = nodes.new("ShaderNodeMix")
                hyb_col.data_type = 'RGBA'
                hyb_col.name = NODE_PREFIX + "HybCol"
                hyb_col.parent = frame
                hyb_col.location = (bx + 2760, by)
                links.new(val_use_full.outputs[0], hyb_col.inputs["Factor"])
                links.new(face_col_out, hyb_col.inputs["A"])
                links.new(f_col, hyb_col.inputs["B"])

                hyb_alpha = nodes.new("ShaderNodeMix")
                hyb_alpha.data_type = 'FLOAT'
                hyb_alpha.name = NODE_PREFIX + "HybAlpha"
                hyb_alpha.parent = frame
                hyb_alpha.location = (bx + 2760, by - 220)
                links.new(val_use_full.outputs[0], hyb_alpha.inputs["Factor"])
                links.new(face_alpha_out, hyb_alpha.inputs["A"])
                links.new(f_alpha, hyb_alpha.inputs["B"])

                face_col_out = hyb_col.outputs["Result"]
                face_alpha_out = hyb_alpha.outputs["Result"]
            else:
                face_col_out = f_col
                face_alpha_out = f_alpha

        # Original face.png fallback when ALL active channels are 0 (in SPLIT / HYBRID)
        if mode != 'FULL' and orig_img is not None:
            orig_tex = nodes.new("ShaderNodeTexImage")
            orig_tex.name = NODE_PREFIX + "OrigTex"
            orig_tex.parent = frame
            orig_tex.location = (bx + 2400, by - 720)
            orig_tex.image = orig_img
            orig_tex.extension = 'CLIP'
            links.new(uv_node.outputs[0], orig_tex.inputs["Vector"])

            val_use_orig = nodes.new("ShaderNodeValue")
            val_use_orig.name = NODE_PREFIX + "UseOrig"
            val_use_orig.parent = frame
            val_use_orig.location = (bx + 2400, by - 960)
            orig_vars = [
                ("de", "rbx_face_dual_eyes"),
                ("e", "rbx_eye_index"),
                ("le", "rbx_left_eye_index"),
                ("re", "rbx_right_eye_index"),
                ("m", "rbx_mouth_index"),
            ]
            eye_zero_expr = "((int(round(de)) == 0 and int(round(e)) == 0) or (int(round(de)) >= 1 and int(round(le)) == 0 and int(round(re)) == 0))"
            if mode == 'HYBRID':
                orig_vars.append(("sw", "rbx_face_layer_switch"))
                _add_multi_prop_driver(
                    val_use_orig, driver_owner, orig_vars,
                    f"1.0 if (int(round(sw)) >= 1 and int(round(m)) == 0 and {eye_zero_expr}) else 0.0",
                )
            else:
                _add_multi_prop_driver(
                    val_use_orig, driver_owner, orig_vars,
                    f"1.0 if (int(round(m)) == 0 and {eye_zero_expr}) else 0.0",
                )

            final_col = nodes.new("ShaderNodeMix")
            final_col.data_type = 'RGBA'
            final_col.name = NODE_PREFIX + "FinalCol"
            final_col.parent = frame
            final_col.location = (bx + 2960, by)
            links.new(val_use_orig.outputs[0], final_col.inputs["Factor"])
            links.new(face_col_out, final_col.inputs["A"])
            links.new(orig_tex.outputs["Color"], final_col.inputs["B"])

            final_alpha = nodes.new("ShaderNodeMix")
            final_alpha.data_type = 'FLOAT'
            final_alpha.name = NODE_PREFIX + "FinalAlpha"
            final_alpha.parent = frame
            final_alpha.location = (bx + 2960, by - 220)
            links.new(val_use_orig.outputs[0], final_alpha.inputs["Factor"])
            links.new(face_alpha_out, final_alpha.inputs["A"])
            links.new(orig_tex.outputs["Alpha"], final_alpha.inputs["B"])

            face_col_out = final_col.outputs["Result"]
            face_alpha_out = final_alpha.outputs["Result"]

        # Composite active Pro Extra / FX layers in Cylindrical (360° Shader) mode too!
        extra_cnt_sh = max(1, min(MAX_EXTRA_LAYERS, int(getattr(driver_owner, "rbx_extra_layer_count", 1))))
        if extra_img is not None and face_col_out is not None:
            for ei in range(1, extra_cnt_sh + 1):
                ex_col, ex_a = _build_atlas_sampler_chain(
                    nodes, links, frame, f"CEXTRA{ei}", bx + 200, by - 1750 - ei * 480,
                    theta_sock, v_cyl_sock, extra_img, x_cols, x_rows, x_tot,
                    driver_owner, extra_prop_name(ei),
                    is_cylindrical=True, rig_obj=rig_obj, ctrl_bone_name=extra_bone_name(ei),
                    head_scale=head_scale, limit_owner=driver_owner,
                )
                ex_gate = nodes.new("ShaderNodeValue")
                ex_gate.name = NODE_PREFIX + f"CExtraGate{ei}"
                ex_gate.parent = frame
                ex_gate.location = (bx + 2960, by - 600 - ei * 180)
                _add_multi_prop_driver(
                    ex_gate, driver_owner,
                    [("ex", "rbx_face_extra_enabled"), ("cnt", "rbx_extra_layer_count")],
                    f"1.0 if (int(round(ex)) >= 1 and int(round(cnt)) >= {ei}) else 0.0",
                )
                ex_mul = nodes.new("ShaderNodeMath")
                ex_mul.operation = 'MULTIPLY'
                ex_mul.use_clamp = True
                ex_mul.parent = frame
                ex_mul.location = (bx + 3060, by - 600 - ei * 180)
                links.new(ex_a, ex_mul.inputs[0])
                links.new(ex_gate.outputs[0], ex_mul.inputs[1])
                face_col_out, face_alpha_out = _composite_rgba_over(
                    nodes, links, frame, f"CExtraOver{ei}", bx + 3060 + ei * 140, by - 400,
                    face_col_out, face_alpha_out, ex_col, ex_mul.outputs[0],
                )

        col_with_bnd = nodes.new("ShaderNodeMix")
        col_with_bnd.data_type = 'RGBA'
        col_with_bnd.name = NODE_PREFIX + "ColWithBnd"
        col_with_bnd.parent = frame
        col_with_bnd.location = (bx + 3180, by)
        col_with_bnd.inputs["B"].default_value = (1.0, 0.06, 0.06, 1.0)
        links.new(bnd_alpha, col_with_bnd.inputs["Factor"])
        links.new(face_col_out, col_with_bnd.inputs["A"])

        alpha_with_bnd = nodes.new("ShaderNodeMath")
        alpha_with_bnd.operation = 'MAXIMUM'
        alpha_with_bnd.use_clamp = True
        alpha_with_bnd.name = NODE_PREFIX + "AlphaWithBnd"
        alpha_with_bnd.parent = frame
        alpha_with_bnd.location = (bx + 3180, by - 220)
        links.new(face_alpha_out, alpha_with_bnd.inputs[0])
        links.new(bnd_alpha, alpha_with_bnd.inputs[1])

        links.new(alpha_with_bnd.outputs[0], mix_node.inputs["Factor"])
        links.new(col_with_bnd.outputs["Result"], mix_node.inputs["B"])
        eye_lbl = i18n.t("eye_lbl_dual", context) if dual_eyes else i18n.t("eye_lbl_single", context)
        summary = f"360° Shader {mode} ({eye_lbl}) + Rig ({rig_obj.name})"

    head_obj["rbx_face_setup"] = True
    head_obj["rbx_face_mode"] = mode
    head_obj["rbx_face_display_mode"] = display_mode
    head_obj["rbx_face_dual_eyes"] = bool(dual_eyes)
    head_obj.rbx_ref_owner = driver_owner
    head_obj["rbx_face_driver_owner"] = driver_owner.name

    # Keep 3D Look-At constraints synchronized whenever face system is refreshed
    if bool(getattr(driver_owner, "rbx_lookat_enabled", False)):
        sync_lookat_rig(head_obj, driver_owner, context=context)

    # Safely clean up unreferenced stale atlas images (never removes images still bound to any material!)
    for stale_img in list(bpy.data.images):
        if stale_img.name.startswith("_rbxfa_old_") and stale_img.users == 0:
            try:
                bpy.data.images.remove(stale_img)
            except Exception:
                pass

    if context and context.scene:
        context.scene.frame_set(context.scene.frame_current)

    return summary


# =============================================================================
# 3D LOOK-AT CONSTRAINT SYSTEM (60 FPS Pure Blender Constraints)
# =============================================================================

LOOKAT_CON_NAME = "RBX_LookAt"
LOOKAT_CON_Y_NAME = "RBX_LookAt_Y"
LOOKAT_TRACK_NAME = "RBX_LookAt_Track"
LOOKAT_CAMLOCK_NAME = "RBX_LookAt_CamLock"
LOOKAT_TARGET_BONE = "LookAt_Target"
LOOKAT_WIDGET_NAME = "RBX_WGT_LookTarget"


def _ensure_lookat_widget_object():
    """Return an unlinked wireframe 3-ring sphere Object used as the custom PoseBone shape for LookAt_Target."""
    wgt = bpy.data.objects.get(LOOKAT_WIDGET_NAME)
    if wgt is not None and wgt.type == 'MESH':
        wgt.use_fake_user = True
        return wgt

    mesh = bpy.data.meshes.get(f"{LOOKAT_WIDGET_NAME}_Mesh")
    if mesh is None:
        mesh = bpy.data.meshes.new(f"{LOOKAT_WIDGET_NAME}_Mesh")
    mesh.clear_geometry()

    segs = 24
    r = 0.55
    verts = []
    edges = []
    # 3 orthogonal wireframe rings (XY, XZ, YZ)
    for plane in range(3):
        base = len(verts)
        for i in range(segs):
            ang = (2.0 * math.pi * i) / segs
            ca, sa = math.cos(ang) * r, math.sin(ang) * r
            if plane == 0:
                verts.append((ca, sa, 0.0))
            elif plane == 1:
                verts.append((ca, 0.0, sa))
            else:
                verts.append((0.0, ca, sa))
            edges.append((base + i, base + ((i + 1) % segs)))
    mesh.from_pydata(verts, edges, [])
    mesh.update()

    if wgt is not None:
        bpy.data.objects.remove(wgt, do_unlink=True)
    wgt = bpy.data.objects.new(LOOKAT_WIDGET_NAME, mesh)
    wgt.use_fake_user = True
    return wgt


def get_lookat_target_object(head_obj):
    if head_obj is None:
        return None
    ref = getattr(head_obj, "rbx_ref_lookat", None)
    if ref is not None and ref.name in bpy.data.objects:
        return ref
    tname = head_obj.get("rbx_lookat_target_obj", "")
    if tname:
        obj = bpy.data.objects.get(tname)
        if obj is not None:
            return obj
    fallback = f"RBX_LookTarget_{head_obj.name.replace('/', '_')}"
    return bpy.data.objects.get(fallback)


def ensure_lookat_target(head_obj, rig_obj=None, owner=None):
    """
    Create or return the 3D Look-At Target as a lightweight 1-bone Armature (LookAt_Target)
    so animators can select it together with their Body & Face rigs in Multi-Object Pose Mode
    without ever leaving Pose Mode!
    Automatically upgrades any legacy Empty RBX_LookTarget_* while preserving its world position.
    """
    existing = get_lookat_target_object(head_obj)
    legacy_loc = None
    if existing is not None:
        if existing.type == 'ARMATURE' and LOOKAT_TARGET_BONE in existing.data.bones:
            existing.rbx_ref_head = head_obj
            if owner is not None:
                existing.rbx_ref_owner = owner
            head_obj.rbx_ref_lookat = existing
            existing["rbx_facerig_head"] = head_obj.name
            if owner is not None:
                existing["rbx_facerig_main_arm"] = owner.name
            existing["rbx_is_lookat_target"] = True
            head_obj["rbx_lookat_target_obj"] = existing.name
            pb = existing.pose.bones.get(LOOKAT_TARGET_BONE)
            if pb is not None and pb.custom_shape is None:
                pb.custom_shape = _ensure_lookat_widget_object()
                pb.use_custom_shape_bone_size = True
            return existing
        # Legacy EMPTY (or broken armature): preserve world position and upgrade cleanly
        legacy_loc = existing.matrix_world.translation.copy()
        old_data = existing.data if existing.type == 'ARMATURE' else None
        bpy.data.objects.remove(existing, do_unlink=True)
        if old_data is not None and old_data.users == 0:
            bpy.data.armatures.remove(old_data)

    tname = f"RBX_LookTarget_{head_obj.name.replace('/', '_')}"
    hf = rig_resolver.compute_head_frame(head_obj, owner)
    center, size = hf.rig_center, hf.size
    head_scale = hf.head_scale

    arm_data = bpy.data.armatures.new(f"{tname}_Data")
    arm_data.display_type = 'OCTAHEDRAL'
    arm_data.show_names = True
    target = bpy.data.objects.new(tname, arm_data)
    target.show_in_front = True

    col = rig_resolver.resolve_safe_collection(head_obj, owner)
    col.objects.link(target)

    # Preserve current active object, selection, and mode (including multi-object Pose Mode!)
    vl = bpy.context.view_layer
    prev_active = vl.objects.active
    prev_mode = prev_active.mode if prev_active else 'OBJECT'
    prev_selected = [o for o in vl.objects if o.select_get()]

    if prev_active and prev_mode != 'OBJECT':
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass

    vl.objects.active = target
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones.new(LOOKAT_TARGET_BONE)
    eb.head = (0.0, 0.0, 0.0)
    eb.tail = (0.0, 0.0, head_scale * 0.42)
    eb.roll = 0.0
    bpy.ops.object.mode_set(mode='OBJECT')

    pb = target.pose.bones.get(LOOKAT_TARGET_BONE)
    if pb is not None:
        pb.rotation_mode = 'XYZ'
        pb.custom_shape = _ensure_lookat_widget_object()
        pb.use_custom_shape_bone_size = True

    # Place 2.5 head-scales straight ahead of the face (or preserve legacy position)
    if legacy_loc is not None:
        target.location = legacy_loc
    elif rig_obj is not None:
        from mathutils import Vector
        local_pos = Vector((center.x, center.y + head_scale * 2.5, center.z + size.z * 0.14))
        target.location = rig_obj.matrix_world @ local_pos
    else:
        target.location = head_obj.matrix_world.translation.copy()

    target.rbx_ref_head = head_obj
    target.rbx_ref_owner = owner if owner is not None else head_obj
    head_obj.rbx_ref_lookat = target
    target["rbx_facerig_head"] = head_obj.name
    target["rbx_facerig_main_arm"] = owner.name if owner is not None else ""
    target["rbx_is_lookat_target"] = True
    head_obj["rbx_lookat_target_obj"] = target.name

    # Restore previous selection & mode
    for o in vl.objects:
        o.select_set(o in prev_selected)
    if prev_active is not None:
        vl.objects.active = prev_active
        if prev_mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode=prev_mode)
            except Exception:
                pass

    return target


def sync_lookat_rig(head_obj, owner, context=None):
    """
    Synchronize pure Blender DAMPED_TRACK + TRANSFORM constraints for 3D Look-At:
      - LookAt_Aim bone tracks RBX_LookTarget_<Head>.LookAt_Target (+Y axis)
      - Pupil_Ctrl and/or Eye_Ctrl (or LeftEye_Ctrl + RightEye_Ctrl in Dual Eye mode)
        maps LookAt_Aim local Yaw(Z)/Pitch(X) -> Location X/Y (ADD mode)
      - Influence (0..1) is driven by owner.rbx_lookat_influence so it can be keyframed!
    """
    if head_obj is None or owner is None:
        return None
    rig_obj = face_library.get_face_rig_object(head_obj)
    if rig_obj is None or rig_obj.type != 'ARMATURE':
        return None

    enabled = bool(getattr(owner, "rbx_lookat_enabled", False))
    channel = str(getattr(owner, "rbx_lookat_channel", 'PUPIL'))
    infl = float(getattr(owner, "rbx_lookat_influence", 1.0))
    range_x = float(getattr(owner, "rbx_lookat_range_x", 0.18))
    range_y = float(getattr(owner, "rbx_lookat_range_y", 0.12))
    dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", False))

    # Ensure LookAt_Aim and LookAt_Pitch bones exist on older rigs
    if enabled and ("LookAt_Aim" not in rig_obj.data.bones or "LookAt_Pitch" not in rig_obj.data.bones):
        main_arm = owner if owner.type == 'ARMATURE' else None
        ensure_face_control_rig(
            head_obj, main_arm,
            mode=head_obj.get("rbx_face_mode", 'HYBRID'),
            roblox_limit_enabled=bool(getattr(owner, "rbx_face_limit_enabled", False)),
            context=context,
            dual_eyes=dual_eyes,
        )

    # Auto-upgrade any legacy SINGLE_PROP bone drivers so Look-At moves 2D planes & shaders live!
    if enabled:
        _upgrade_bone_drivers_to_transforms(head_obj, owner, rig_obj)

    aim_pb = rig_obj.pose.bones.get("LookAt_Aim")
    pitch_pb = rig_obj.pose.bones.get("LookAt_Pitch")
    target = ensure_lookat_target(head_obj, rig_obj, owner=owner) if enabled else get_lookat_target_object(head_obj)

    if target is not None:
        target.hide_viewport = not enabled

    # 1. Two-stage gimbal-lock-free LOCKED_TRACK:
    #    - LookAt_Aim   (parent=None)       : LOCKED_TRACK (TRACK_Y, LOCK_Z) -> pure local Z yaw in Head space!
    #    - LookAt_Pitch (parent=LookAt_Aim) : LOCKED_TRACK (TRACK_Y, LOCK_X) -> pure local X pitch in Head space!
    #    Zero pitch inversion behind the head, zero gimbal flip even when Head is bent 130+ degrees!
    for pb_stage, lock_ax in ((aim_pb, 'LOCK_Z'), (pitch_pb, 'LOCK_X')):
        if pb_stage is None:
            continue
        tr_con = pb_stage.constraints.get(LOOKAT_TRACK_NAME)
        if enabled and target is not None:
            if tr_con is not None and tr_con.type != 'LOCKED_TRACK':
                pb_stage.constraints.remove(tr_con)
                tr_con = None
            if tr_con is None:
                tr_con = pb_stage.constraints.new('LOCKED_TRACK')
                tr_con.name = LOOKAT_TRACK_NAME
            tr_con.target = target
            if target.type == 'ARMATURE' and LOOKAT_TARGET_BONE in target.data.bones:
                tr_con.subtarget = LOOKAT_TARGET_BONE
            else:
                tr_con.subtarget = ""
            tr_con.track_axis = 'TRACK_Y'
            tr_con.lock_axis = lock_ax
            tr_con.influence = 1.0
            tr_con.mute = False
        elif tr_con is not None:
            tr_con.mute = True

    # 2. TRANSFORM (Rotation -> Location) on Pupil_Ctrl / Eye_Ctrl (and Dual Eyes if active)
    # Exact 1:1 geometric calibration:
    #   - RBX_LookAt   (REPLACE) maps LookAt_Aim   Z_rot [-pi, +pi]     -> X_loc (zero overshoot across 360 deg!)
    #   - RBX_LookAt_Y (ADD)     maps LookAt_Pitch X_rot [-pi/2, +pi/2] -> Y_loc (never inverts behind head!)
    head_scale = rig_resolver.compute_head_frame(head_obj, owner).head_scale
    eye_max_yaw = math.pi
    eye_max_pitch = math.pi * 0.5
    eye_dx = (math.pi / 1.48) * head_scale * max(0.05, range_x)
    eye_dy = 0.45 * head_scale * max(0.05, range_y)
    pupil_max_rad = math.radians(60.0)
    pupil_dx = 0.28 * head_scale * max(0.05, range_x)
    pupil_dy = 0.20 * head_scale * max(0.05, range_y)

    active_bones = set()
    if enabled:
        if channel in ('PUPIL', 'BOTH'):
            active_bones.add("Pupil_Ctrl")
        if channel in ('EYE', 'BOTH'):
            active_bones.add("Eye_Ctrl")
            if dual_eyes:
                active_bones.add("LeftEye_Ctrl")
                active_bones.add("RightEye_Ctrl")

    def _drive_con_influence(bn_name, cname):
        dp = f'pose.bones["{bn_name}"].constraints["{cname}"].influence'
        try:
            rig_obj.driver_remove(dp)
        except Exception:
            pass
        fcu = rig_obj.driver_add(dp)
        drv = fcu.driver
        drv.type = 'SCRIPTED'
        drv.expression = "max(0.0, min(1.0, inf)) if en >= 0.5 else 0.0"
        v_inf = drv.variables.new()
        v_inf.name = "inf"
        v_inf.type = 'SINGLE_PROP'
        v_inf.targets[0].id = owner
        v_inf.targets[0].data_path = "rbx_lookat_influence"
        v_en = drv.variables.new()
        v_en.name = "en"
        v_en.type = 'SINGLE_PROP'
        v_en.targets[0].id = owner
        v_en.targets[0].data_path = "rbx_lookat_enabled"

    for bn in ("Pupil_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl"):
        pb = rig_obj.pose.bones.get(bn)
        if pb is None:
            continue
        con_x = pb.constraints.get(LOOKAT_CON_NAME)
        con_y = pb.constraints.get(LOOKAT_CON_Y_NAME)
        if bn in active_bones and aim_pb is not None and pitch_pb is not None:
            if con_x is None:
                con_x = pb.constraints.new('TRANSFORM')
                con_x.name = LOOKAT_CON_NAME
            if con_y is None:
                con_y = pb.constraints.new('TRANSFORM')
                con_y.name = LOOKAT_CON_Y_NAME
            # Order: RBX_LookAt (REPLACE X) -> RBX_LookAt_Y (ADD Y) -> RBXFA_LimitLoc
            try:
                lim_con = pb.constraints.get("RBXFA_LimitLoc")
                if lim_con is not None:
                    for c_mov in (con_x, con_y):
                        ci = list(pb.constraints).index(c_mov)
                        li = list(pb.constraints).index(lim_con)
                        if ci > li:
                            pb.constraints.move(ci, li)
                ix = list(pb.constraints).index(con_x)
                iy = list(pb.constraints).index(con_y)
                if ix > iy:
                    pb.constraints.move(ix, iy)
            except Exception:
                pass

            is_pupil = (bn == "Pupil_Ctrl")
            max_z = pupil_max_rad if is_pupil else eye_max_yaw
            max_x = pupil_max_rad if is_pupil else eye_max_pitch
            dx = pupil_dx if is_pupil else eye_dx
            dy = pupil_dy if is_pupil else eye_dy

            # Horizontal Yaw (LookAt_Aim Z -> X, REPLACE clears stale manual pose at inf=1)
            con_x.target = rig_obj
            con_x.subtarget = "LookAt_Aim"
            con_x.owner_space = 'LOCAL'
            con_x.target_space = 'LOCAL'
            con_x.map_from = 'ROTATION'
            con_x.map_to = 'LOCATION'
            con_x.from_rotation_mode = 'XYZ'
            con_x.use_motion_extrapolate = False
            con_x.mix_mode = 'REPLACE'
            con_x.from_min_z_rot = -max_z
            con_x.from_max_z_rot = max_z
            con_x.from_min_x_rot = 0.0
            con_x.from_max_x_rot = 0.0
            con_x.map_to_x_from = 'Z'
            con_x.map_to_y_from = 'X'
            con_x.map_to_z_from = 'Y'
            con_x.to_min_x = dx
            con_x.to_max_x = -dx
            con_x.to_min_y = 0.0
            con_x.to_max_y = 0.0
            con_x.to_min_z = 0.0
            con_x.to_max_z = 0.0
            con_x.influence = max(0.0, min(1.0, infl))
            con_x.mute = False
            _drive_con_influence(bn, LOOKAT_CON_NAME)

            # Vertical Pitch (LookAt_Pitch X -> Y, ADD onto X-replaced pose)
            con_y.target = rig_obj
            con_y.subtarget = "LookAt_Pitch"
            con_y.owner_space = 'LOCAL'
            con_y.target_space = 'LOCAL'
            con_y.map_from = 'ROTATION'
            con_y.map_to = 'LOCATION'
            con_y.from_rotation_mode = 'XYZ'
            con_y.use_motion_extrapolate = False
            con_y.mix_mode = 'ADD'
            con_y.from_min_x_rot = -max_x
            con_y.from_max_x_rot = max_x
            con_y.from_min_z_rot = 0.0
            con_y.from_max_z_rot = 0.0
            con_y.map_to_x_from = 'Z'
            con_y.map_to_y_from = 'X'
            con_y.map_to_z_from = 'Y'
            con_y.to_min_x = 0.0
            con_y.to_max_x = 0.0
            con_y.to_min_y = -dy
            con_y.to_max_y = dy
            con_y.to_min_z = 0.0
            con_y.to_max_z = 0.0
            con_y.influence = max(0.0, min(1.0, infl))
            con_y.mute = False
            _drive_con_influence(bn, LOOKAT_CON_Y_NAME)
        else:
            for c_off in (con_x, con_y):
                if c_off is not None:
                    c_off.mute = True
                    c_off.influence = 0.0

    rig_obj.update_tag()
    return target


# =============================================================================
# STRICT MULTI-CHARACTER COLLECTION ISOLATION (Duplicate Collection / Ctrl+D)
# =============================================================================

_CTRL_BONE_MARKERS = (
    "Face_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl",
    "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl", "Extra_Ctrl",
)


def _name_dup_suffix(name):
    """Return '.001' style numeric suffix if present, else ''."""
    import re
    m = re.search(r"(\.\d{3,})$", name or "")
    return m.group(1) if m else ""


def _find_matching_rig_object(head_obj, owner, prefix, obj_type=None):
    """
    Find the matching duplicated object for head_obj across BOTH:
      - Duplicate Collection (separate collection)
      - Ctrl+C / Ctrl+V or Shift+D (same collection, matching '.001' suffix!)
    Never steals an object already owned by another head.
    """
    suffix = _name_dup_suffix(head_obj.name) or _name_dup_suffix(owner.name if owner else "")
    cols = []
    for src_o in (owner, head_obj):
        if src_o and src_o.users_collection:
            for c in src_o.users_collection:
                if c not in cols:
                    cols.append(c)
    pool = []
    seen = set()
    for col in cols:
        for o in col.objects:
            if o.name.startswith(prefix) and (obj_type is None or o.type == obj_type) and o.name not in seen:
                pool.append(o)
                seen.add(o.name)
    for o in bpy.data.objects:
        if o.name.startswith(prefix) and (obj_type is None or o.type == obj_type) and o.name not in seen:
            pool.append(o)
            seen.add(o.name)

    def _is_claimed_by_other_head(o):
        if prefix == "RBX_FaceRig_":
            claimed = o.get("rbx_facerig_head", "")
            if claimed and claimed != head_obj.name:
                other = bpy.data.objects.get(claimed)
                if other is not None and other.get("rbx_facerig_obj", "") == o.name:
                    return True
        return False

    # Priority 1: exact suffix match (Ctrl+C/Ctrl+V & Shift+D in same collection!)
    if suffix:
        for o in pool:
            if o.name.endswith(suffix) and not _is_claimed_by_other_head(o):
                return o
    # Priority 2: Follow_RBX_Head already targets this owner/driver_arm/head
    drv_target, _ = rig_resolver.resolve_head_driver_target(head_obj, owner)
    valid_targets = {t for t in (owner, drv_target, head_obj) if t is not None}
    for o in pool:
        c = o.constraints.get("Follow_RBX_Head")
        if c and c.target in valid_targets:
            return o
    # Priority 3: unclaimed object in the same collection
    col_set = set(cols)
    for o in pool:
        if any(c in col_set for c in o.users_collection) and not _is_claimed_by_other_head(o):
            return o
    return None


def _plane_prop_key_for_name(name):
    """Map an RBX_*Plane* object name back to its head_obj custom property key."""
    if name.startswith("RBX_FullFacePlane_"):
        return "rbx_plane_full"
    if name.startswith("RBX_EyePlane_"):
        return "rbx_plane_eye"
    if name.startswith("RBX_LeftEyePlane_"):
        return "rbx_plane_left_eye"
    if name.startswith("RBX_RightEyePlane_"):
        return "rbx_plane_right_eye"
    if name.startswith("RBX_MouthPlane_"):
        return "rbx_plane_mouth"
    if name.startswith("RBX_ExtraPlane_"):
        for ei in range(2, MAX_EXTRA_LAYERS + 1):
            if name.startswith(f"RBX_ExtraPlane_{ei}_"):
                return f"rbx_plane_extra_{ei}"
        return "rbx_plane_extra"
    return None


def _driver_has_foreign_target(anim, owner, rig_obj):
    """Return True if any driver in anim.drivers points to a different character's owner or FaceRig."""
    if not anim or not anim.drivers:
        return False
    for fc in anim.drivers:
        drv = fc.driver
        if not drv:
            continue
        for var in drv.variables:
            for tgt in var.targets:
                if tgt.id is None:
                    continue
                dp = getattr(tgt, "data_path", "") or ""
                bt = getattr(tgt, "bone_target", "") or ""
                if "rbx_" in dp and tgt.id != owner:
                    return True
                if rig_obj is not None and (bt in _CTRL_BONE_MARKERS or any(bm in dp for bm in _CTRL_BONE_MARKERS)) and tgt.id != rig_obj:
                    return True
    return False


def _retarget_drivers(anim, owner, rig_obj):
    """Retarget all drivers in anim.drivers (SINGLE_PROP & TRANSFORMS) to this character's owner & rig_obj."""
    fixed = 0
    if not anim or not anim.drivers:
        return 0
    for fc in anim.drivers:
        drv = fc.driver
        if not drv:
            continue
        drv_changed = False
        for var in drv.variables:
            for tgt in var.targets:
                if tgt.id is None:
                    continue
                dp = getattr(tgt, "data_path", "") or ""
                bt = getattr(tgt, "bone_target", "") or ""
                if "rbx_" in dp and tgt.id != owner:
                    tgt.id = owner
                    fixed += 1
                    drv_changed = True
                elif rig_obj is not None and (bt in _CTRL_BONE_MARKERS or any(bm in dp for bm in _CTRL_BONE_MARKERS)) and tgt.id != rig_obj:
                    tgt.id = rig_obj
                    fixed += 1
                    drv_changed = True
        if drv_changed:
            # Force Blender to re-compile/re-evaluate the driver expression immediately
            drv.expression = drv.expression
    return fixed


def _collect_character_planes(head_obj, owner=None, rig_obj=None):
    """
    Return ONLY the RBX_*Plane* objects belonging to head_obj.
    Uses Blender's natively remapped links (PointerProperty rbx_ref_head, parent, CHILD_OF constraint,
    collection + numeric suffix) so a duplicated Head.001 NEVER steals Character 1's planes!
    """
    found = []
    seen = set()
    if head_obj is None:
        return found
    if rig_obj is None:
        rig_obj = face_library.get_face_rig_object(head_obj)

    suffix = _name_dup_suffix(head_obj.name) or _name_dup_suffix(owner.name if owner else "")
    cols = set(head_obj.users_collection) if head_obj.users_collection else set()
    if owner is not None and owner.users_collection:
        cols.update(owner.users_collection)
    drv_target, _ = rig_resolver.resolve_head_driver_target(head_obj, owner)
    parent_targets = {t for t in (head_obj, rig_obj) if t is not None}
    con_targets = {t for t in (head_obj, owner, drv_target, rig_obj) if t is not None}

    def _belongs_to_other_head(o):
        ref_h = getattr(o, "rbx_ref_head", None)
        if ref_h is not None and ref_h != head_obj:
            return True
        if o.parent is not None and o.parent not in parent_targets:
            return True
        for c in o.constraints:
            if c.type == 'CHILD_OF' and c.target is not None and c.target not in con_targets:
                return True
        return False

    for o in bpy.data.objects:
        if o.type != 'MESH' or not o.name.startswith("RBX_") or "Plane" not in o.name or o.name in seen:
            continue
        # 1. Native PointerProperty (100% auto-remapped by Blender on duplication!)
        if getattr(o, "rbx_ref_head", None) == head_obj:
            found.append(o)
            seen.add(o.name)
            continue
        # 2. Parent or CHILD_OF constraint targeting this character's Head / Owner / FaceRig
        if o.parent in parent_targets:
            found.append(o)
            seen.add(o.name)
            continue
        if any(c.type == 'CHILD_OF' and c.target in con_targets for c in o.constraints):
            found.append(o)
            seen.add(o.name)
            continue
        # 3. Same collection + matching numeric suffix (or unsuffixed when head is unsuffixed)
        if not _belongs_to_other_head(o):
            in_same_col = bool(cols and any(c in cols for c in o.users_collection))
            o_suf = _name_dup_suffix(o.name)
            if in_same_col and o_suf == suffix:
                found.append(o)
                seen.add(o.name)
                continue
            if suffix and o_suf == suffix and not cols:
                found.append(o)
                seen.add(o.name)
                continue

    # 4. Safe legacy fallback: head_obj["rbx_plane_*"] ONLY if plane isn't owned by another head & matches suffix
    for k in list(head_obj.keys()):
        if isinstance(k, str) and k.startswith("rbx_plane_"):
            pname = head_obj.get(k, "")
            if isinstance(pname, str) and pname and pname not in seen:
                po = bpy.data.objects.get(pname)
                if po is not None and po.type == 'MESH' and not _belongs_to_other_head(po):
                    if _name_dup_suffix(po.name) == suffix:
                        found.append(po)
                        seen.add(po.name)
    return found


def _is_rbx_driven_material(mat, obj_is_plane=False):
    """Return True if mat is a 2D face plane material or carries RBXFA shader nodes/drivers."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    if obj_is_plane or mat.name.startswith("RBX_PlaneMat_"):
        return True
    anim = mat.node_tree.animation_data
    if anim and anim.drivers:
        return True
    return any(n.name.startswith(NODE_PREFIX) for n in mat.node_tree.nodes)


def _material_shared_by_other_object(mat, allowed_objs):
    """Return True ONLY if mat is actually assigned to another object outside allowed_objs (ignores Fake Users!)."""
    if mat is None:
        return False
    real_users = mat.users - (1 if mat.use_fake_user else 0)
    if real_users <= 1:
        return False
    for other in bpy.data.objects:
        if other in allowed_objs or not hasattr(other, "material_slots"):
            continue
        for sl in other.material_slots:
            if sl.material == mat:
                return True
    return False


def _action_shared_by_other_object(act, allowed_objs):
    """Return True ONLY if act is actively assigned to another object outside allowed_objs (ignores Fake Users & NLA!)."""
    if act is None:
        return False
    real_users = act.users - (1 if act.use_fake_user else 0)
    if real_users <= 1:
        return False
    for other in bpy.data.objects:
        if other in allowed_objs:
            continue
        if other.animation_data and other.animation_data.action == act:
            return True
    return False


def detect_duplicated_rig_issues(head_obj, owner):
    """
    Fast read-only check: returns True ONLY if head_obj/owner actually shares RBX materials,
    active actions, or driver/rig targets with a DIFFERENT character (zero false positives from
    Fake Users, NLA strips, or plain non-RBX skin materials).
    """
    if head_obj is None or owner is None or not head_obj.get("rbx_face_setup"):
        return False

    # 1. Stale driver owner metadata or PointerProperty mismatch
    if head_obj.get("rbx_face_driver_owner", "") not in ("", owner.name):
        return True
    ref_owner = getattr(head_obj, "rbx_ref_owner", None)
    if ref_owner is not None and ref_owner != owner:
        return True

    # 2. Stale or mismatched RBX_FaceRig reference
    rig_obj = face_library.get_face_rig_object(head_obj)
    if rig_obj is not None:
        if rig_obj.get("rbx_facerig_head", "") not in ("", head_obj.name):
            return True
        ref_h = getattr(rig_obj, "rbx_ref_head", None)
        if ref_h is not None and ref_h != head_obj:
            return True
        c_head = rig_obj.constraints.get("Follow_RBX_Head")
        drv_target, _ = rig_resolver.resolve_head_driver_target(head_obj, owner)
        if c_head is not None and c_head.target not in (None, owner, drv_target, head_obj):
            return True
        if _driver_has_foreign_target(rig_obj.animation_data, owner, rig_obj):
            return True

    # 3. Shared RBX materials or foreign object/shader driver targets on Head or its 2D planes
    planes = _collect_character_planes(head_obj, owner, rig_obj=rig_obj)
    objs_to_check = [head_obj] + planes
    own_obj_set = set(objs_to_check)
    for obj in objs_to_check:
        is_plane = (obj != head_obj)
        if is_plane and _driver_has_foreign_target(obj.animation_data, owner, rig_obj):
            return True
        for slot in obj.material_slots:
            mat = slot.material
            if not _is_rbx_driven_material(mat, obj_is_plane=is_plane):
                continue
            if _material_shared_by_other_object(mat, own_obj_set):
                return True
            if _driver_has_foreign_target(mat.node_tree.animation_data, owner, rig_obj):
                return True

    # 4. Active Action shared with a different character (ignores Fake Users & NLA strips!)
    lt_obj = get_lookat_target_object(head_obj)
    char_anim_objs = {o for o in (owner, rig_obj, lt_obj, head_obj) if o is not None}
    for act_obj in (owner, rig_obj, lt_obj):
        if act_obj is not None and act_obj.animation_data and act_obj.animation_data.action:
            if _action_shared_by_other_object(act_obj.animation_data.action, char_anim_objs):
                return True

    return False


def isolate_duplicated_rig(head_obj, owner, context=None):
    """
    Completely isolate a duplicated character (Duplicate Collection / Shift+D / Ctrl+C-V):
      - Re-binds head to its own RBX_FaceRig & sets native PointerProperties + string mirrors
      - Makes single-user copies of head + all RBX_*Plane* materials
      - Retargets ALL object, shader & constraint drivers (SINGLE_PROP + TRANSFORMS) to this character's owner & rig_obj
      - Isolates RBX_LookTarget & shared Actions (users > 1)
    """
    mats_fixed = 0
    drivers_fixed = 0
    rigs_fixed = 0

    # 1. Resolve or re-bind to this character's own RBX_FaceRig
    rig_obj = getattr(head_obj, "rbx_ref_facerig", None)
    if rig_obj is None:
        rig_obj = face_library.get_face_rig_object(head_obj)
    rig_belongs_to_other = False
    drv_target, drv_bone = rig_resolver.resolve_head_driver_target(head_obj, owner)
    if rig_obj is not None:
        c_chk = rig_obj.constraints.get("Follow_RBX_Head")
        if c_chk is not None and c_chk.target not in (None, owner, drv_target, head_obj):
            rig_belongs_to_other = True
        elif rig_obj.get("rbx_facerig_head", "") not in ("", head_obj.name):
            rig_belongs_to_other = True
        elif getattr(rig_obj, "rbx_ref_head", None) not in (None, head_obj):
            rig_belongs_to_other = True

    if rig_obj is None or rig_belongs_to_other:
        local_rig = _find_matching_rig_object(head_obj, owner, "RBX_FaceRig_", obj_type='ARMATURE')
        if local_rig is not None and local_rig != rig_obj:
            rig_obj = local_rig
            rigs_fixed += 1
        elif rig_obj is None or rig_belongs_to_other:
            # Duplicate rig cleanly if user only duplicated Head+Armature without RBX_FaceRig
            main_arm = owner if owner.type == 'ARMATURE' else None
            head_obj.rbx_ref_facerig = None
            head_obj["rbx_facerig_obj"] = ""
            rig_obj = ensure_face_control_rig(
                head_obj, main_arm,
                mode=head_obj.get("rbx_face_mode", 'HYBRID'),
                roblox_limit_enabled=bool(getattr(owner, "rbx_face_limit_enabled", False)),
                context=context,
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", False)),
            )
            rigs_fixed += 1

    if rig_obj is not None:
        rig_obj.rbx_ref_head = head_obj
        rig_obj.rbx_ref_owner = owner
        head_obj.rbx_ref_facerig = rig_obj
        rig_obj["rbx_facerig_head"] = head_obj.name
        rig_obj["rbx_facerig_main_arm"] = owner.name
        head_obj["rbx_facerig_obj"] = rig_obj.name
        # Fix Follow_RBX_Head constraint on the duplicated face rig
        c_head = rig_obj.constraints.get("Follow_RBX_Head")
        if c_head is not None:
            if drv_target is not None and drv_target.type == 'ARMATURE' and drv_bone and drv_bone in drv_target.data.bones:
                if c_head.target != drv_target or c_head.subtarget != drv_bone:
                    c_head.target = drv_target
                    c_head.subtarget = drv_bone
                    drivers_fixed += 1
            elif c_head.target != head_obj:
                c_head.target = head_obj
                drivers_fixed += 1
        # Fix all drivers on rig_obj itself (e.g. LookAt influence, LimitLoc influence)
        drivers_fixed += _retarget_drivers(rig_obj.animation_data, owner, rig_obj)

    # 2. Re-bind matching duplicated LookAt target if present (Armature or legacy Empty)
    local_lt = getattr(head_obj, "rbx_ref_lookat", None)
    if local_lt is None or getattr(local_lt, "rbx_ref_head", None) not in (None, head_obj) or local_lt.get("rbx_facerig_head", "") not in ("", head_obj.name):
        cand_lt = _find_matching_rig_object(head_obj, owner, "RBX_LookTarget_", obj_type=None)
        if cand_lt is not None:
            local_lt = cand_lt
    if local_lt is not None:
        head_obj.rbx_ref_lookat = local_lt
        local_lt.rbx_ref_head = head_obj
        local_lt.rbx_ref_owner = owner
        head_obj["rbx_lookat_target_obj"] = local_lt.name
        local_lt["rbx_facerig_head"] = head_obj.name
        local_lt["rbx_facerig_main_arm"] = owner.name
        local_lt["rbx_is_lookat_target"] = True
        if rig_obj is not None:
            for stage_bn in ("LookAt_Aim", "LookAt_Pitch"):
                stage_pb = rig_obj.pose.bones.get(stage_bn)
                if stage_pb is not None:
                    tr_con = stage_pb.constraints.get(LOOKAT_TRACK_NAME)
                    if tr_con is not None:
                        if tr_con.target != local_lt:
                            tr_con.target = local_lt
                            drivers_fixed += 1
                        if local_lt.type == 'ARMATURE' and LOOKAT_TARGET_BONE in local_lt.data.bones:
                            tr_con.subtarget = LOOKAT_TARGET_BONE

    # 3. Isolate materials, constraints & drivers on Head AND all 2D planes belonging strictly to THIS character
    planes = _collect_character_planes(head_obj, owner, rig_obj=rig_obj)
    objs_to_fix = [head_obj] + planes
    for obj in objs_to_fix:
        if obj != head_obj:
            obj.rbx_ref_head = head_obj
            obj["rbx_plane_head"] = head_obj.name
            pkey = _plane_prop_key_for_name(obj.name)
            if pkey:
                head_obj[pkey] = obj.name
            # Fix Child Of constraint on duplicated planes
            for c in obj.constraints:
                if c.type == 'CHILD_OF' and c.target is not None:
                    if c.target.type == 'ARMATURE' and c.target != owner and owner.type == 'ARMATURE':
                        c.target = owner
                        drivers_fixed += 1
                    elif c.target.type == 'MESH' and c.target != head_obj:
                        c.target = head_obj
                        drivers_fixed += 1
            # Fix object-level transform/visibility drivers on duplicated 2D planes
            drivers_fixed += _retarget_drivers(obj.animation_data, owner, rig_obj)

        if obj.type == 'MESH' and obj.data is not None and obj.data.users > 1:
            obj.data = obj.data.copy()
            rigs_fixed += 1

        is_plane = (obj != head_obj)
        own_obj_set = set(objs_to_fix)
        for slot in obj.material_slots:
            mat = slot.material
            if not _is_rbx_driven_material(mat, obj_is_plane=is_plane):
                continue
            if _material_shared_by_other_object(mat, own_obj_set):
                mat = mat.copy()
                slot.material = mat
                mats_fixed += 1
            drivers_fixed += _retarget_drivers(mat.node_tree.animation_data, owner, rig_obj)

    # 4. Make shared Actions single-user ONLY when shared with a different character (ignores Fake User!)
    char_anim_objs = {o for o in (owner, rig_obj, local_lt, head_obj) if o is not None}
    for act_obj in (owner, rig_obj, local_lt):
        if act_obj is not None and act_obj.animation_data and act_obj.animation_data.action:
            act = act_obj.animation_data.action
            if _action_shared_by_other_object(act, char_anim_objs):
                act_obj.animation_data.action = act.copy()
                rigs_fixed += 1

    head_obj.rbx_ref_owner = owner
    head_obj["rbx_face_driver_owner"] = owner.name
    head_obj.update_tag()
    owner.update_tag()
    if rig_obj is not None:
        rig_obj.update_tag()
    if local_lt is not None:
        local_lt.update_tag()
    for p in planes:
        p.update_tag()
    if context and context.view_layer:
        context.view_layer.update()
    if context and context.scene:
        context.scene.frame_set(context.scene.frame_current)
    return mats_fixed, drivers_fixed, rigs_fixed
