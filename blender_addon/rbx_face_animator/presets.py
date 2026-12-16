"""
Kanır RBX Face Animator — Versioned, Cross-PC Shareable Expression Presets Engine.

Architecture guarantees:
  - Forward & backward compatibility via `schema_version` + `migrate_preset_dict()`.
  - Unknown future fields are preserved under `ext` (never stripped or crashed on).
  - Cross-PC portability: every PNG slot is stored by `(asset_id, filename, name, slot)`
    and resolved in that priority order so presets work even when another PC has a
    different folder layout or slot ordering.
  - Compact single-line shareable code: `KANIR_PRESET_V1:<urlsafe_b64(zlib(json))>`
    (raw JSON is also accepted on import).
  - Auto-generated 128x128 composite RGBA thumbnails saved alongside `<slug>.json`
    using Blender's built-in NumPy + `bpy.data.images` (zero external dependencies).
"""

import base64
import datetime
import json
import os
import re
import uuid
import zlib

import bpy
import numpy as np

from . import face_library

SCHEMA_NAME = "kanir_face_preset"
CURRENT_SCHEMA_VERSION = 1
CODE_PREFIX = "KANIR_PRESET_V1:"

SLOT_SPECS = (
    ("face",        "FACE",  "rbx_face_index",        "rbx_face_manifest"),
    ("eye",         "EYE",   "rbx_eye_index",         "rbx_eye_manifest"),
    ("left_eye",    "EYE",   "rbx_left_eye_index",    "rbx_eye_manifest"),
    ("right_eye",   "EYE",   "rbx_right_eye_index",   "rbx_eye_manifest"),
    ("pupil",       "EYE",   "rbx_pupil_index",       "rbx_eye_manifest"),
    ("left_pupil",  "EYE",   "rbx_left_pupil_index",  "rbx_eye_manifest"),
    ("right_pupil", "EYE",   "rbx_right_pupil_index", "rbx_eye_manifest"),
    ("mouth",       "MOUTH", "rbx_mouth_index",       "rbx_mouth_manifest"),
    ("extra",       "EXTRA", "rbx_extra_index",       "rbx_extra_manifest"),
)

BONE_NAMES = (
    "Face_Ctrl",
    "Eye_Ctrl",
    "LeftEye_Ctrl",
    "RightEye_Ctrl",
    "Pupil_Ctrl",
    "LeftPupil_Ctrl",
    "RightPupil_Ctrl",
    "Mouth_Ctrl",
    "Extra_Ctrl",
)


def _slugify(name):
    s = re.sub(r"[^A-Za-z0-9_\-]+", "_", (name or "preset").strip())
    s = s.strip("_") or "preset"
    return s[:48]


def _default_slot_ref():
    return {"asset_id": "", "filename": "", "name": "", "slot": 0}


def _default_state():
    return {
        "mode": "HYBRID",
        "layer_switch": 0,
        "dual_eyes": False,
        "pupil_enabled": False,
        "pupil_clip": False,
        "extra_enabled": False,
    }


def migrate_preset_dict(raw):
    """
    Upgrade any older (v0 / legacy) or partially populated preset dict to CURRENT_SCHEMA_VERSION,
    while preserving any unknown future fields in `ext` for forward/backward compatibility.
    """
    if not isinstance(raw, dict):
        raise ValueError("Preset data must be a JSON object")

    data = dict(raw)
    ver = int(data.get("schema_version", 0) or 0)

    # v0 -> v1 migration (if someone hand-crafted a flat dict or legacy format)
    if ver < 1:
        if "state" not in data or not isinstance(data.get("state"), dict):
            data["state"] = {
                "mode": str(data.get("mode", "HYBRID")),
                "layer_switch": int(data.get("layer_switch", 0) or 0),
                "dual_eyes": bool(data.get("dual_eyes", False)),
                "pupil_enabled": bool(data.get("pupil_enabled", False)),
                "pupil_clip": bool(data.get("pupil_clip", False)),
                "extra_enabled": bool(data.get("extra_enabled", False)),
            }
        if "slots" not in data or not isinstance(data.get("slots"), dict):
            data["slots"] = {}
        if "bones" not in data or not isinstance(data.get("bones"), dict):
            data["bones"] = {}
        ver = 1

    # Future migrators can be chained here:
    # if ver == 1: data = _migrate_v1_to_v2(data); ver = 2

    # Normalize core structure while preserving future/extra keys in `ext`
    known_top = {"schema", "schema_version", "min_addon_version", "id", "name", "catalog", "created_at", "state", "slots", "bones", "ext"}
    ext = dict(data.get("ext", {})) if isinstance(data.get("ext"), dict) else {}
    for k, v in data.items():
        if k not in known_top:
            ext[k] = v

    st = _default_state()
    raw_st = data.get("state") if isinstance(data.get("state"), dict) else {}
    st["mode"] = str(raw_st.get("mode", st["mode"]))
    st["layer_switch"] = int(raw_st.get("layer_switch", st["layer_switch"]) or 0)
    st["dual_eyes"] = bool(raw_st.get("dual_eyes", st["dual_eyes"]))
    st["pupil_enabled"] = bool(raw_st.get("pupil_enabled", st["pupil_enabled"]))
    st["pupil_clip"] = bool(raw_st.get("pupil_clip", st["pupil_clip"]))
    st["extra_enabled"] = bool(raw_st.get("extra_enabled", st["extra_enabled"]))
    # Preserve any future state keys too
    for k, v in raw_st.items():
        if k not in st:
            st[k] = v

    slots = {}
    raw_slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    for key, _lk, _prop, _mkey in SLOT_SPECS:
        sr = raw_slots.get(key)
        if isinstance(sr, dict):
            slots[key] = {
                "asset_id": str(sr.get("asset_id", "") or ""),
                "filename": str(sr.get("filename", "") or ""),
                "name": str(sr.get("name", "") or ""),
                "slot": int(sr.get("slot", 0) or 0),
            }
        elif isinstance(sr, int):
            slots[key] = {"asset_id": "", "filename": "", "name": "", "slot": int(sr)}
        else:
            slots[key] = _default_slot_ref()
    # Keep unknown future slot channels intact
    for k, v in raw_slots.items():
        if k not in slots:
            slots[k] = v

    bones = {}
    raw_bones = data.get("bones") if isinstance(data.get("bones"), dict) else {}
    for bn, bval in raw_bones.items():
        if isinstance(bval, dict):
            loc = bval.get("loc", [0.0, 0.0, 0.0])
            rot = bval.get("rot", [0.0, 0.0, 0.0])
            scl = bval.get("scale", [1.0, 1.0, 1.0])
            if isinstance(loc, (list, tuple)) and len(loc) == 3 and isinstance(rot, (list, tuple)) and len(rot) == 3 and isinstance(scl, (list, tuple)) and len(scl) == 3:
                bones[bn] = {
                    "loc": [round(float(x), 5) for x in loc],
                    "rot": [round(float(x), 5) for x in rot],
                    "scale": [round(float(x), 5) for x in scl],
                }

    out = {
        "schema": f"{SCHEMA_NAME}.v{max(ver, CURRENT_SCHEMA_VERSION)}",
        "schema_version": max(ver, CURRENT_SCHEMA_VERSION),
        "min_addon_version": data.get("min_addon_version", [3, 14, 0]),
        "id": str(data.get("id") or uuid.uuid4().hex[:12]),
        "name": str(data.get("name") or "Untitled Preset").strip() or "Untitled Preset",
        "catalog": str(data.get("catalog") or "").strip(),
        "created_at": str(data.get("created_at") or datetime.datetime.now().isoformat(timespec="seconds")),
        "state": st,
        "slots": slots,
        "bones": bones,
        "ext": ext,
    }
    return out


def encode_preset_code(preset_dict):
    """Encode a preset dict into a compact, single-line shareable code string."""
    norm = migrate_preset_dict(preset_dict)
    raw_bytes = json.dumps(norm, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_bytes, level=9)
    b64 = base64.urlsafe_b64encode(compressed).decode("ascii")
    return f"{CODE_PREFIX}{b64}"


def decode_preset_code(text):
    """Decode either a `KANIR_PRESET_V1:...` code OR raw JSON into a migrated preset dict."""
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty preset code")

    # Match versioned prefix `KANIR_PRESET_V<N>:`
    m = re.match(r"^KANIR_PRESET_V(\d+):(.+)$", s, flags=re.DOTALL)
    if m:
        payload = re.sub(r"\s+", "", m.group(2))
        # Pad base64 if truncated padding
        pad = (-len(payload)) % 4
        if pad:
            payload += "=" * pad
        raw_bytes = zlib.decompress(base64.urlsafe_b64decode(payload.encode("ascii")))
        obj = json.loads(raw_bytes.decode("utf-8"))
        return migrate_preset_dict(obj)

    # Raw JSON fallback
    obj = json.loads(s)
    return migrate_preset_dict(obj)


def _slot_ref_from_entry(slot_idx, entries, manifest):
    slot_idx = int(slot_idx or 0)
    if slot_idx <= 0:
        return _default_slot_ref()
    e = next((x for x in entries if x["slot"] == slot_idx), None)
    if e:
        return {
            "asset_id": str(e.get("asset_id", "") or ""),
            "filename": str(e.get("filename", "") or ""),
            "name": str(e.get("name", "") or ""),
            "slot": slot_idx,
        }
    m = manifest.get(slot_idx, {}) if isinstance(manifest, dict) else {}
    return {
        "asset_id": str(m.get("asset_id", "") or ""),
        "filename": str(m.get("filename", "") or ""),
        "name": str(m.get("name", "") or ""),
        "slot": slot_idx,
    }


def resolve_slot_ref(ref, lib_kind, context=None):
    """
    Resolve a portable slot reference on the current PC:
      1. Exact Roblox Asset ID match
      2. Exact case-insensitive filename match
      3. Exact case-insensitive stem name match
      4. Fallback to saved slot index (if valid)
    Returns `(slot_idx, entry_or_None)`.
    """
    if not isinstance(ref, dict):
        return 0, None
    aid = str(ref.get("asset_id", "") or "").strip()
    fname = str(ref.get("filename", "") or "").strip()
    name = str(ref.get("name", "") or "").strip()
    fallback_slot = int(ref.get("slot", 0) or 0)
    if not aid and not fname and not name and fallback_slot <= 0:
        return 0, None

    entries = face_library.scan_kind_library(lib_kind, context)
    if aid:
        for e in entries:
            if str(e.get("asset_id", "")).strip() == aid:
                return e["slot"], e
    if fname:
        fl = fname.lower()
        for e in entries:
            if str(e.get("filename", "")).lower() == fl:
                return e["slot"], e
    if name:
        nl = name.lower()
        for e in entries:
            if str(e.get("name", "")).lower() == nl:
                return e["slot"], e
    if fallback_slot > 0:
        e = next((x for x in entries if x["slot"] == fallback_slot), None)
        if e:
            return e["slot"], e
    return 0, None


def capture_preset_from_rig(context, head, owner, name, catalog=""):
    """Capture current rig expression (mode flags, slots with asset IDs, and control bone poses)."""
    from . import operators

    entries_by_kind = {
        "FACE": face_library.scan_kind_library('FACE', context),
        "EYE": face_library.scan_kind_library('EYE', context),
        "MOUTH": face_library.scan_kind_library('MOUTH', context),
        "EXTRA": face_library.scan_kind_library('EXTRA', context),
    }

    slots = {}
    for key, lk, prop_name, mkey in SLOT_SPECS:
        cur_val = int(getattr(owner, prop_name, 0) or 0)
        manifest = operators.get_manifest_dict(head, mkey)
        slots[key] = _slot_ref_from_entry(cur_val, entries_by_kind[lk], manifest)

    bones = {}
    rig_obj = face_library.get_face_rig_object(head)
    if rig_obj is not None and rig_obj.type == 'ARMATURE':
        for bn in BONE_NAMES:
            pb = rig_obj.pose.bones.get(bn)
            if pb is None:
                continue
            loc = [round(float(pb.location[i]), 5) for i in range(3)]
            if pb.rotation_mode == 'QUATERNION':
                eul = pb.rotation_quaternion.to_euler('XYZ')
            else:
                eul = pb.rotation_euler
            rot = [round(float(eul[i]), 5) for i in range(3)]
            scl = [round(float(pb.scale[i]), 5) for i in range(3)]
            # Only store non-identity poses to keep preset codes super compact
            if (
                any(abs(v) > 1e-5 for v in loc)
                or any(abs(v) > 1e-5 for v in rot)
                or any(abs(v - 1.0) > 1e-5 for v in scl)
            ):
                bones[bn] = {"loc": loc, "rot": rot, "scale": scl}

    from . import shader_setup
    _, head_size = shader_setup._head_local_bounds(head)
    head_scale = round(float(max(head_size.x, head_size.z, 0.5)), 4)

    state = {
        "mode": str(head.get("rbx_face_mode", getattr(context.scene, "rbx_face_setup_mode", "HYBRID"))),
        "layer_switch": int(getattr(owner, "rbx_face_layer_switch", 0) or 0),
        "dual_eyes": bool(getattr(owner, "rbx_face_dual_eyes", False)),
        "pupil_enabled": bool(getattr(owner, "rbx_face_pupil_enabled", False)),
        "pupil_clip": bool(getattr(owner, "rbx_face_pupil_clip", False)),
        "extra_enabled": bool(getattr(owner, "rbx_face_extra_enabled", False)),
        "head_scale": head_scale,
    }

    raw = {
        "schema": f"{SCHEMA_NAME}.v{CURRENT_SCHEMA_VERSION}",
        "schema_version": CURRENT_SCHEMA_VERSION,
        "min_addon_version": [3, 14, 0],
        "id": uuid.uuid4().hex[:12],
        "name": (name or "Expression").strip() or "Expression",
        "catalog": (catalog or "").strip(),
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "state": state,
        "slots": slots,
        "bones": bones,
        "ext": {},
    }
    return migrate_preset_dict(raw)


def _load_rgba_resized(filepath, size=128):
    if not filepath or not os.path.isfile(filepath):
        return None
    img = bpy.data.images.load(filepath, check_existing=False)
    try:
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0:
            return None
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        src = buf.reshape((h, w, 4))
    finally:
        bpy.data.images.remove(img)
    yy = np.linspace(0, h - 1, size).astype(np.int32)
    xx = np.linspace(0, w - 1, size).astype(np.int32)
    return src[yy][:, xx].copy()


def _alpha_over(base, top):
    if top is None:
        return base
    ta = top[:, :, 3:4]
    ba = base[:, :, 3:4]
    out_a = ta + ba * (1.0 - ta)
    safe_a = np.where(out_a > 1e-6, out_a, 1.0)
    out_rgb = (top[:, :, :3] * ta + base[:, :, :3] * ba * (1.0 - ta)) / safe_a
    out = np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)], axis=-1)
    return out.astype(np.float32)


def _warp_rgba_layer(src, size, dx_norm=0.0, dy_norm=0.0, sx=1.0, sy=1.0, rot_z=0.0, zoom=0.76):
    """
    Transform a (size, size, 4) RGBA layer onto the destination canvas using exact
    Blender 2D-Plane bone offsets (normalized by head_scale), scale, 2D roll, and
    a zoom-out framing factor so Eyes + Pupils + Mouth never clip or overlap!
    """
    if src is None:
        return None
    h, w = src.shape[0], src.shape[1]
    sx = max(0.15, abs(float(sx)))
    sy = max(0.15, abs(float(sy)))
    # Destination pixel grid in [-0.5, 0.5] centered space (Blender image Y=0 is bottom)
    lin = (np.arange(size, dtype=np.float32) + 0.5) / float(size) - 0.5
    gx, gy = np.meshgrid(lin, lin)
    # Apply zoom-out framing (zoom < 1 shrinks face slightly to show full head framing)
    px = gx / float(zoom) - float(dx_norm)
    py = gy / float(zoom) - float(dy_norm)
    # Inverse 2D roll
    if abs(rot_z) > 1e-5:
        c = float(np.cos(-rot_z))
        s = float(np.sin(-rot_z))
        rx = px * c - py * s
        ry = px * s + py * c
        px, py = rx, ry
    # Inverse scale -> source UV in [0, 1]
    u = px / sx + 0.5
    v = py / sy + 0.5
    valid = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    iu = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iv = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    out = np.zeros((size, size, 4), dtype=np.float32)
    out[valid] = src[iv[valid], iu[valid]]
    return out


def _bone_norm_tf(bones, bone_names, head_scale):
    """Combine one or more control bones (e.g. Eye_Ctrl + Pupil_Ctrl + LeftPupil_Ctrl) into normalized 2D transform."""
    lx = ly = rot = 0.0
    sx = sy = 1.0
    hs = max(float(head_scale or 1.2), 0.2)
    # Plane width/height is 0.84 * head_scale
    plane_span = hs * 0.84
    for bn in bone_names:
        b = bones.get(bn)
        if not isinstance(b, dict):
            continue
        loc = b.get("loc", (0.0, 0.0, 0.0))
        r = b.get("rot", (0.0, 0.0, 0.0))
        sc = b.get("scale", (1.0, 1.0, 1.0))
        # In front view: +X bone local moves image LEFT (-u), +Y bone local moves image UP (+v)
        lx += -float(loc[0]) / plane_span
        ly += float(loc[1]) / plane_span
        rot += float(r[2])
        sx *= max(0.15, abs(float(sc[0])))
        sy *= max(0.15, abs(float(sc[1])))
    # Clamp extreme offsets so eyes & mouth stay framed cleanly inside the thumbnail
    lx = max(-0.35, min(0.35, lx))
    ly = max(-0.35, min(0.35, ly))
    sx = max(0.25, min(2.2, sx))
    sy = max(0.25, min(2.2, sy))
    return lx, ly, sx, sy, rot


def generate_preset_thumbnail(preset_dict, out_png_path, context=None, size=128):
    """Composite the active PNG layers with real bone transforms & framed zoom-out into a crisp 128x128 RGBA thumbnail."""
    try:
        norm = migrate_preset_dict(preset_dict)
        st = norm["state"]
        slots = norm["slots"]
        bones = norm["bones"]
        head_scale = float(st.get("head_scale", 1.2) or 1.2)

        canvas = np.zeros((size, size, 4), dtype=np.float32)
        mode = st.get("mode", "HYBRID")
        sw = int(st.get("layer_switch", 0) or 0)
        is_full = (mode == "FULL") or (mode == "HYBRID" and sw == 0)
        dual = bool(st.get("dual_eyes", False))
        pupil_on = bool(st.get("pupil_enabled", False)) or (mode == "PUPIL_EYE") or (mode == "HYBRID" and sw == 2)
        extra_on = bool(st.get("extra_enabled", False))

        # (slot_key, lib_kind, bone_chain)
        layer_order = []
        if is_full:
            layer_order.append(("face", "FACE", ("Face_Ctrl",)))
        else:
            if dual and not pupil_on:
                layer_order.append(("left_eye", "EYE", ("LeftEye_Ctrl",)))
                layer_order.append(("right_eye", "EYE", ("RightEye_Ctrl",)))
            else:
                layer_order.append(("eye", "EYE", ("Eye_Ctrl",)))
                if pupil_on:
                    layer_order.append(("pupil", "EYE", ("Eye_Ctrl", "Pupil_Ctrl")))
                    layer_order.append(("left_pupil", "EYE", ("Eye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl")))
                    layer_order.append(("right_pupil", "EYE", ("Eye_Ctrl", "Pupil_Ctrl", "RightPupil_Ctrl")))
            layer_order.append(("mouth", "MOUTH", ("Mouth_Ctrl",)))
        if extra_on:
            layer_order.append(("extra", "EXTRA", ("Extra_Ctrl",)))

        drew_any = False
        for skey, lk, bchain in layer_order:
            _slot, entry = resolve_slot_ref(slots.get(skey), lk, context)
            if entry and entry.get("path"):
                rgba = _load_rgba_resized(entry["path"], size=size)
                if rgba is not None:
                    dx, dy, sx, sy, rot = _bone_norm_tf(bones, bchain, head_scale)
                    warped = _warp_rgba_layer(rgba, size, dx, dy, sx, sy, rot, zoom=0.76)
                    canvas = _alpha_over(canvas, warped)
                    drew_any = True

        if not drew_any:
            # Subtle neutral placeholder tile if all slots are 0 (Original)
            canvas[:, :, :3] = 0.32
            canvas[:, :, 3] = 0.85

        os.makedirs(os.path.dirname(out_png_path), exist_ok=True)
        # Flip vertically for top-down PNG format & write via pure Python encoder (zero bpy.data.images!)
        rgba_u8 = np.clip(canvas[::-1, :, :] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        face_library._encode_png_rgba_pure(rgba_u8, out_png_path)
        return out_png_path
    except Exception:
        return ""


def save_preset_file(preset_dict, context=None, overwrite_path=None):
    """Save preset JSON + composite PNG thumbnail to `presets/[catalog]/<slug>.json`."""
    norm = migrate_preset_dict(preset_dict)
    base_dir = face_library.get_presets_dir(context)
    cat = norm.get("catalog", "").strip()
    cat_safe = re.sub(r'[<>:"/\\|?*]+', "_", cat).strip(" .") if cat else ""
    target_dir = os.path.join(base_dir, cat_safe) if cat_safe else base_dir
    os.makedirs(target_dir, exist_ok=True)

    if overwrite_path and os.path.isfile(overwrite_path):
        json_path = overwrite_path
    else:
        slug = _slugify(norm["name"])
        json_path = os.path.join(target_dir, f"{slug}.json")
        idx = 2
        while os.path.exists(json_path):
            json_path = os.path.join(target_dir, f"{slug}_{idx}.json")
            idx += 1

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(norm, f, indent=2, ensure_ascii=False)

    png_path = os.path.splitext(json_path)[0] + ".png"
    generate_preset_thumbnail(norm, png_path, context=context)
    return json_path, png_path


def delete_preset_file(json_path):
    """Delete preset JSON and its paired PNG thumbnail safely."""
    if json_path and os.path.isfile(json_path):
        try:
            os.remove(json_path)
        except OSError:
            pass
    png_path = os.path.splitext(json_path)[0] + ".png" if json_path else ""
    if png_path and os.path.isfile(png_path):
        try:
            os.remove(png_path)
        except OSError:
            pass


def scan_presets(context=None):
    """Scan `presets/` and 1-level catalog subfolders for `.json` presets."""
    base_dir = face_library.get_presets_dir(context)
    entries = []
    if not os.path.isdir(base_dir):
        return entries

    def _read_one(cat, jpath):
        try:
            with open(jpath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            norm = migrate_preset_dict(raw)
            if cat and not norm.get("catalog"):
                norm["catalog"] = cat
            png_path = os.path.splitext(jpath)[0] + ".png"
            if not os.path.isfile(png_path):
                generate_preset_thumbnail(norm, png_path, context=context)
            entries.append({
                "id": norm["id"],
                "name": norm["name"],
                "catalog": cat,
                "json_path": jpath,
                "thumb_path": png_path if os.path.isfile(png_path) else "",
                "data": norm,
            })
        except Exception:
            pass

    try:
        with os.scandir(base_dir) as it:
            root_files = []
            subdirs = []
            for ent in it:
                if ent.name.startswith("_") or ent.name.startswith("."):
                    continue
                if ent.is_file() and ent.name.lower().endswith(".json"):
                    root_files.append((ent.name, ent.path))
                elif ent.is_dir():
                    subdirs.append((ent.name, ent.path))
        for _fn, fp in sorted(root_files):
            _read_one("", fp)
        for cat, cpath in sorted(subdirs):
            try:
                with os.scandir(cpath) as sub_it:
                    cfiles = [
                        (ent.name, ent.path) for ent in sub_it
                        if not ent.name.startswith("_") and not ent.name.startswith(".")
                        and ent.is_file() and ent.name.lower().endswith(".json")
                    ]
                for _fn, fp in sorted(cfiles):
                    _read_one(cat, fp)
            except OSError:
                pass
    except OSError:
        pass
    return entries


def apply_preset_to_rig(context, head, owner, preset_dict, apply_transforms=True, keyframe_if_autokey=True):
    """
    Apply a migrated preset at the CURRENT timeline frame ONLY (never overwrites earlier frames!):
      - Anchors previous values at `frame_start` if a channel has no keyframes yet (so earlier frames stay intact)
      - Always inserts CONSTANT keyframes at `scene.frame_current` so only the current frame onward changes
      - If preset was saved in another mode (FULL / SPLIT / PUPIL_EYE), automatically promotes non-destructively
        to HYBRID and keyframes `rbx_face_layer_switch` (0 / 1 / 2) at the current frame!
    Returns `(applied_slot_count, missing_list)`.
    """
    from . import operators, shader_setup

    norm = migrate_preset_dict(preset_dict)
    st = norm["state"]
    slots = norm["slots"]
    bones = norm["bones"]
    scene = context.scene
    frame = int(scene.frame_current)
    f_start = int(scene.frame_start)

    def _has_prop_keys(obj, prop_name):
        return any(
            fc.data_path == prop_name and len(fc.keyframe_points) > 0
            for fc in operators.iter_object_fcurves(obj)
        )

    def _set_and_key_prop(obj, prop_name, new_val):
        if not hasattr(obj, prop_name):
            return
        old_val = getattr(obj, prop_name)
        if frame > f_start and not _has_prop_keys(obj, prop_name):
            # Anchor previous state at frame_start so earlier timeline frames NEVER change!
            operators.insert_prop_keyframe(obj, prop_name, f_start, 'CONSTANT')
        setattr(obj, prop_name, new_val)
        operators.insert_prop_keyframe(obj, prop_name, frame, 'CONSTANT')

    # 1. Resolve target mode / Hybrid layer_switch (0=FULL, 1=SPLIT, 2=PUPIL_EYE)
    cur_mode = head.get("rbx_face_mode", "HYBRID")
    preset_mode = str(st.get("mode", "HYBRID") or "HYBRID")
    if preset_mode == "FULL":
        target_sw = 0
    elif preset_mode == "PUPIL_EYE":
        target_sw = 2
    elif preset_mode == "SPLIT":
        target_sw = 1
    else:
        target_sw = max(0, min(2, int(st.get("layer_switch", 0) or 0)))

    # If rig is in single mode (FULL/SPLIT/PUPIL_EYE) and preset is from a DIFFERENT mode,
    # non-destructively promote to HYBRID so earlier frames keep their original mode and current frame switches!
    if cur_mode != "HYBRID" and cur_mode != preset_mode:
        old_sw = 0 if cur_mode == "FULL" else (2 if cur_mode == "PUPIL_EYE" else 1)
        if frame > f_start and not _has_prop_keys(owner, "rbx_face_layer_switch"):
            owner.rbx_face_layer_switch = old_sw
            operators.insert_prop_keyframe(owner, "rbx_face_layer_switch", f_start, 'CONSTANT')
        owner.rbx_face_layer_switch = target_sw
        operators.insert_prop_keyframe(owner, "rbx_face_layer_switch", frame, 'CONSTANT')
        dual_now = bool(getattr(owner, "rbx_face_dual_eyes", False)) and (target_sw != 2)
        shader_setup.setup_head_face_shader(
            head, owner, mode='HYBRID', keep_rig=True, context=context,
            display_mode=head.get("rbx_face_display_mode", 'PLANE'),
            dual_eyes=dual_now,
        )
        cur_mode = "HYBRID"
    elif cur_mode == "HYBRID" and hasattr(owner, "rbx_face_layer_switch"):
        _set_and_key_prop(owner, "rbx_face_layer_switch", target_sw)

    # Apply boolean mode flags with frame_start anchoring + current frame keyframe
    want_pupil = (target_sw == 2) or bool(st.get("pupil_enabled", False)) or (preset_mode == "PUPIL_EYE")
    _set_and_key_prop(owner, "rbx_face_pupil_enabled", want_pupil)

    want_dual = bool(st.get("dual_eyes", False)) and not want_pupil
    _set_and_key_prop(owner, "rbx_face_dual_eyes", want_dual)

    _set_and_key_prop(owner, "rbx_face_pupil_clip", bool(st.get("pupil_clip", False)))
    _set_and_key_prop(owner, "rbx_face_extra_enabled", bool(st.get("extra_enabled", False)))

    # 2. Resolve & set slots (anchor old slot at frame_start if unkeyed, then keyframe new slot at current frame)
    applied = 0
    missing = []
    for key, lk, prop_name, _mkey in SLOT_SPECS:
        if not hasattr(owner, prop_name):
            continue
        ref = slots.get(key)
        slot_idx, entry = resolve_slot_ref(ref, lk, context)
        if isinstance(ref, dict) and (ref.get("asset_id") or ref.get("filename") or ref.get("name")) and entry is None:
            missing.append(f"{key}: {ref.get('name') or ref.get('filename') or ref.get('asset_id')}")
        _set_and_key_prop(owner, prop_name, slot_idx)
        if slot_idx > 0:
            applied += 1

    # 3. Apply bone transforms with frame_start anchoring + current frame keyframe
    rig_obj = face_library.get_face_rig_object(head)
    if apply_transforms and rig_obj is not None and rig_obj.type == 'ARMATURE':
        for bn in BONE_NAMES:
            pb = rig_obj.pose.bones.get(bn)
            if pb is None:
                continue
            bval = bones.get(bn)
            has_b_keys = any(
                f'pose.bones["{bn}"].' in fc.data_path and len(fc.keyframe_points) > 0
                for fc in operators.iter_object_fcurves(rig_obj)
            )
            if frame > f_start and not has_b_keys:
                operators.insert_bone_keyframe(rig_obj, bn, f_start)
            if isinstance(bval, dict):
                pb.location = tuple(bval["loc"])
                if pb.rotation_mode == 'QUATERNION':
                    from mathutils import Euler
                    pb.rotation_quaternion = Euler(tuple(bval["rot"]), 'XYZ').to_quaternion()
                else:
                    pb.rotation_euler = tuple(bval["rot"])
                pb.scale = tuple(bval["scale"])
            else:
                pb.location = (0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                pb.scale = (1.0, 1.0, 1.0)
            operators.insert_bone_keyframe(rig_obj, bn, frame)
        rig_obj.update_tag()

    # Sync rig bone visibility for the switched mode/layer immediately
    main_arm = owner if owner.type == 'ARMATURE' else None
    shader_setup.sync_face_rig_visibility(
        rig_obj, head.get("rbx_face_mode", cur_mode), main_arm,
        dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", False)) and not want_pupil,
        layer_switch=int(getattr(owner, "rbx_face_layer_switch", target_sw)),
    )
    owner.update_tag()
    head.update_tag()
    return applied, missing
