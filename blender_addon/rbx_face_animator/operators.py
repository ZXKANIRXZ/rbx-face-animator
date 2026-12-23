from collections import deque
import json
import math
import os
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import face_library, i18n, live_bridge, presets, rig_resolver, shader_setup

_DIAG_LOG = deque(maxlen=80)


def diag_log(tag, msg, level="INFO"):
    """Record a compact timestamped diagnostic/error line to memory, driver_namespace, and Blender Console."""
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] [{level}] [KanirFace:{tag}] {msg}"
    _DIAG_LOG.append(line)
    try:
        bpy.app.driver_namespace["rbxfa_diag_log"] = list(_DIAG_LOG)
    except Exception:
        pass
    print(line)
    return line


def get_diag_log_text():
    return "\n".join(_DIAG_LOG)


class RBXFA_OT_CopyDiagLog(bpy.types.Operator):
    bl_idname = "rbxfa.copy_diag_log"
    bl_label = "Copy Debug Log"
    bl_description = "Copy recent Kanır RBX Face Animator diagnostic and error logs to clipboard"
    bl_options = {'REGISTER'}

    def execute(self, context):
        txt = get_diag_log_text() or "(No Kanır Face diagnostic logs recorded yet)"
        context.window_manager.clipboard = txt
        self.report({'INFO'}, i18n.t("diag_log_copied", context, count=len(_DIAG_LOG)))
        return {'FINISHED'}


def iter_object_fcurves(obj):
    anim = getattr(obj, "animation_data", None)
    if not anim or not anim.action:
        return
    action = anim.action
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        for fc in bag.fcurves:
                            yield fc
    elif hasattr(action, "fcurves"):
        for fc in action.fcurves:
            yield fc


def clear_object_fcurves(obj, data_paths):
    """Remove all F-Curves matching data_paths from obj's active action (Blender 4.x & 5.x)."""
    anim = getattr(obj, "animation_data", None)
    if not anim or not anim.action:
        return 0
    action = anim.action
    targets = set(data_paths)
    removed_kfs = 0
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                if hasattr(strip, "channelbags"):
                    for bag in strip.channelbags:
                        to_rm = [fc for fc in bag.fcurves if fc.data_path in targets]
                        for fc in to_rm:
                            removed_kfs += len(fc.keyframe_points)
                            bag.fcurves.remove(fc)
    elif hasattr(action, "fcurves"):
        to_rm = [fc for fc in action.fcurves if fc.data_path in targets]
        for fc in to_rm:
            removed_kfs += len(fc.keyframe_points)
            action.fcurves.remove(fc)
    return removed_kfs


DISCRETE_FACE_PROPS = frozenset({
    "rbx_face_index",
    "rbx_eye_index",
    "rbx_left_eye_index",
    "rbx_right_eye_index",
    "rbx_pupil_index",
    "rbx_left_pupil_index",
    "rbx_right_pupil_index",
    "rbx_mouth_index",
    "rbx_extra_index",
    "rbx_extra_index_2",
    "rbx_extra_index_3",
    "rbx_extra_index_4",
    "rbx_extra_index_5",
    "rbx_extra_index_6",
    "rbx_extra_index_7",
    "rbx_extra_index_8",
    "rbx_face_layer_switch",
    "rbx_face_dual_eyes",
    "rbx_face_pupil_enabled",
    "rbx_face_extra_enabled",
    "rbx_lookat_influence",
})


def enforce_constant_slot_keyframes(obj=None):
    """Ensure all discrete face slot & switch keyframes always use CONSTANT interpolation."""
    targets = [obj] if obj is not None else list(bpy.data.objects)
    changed_any = False
    for o in targets:
        if o is None:
            continue
        anim = getattr(o, "animation_data", None)
        if not anim or not anim.action:
            continue
        for fc in iter_object_fcurves(o):
            if fc.data_path in DISCRETE_FACE_PROPS:
                fc_changed = False
                for kp in fc.keyframe_points:
                    if kp.interpolation != 'CONSTANT':
                        kp.interpolation = 'CONSTANT'
                        fc_changed = True
                if fc_changed:
                    fc.update()
                    changed_any = True
    return changed_any


def set_fcurve_keyframe_interp(obj, data_path, frame=None, interpolation='CONSTANT'):
    """Set interpolation on matching F-Curve(s) (Blender 4.x & 5.x Layered Actions)."""
    for fc in iter_object_fcurves(obj):
        if fc.data_path != data_path:
            continue
        changed = False
        for kp in fc.keyframe_points:
            if frame is None or abs(kp.co.x - frame) < 0.01:
                if kp.interpolation != interpolation:
                    kp.interpolation = interpolation
                    changed = True
        if changed:
            fc.update()


def hold_lookat_pose_on_bones(owner, head, context, insert_kf=False, frame=None, record_auto_bake=False):
    """
    Compute the current 3D Look-At (X, Y) offset from LookAt_Aim + LookAt_Pitch constraints
    and write it directly onto the active Eye/Pupil control bones so dropping Look-At Influence
    to 0.0 keeps the eyes right where they were looking (zero snap-back).
    When insert_kf=True, also inserts a location keyframe at `frame` so playback & existing
    keyframes never pull the eyes back to an old pose.
    When record_auto_bake=True, stores the auto-baked (frame, bone, x, y) on rig_obj so if
    LookAt_Target is animated/edited later, hitting that 1->0 drop frame auto-updates the hold!
    """
    if owner is None or head is None or context is None:
        return []
    rig_obj = face_library.get_face_rig_object(head)
    if rig_obj is None or rig_obj.type != 'ARMATURE':
        return []
    if getattr(context, "view_layer", None) is not None:
        context.view_layer.update()
    deps = context.evaluated_depsgraph_get()
    erig = rig_obj.evaluated_get(deps)
    aim_epb = erig.pose.bones.get("LookAt_Aim")
    pitch_epb = erig.pose.bones.get("LookAt_Pitch")
    if aim_epb is None or pitch_epb is None:
        return []

    aim_loc = aim_epb.bone.matrix_local.inverted() @ aim_epb.matrix
    yaw_z = float(aim_loc.to_euler('XYZ').z)
    p_rest = aim_epb.bone.matrix_local.inverted() @ pitch_epb.bone.matrix_local
    p_pose = aim_epb.matrix.inverted() @ pitch_epb.matrix
    pitch_x = float((p_rest.inverted() @ p_pose).to_euler('XYZ').x)

    channel = str(getattr(owner, "rbx_lookat_channel", 'PUPIL'))
    dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", False))
    bones = []
    if channel in ('PUPIL', 'BOTH'):
        bones.append("Pupil_Ctrl")
    if channel in ('EYE', 'BOTH'):
        bones.append("Eye_Ctrl")
        if dual_eyes:
            bones.extend(("LeftEye_Ctrl", "RightEye_Ctrl"))

    if frame is None and getattr(context, "scene", None) is not None:
        frame = int(context.scene.frame_current)

    auto_map = {}
    if record_auto_bake and frame is not None:
        try:
            raw = rig_obj.get("rbx_lookat_auto_baked", "")
            if raw:
                auto_map = json.loads(raw)
        except Exception:
            auto_map = {}

    baked = []
    for bn in bones:
        pb = rig_obj.pose.bones.get(bn)
        if pb is None:
            continue
        cx = pb.constraints.get(shader_setup.LOOKAT_CON_NAME)
        cy = pb.constraints.get(shader_setup.LOOKAT_CON_Y_NAME)
        if cx is not None and not cx.mute and cy is not None and not cy.mute:
            span_z = max(1e-6, cx.from_max_z_rot - cx.from_min_z_rot)
            tz = max(0.0, min(1.0, (yaw_z - cx.from_min_z_rot) / span_z))
            lx = cx.to_min_x + tz * (cx.to_max_x - cx.to_min_x)
            span_x = max(1e-6, cy.from_max_x_rot - cy.from_min_x_rot)
            tx = max(0.0, min(1.0, (pitch_x - cy.from_min_x_rot) / span_x))
            ly = cy.to_min_y + tx * (cy.to_max_y - cy.to_min_y)
            lim = pb.constraints.get("RBXFA_LimitLoc")
            if lim is not None and not lim.mute and lim.influence > 0.5:
                if lim.use_min_x:
                    lx = max(lim.min_x, lx)
                if lim.use_max_x:
                    lx = min(lim.max_x, lx)
                if lim.use_min_y:
                    ly = max(lim.min_y, ly)
                if lim.use_max_y:
                    ly = min(lim.max_y, ly)
            pb.location = (float(lx), float(ly), 0.0)
            if insert_kf and frame is not None:
                try:
                    pb.keyframe_insert(data_path="location", frame=frame)
                except Exception:
                    pass
                if record_auto_bake:
                    fkey = str(int(frame))
                    auto_map.setdefault(fkey, {})[bn] = [round(float(lx), 5), round(float(ly), 5)]
            baked.append(bn)
    if record_auto_bake and baked and frame is not None:
        try:
            rig_obj["rbx_lookat_auto_baked"] = json.dumps(auto_map)
        except Exception:
            pass
    if baked:
        rig_obj.update_tag()
    return baked


def insert_prop_keyframe(owner_obj, data_path, frame, interpolation='CONSTANT'):
    owner_obj.keyframe_insert(data_path=data_path, frame=frame)
    for fc in iter_object_fcurves(owner_obj):
        if fc.data_path == data_path:
            fc_changed = False
            if data_path in DISCRETE_FACE_PROPS:
                for kp in fc.keyframe_points:
                    if kp.interpolation != 'CONSTANT':
                        kp.interpolation = 'CONSTANT'
                        fc_changed = True
            else:
                for kp in fc.keyframe_points:
                    if abs(kp.co.x - frame) < 0.01 and kp.interpolation != interpolation:
                        kp.interpolation = interpolation
                        fc_changed = True
            if fc_changed:
                fc.update()


_RESTRICTIVE_KEYING_SETS = {
    "BUILTIN_KSI_LocRot",
    "Location",
    "Rotation",
    "BUILTIN_KSI_VisualLocRot",
    "BUILTIN_KSI_VisualLoc",
    "BUILTIN_KSI_VisualRot",
}

_SUPERSET_KEYING_SETS = {
    "LocRotScale",
    "LocRotScaleCProp",
    "BUILTIN_KSI_VisualLocRotScale",
    "WholeCharacter",
    "WholeCharacterSelected",
}


def ensure_face_autokey_keyingset(scene, enable_blender_autokey=False):
    """
    Ensure Blender's Auto-Keying never silently drops Scale keyframes on face control bones
    (e.g. community rigs like Aeresei R6 ship with active keying set 'Location & Rotation').
    When enable_blender_autokey=True, enables Blender Auto-Keying with Location, Rotation & Scale.
    """
    if scene is None:
        return False
    ts = getattr(scene, "tool_settings", None)
    ks_all = getattr(scene, "keying_sets_all", None)
    if ts is None or ks_all is None:
        return False

    target_ks = next((ks for ks in ks_all if ks.bl_idname == "LocRotScale"), None)
    if target_ks is None:
        target_ks = ks_all.get("Location, Rotation & Scale") or ks_all.get("LocRotScale")

    changed = False
    if enable_blender_autokey:
        if not ts.use_keyframe_insert_auto:
            ts.use_keyframe_insert_auto = True
            changed = True
        if not ts.use_keyframe_insert_keyingset:
            ts.use_keyframe_insert_keyingset = True
            changed = True
        cur_id = ks_all.active.bl_idname if ks_all.active else ""
        if cur_id not in _SUPERSET_KEYING_SETS and target_ks is not None:
            ks_all.active = target_ks
            changed = True
    else:
        if ts.use_keyframe_insert_auto and ts.use_keyframe_insert_keyingset:
            cur_id = ks_all.active.bl_idname if ks_all.active else ""
            if cur_id in _RESTRICTIVE_KEYING_SETS and target_ks is not None:
                ks_all.active = target_ks
                changed = True
    return changed


def _bone_name_for_kind(kind):
    if kind == 'FACE':
        return "Face_Ctrl"
    if kind == 'EYE':
        return "Eye_Ctrl"
    if kind == 'LEFT_EYE':
        return "LeftEye_Ctrl"
    if kind == 'RIGHT_EYE':
        return "RightEye_Ctrl"
    if kind == 'MOUTH':
        return "Mouth_Ctrl"
    if kind == 'PUPIL':
        return "Pupil_Ctrl"
    if kind == 'LEFT_PUPIL':
        return "LeftPupil_Ctrl"
    if kind == 'RIGHT_PUPIL':
        return "RightPupil_Ctrl"
    if kind == 'EXTRA':
        return "Extra_Ctrl"
    if str(kind).startswith("EXTRA_"):
        suffix = str(kind).split("_", 1)[1]
        if suffix.isdigit():
            return f"Extra_Ctrl_{suffix}"
    return None


def insert_bone_keyframe(rig_obj, bone_name, frame):
    if rig_obj is None or rig_obj.type != 'ARMATURE' or not bone_name or bone_name not in rig_obj.pose.bones:
        return
    pb = rig_obj.pose.bones[bone_name]
    pb.rotation_mode = 'XYZ'
    pb.keyframe_insert(data_path="location", frame=frame)
    pb.keyframe_insert(data_path="rotation_euler", frame=frame)
    pb.keyframe_insert(data_path="scale", frame=frame)


def get_manifest_dict(head_obj, key="rbx_face_manifest"):
    raw = head_obj.get(key, "")
    if not raw:
        return {}
    try:
        items = json.loads(raw)
        return {int(i["slot"]): i for i in items}
    except Exception:
        return {}


def _open_folder_in_os(folder):
    os.makedirs(folder, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(folder)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])


def _get_catalog_prop_name(kind):
    if kind in ('EYE', 'LEFT_EYE', 'RIGHT_EYE', 'PUPIL', 'LEFT_PUPIL', 'RIGHT_PUPIL', 'BLINK_EYE', 'BLINK_LEFT', 'BLINK_RIGHT', 'IDLE_EYE'):
        return "rbx_eye_catalog"
    if kind in ('MOUTH', 'IDLE_MOUTH'):
        return "rbx_mouth_catalog"
    if kind == 'EXTRA' or str(kind).startswith("EXTRA_"):
        return "rbx_extra_catalog"
    return "rbx_face_catalog"


def _get_index_prop_name(kind):
    if kind == 'EYE':
        return "rbx_eye_index"
    if kind == 'LEFT_EYE':
        return "rbx_left_eye_index"
    if kind == 'RIGHT_EYE':
        return "rbx_right_eye_index"
    if kind == 'PUPIL':
        return "rbx_pupil_index"
    if kind == 'LEFT_PUPIL':
        return "rbx_left_pupil_index"
    if kind == 'RIGHT_PUPIL':
        return "rbx_right_pupil_index"
    if kind == 'PUPIL_ENABLED':
        return "rbx_face_pupil_enabled"
    if kind == 'BLINK_EYE':
        return "rbx_blink_eye_slot"
    if kind == 'BLINK_LEFT':
        return "rbx_blink_left_slot"
    if kind == 'BLINK_RIGHT':
        return "rbx_blink_right_slot"
    if kind == 'MOUTH':
        return "rbx_mouth_index"
    if kind == 'EXTRA':
        return "rbx_extra_index"
    if kind == 'EXTRA_ENABLED':
        return "rbx_face_extra_enabled"
    if str(kind).startswith("EXTRA_"):
        suffix = str(kind).split("_", 1)[1]
        if suffix.isdigit():
            return f"rbx_extra_index_{suffix}"
    if kind == 'SWITCH':
        return "rbx_face_layer_switch"
    if kind == 'DUAL_EYES':
        return "rbx_face_dual_eyes"
    if kind == 'LOOKAT_INFLUENCE':
        return "rbx_lookat_influence"
    if kind == 'LIMIT':
        return "rbx_face_limit_enabled"
    if kind == 'BOUNDS':
        return "rbx_face_show_bounds"
    if kind == 'PUPIL_CLIP':
        return "rbx_face_pupil_clip"
    return "rbx_face_index"


def _library_kind(kind):
    if kind in ('EYE', 'LEFT_EYE', 'RIGHT_EYE', 'PUPIL', 'LEFT_PUPIL', 'RIGHT_PUPIL', 'BLINK_EYE', 'BLINK_LEFT', 'BLINK_RIGHT', 'IDLE_EYE'):
        return 'EYE'
    if kind == 'IDLE_MOUTH':
        return 'MOUTH'
    if kind == 'EXTRA' or str(kind).startswith("EXTRA_"):
        return 'EXTRA'
    return kind


class RBXFA_OT_SetupHead(bpy.types.Operator):
    bl_idname = "rbxfa.setup_head"
    bl_label = "Setup / Refresh Face System"
    bl_description = "Set up the face system in the selected mode while preserving existing rigs and keyframes"
    bl_options = {'REGISTER', 'UNDO'}

    keep_previous_rig: BoolProperty(
        name="Keep Previous Eye/Mouth Rig",
        description="Keep existing RBX_FaceRig when switching modes so keyframes are preserved",
        default=True,
    )

    def invoke(self, context, event):
        head, _owner = face_library.resolve_target_rig(context)
        if head and head.get("rbx_face_setup"):
            old_mode = head.get("rbx_face_mode", 'FULL')
            new_mode = context.scene.rbx_face_setup_mode
            has_rig = face_library.get_face_rig_object(head) is not None
            if old_mode != new_mode and has_rig:
                return context.window_manager.invoke_props_dialog(self, width=340)
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        layout.label(text=i18n.t("mode_changing_title", context), icon='QUESTION')
        layout.prop(self, "keep_previous_rig", text=i18n.t("keep_prev_rig_lbl", context))

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            self.report({'WARNING'}, i18n.t("err_no_target", context))
            return {'CANCELLED'}

        mode = context.scene.rbx_face_setup_mode
        display_mode = getattr(context.scene, "rbx_face_display_mode", 'PLANE')
        dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))
        summary = shader_setup.setup_head_face_shader(
            head, owner, mode=mode, keep_rig=self.keep_previous_rig, context=context,
            display_mode=display_mode, dual_eyes=dual_eyes,
        )
        enforce_constant_slot_keyframes(owner)
        if getattr(context.scene, "rbx_face_autokey", True):
            ensure_face_autokey_keyingset(context.scene, enable_blender_autokey=True)
        # Auto-switch Solid/Wireframe 3D viewports to Material Preview so face shaders & hidden baked faces render properly
        # (e.g. community rigs like MrXen0 R15 ship in Solid+Texture mode which ignores shader nodes and shows the raw atlas!)
        if context.screen is not None:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    sp = area.spaces.active
                    if sp is not None and sp.shading.type in ('SOLID', 'WIREFRAME'):
                        sp.shading.type = 'MATERIAL'
                        area.tag_redraw()
        self.report({'INFO'}, i18n.t("setup_ready", context, head=head.name, summary=summary))
        return {'FINISHED'}


_ALL_SLOT_PROPS = (
    "rbx_face_index",
    "rbx_eye_index",
    "rbx_left_eye_index",
    "rbx_right_eye_index",
    "rbx_mouth_index",
    "rbx_pupil_index",
    "rbx_left_pupil_index",
    "rbx_right_pupil_index",
)


def keyframe_switch_slots(owner, frame, frame_start=None):
    """Auto-keyframe all expression slot properties as CONSTANT on a mode / Dual-Eye switch frame.
    If a slot has no keyframes yet and frame > frame_start, also anchor its current value at frame_start
    so changing a face/eye/mouth later never retroactively overwrites earlier segments."""
    if owner is None:
        return
    keyed_paths = {
        fc.data_path
        for fc in iter_object_fcurves(owner)
        if len(fc.keyframe_points) > 0
    }
    for prop_name in _ALL_SLOT_PROPS:
        if not hasattr(owner, prop_name):
            continue
        if frame_start is not None and frame > frame_start and prop_name not in keyed_paths:
            insert_prop_keyframe(owner, prop_name, frame_start, 'CONSTANT')
        insert_prop_keyframe(owner, prop_name, frame, 'CONSTANT')


def keyframe_switch_rigs(rig_obj, dual_eyes, frame):
    """Auto-keyframe Full Face + Eye/Pupil/Mouth control bones (Loc+Rot+Scale) on a layer switch frame."""
    if rig_obj is None:
        return
    insert_bone_keyframe(rig_obj, "Face_Ctrl", frame)
    if dual_eyes:
        insert_bone_keyframe(rig_obj, "LeftEye_Ctrl", frame)
        insert_bone_keyframe(rig_obj, "RightEye_Ctrl", frame)
    else:
        insert_bone_keyframe(rig_obj, "Eye_Ctrl", frame)
    insert_bone_keyframe(rig_obj, "Pupil_Ctrl", frame)
    insert_bone_keyframe(rig_obj, "LeftPupil_Ctrl", frame)
    insert_bone_keyframe(rig_obj, "RightPupil_Ctrl", frame)
    insert_bone_keyframe(rig_obj, "Mouth_Ctrl", frame)


class RBXFA_OT_SetLayerSwitch(bpy.types.Operator):
    bl_idname = "rbxfa.set_layer_switch"
    bl_label = "Layer Switch (0/1/2)"
    bl_description = "0 = Full Face, 1 = Eyes & Mouth, 2 = Pupil Eye (auto-inserts Constant keyframe & rig keyframes)"
    bl_options = {'REGISTER', 'UNDO'}

    value: IntProperty(default=0, min=0, max=2)

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        scene = context.scene
        prev_val = int(getattr(owner, "rbx_face_layer_switch", 0))
        new_val = int(self.value)
        rig_obj = face_library.get_face_rig_object(head)
        dual = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))
        has_sw_keys = any(
            fc.data_path == "rbx_face_layer_switch" and len(fc.keyframe_points) > 0
            for fc in iter_object_fcurves(owner)
        )
        # If user switches Full <-> Split mid-animation for the first time, anchor the old layer at frame_start
        # so ALL previous animation before this frame is preserved!
        if not has_sw_keys and new_val != prev_val and scene.frame_current > scene.frame_start:
            owner.rbx_face_layer_switch = prev_val
            insert_prop_keyframe(owner, "rbx_face_layer_switch", scene.frame_start, 'CONSTANT')
            owner.rbx_face_layer_switch = new_val
            insert_prop_keyframe(owner, "rbx_face_layer_switch", scene.frame_current, 'CONSTANT')
            keyframe_switch_slots(owner, scene.frame_current, scene.frame_start)
            keyframe_switch_rigs(rig_obj, dual, scene.frame_current)
        else:
            owner.rbx_face_layer_switch = new_val
            if scene.rbx_face_autokey or has_sw_keys or new_val != prev_val:
                insert_prop_keyframe(owner, "rbx_face_layer_switch", scene.frame_current, 'CONSTANT')
                keyframe_switch_slots(owner, scene.frame_current, scene.frame_start)
                keyframe_switch_rigs(rig_obj, dual, scene.frame_current)
        mode = head.get("rbx_face_mode", 'HYBRID')
        main_arm = owner if owner.type == 'ARMATURE' else None
        shader_setup.sync_face_rig_visibility(rig_obj, mode, main_arm, dual_eyes=dual, layer_switch=new_val)
        head.update_tag()
        owner.update_tag()
        if context.view_layer:
            context.view_layer.update()
        return {'FINISHED'}


def _manifest_key_for_lib_kind(lib_kind):
    if lib_kind == 'EYE':
        return "rbx_eye_manifest"
    if lib_kind == 'MOUTH':
        return "rbx_mouth_manifest"
    if lib_kind == 'EXTRA':
        return "rbx_extra_manifest"
    return "rbx_face_manifest"


def _is_head_manifest_stale(head, lib_kind, context):
    """Return True if disk PNGs for lib_kind no longer match head's compiled shader manifest."""
    if head is None or not head.get("rbx_face_setup"):
        return False
    m_key = _manifest_key_for_lib_kind(lib_kind)
    manifest = get_manifest_dict(head, m_key)
    entries = face_library.scan_kind_library(lib_kind, context)
    # Manifest always contains slot 0 (None/Original); compare slot count & filenames
    compiled_slots = [k for k in manifest.keys() if k > 0]
    if len(compiled_slots) != len(entries):
        return True
    for e in entries:
        info = manifest.get(e["slot"])
        if not info or info.get("filename") != e.get("filename"):
            return True
    return False


class RBXFA_OT_SelectSlot(bpy.types.Operator):
    bl_idname = "rbxfa.select_slot"
    bl_label = "Select Expression"
    bl_description = "Select this expression slot (auto-inserts Constant keyframe when Auto-Key is ON)"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(
        items=[
            ('FACE', "Face", ""),
            ('EYE', "Eye", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('BLINK_EYE', "Blink Eye", ""),
            ('BLINK_LEFT', "Blink Left Eye", ""),
            ('BLINK_RIGHT', "Blink Right Eye", ""),
            ('IDLE_EYE', "Idle Eye Step", ""),
            ('IDLE_MOUTH', "Idle Mouth Step", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX #1", ""),
            ('EXTRA_2', "Extra / FX #2", ""),
            ('EXTRA_3', "Extra / FX #3", ""),
            ('EXTRA_4', "Extra / FX #4", ""),
            ('EXTRA_5', "Extra / FX #5", ""),
            ('EXTRA_6', "Extra / FX #6", ""),
            ('EXTRA_7', "Extra / FX #7", ""),
            ('EXTRA_8', "Extra / FX #8", ""),
            ('SWITCH', "Layer Switch (0/1/2)", ""),
        ],
        default='FACE',
    )
    slot: IntProperty(default=0)
    idle_index: IntProperty(default=-1)

    def execute(self, context):
        if self.kind in ('IDLE_EYE', 'IDLE_MOUTH'):
            col = context.scene.rbx_idle_eye_steps if self.kind == 'IDLE_EYE' else context.scene.rbx_idle_mouth_steps
            if 0 <= self.idle_index < len(col):
                col[self.idle_index].slot = self.slot
            return {'FINISHED'}

        if self.kind in ('BLINK_EYE', 'BLINK_LEFT', 'BLINK_RIGHT'):
            prop = _get_index_prop_name(self.kind)
            setattr(context.scene, prop, self.slot)
            return {'FINISHED'}

        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}

        # If user dropped new PNGs into faces/eyes/mouths/extras after setup, auto-rebuild manifest & shader nodes!
        lib_kind = _library_kind(self.kind)
        if self.slot > 0 and _is_head_manifest_stale(head, lib_kind, context):
            shader_setup.setup_head_face_shader(
                head, owner, mode=head.get("rbx_face_mode", 'HYBRID'), keep_rig=True, context=context,
                display_mode=head.get("rbx_face_display_mode", 'PLANE'),
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))),
            )

        prop = _get_index_prop_name(self.kind)
        prev_slot = getattr(owner, prop, 0)
        if context.scene.rbx_face_autokey and context.scene.frame_current > context.scene.frame_start and prev_slot != self.slot:
            has_prop_keys = any(
                fc.data_path == prop and len(fc.keyframe_points) > 0
                for fc in iter_object_fcurves(owner)
            )
            if not has_prop_keys:
                # Anchor the previous expression at frame_start so earlier frames are NEVER overwritten retroactively!
                insert_prop_keyframe(owner, prop, context.scene.frame_start, 'CONSTANT')
        setattr(owner, prop, self.slot)
        if context.scene.rbx_face_autokey:
            ensure_face_autokey_keyingset(context.scene, enable_blender_autokey=False)
            insert_prop_keyframe(owner, prop, context.scene.frame_current, 'CONSTANT')
            bname = _bone_name_for_kind(self.kind)
            if bname:
                rig_obj = face_library.get_face_rig_object(head)
                insert_bone_keyframe(rig_obj, bname, context.scene.frame_current)
        head.update_tag()
        owner.update_tag()
        if context.screen:
            for area in context.screen.areas:
                if area.type in ('VIEW_3D', 'DOPESHEET_EDITOR', 'GRAPH_EDITOR'):
                    area.tag_redraw()
        return {'FINISHED'}


_GALLERY_PAGE_SIZE = 24

_KIND_TO_INDEX_PROPS = {
    'FACE': ("rbx_face_index",),
    'EYE': (
        "rbx_eye_index", "rbx_left_eye_index", "rbx_right_eye_index",
        "rbx_pupil_index", "rbx_left_pupil_index", "rbx_right_pupil_index",
    ),
    'MOUTH': ("rbx_mouth_index",),
    'EXTRA': tuple("rbx_extra_index" if i == 1 else f"rbx_extra_index_{i}" for i in range(1, 9)),
}


def _get_multi_selected(scene):
    raw = getattr(scene, "rbx_tree_multi_paths", "[]") or "[]"
    try:
        arr = json.loads(raw)
        if isinstance(arr, list):
            return [p for p in arr if isinstance(p, str) and p]
    except Exception:
        pass
    return []


def _set_multi_selected(scene, paths):
    # Preserve order, deduplicate
    seen = set()
    clean = []
    for p in paths:
        np_p = os.path.normpath(p)
        if np_p not in seen:
            seen.add(np_p)
            clean.append(p)
    scene.rbx_tree_multi_paths = json.dumps(clean)


_KIND_FOLDER_NAMES = {
    'FACE': "faces/",
    'EYE': "eyes/",
    'MOUTH': "mouths/",
    'EXTRA': "extras/",
    'PACK': "pack/",
}


def _kind_folder_name(kind):
    return _KIND_FOLDER_NAMES.get(kind, f"{str(kind).lower()}s/")


def _get_open_tree_paths(scene):
    raw = getattr(scene, "rbx_tree_open_paths", "[]") or "[]"
    try:
        arr = json.loads(raw)
        if isinstance(arr, list):
            return {str(x) for x in arr if isinstance(x, str)}
    except Exception:
        pass
    return set()


def _set_open_tree_paths(scene, paths):
    scene.rbx_tree_open_paths = json.dumps(sorted(paths))


def _get_filtered_gallery_entries(context, browse_kind, browse_cat):
    browse_dir = face_library.get_dir_for_kind(browse_kind, context)
    entries = face_library.scan_library(browse_dir, include_subfolders=True)
    if browse_cat == "__ALL__":
        return entries
    if browse_cat == "__ROOT__":
        return [e for e in entries if e["catalog"] == ""]
    prefix = browse_cat + "/"
    return [e for e in entries if e["catalog"] == browse_cat or e["catalog"].startswith(prefix)]


def _infer_kind_from_path(filepath, context):
    np_f = os.path.normcase(os.path.normpath(filepath))
    for k in ('FACE', 'EYE', 'MOUTH', 'EXTRA', 'PACK'):
        d = os.path.normcase(os.path.normpath(face_library.get_dir_for_kind(k, context)))
        if np_f.startswith(d + os.sep) or np_f == d:
            return k
    return ""


def _snapshot_slot_maps(context):
    """Capture {kind: {slot_int: filename}} BEFORE moving files so all keyframes can be remapped losslessly!"""
    maps = {}
    for k in ('FACE', 'EYE', 'MOUTH', 'EXTRA'):
        entries = face_library.scan_kind_library(k, context)
        maps[k] = {int(e["slot"]): e["filename"] for e in entries}
    return maps


def _find_used_filenames_by_kind(context, old_maps):
    """Return {kind: set(filenames)} actively referenced by any object property, FCurve keyframe, Blink or Idle step."""
    used = {k: set() for k in ('FACE', 'EYE', 'MOUTH', 'EXTRA')}
    for obj in bpy.data.objects:
        for k, props in _KIND_TO_INDEX_PROPS.items():
            smap = old_maps.get(k, {})
            if not smap:
                continue
            for p in props:
                if hasattr(obj, p):
                    v = int(getattr(obj, p, 0))
                    if v in smap:
                        used[k].add(smap[v])
            for fc in iter_object_fcurves(obj):
                if fc.data_path in props:
                    for kp in fc.keyframe_points:
                        v = int(round(kp.co[1]))
                        if v in smap:
                            used[k].add(smap[v])
    sc = getattr(context, "scene", None)
    if sc is not None:
        eye_map = old_maps.get('EYE', {})
        for bp in ("rbx_blink_eye_slot", "rbx_blink_left_slot", "rbx_blink_right_slot"):
            v = int(getattr(sc, bp, 0))
            if v in eye_map:
                used['EYE'].add(eye_map[v])
        for st in getattr(sc, "rbx_idle_eye_steps", ()):
            v = int(getattr(st, "slot", 0))
            if v in eye_map:
                used['EYE'].add(eye_map[v])
        mouth_map = old_maps.get('MOUTH', {})
        for st in getattr(sc, "rbx_idle_mouth_steps", ()):
            v = int(getattr(st, "slot", 0))
            if v in mouth_map:
                used['MOUTH'].add(mouth_map[v])
    return used


def _remap_slots_after_move(context, old_maps):
    """Remap all object properties, FCurve keyframes, Blink and Idle slots after files move so ZERO animations break!"""
    remaps = {}
    for k in ('FACE', 'EYE', 'MOUTH', 'EXTRA'):
        old_smap = old_maps.get(k, {})
        if not old_smap:
            continue
        new_entries = face_library.scan_kind_library(k, context)
        fname_to_new = {e["filename"]: int(e["slot"]) for e in new_entries}
        rm = {}
        for old_slot, fname in old_smap.items():
            new_slot = fname_to_new.get(fname)
            if new_slot is not None and new_slot != old_slot:
                rm[old_slot] = new_slot
        if rm:
            remaps[k] = rm

    if not remaps:
        return 0

    remapped_keys = 0
    for obj in bpy.data.objects:
        touched = False
        for k, rm in remaps.items():
            props = _KIND_TO_INDEX_PROPS[k]
            for p in props:
                if hasattr(obj, p):
                    cur = int(getattr(obj, p, 0))
                    if cur in rm:
                        try:
                            setattr(obj, p, rm[cur])
                            touched = True
                        except Exception:
                            pass
            for fc in iter_object_fcurves(obj):
                if fc.data_path in props:
                    fc_changed = False
                    for kp in fc.keyframe_points:
                        old_v = int(round(kp.co[1]))
                        if old_v in rm:
                            nv = float(rm[old_v])
                            dy = nv - kp.co[1]
                            kp.co[1] = nv
                            kp.handle_left[1] += dy
                            kp.handle_right[1] += dy
                            remapped_keys += 1
                            fc_changed = True
                    if fc_changed:
                        fc.update()
                        touched = True
        if touched:
            obj.update_tag()

    sc = getattr(context, "scene", None)
    if sc is not None:
        eye_rm = remaps.get('EYE', {})
        if eye_rm:
            for bp in ("rbx_blink_eye_slot", "rbx_blink_left_slot", "rbx_blink_right_slot"):
                cur = int(getattr(sc, bp, 0))
                if cur in eye_rm:
                    setattr(sc, bp, eye_rm[cur])
            for st in getattr(sc, "rbx_idle_eye_steps", ()):
                cur = int(getattr(st, "slot", 0))
                if cur in eye_rm:
                    st.slot = eye_rm[cur]
        mouth_rm = remaps.get('MOUTH', {})
        if mouth_rm:
            for st in getattr(sc, "rbx_idle_mouth_steps", ()):
                cur = int(getattr(st, "slot", 0))
                if cur in mouth_rm:
                    st.slot = mouth_rm[cur]
    return remapped_keys


class RBXFA_OT_ToggleSelectPng(bpy.types.Operator):
    """Toggle a PNG in multi-selection (Hold Shift+Click to select a range of PNGs!)."""
    bl_idname = "rbxfa.toggle_select_png"
    bl_label = "Select PNG for Batch Move"
    bl_description = "Select/deselect this PNG for batch moving (Hold Shift + Click to select a range!)"

    src_path: StringProperty(default="")
    item_idx: IntProperty(default=-1)

    def invoke(self, context, event):
        scene = context.scene
        if not self.src_path:
            return {'CANCELLED'}
        sel = _get_multi_selected(scene)
        sel_norm = {os.path.normpath(p) for p in sel}
        last_idx = getattr(scene, "rbx_tree_last_idx", -1)

        if event.shift and last_idx >= 0 and self.item_idx >= 0:
            browse_kind = getattr(scene, "rbx_tree_browse_kind", "FACE") or "FACE"
            browse_cat = getattr(scene, "rbx_tree_browse_cat", "__ALL__") or "__ALL__"
            filtered = _get_filtered_gallery_entries(context, browse_kind, browse_cat)
            lo = max(0, min(last_idx, self.item_idx))
            hi = min(len(filtered) - 1, max(last_idx, self.item_idx))
            for idx in range(lo, hi + 1):
                p = filtered[idx]["path"]
                if os.path.normpath(p) not in sel_norm:
                    sel.append(p)
                    sel_norm.add(os.path.normpath(p))
            _set_multi_selected(scene, sel)
        else:
            np_src = os.path.normpath(self.src_path)
            if np_src in sel_norm:
                sel = [p for p in sel if os.path.normpath(p) != np_src]
            else:
                sel.append(self.src_path)
            _set_multi_selected(scene, sel)

        scene.rbx_tree_last_idx = self.item_idx
        scene.rbx_tree_drag_path = ""
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_BatchSelectAction(bpy.types.Operator):
    """Select all PNGs in current folder/page or clear selection."""
    bl_idname = "rbxfa.batch_select_action"
    bl_label = "Batch Select PNGs"
    bl_description = "Select all PNGs in the current folder or clear selection"

    action: EnumProperty(
        items=[
            ('ALL_FOLDER', "Select All in Folder", ""),
            ('CLEAR', "Clear Selection", ""),
        ],
        default='ALL_FOLDER',
    )

    def execute(self, context):
        scene = context.scene
        if self.action == 'CLEAR':
            scene.rbx_tree_multi_paths = "[]"
            scene.rbx_tree_drag_path = ""
            scene.rbx_tree_last_idx = -1
        else:
            browse_kind = getattr(scene, "rbx_tree_browse_kind", "FACE") or "FACE"
            browse_cat = getattr(scene, "rbx_tree_browse_cat", "__ALL__") or "__ALL__"
            filtered = _get_filtered_gallery_entries(context, browse_kind, browse_cat)
            _set_multi_selected(scene, [e["path"] for e in filtered])
            scene.rbx_tree_drag_path = ""
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


_IN_GALLERY_STATE_LOAD = False
_GALLERY_STATE_LOADED_SCENES = set()

_TREE_ROOT_PROPS = {
    'FACE': "rbx_tree_open_face",
    'EYE': "rbx_tree_open_eye",
    'MOUTH': "rbx_tree_open_mouth",
    'EXTRA': "rbx_tree_open_extra",
    'PACK': "rbx_tree_open_pack",
}


def _gallery_state_file():
    try:
        cfg = bpy.utils.user_resource('CONFIG', create=True)
        if cfg:
            return os.path.join(cfg, "kanir_rbx_face_gallery_state.json")
    except Exception:
        pass
    return None


def save_gallery_state(scene):
    """Persist Face Gallery tree open/closed states & last visited folder/page across popups and restarts."""
    if _IN_GALLERY_STATE_LOAD or scene is None:
        return
    path = _gallery_state_file()
    if not path:
        return
    try:
        state = {
            "remember_last": bool(getattr(scene, "rbx_tree_remember_last", True)),
            "open_roots": {
                k: bool(getattr(scene, p, True)) for k, p in _TREE_ROOT_PROPS.items()
            },
            "open_paths": sorted(_get_open_tree_paths(scene)),
            "last_browse": {
                "kind": str(getattr(scene, "rbx_tree_browse_kind", "FACE") or "FACE"),
                "cat": str(getattr(scene, "rbx_tree_browse_cat", "__ALL__") or "__ALL__"),
                "page": int(max(0, getattr(scene, "rbx_tree_page", 0))),
            },
        }
        with open(path, "w", encoding="utf-8") as fp:
            json.dump(state, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_gallery_state_into_scene(scene, force=False):
    """Load persisted gallery tree states & last folder into scene (once per scene or when forced)."""
    global _IN_GALLERY_STATE_LOAD
    if scene is None:
        return None
    path = _gallery_state_file()
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fp:
            state = json.load(fp)
    except Exception:
        return None
    if not isinstance(state, dict):
        return None

    scene_key = scene.as_pointer()
    if force or scene_key not in _GALLERY_STATE_LOADED_SCENES:
        _IN_GALLERY_STATE_LOAD = True
        try:
            if "remember_last" in state and hasattr(scene, "rbx_tree_remember_last"):
                scene.rbx_tree_remember_last = bool(state["remember_last"])
            open_roots = state.get("open_roots")
            if isinstance(open_roots, dict):
                for k, p in _TREE_ROOT_PROPS.items():
                    if k in open_roots and hasattr(scene, p):
                        setattr(scene, p, bool(open_roots[k]))
            open_paths = state.get("open_paths")
            if isinstance(open_paths, list) and hasattr(scene, "rbx_tree_open_paths"):
                scene.rbx_tree_open_paths = json.dumps(sorted({str(x) for x in open_paths if x}))
            lb = state.get("last_browse")
            if isinstance(lb, dict) and bool(getattr(scene, "rbx_tree_remember_last", True)):
                if lb.get("kind"):
                    scene.rbx_tree_browse_kind = str(lb["kind"])
                if lb.get("cat"):
                    scene.rbx_tree_browse_cat = str(lb["cat"])
                scene.rbx_tree_page = int(max(0, lb.get("page", 0)))
            _GALLERY_STATE_LOADED_SCENES.add(scene_key)
        finally:
            _IN_GALLERY_STATE_LOAD = False
    return state


class RBXFA_OT_SetGalleryPage(bpy.types.Operator):
    """Navigate gallery pages (24 thumbnails per page for instant 60 FPS browsing)."""
    bl_idname = "rbxfa.set_gallery_page"
    bl_label = "Gallery Page"
    bl_description = "Switch gallery page"

    delta: IntProperty(default=0)
    page: IntProperty(default=-1)

    def execute(self, context):
        scene = context.scene
        if self.page >= 0:
            scene.rbx_tree_page = self.page
        else:
            scene.rbx_tree_page = max(0, getattr(scene, "rbx_tree_page", 0) + self.delta)
        save_gallery_state(scene)
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_PickPngForDrop(bpy.types.Operator):
    """Pick up a PNG in the Catalog Gallery so clicking any folder in the left tree drops (moves) it there!"""
    bl_idname = "rbxfa.pick_png_for_drop"
    bl_label = "Pick Up PNG to Move"
    bl_description = "Pick up this PNG and click any folder in the left tree to move it there (click again to cancel)"

    src_path: StringProperty(default="")

    def execute(self, context):
        scene = context.scene
        if not self.src_path or scene.rbx_tree_drag_path == self.src_path:
            scene.rbx_tree_drag_path = ""
        else:
            scene.rbx_tree_drag_path = self.src_path
            scene.rbx_tree_multi_paths = "[]"
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_DropPngIntoFolder(bpy.types.Operator):
    """Drop (move) single or batch-selected PNGs into the clicked folder with automatic keyframe slot protection!"""
    bl_idname = "rbxfa.drop_png_into_folder"
    bl_label = "Drop PNG(s) Here"
    bl_description = "Move picked/selected PNG(s) into this folder (auto-remaps keyframes so animations never break)"

    target_kind: StringProperty(default="FACE")
    catalog: StringProperty(default="__ROOT__")

    def execute(self, context):
        scene = context.scene
        multi = _get_multi_selected(scene)
        drag = getattr(scene, "rbx_tree_drag_path", "")
        src_list = [p for p in multi if os.path.isfile(p)] if multi else ([drag] if (drag and os.path.isfile(drag)) else [])
        scene.rbx_tree_drag_path = ""
        scene.rbx_tree_multi_paths = "[]"
        scene.rbx_tree_last_idx = -1

        if not src_list:
            self.report({'WARNING'}, i18n.t("err_file_missing", context))
            return {'CANCELLED'}

        # Snapshot existing slot -> filename maps & active animation references BEFORE moving!
        old_maps = _snapshot_slot_maps(context)
        used_by_kind = _find_used_filenames_by_kind(context, old_maps)

        base_dir = face_library.get_dir_for_kind(self.target_kind, context)
        if self.catalog in ("__ALL__", "__ROOT__", ""):
            dst_dir = base_dir
            dst_label = os.path.basename(base_dir.rstrip("\\/")) + "/"
        else:
            dst_dir = os.path.normpath(os.path.join(base_dir, *[p for p in self.catalog.split("/") if p]))
            dst_label = f"{os.path.basename(base_dir.rstrip(chr(92) + '/'))}/{self.catalog}"
        os.makedirs(dst_dir, exist_ok=True)

        moved_cnt = 0
        copied_protected = 0
        touched_shader_kinds = set()

        for src_path in src_list:
            fname = os.path.basename(src_path)
            dst_path = os.path.join(dst_dir, fname)
            if os.path.normpath(src_path) == os.path.normpath(dst_path):
                continue
            src_kind = _infer_kind_from_path(src_path, context)
            if src_kind in ('FACE', 'EYE', 'MOUTH', 'EXTRA'):
                touched_shader_kinds.add(src_kind)
            if self.target_kind in ('FACE', 'EYE', 'MOUTH', 'EXTRA'):
                touched_shader_kinds.add(self.target_kind)

            # Cross-category move protection: if this PNG is used in scene keyframes of src_kind, COPY instead of deleting from src_kind!
            if src_kind and src_kind != self.target_kind and fname in used_by_kind.get(src_kind, ()):
                shutil.copy2(src_path, dst_path)
                copied_protected += 1
            else:
                shutil.move(src_path, dst_path)
                moved_cnt += 1

        if moved_cnt == 0 and copied_protected == 0:
            return {'FINISHED'}

        face_library.reload_all_libraries(context)
        remapped_keys = _remap_slots_after_move(context, old_maps)

        head, owner = face_library.resolve_target_rig(context)
        if touched_shader_kinds and head is not None and owner is not None and head.get("rbx_face_setup"):
            shader_setup.setup_head_face_shader(
                head, owner, mode=head.get("rbx_face_mode", 'HYBRID'), keep_rig=True, context=context,
                display_mode=head.get("rbx_face_display_mode", 'PLANE'),
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))),
            )

        scene.rbx_tree_browse_kind = self.target_kind
        scene.rbx_tree_browse_cat = "__ROOT__" if self.catalog in ("__ALL__", "__ROOT__", "") else self.catalog
        scene.rbx_tree_page = 0

        is_en = (i18n.get_lang(context) == "EN")
        parts = []
        if moved_cnt:
            parts.append(f"{moved_cnt} moved" if is_en else f"{moved_cnt} taşındı")
        if copied_protected:
            parts.append(
                f"{copied_protected} copied (kept in old folder to protect keyframes)" if is_en
                else f"{copied_protected} kopyalandı (eski keyframe'ler korundu)"
            )
        if remapped_keys:
            parts.append(f"{remapped_keys} keyframes auto-remapped" if is_en else f"{remapped_keys} keyframe otomatik güncellendi")
        self.report({'INFO'}, f"→ {dst_label}: " + " · ".join(parts))
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_ToggleCatalogTreeFolder(bpy.types.Operator):
    """Expand or collapse a nested subfolder node inside the Reddit-style Catalog Tree."""
    bl_idname = "rbxfa.toggle_catalog_tree_folder"
    bl_label = "Toggle Folder"
    bl_description = "Expand or collapse this subfolder's nested folders"

    node_key: StringProperty(default="")

    def execute(self, context):
        scene = context.scene
        if not self.node_key:
            return {'CANCELLED'}
        opened = _get_open_tree_paths(scene)
        if self.node_key in opened:
            opened.remove(self.node_key)
        else:
            opened.add(self.node_key)
        _set_open_tree_paths(scene, opened)
        save_gallery_state(scene)
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_SelectCatalogTreeNode(bpy.types.Operator):
    """Switch active folder/subfolder inside the Reddit-style Catalog Tree."""
    bl_idname = "rbxfa.select_catalog_tree_node"
    bl_label = "Select Catalog Folder"
    bl_description = "Browse PNGs inside this category or subfolder"

    browse_kind: StringProperty(default="FACE")
    catalog: StringProperty(default="__ALL__")
    sync_prop: StringProperty(default="")

    def execute(self, context):
        scene = context.scene
        scene.rbx_tree_browse_kind = self.browse_kind
        scene.rbx_tree_browse_cat = self.catalog
        scene.rbx_tree_page = 0
        scene.rbx_tree_last_idx = -1
        if self.sync_prop and hasattr(scene, self.sync_prop):
            try:
                setattr(scene, self.sync_prop, self.catalog)
            except Exception:
                pass
        save_gallery_state(scene)
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_CopyPngToKindAndSelect(bpy.types.Operator):
    """Copy a PNG from another folder (e.g. pack/ or faces/) into the active channel folder and select it."""
    bl_idname = "rbxfa.copy_png_to_kind"
    bl_label = "Copy & Use"
    bl_description = "Copy this PNG into the active channel folder and apply it"

    src_path: StringProperty(default="")
    target_kind: StringProperty(default="FACE")
    idle_index: IntProperty(default=-1)

    def execute(self, context):
        if not self.src_path or not os.path.isfile(self.src_path):
            return {'CANCELLED'}
        lib_kind = _library_kind(self.target_kind)
        dst_dir = face_library.get_dir_for_kind(lib_kind, context)
        os.makedirs(dst_dir, exist_ok=True)
        fname = os.path.basename(self.src_path)
        dst_path = os.path.join(dst_dir, fname)
        if os.path.normpath(self.src_path) != os.path.normpath(dst_path):
            shutil.copy2(self.src_path, dst_path)
        face_library.reload_all_libraries(context)
        head, owner = face_library.resolve_target_rig(context)
        if head is not None and owner is not None and head.get("rbx_face_setup"):
            shader_setup.setup_head_face_shader(
                head, owner, mode=head.get("rbx_face_mode", 'HYBRID'), keep_rig=True, context=context,
                display_mode=head.get("rbx_face_display_mode", 'PLANE'),
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))),
            )
        entries = face_library.scan_kind_library(lib_kind, context)
        found = next((e for e in entries if os.path.normpath(e["path"]) == os.path.normpath(dst_path)), None)
        if found:
            bpy.ops.rbxfa.select_slot(kind=self.target_kind, slot=found["slot"], idle_index=self.idle_index)
            self.report({'INFO'}, f"Copied & applied '{fname}' -> {lib_kind.lower()}s/")
        return {'FINISHED'}


class RBXFA_OT_OpenPickerPopup(bpy.types.Operator):
    """Custom Gallery Popup with Reddit-style Collapsible Catalog Folder Tree + Live Grid!"""
    bl_idname = "rbxfa.open_picker_popup"
    bl_label = "Face Gallery"
    bl_description = "Open the face/eye/mouth/extra catalog gallery with collapsible folder tree"

    kind: EnumProperty(
        items=[
            ('FACE', "Full Face", ""),
            ('EYE', "Eyes", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('BLINK_EYE', "Blink Eye", ""),
            ('BLINK_LEFT', "Blink Left Eye", ""),
            ('BLINK_RIGHT', "Blink Right Eye", ""),
            ('IDLE_EYE', "Idle Eye Step", ""),
            ('IDLE_MOUTH', "Idle Mouth Step", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX #1", ""),
            ('EXTRA_2', "Extra / FX #2", ""),
            ('EXTRA_3', "Extra / FX #3", ""),
            ('EXTRA_4', "Extra / FX #4", ""),
            ('EXTRA_5', "Extra / FX #5", ""),
            ('EXTRA_6', "Extra / FX #6", ""),
            ('EXTRA_7', "Extra / FX #7", ""),
            ('EXTRA_8', "Extra / FX #8", ""),
        ],
        default='FACE',
    )
    idle_index: IntProperty(default=-1)

    def invoke(self, context, event):
        # Auto-detect newly dropped PNGs on disk in <0.5ms OR stale compiled shader manifest!
        lib_kind = _library_kind(self.kind)
        face_library.ensure_default_library_dirs(context)
        head, owner = face_library.resolve_target_rig(context)
        changed = face_library.check_library_changed(lib_kind, context)
        stale = _is_head_manifest_stale(head, lib_kind, context)
        if changed or stale:
            if changed:
                face_library.reload_all_libraries(context)
            if head is not None and owner is not None and head.get("rbx_face_setup"):
                shader_setup.setup_head_face_shader(
                    head, owner, mode=head.get("rbx_face_mode", 'HYBRID'), keep_rig=True, context=context,
                    display_mode=head.get("rbx_face_display_mode", 'PLANE'),
                    dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))),
                )
        scene = context.scene
        cat_prop = _get_catalog_prop_name(self.kind)
        saved_state = load_gallery_state_into_scene(scene, force=False)
        remember_last = bool(getattr(scene, "rbx_tree_remember_last", True))
        cur_kind = getattr(scene, "rbx_tree_browse_kind", "") or ""
        cur_cat = getattr(scene, "rbx_tree_browse_cat", "") or ""

        if remember_last and cur_kind in _TREE_ROOT_PROPS:
            # Keep the exact last clicked folder & page (only fall back if that subfolder was deleted on disk)
            if cur_cat not in ("__ALL__", "__ROOT__", ""):
                valid_cats = set(face_library.list_catalogs(face_library.get_dir_for_kind(cur_kind, context)))
                if cur_cat not in valid_cats:
                    scene.rbx_tree_browse_cat = "__ALL__"
                    scene.rbx_tree_page = 0
        else:
            scene.rbx_tree_browse_kind = lib_kind
            scene.rbx_tree_browse_cat = getattr(scene, cat_prop, "__ALL__")
            scene.rbx_tree_page = 0
            if saved_state is None and lib_kind in _TREE_ROOT_PROPS:
                setattr(scene, _TREE_ROOT_PROPS[lib_kind], True)
        scene.rbx_tree_last_idx = -1
        # Use invoke_props_dialog so clicking folder tree / Pick-Up / Drop NEVER closes the gallery window!
        return context.window_manager.invoke_props_dialog(self, width=700)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            layout.label(text=i18n.t("err_target_missing", context), icon='ERROR')
            return

        kind = self.kind
        lib_kind = _library_kind(kind)
        cat_prop = _get_catalog_prop_name(kind)
        idx_prop = _get_index_prop_name(kind)
        if kind in ('IDLE_EYE', 'IDLE_MOUTH'):
            col = scene.rbx_idle_eye_steps if kind == 'IDLE_EYE' else scene.rbx_idle_mouth_steps
            cur_slot = col[self.idle_index].slot if 0 <= self.idle_index < len(col) else 0
        else:
            cur_slot = getattr(scene, idx_prop, 0) if kind in ('BLINK_EYE', 'BLINK_LEFT', 'BLINK_RIGHT') else getattr(owner, idx_prop, 0)

        browse_kind = getattr(scene, "rbx_tree_browse_kind", lib_kind) or lib_kind
        browse_cat = getattr(scene, "rbx_tree_browse_cat", "__ALL__") or "__ALL__"
        is_same_kind = (browse_kind == lib_kind)
        is_en = (i18n.get_lang(context) == "EN")

        # === TOP ACTION BAR ===
        top = layout.box()
        r1 = top.row(align=True)
        if is_en:
            title_map = {
                'FACE': "Full Face Catalog", 'EYE': "Eye Catalog",
                'LEFT_EYE': "Left Eye Catalog", 'RIGHT_EYE': "Right Eye Catalog",
                'PUPIL': "Pupil Catalog", 'LEFT_PUPIL': "Left Pupil Catalog", 'RIGHT_PUPIL': "Right Pupil Catalog",
                'BLINK_EYE': "Select Blink Eye", 'BLINK_LEFT': "Select Left Blink", 'BLINK_RIGHT': "Select Right Blink",
                'IDLE_EYE': f"Idle Eye Step #{self.idle_index + 1}", 'IDLE_MOUTH': f"Idle Mouth Step #{self.idle_index + 1}",
                'MOUTH': "Mouth Catalog",
                'EXTRA': "Extra / FX #1", 'EXTRA_2': "Extra / FX #2", 'EXTRA_3': "Extra / FX #3",
                'EXTRA_4': "Extra / FX #4", 'EXTRA_5': "Extra / FX #5", 'EXTRA_6': "Extra / FX #6",
                'EXTRA_7': "Extra / FX #7", 'EXTRA_8': "Extra / FX #8",
            }
            mv_txt = "Move"
        else:
            title_map = {
                'FACE': "Tam Yüz Kataloğu", 'EYE': "Göz Kataloğu",
                'LEFT_EYE': "Sol Göz Kataloğu", 'RIGHT_EYE': "Sağ Göz Kataloğu",
                'PUPIL': "Göz Bebeği Kataloğu", 'LEFT_PUPIL': "Sol Göz Bebeği", 'RIGHT_PUPIL': "Sağ Göz Bebeği",
                'BLINK_EYE': "Kırpma Gözü Seç", 'BLINK_LEFT': "Sol Kırpma Gözü", 'BLINK_RIGHT': "Sağ Kırpma Gözü",
                'IDLE_EYE': f"Idle Göz Adımı #{self.idle_index + 1}", 'IDLE_MOUTH': f"Idle Ağız Adımı #{self.idle_index + 1}",
                'MOUTH': "Ağız Kataloğu",
                'EXTRA': "Extra / FX #1", 'EXTRA_2': "Extra / FX #2", 'EXTRA_3': "Extra / FX #3",
                'EXTRA_4': "Extra / FX #4", 'EXTRA_5': "Extra / FX #5", 'EXTRA_6': "Extra / FX #6",
                'EXTRA_7': "Extra / FX #7", 'EXTRA_8': "Extra / FX #8",
            }
            mv_txt = "Taşı"
        r1.label(text=title_map.get(kind, "Catalog"), icon='ASSET_MANAGER')
        op_add = r1.operator("rbxfa.create_catalog", text="+ Klasör" if not is_en else "+ Folder", icon='ADD')
        op_add.kind = lib_kind
        op_ren = r1.operator("rbxfa.rename_catalog", text="", icon='GREASEPENCIL')
        op_ren.kind = lib_kind
        op_mv = r1.operator("rbxfa.move_to_catalog", text=mv_txt, icon='FILE_PARENT')
        op_mv.kind = lib_kind
        r1.operator("rbxfa.refresh_library", text="", icon='FILE_REFRESH')
        r1.prop(
            scene, "rbx_tree_remember_last",
            text="Remember Last" if is_en else "Son Yeri Hatırla",
            toggle=True,
            icon='PINNED' if getattr(scene, "rbx_tree_remember_last", True) else 'UNPINNED',
        )

        # Background contrast row (Checkerboard / Light / Dark / Custom Color)
        r_bg = top.row(align=True)
        r_bg.label(text=i18n.t("bg_lbl", context), icon='BRUSH_DATA')
        r_bg.prop(scene, "rbx_thumb_bg_mode", expand=True)
        if scene.rbx_thumb_bg_mode == 'CUSTOM':
            r_bg.prop(scene, "rbx_thumb_bg_color", text="")

        bg_mode, bg_col = face_library.get_thumb_bg_settings(context)

        # === TWO-COLUMN SPLIT: LEFT REDDIT-STYLE COLLAPSIBLE TREE | RIGHT THUMBNAIL GALLERY ===
        drag_path = getattr(scene, "rbx_tree_drag_path", "")
        if drag_path and not os.path.isfile(drag_path):
            drag_path = ""
        multi_sel = _get_multi_selected(scene)
        multi_sel_norm = {os.path.normpath(p) for p in multi_sel}
        has_move_pending = bool(drag_path or multi_sel)

        if has_move_pending:
            dbar = layout.box()
            dbar.alert = True
            dr = dbar.row(align=True)
            if multi_sel:
                dr.label(
                    text=(
                        f"{len(multi_sel)} PNG(s) selected — click any folder on the left to move them all!"
                        if is_en else
                        f"{len(multi_sel)} PNG seçili — hepsini taşımak için sol ağaçtan hedef klasöre tıkla!"
                    ),
                    icon='EXPORT',
                )
            else:
                dr.label(
                    text=(
                        f"Moving '{os.path.basename(drag_path)}' — click any folder on the left to drop!"
                        if is_en else
                        f"Taşınıyor: '{os.path.basename(drag_path)}' — bırakmak için sol ağaçtan hedef klasöre tıkla!"
                    ),
                    icon='EXPORT',
                )
            op_cancel = dr.operator("rbxfa.batch_select_action", text="Cancel" if is_en else "İptal", icon='X')
            op_cancel.action = 'CLEAR'

        split = layout.split(factor=0.32, align=False)

        # --- LEFT COLUMN: COLLAPSIBLE FOLDER TREE (also Drop Targets when Moving!) ---
        tree_box = split.box()
        tree_box.label(
            text=(
                (f"Move {len(multi_sel) or 1} PNG -> Folder:" if is_en else f"{len(multi_sel) or 1} PNG -> Klasöre Bırak:")
                if has_move_pending else ("Folders" if is_en else "Klasörler")
            ),
            icon='IMPORT' if has_move_pending else 'OUTLINER',
        )

        tree_specs = [
            ('FACE',  "Faces (faces/)" if is_en else "Tam Yüz (faces/)",   "rbx_tree_open_face",  'USER',      "rbx_face_catalog"),
            ('EYE',   "Eyes (eyes/)" if is_en else "Gözler (eyes/)",       "rbx_tree_open_eye",   'HIDE_OFF',  "rbx_eye_catalog"),
            ('MOUTH', "Mouths (mouths/)" if is_en else "Ağızlar (mouths/)","rbx_tree_open_mouth", 'SPEAKER',   "rbx_mouth_catalog"),
            ('EXTRA', "Extras / FX" if is_en else "Extra / FX (extras/)",  "rbx_tree_open_extra", 'SHADERFX',  "rbx_extra_catalog"),
            ('PACK',  "Packs (pack/)" if is_en else "Paketler (pack/)",    "rbx_tree_open_pack",  'PACKAGE',   ""),
        ]

        open_sub_paths = _get_open_tree_paths(scene)

        for tk, t_lbl, open_prop, t_icon, sync_p in tree_specs:
            t_dir = face_library.get_dir_for_kind(tk, context)
            t_entries = face_library.scan_library(t_dir, include_subfolders=True)
            t_tree = face_library.get_folder_tree(t_dir)
            is_open = bool(getattr(scene, open_prop, False))

            # Single-pass exact & recursive counts by folder rel_path
            exact_counts = {}
            rec_counts = {}
            for x in t_entries:
                c = x["catalog"]
                exact_counts[c] = exact_counts.get(c, 0) + 1
                if c:
                    parts = c.split("/")
                    acc = ""
                    for p in parts:
                        acc = f"{acc}/{p}" if acc else p
                        rec_counts[acc] = rec_counts.get(acc, 0) + 1

            # Category header row (Reddit-style collapse triangle + name + count + open folder)
            hdr = tree_box.row(align=True)
            hdr.prop(
                scene, open_prop,
                text="",
                icon='TRIA_DOWN' if is_open else 'TRIA_RIGHT',
                emboss=False,
            )
            if has_move_pending:
                op_drop = hdr.operator(
                    "rbxfa.drop_png_into_folder",
                    text=f"→ {t_lbl}",
                    icon='IMPORT',
                )
                op_drop.target_kind = tk
                op_drop.catalog = "__ROOT__"
            else:
                is_active_cat_all = (browse_kind == tk and browse_cat == "__ALL__")
                op_all = hdr.operator(
                    "rbxfa.select_catalog_tree_node",
                    text=f"{t_lbl} ({len(t_entries)})",
                    icon=t_icon,
                    depress=is_active_cat_all,
                )
                op_all.browse_kind = tk
                op_all.catalog = "__ALL__"
                op_all.sync_prop = sync_p if tk == lib_kind else ""

            op_fo = hdr.operator("rbxfa.open_folder", text="", icon='FILE_FOLDER', emboss=False)
            op_fo.kind = tk

            if is_open:
                # Indented thread children (Reddit / YouTube nested comment style, unlimited depth)
                root_cnt = exact_counts.get("", 0)
                sub_r = tree_box.row(align=True)
                sub_r.label(text="  └" if not t_tree else "  ├")
                if has_move_pending:
                    op_drt = sub_r.operator(
                        "rbxfa.drop_png_into_folder",
                        text=("Drop in Root" if is_en else "Ana Klasöre Bırak"),
                        icon='IMPORT',
                    )
                    op_drt.target_kind = tk
                    op_drt.catalog = "__ROOT__"
                else:
                    op_rt = sub_r.operator(
                        "rbxfa.select_catalog_tree_node",
                        text=("Root" if is_en else "Ana Klasör") + f" ({root_cnt})",
                        depress=(browse_kind == tk and browse_cat == "__ROOT__"),
                    )
                    op_rt.browse_kind = tk
                    op_rt.catalog = "__ROOT__"
                    op_rt.sync_prop = sync_p if tk == lib_kind else ""

                def _draw_nested_nodes(nodes, ancestor_prefix):
                    for ni, node in enumerate(nodes):
                        is_last = (ni == len(nodes) - 1)
                        rel = node["rel_path"]
                        nm = node["name"]
                        children = node["children"]
                        c_cnt = rec_counts.get(rel, 0)
                        node_key = f"{tk}::{rel}"
                        node_open = (node_key in open_sub_paths)

                        branch = "└" if is_last else "├"
                        crow = tree_box.row(align=True)
                        # Compact visual thread indent matching Reddit/YouTube comment trees
                        ind_col = crow.row(align=True)
                        ind_col.scale_x = 0.55
                        ind_col.label(text=f"{ancestor_prefix}{branch}")

                        if children:
                            op_tog = crow.operator(
                                "rbxfa.toggle_catalog_tree_folder",
                                text="",
                                icon='TRIA_DOWN' if node_open else 'TRIA_RIGHT',
                                emboss=False,
                            )
                            op_tog.node_key = node_key

                        if has_move_pending:
                            op_dc = crow.operator(
                                "rbxfa.drop_png_into_folder",
                                text=f"→ {nm}",
                                icon='IMPORT',
                            )
                            op_dc.target_kind = tk
                            op_dc.catalog = rel
                        else:
                            op_c = crow.operator(
                                "rbxfa.select_catalog_tree_node",
                                text=f"{nm} ({c_cnt})",
                                icon='FILE_FOLDER',
                                depress=(browse_kind == tk and browse_cat == rel),
                            )
                            op_c.browse_kind = tk
                            op_c.catalog = rel
                            op_c.sync_prop = sync_p if tk == lib_kind else ""

                        if children and node_open:
                            child_prefix = ancestor_prefix + ("   " if is_last else "│  ")
                            _draw_nested_nodes(children, child_prefix)

                _draw_nested_nodes(t_tree, "  ")

        # --- RIGHT COLUMN: PAGINATED THUMBNAIL GRID (24/page = 60 FPS!) ---
        right_col = split.column(align=False)
        filtered = _get_filtered_gallery_entries(context, browse_kind, browse_cat)
        total_items = len(filtered)
        total_pages = max(1, (total_items + _GALLERY_PAGE_SIZE - 1) // _GALLERY_PAGE_SIZE)
        cur_page = max(0, min(getattr(scene, "rbx_tree_page", 0), total_pages - 1))
        page_start = cur_page * _GALLERY_PAGE_SIZE
        page_entries = filtered[page_start:page_start + _GALLERY_PAGE_SIZE]

        # Batch Selection + Pagination Bar
        ctrl_bar = right_col.row(align=True)
        op_sel_all = ctrl_bar.operator(
            "rbxfa.batch_select_action",
            text=(f"Select All ({total_items})" if is_en else f"Tümünü Seç ({total_items})"),
            icon='CHECKBOX_HLT',
        )
        op_sel_all.action = 'ALL_FOLDER'
        if multi_sel:
            op_clr = ctrl_bar.operator(
                "rbxfa.batch_select_action",
                text=("Clear" if is_en else "Temizle"),
                icon='X',
            )
            op_clr.action = 'CLEAR'

        if total_pages > 1:
            ctrl_bar.separator()
            sub_prev = ctrl_bar.row(align=True)
            sub_prev.enabled = (cur_page > 0)
            op_prev = sub_prev.operator("rbxfa.set_gallery_page", text="", icon='TRIA_LEFT')
            op_prev.delta = -1
            ctrl_bar.label(text=f" {cur_page + 1}/{total_pages} ({total_items}) ")
            sub_next = ctrl_bar.row(align=True)
            sub_next.enabled = (cur_page < total_pages - 1)
            op_next = sub_next.operator("rbxfa.set_gallery_page", text="", icon='TRIA_RIGHT')
            op_next.delta = 1

        if not is_same_kind:
            info_b = right_col.box()
            b_lbl = _kind_folder_name(browse_kind)
            l_lbl = _kind_folder_name(lib_kind)
            info_b.label(
                text=(
                    f"Viewing {b_lbl} — click any PNG to copy & use in {l_lbl}"
                    if is_en else
                    f"{b_lbl} klasörüne bakılıyor — tıklayınca {l_lbl} içine kopyalayıp uygular"
                ),
                icon='INFO',
            )

        grid = right_col.grid_flow(row_major=True, columns=4, even_columns=True, even_rows=False, align=True)

        # Slot 0 (Original / None) shown on page 1 when browsing active channel's own folder
        if is_same_kind and cur_page == 0:
            c0 = grid.box()
            orig_path = head.get("rbx_face_orig_path", "")
            orig_icon = face_library.ensure_preview_icon(f"orig::{orig_path}", orig_path, bg_mode, bg_col) if (kind == 'FACE' and orig_path) else 0
            if orig_icon:
                c0.template_icon(icon_value=orig_icon, scale=4.0)
            else:
                c0.template_icon(icon_value=0, scale=1.0)
                c0.label(
                    text=i18n.t("orig_slot_label", context) if kind == 'FACE' else i18n.t("none_slot_label", context),
                    icon='USER' if kind == 'FACE' else 'HIDE_OFF',
                )
            op0 = c0.operator(
                "rbxfa.select_slot",
                text=i18n.t("orig_slot_label", context) if kind == 'FACE' else i18n.t("none_orig_slot_label", context),
                depress=(cur_slot == 0),
            )
            op0.kind = kind
            op0.slot = 0
            op0.idle_index = self.idle_index

        if not filtered:
            hint = right_col.box()
            b_lbl = _kind_folder_name(browse_kind)
            if is_en:
                hint.label(text=f"No PNGs found in {b_lbl} ({browse_cat}).", icon='INFO')
                op_of = hint.operator("rbxfa.open_folder", text=f"Open {b_lbl} Folder", icon='FILE_FOLDER')
            else:
                hint.label(text=f"{b_lbl} içinde PNG bulunamadı.", icon='INFO')
                op_of = hint.operator("rbxfa.open_folder", text=f"{b_lbl} Klasörünü Aç", icon='FILE_FOLDER')
            op_of.kind = browse_kind

        for local_i, e in enumerate(page_entries):
            global_i = page_start + local_i
            cell = grid.box()
            icon_id = face_library.ensure_preview_icon(e["path"], e["path"], bg_mode, bg_col)
            if icon_id:
                cell.template_icon(icon_value=icon_id, scale=4.0)
            lbl = face_library.format_label(e)
            brow = cell.row(align=True)
            is_checked = (os.path.normpath(e["path"]) in multi_sel_norm)
            op_chk = brow.operator(
                "rbxfa.toggle_select_png",
                text="",
                icon='CHECKBOX_HLT' if is_checked else 'CHECKBOX_DEHLT',
                depress=is_checked,
            )
            op_chk.src_path = e["path"]
            op_chk.item_idx = global_i
            if is_same_kind:
                op = brow.operator("rbxfa.select_slot", text=lbl, depress=(cur_slot == e["slot"]))
                op.kind = kind
                op.slot = e["slot"]
                op.idle_index = self.idle_index
            else:
                op = brow.operator("rbxfa.copy_png_to_kind", text=lbl, icon='COPYDOWN')
                op.src_path = e["path"]
                op.target_kind = kind
                op.idle_index = self.idle_index

    def execute(self, context):
        return {'FINISHED'}


class RBXFA_OT_SelectControlBone(bpy.types.Operator):
    bl_idname = "rbxfa.select_control_bone"
    bl_label = "Select Control Rig"
    bl_description = "Select the face/eye/mouth control bone (or return to the R6 Armature) in Pose Mode"

    target: EnumProperty(
        items=[
            ('FACE', "Face_Ctrl", "Select full face control bone"),
            ('EYE', "Eye_Ctrl", "Select eye control bone"),
            ('LEFT_EYE', "LeftEye_Ctrl", "Select left eye control bone"),
            ('RIGHT_EYE', "RightEye_Ctrl", "Select right eye control bone"),
            ('PUPIL', "Pupil_Ctrl", "Select Master pupil control bone (moves Left + Right Pupils together)"),
            ('LEFT_PUPIL', "LeftPupil_Ctrl", "Select individual Left pupil control bone (parented to Pupil_Ctrl)"),
            ('RIGHT_PUPIL', "RightPupil_Ctrl", "Select individual Right pupil control bone (parented to Pupil_Ctrl)"),
            ('MOUTH', "Mouth_Ctrl", "Select mouth control bone"),
            ('EXTRA', "Extra_Ctrl", "Select Pro Extra / FX #1 control bone"),
            ('EXTRA_2', "Extra_Ctrl_2", "Select Pro Extra / FX #2 control bone"),
            ('EXTRA_3', "Extra_Ctrl_3", "Select Pro Extra / FX #3 control bone"),
            ('EXTRA_4', "Extra_Ctrl_4", "Select Pro Extra / FX #4 control bone"),
            ('EXTRA_5', "Extra_Ctrl_5", "Select Pro Extra / FX #5 control bone"),
            ('EXTRA_6', "Extra_Ctrl_6", "Select Pro Extra / FX #6 control bone"),
            ('EXTRA_7', "Extra_Ctrl_7", "Select Pro Extra / FX #7 control bone"),
            ('EXTRA_8', "Extra_Ctrl_8", "Select Pro Extra / FX #8 control bone"),
            ('R6', "R6 Armature", "Return to main R6 Armature"),
        ],
        default='EYE',
    )

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None:
            return {'CANCELLED'}

        if self.target == 'R6':
            if owner and owner.type == 'ARMATURE':
                if context.active_object and context.active_object.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                bpy.ops.object.select_all(action='DESELECT')
                owner.select_set(True)
                context.view_layer.objects.active = owner
                bpy.ops.object.mode_set(mode='POSE')
            return {'FINISHED'}

        rig_obj = face_library.get_face_rig_object(head)
        if rig_obj is None:
            self.report({'WARNING'}, i18n.t("err_setup_split_first", context))
            return {'CANCELLED'}

        rig_obj.hide_viewport = False
        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        rig_obj.select_set(True)
        context.view_layer.objects.active = rig_obj
        bpy.ops.object.mode_set(mode='POSE')

        bone_name = {
            "FACE": "Face_Ctrl",
            "EYE": "Eye_Ctrl",
            "LEFT_EYE": "LeftEye_Ctrl",
            "RIGHT_EYE": "RightEye_Ctrl",
            "PUPIL": "Pupil_Ctrl",
            "LEFT_PUPIL": "LeftPupil_Ctrl",
            "RIGHT_PUPIL": "RightPupil_Ctrl",
            "MOUTH": "Mouth_Ctrl",
            "EXTRA": "Extra_Ctrl",
            "EXTRA_2": "Extra_Ctrl_2",
            "EXTRA_3": "Extra_Ctrl_3",
            "EXTRA_4": "Extra_Ctrl_4",
            "EXTRA_5": "Extra_Ctrl_5",
            "EXTRA_6": "Extra_Ctrl_6",
            "EXTRA_7": "Extra_Ctrl_7",
            "EXTRA_8": "Extra_Ctrl_8",
        }[self.target]
        if bone_name not in rig_obj.data.bones:
            # Auto-add missing pupil/eye bones on existing rigs so clicking the button always works!
            main_arm_tmp = owner if (owner and owner.type == 'ARMATURE') else None
            shader_setup.ensure_face_control_rig(
                head, main_arm_tmp,
                mode=head.get("rbx_face_mode", 'HYBRID'),
                roblox_limit_enabled=bool(getattr(owner, "rbx_face_limit_enabled", False)),
                context=context,
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", False)),
            )
            bpy.ops.object.mode_set(mode='POSE')
        active_mode = head.get("rbx_face_mode", 'FULL' if self.target == 'FACE' else 'SPLIT')
        dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))
        layer_sw = int(getattr(owner, "rbx_face_layer_switch", 0))
        main_arm = owner if (owner and owner.type == 'ARMATURE') else None
        shader_setup.sync_face_rig_visibility(rig_obj, active_mode, main_arm, dual_eyes=dual_eyes, layer_switch=layer_sw)
        shader_setup.set_bone_hidden(rig_obj, bone_name, False)
        for pb in rig_obj.pose.bones:
            is_sel = (pb.name == bone_name)
            if hasattr(pb, "select"):
                pb.select = is_sel
            elif hasattr(pb.bone, "select"):
                pb.bone.select = is_sel
        if bone_name in rig_obj.data.bones:
            rig_obj.data.bones.active = rig_obj.data.bones[bone_name]
        return {'FINISHED'}


class RBXFA_OT_ResetControlBone(bpy.types.Operator):
    bl_idname = "rbxfa.reset_control_bone"
    bl_label = "Reset Control Bone"
    bl_description = "Reset location and scale of the selected face control bone"
    bl_options = {'REGISTER', 'UNDO'}

    target: EnumProperty(
        items=[
            ('FACE', "Face", ""),
            ('EYE', "Eye", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX #1", ""),
            ('EXTRA_2', "Extra / FX #2", ""),
            ('EXTRA_3', "Extra / FX #3", ""),
            ('EXTRA_4', "Extra / FX #4", ""),
            ('EXTRA_5', "Extra / FX #5", ""),
            ('EXTRA_6', "Extra / FX #6", ""),
            ('EXTRA_7', "Extra / FX #7", ""),
            ('EXTRA_8', "Extra / FX #8", ""),
            ('SWITCH', "Layer Switch (0/1/2)", ""),
        ],
        default='EYE',
    )

    def execute(self, context):
        head, _owner = face_library.resolve_target_rig(context)
        rig_obj = face_library.get_face_rig_object(head) if head else None
        if rig_obj is None:
            return {'CANCELLED'}
        bname = {
            "FACE": "Face_Ctrl",
            "EYE": "Eye_Ctrl",
            "LEFT_EYE": "LeftEye_Ctrl",
            "RIGHT_EYE": "RightEye_Ctrl",
            "PUPIL": "Pupil_Ctrl",
            "LEFT_PUPIL": "LeftPupil_Ctrl",
            "RIGHT_PUPIL": "RightPupil_Ctrl",
            "MOUTH": "Mouth_Ctrl",
            "EXTRA": "Extra_Ctrl",
            "EXTRA_2": "Extra_Ctrl_2",
            "EXTRA_3": "Extra_Ctrl_3",
            "EXTRA_4": "Extra_Ctrl_4",
            "EXTRA_5": "Extra_Ctrl_5",
            "EXTRA_6": "Extra_Ctrl_6",
            "EXTRA_7": "Extra_Ctrl_7",
            "EXTRA_8": "Extra_Ctrl_8",
        }[self.target]
        pb = rig_obj.pose.bones.get(bname)
        if pb:
            pb.location = (0.0, 0.0, 0.0)
            pb.rotation_euler = (0.0, 0.0, 0.0)
            pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)
            if (
                getattr(context.scene, "rbx_face_autokey", False)
                or getattr(context.scene.tool_settings, "use_keyframe_insert_auto", False)
            ):
                insert_bone_keyframe(rig_obj, bname, context.scene.frame_current)
            rig_obj.update_tag()
            if context.view_layer:
                context.view_layer.update()
            if context.screen:
                for area in context.screen.areas:
                    if area.type in ('VIEW_3D', 'DOPESHEET_EDITOR', 'GRAPH_EDITOR'):
                        area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_InsertKeyframe(bpy.types.Operator):
    bl_idname = "rbxfa.insert_keyframe"
    bl_label = "Insert Keyframe"
    bl_description = "Insert Constant expression keyframe and control bone keyframe at the current frame"
    bl_options = {'REGISTER', 'UNDO'}

    channel: EnumProperty(
        items=[
            ('FACE', "Full Face", ""),
            ('EYE', "Eyes", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('PUPIL_ENABLED', "Pupil Layer", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX #1", ""),
            ('EXTRA_2', "Extra / FX #2", ""),
            ('EXTRA_3', "Extra / FX #3", ""),
            ('EXTRA_4', "Extra / FX #4", ""),
            ('EXTRA_5', "Extra / FX #5", ""),
            ('EXTRA_6', "Extra / FX #6", ""),
            ('EXTRA_7', "Extra / FX #7", ""),
            ('EXTRA_8', "Extra / FX #8", ""),
            ('EXTRA_ENABLED', "Extra / FX Layer", ""),
            ('LOOKAT_INFLUENCE', "3D Look-At Influence", ""),
            ('LIMIT', "Roblox Bounds Limit", ""),
            ('BOUNDS', "Red Bounds Guide", ""),
            ('PUPIL_CLIP', "Pupil Eye-Alpha Clip", ""),
            ('SWITCH', "Layer Switch (0/1/2)", ""),
            ('DUAL_EYES', "Dual Eye Rigs", ""),
            ('ALL_SPLIT', "Eyes + Mouth", ""),
            ('ALL_HYBRID', "All Channels", ""),
        ],
        default='FACE',
    )

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            self.report({'WARNING'}, i18n.t("err_setup_first_btn", context))
            return {'CANCELLED'}

        frame = context.scene.frame_current
        rig_obj = face_library.get_face_rig_object(head)
        dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))

        if self.channel == 'FACE':
            insert_prop_keyframe(owner, "rbx_face_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Face_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_face", context, frame=frame, val=owner.rbx_face_index))
        elif self.channel == 'EYE':
            insert_prop_keyframe(owner, "rbx_eye_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Eye_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_eye", context, frame=frame, val=owner.rbx_eye_index))
        elif self.channel == 'LEFT_EYE':
            insert_prop_keyframe(owner, "rbx_left_eye_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "LeftEye_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_left_eye", context, frame=frame, val=owner.rbx_left_eye_index))
        elif self.channel == 'RIGHT_EYE':
            insert_prop_keyframe(owner, "rbx_right_eye_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "RightEye_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_right_eye", context, frame=frame, val=owner.rbx_right_eye_index))
        elif self.channel == 'PUPIL':
            insert_prop_keyframe(owner, "rbx_pupil_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Pupil_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_pupil", context, frame=frame, val=owner.rbx_pupil_index))
        elif self.channel == 'LEFT_PUPIL':
            insert_prop_keyframe(owner, "rbx_left_pupil_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "LeftPupil_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_pupil", context, frame=frame, val=owner.rbx_left_pupil_index))
        elif self.channel == 'RIGHT_PUPIL':
            insert_prop_keyframe(owner, "rbx_right_pupil_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "RightPupil_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_pupil", context, frame=frame, val=owner.rbx_right_pupil_index))
        elif self.channel == 'PUPIL_ENABLED':
            insert_prop_keyframe(owner, "rbx_face_pupil_enabled", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: Pupil Layer = {'ON' if owner.rbx_face_pupil_enabled else 'OFF'}")
        elif self.channel == 'MOUTH':
            insert_prop_keyframe(owner, "rbx_mouth_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Mouth_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_mouth", context, frame=frame, val=owner.rbx_mouth_index))
        elif self.channel == 'EXTRA' or (self.channel.startswith("EXTRA_") and self.channel != 'EXTRA_ENABLED'):
            ex_idx = 1 if self.channel == 'EXTRA' else int(self.channel.split("_", 1)[1])
            ex_prop = shader_setup.extra_prop_name(ex_idx)
            ex_bone = shader_setup.extra_bone_name(ex_idx)
            insert_prop_keyframe(owner, ex_prop, frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, ex_bone, frame)
            self.report({'INFO'}, f"Frame {frame}: Extra/FX #{ex_idx} = {getattr(owner, ex_prop, 0)}")
        elif self.channel == 'EXTRA_ENABLED':
            insert_prop_keyframe(owner, "rbx_face_extra_enabled", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: Extra/FX Layer = {'ON' if owner.rbx_face_extra_enabled else 'OFF'}")
        elif self.channel == 'LOOKAT_INFLUENCE':
            infl_val = float(getattr(owner, "rbx_lookat_influence", 1.0))
            if infl_val <= 0.001 and bool(getattr(owner, "rbx_lookat_enabled", False)):
                hold_lookat_pose_on_bones(owner, head, context, insert_kf=True, frame=frame, record_auto_bake=True)
            insert_prop_keyframe(owner, "rbx_lookat_influence", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: 3D Look-At Influence = {infl_val:.2f}")
        elif self.channel == 'LIMIT':
            insert_prop_keyframe(owner, "rbx_face_limit_enabled", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: Roblox Bounds = {'ON' if owner.rbx_face_limit_enabled else 'OFF'}")
        elif self.channel == 'BOUNDS':
            insert_prop_keyframe(owner, "rbx_face_show_bounds", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: Red Bounds Guide = {'ON' if owner.rbx_face_show_bounds else 'OFF'}")
        elif self.channel == 'PUPIL_CLIP':
            insert_prop_keyframe(owner, "rbx_face_pupil_clip", frame, 'CONSTANT')
            self.report({'INFO'}, f"Frame {frame}: Pupil Clip = {'ON' if owner.rbx_face_pupil_clip else 'OFF'}")
        elif self.channel == 'SWITCH':
            insert_prop_keyframe(owner, "rbx_face_layer_switch", frame, 'CONSTANT')
            sw_v = int(owner.rbx_face_layer_switch)
            lbl = i18n.t("switch_lbl_pupil", context) if sw_v == 2 else (i18n.t("switch_lbl_split", context) if sw_v == 1 else i18n.t("switch_lbl_full", context))
            self.report({'INFO'}, i18n.t("kf_switch", context, frame=frame, lbl=lbl))
        elif self.channel == 'DUAL_EYES':
            insert_prop_keyframe(owner, "rbx_face_dual_eyes", frame, 'CONSTANT')
            lbl = i18n.t("dual_on_lbl", context) if dual_eyes else i18n.t("dual_off_lbl", context)
            self.report({'INFO'}, i18n.t("kf_dual_eyes", context, frame=frame, lbl=lbl))
        elif self.channel == 'ALL_HYBRID':
            insert_prop_keyframe(owner, "rbx_face_layer_switch", frame, 'CONSTANT')
            insert_prop_keyframe(owner, "rbx_face_dual_eyes", frame, 'CONSTANT')
            insert_prop_keyframe(owner, "rbx_face_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Face_Ctrl", frame)
            if dual_eyes:
                insert_prop_keyframe(owner, "rbx_left_eye_index", frame, 'CONSTANT')
                insert_prop_keyframe(owner, "rbx_right_eye_index", frame, 'CONSTANT')
                insert_bone_keyframe(rig_obj, "LeftEye_Ctrl", frame)
                insert_bone_keyframe(rig_obj, "RightEye_Ctrl", frame)
            else:
                insert_prop_keyframe(owner, "rbx_eye_index", frame, 'CONSTANT')
                insert_bone_keyframe(rig_obj, "Eye_Ctrl", frame)
            insert_prop_keyframe(owner, "rbx_mouth_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Mouth_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_all_hybrid", context, frame=frame))
        else:
            insert_prop_keyframe(owner, "rbx_face_dual_eyes", frame, 'CONSTANT')
            if dual_eyes:
                insert_prop_keyframe(owner, "rbx_left_eye_index", frame, 'CONSTANT')
                insert_prop_keyframe(owner, "rbx_right_eye_index", frame, 'CONSTANT')
                insert_bone_keyframe(rig_obj, "LeftEye_Ctrl", frame)
                insert_bone_keyframe(rig_obj, "RightEye_Ctrl", frame)
            else:
                insert_prop_keyframe(owner, "rbx_eye_index", frame, 'CONSTANT')
                insert_bone_keyframe(rig_obj, "Eye_Ctrl", frame)
            insert_prop_keyframe(owner, "rbx_mouth_index", frame, 'CONSTANT')
            insert_bone_keyframe(rig_obj, "Mouth_Ctrl", frame)
            self.report({'INFO'}, i18n.t("kf_all_split", context, frame=frame))
        return {'FINISHED'}


class RBXFA_OT_DeleteKeyframe(bpy.types.Operator):
    bl_idname = "rbxfa.delete_keyframe"
    bl_label = "Delete Keyframe"
    bl_description = "Delete keyframe at the current frame (or latest active keyframe)"
    bl_options = {'REGISTER', 'UNDO'}

    channel: EnumProperty(
        items=[
            ('FACE', "Face", ""),
            ('EYE', "Eye", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX #1", ""),
            ('EXTRA_2', "Extra / FX #2", ""),
            ('EXTRA_3', "Extra / FX #3", ""),
            ('EXTRA_4', "Extra / FX #4", ""),
            ('EXTRA_5', "Extra / FX #5", ""),
            ('EXTRA_6', "Extra / FX #6", ""),
            ('EXTRA_7', "Extra / FX #7", ""),
            ('EXTRA_8', "Extra / FX #8", ""),
            ('EXTRA_ENABLED', "Extra / FX Layer (ON/OFF)", ""),
            ('LOOKAT_INFLUENCE', "3D Look-At Influence", ""),
            ('LIMIT', "Roblox Bounds Limit", ""),
            ('BOUNDS', "Red Bounds Guide", ""),
            ('PUPIL_CLIP', "Pupil Eye-Alpha Clip", ""),
            ('SWITCH', "Layer Switch (0/1/2)", ""),
            ('DUAL_EYES', "Dual Eye Rigs", ""),
            ('PUPIL_ENABLED', "Pupil Layer (ON/OFF)", ""),
        ],
        default='FACE',
    )

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if not head or not owner:
            return {'CANCELLED'}
        frame = context.scene.frame_current
        rig_obj = face_library.get_face_rig_object(head)
        prop = _get_index_prop_name(self.channel)
        bname = {
            "FACE": "Face_Ctrl",
            "EYE": "Eye_Ctrl",
            "LEFT_EYE": "LeftEye_Ctrl",
            "RIGHT_EYE": "RightEye_Ctrl",
            "PUPIL": "Pupil_Ctrl",
            "LEFT_PUPIL": "LeftPupil_Ctrl",
            "RIGHT_PUPIL": "RightPupil_Ctrl",
            "MOUTH": "Mouth_Ctrl",
            "EXTRA": "Extra_Ctrl",
            "EXTRA_2": "Extra_Ctrl_2",
            "EXTRA_3": "Extra_Ctrl_3",
            "EXTRA_4": "Extra_Ctrl_4",
            "EXTRA_5": "Extra_Ctrl_5",
            "EXTRA_6": "Extra_Ctrl_6",
            "EXTRA_7": "Extra_Ctrl_7",
            "EXTRA_8": "Extra_Ctrl_8",
        }.get(self.channel)

        def _delete_at(target_frame):
            deleted = False
            try:
                if owner.keyframe_delete(data_path=prop, frame=target_frame):
                    deleted = True
            except RuntimeError:
                pass
            if rig_obj and bname:
                pb = rig_obj.pose.bones.get(bname)
                if pb:
                    for dp in ("location", "rotation_euler", "scale"):
                        try:
                            if pb.keyframe_delete(data_path=dp, frame=target_frame):
                                deleted = True
                        except RuntimeError:
                            pass
            return deleted

        if _delete_at(frame):
            self.report({'INFO'}, i18n.t("kf_deleted", context, frame=frame))
            head.update_tag()
            owner.update_tag()
            return {'FINISHED'}

        # Not directly on a keyframe -> find the active expression keyframe (latest frame <= current)
        prev_frames = []
        for fc in iter_object_fcurves(owner):
            if fc.data_path == prop:
                for kp in fc.keyframe_points:
                    kf_f = int(round(kp.co.x))
                    if kf_f <= frame:
                        prev_frames.append(kf_f)

        if prev_frames:
            target_f = max(prev_frames)
            _delete_at(target_f)
            # If that was the last keyframe on the track, also clear the active slot to 0
            remaining = sum(
                len(fc.keyframe_points) for fc in iter_object_fcurves(owner) if fc.data_path == prop
            )
            if remaining == 0:
                setattr(owner, prop, False if prop in ("rbx_face_dual_eyes", "rbx_face_pupil_enabled", "rbx_face_extra_enabled") else 0)
            self.report({'INFO'}, i18n.t("kf_deleted", context, frame=target_f))
        else:
            # No keyframes at all -> clear currently selected slot back to 0 (None / Original)
            setattr(owner, prop, False if prop in ("rbx_face_dual_eyes", "rbx_face_pupil_enabled", "rbx_face_extra_enabled") else 0)
            self.report({'INFO'}, i18n.t("slot_cleared", context))

        head.update_tag()
        owner.update_tag()
        if context.view_layer:
            context.view_layer.update()
        return {'FINISHED'}


class RBXFA_OT_ClearAllKeyframes(bpy.types.Operator):
    bl_idname = "rbxfa.clear_all_keyframes"
    bl_label = "Delete All Keyframes"
    bl_description = "Delete ALL keyframes for this channel from start to end in one click"
    bl_options = {'REGISTER', 'UNDO'}

    channel: EnumProperty(
        items=[
            ('FACE', "Face", ""),
            ('EYE', "Eye", ""),
            ('LEFT_EYE', "Left Eye", ""),
            ('RIGHT_EYE', "Right Eye", ""),
            ('PUPIL', "Pupil", ""),
            ('LEFT_PUPIL', "Left Pupil", ""),
            ('RIGHT_PUPIL', "Right Pupil", ""),
            ('MOUTH', "Mouth", ""),
            ('EXTRA', "Extra / FX", ""),
            ('EXTRA_ENABLED', "Extra / FX Layer", ""),
            ('LOOKAT_INFLUENCE', "3D Look-At Influence", ""),
            ('SWITCH', "Layer Switch", ""),
            ('DUAL_EYES', "Dual Eye Rigs", ""),
            ('PUPIL_ENABLED', "Pupil Layer", ""),
        ],
        default='DUAL_EYES',
    )

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if not head or not owner:
            return {'CANCELLED'}
        prop = _get_index_prop_name(self.channel)
        count = clear_object_fcurves(owner, (prop,))
        if count > 0:
            self.report({'INFO'}, i18n.t("kf_all_cleared", context, ch=self.channel, count=count))
        else:
            self.report({'INFO'}, i18n.t("kf_all_none", context, ch=self.channel))
        head.update_tag()
        owner.update_tag()
        if context.view_layer:
            context.view_layer.update()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


class RBXFA_OT_CopyAssetID(bpy.types.Operator):
    bl_idname = "rbxfa.copy_asset_id"
    bl_label = "Copy Asset ID"
    bl_description = "Copy Roblox Asset ID to clipboard"

    asset_id: StringProperty(default="")

    def execute(self, context):
        if not self.asset_id:
            return {'CANCELLED'}
        context.window_manager.clipboard = self.asset_id
        self.report({'INFO'}, i18n.t("id_copied", context, id=self.asset_id))
        return {'FINISHED'}


class RBXFA_OT_CreateCatalog(bpy.types.Operator):
    bl_idname = "rbxfa.create_catalog"
    bl_label = "Create New Catalog"
    bl_description = "Create a new catalog subfolder inside faces/, eyes/, or mouths/"

    kind: EnumProperty(items=[('FACE', "Face", ""), ('EYE', "Eye", ""), ('MOUTH', "Mouth", ""), ('EXTRA', "Extra", "")], default='FACE')
    catalog_name: StringProperty(name="Catalog Name", default="NewCatalog")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "catalog_name", text=i18n.t("catalog_name_lbl", context))

    def execute(self, context):
        clean = "".join(c for c in self.catalog_name.strip() if c not in r'\/:*?"<>|')
        if not clean or clean.startswith("_"):
            self.report({'WARNING'}, i18n.t("err_invalid_cat", context))
            return {'CANCELLED'}
        base_dir = face_library.get_dir_for_kind(self.kind, context)
        os.makedirs(os.path.join(base_dir, clean), exist_ok=True)
        face_library.reload_all_libraries(context)
        setattr(context.scene, _get_catalog_prop_name(self.kind), clean)
        self.report({'INFO'}, i18n.t("cat_created", context, path=os.path.join(base_dir, clean)))
        return {'FINISHED'}


class RBXFA_OT_RenameCatalog(bpy.types.Operator):
    bl_idname = "rbxfa.rename_catalog"
    bl_label = "Rename Catalog"
    bl_description = "Rename the selected catalog folder"

    kind: EnumProperty(items=[('FACE', "Face", ""), ('EYE', "Eye", ""), ('MOUTH', "Mouth", ""), ('EXTRA', "Extra", "")], default='FACE')
    new_name: StringProperty(name="New Name", default="")

    def invoke(self, context, event):
        cur = getattr(context.scene, _get_catalog_prop_name(self.kind), "__ALL__")
        if cur in ("__ALL__", "__ROOT__"):
            self.report({'WARNING'}, i18n.t("err_pick_cat_rename", context))
            return {'CANCELLED'}
        self.new_name = cur
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        self.layout.prop(self, "new_name", text=i18n.t("new_name_lbl", context))

    def execute(self, context):
        cat_prop = _get_catalog_prop_name(self.kind)
        cur = getattr(context.scene, cat_prop, "__ALL__")
        clean = "".join(c for c in self.new_name.strip() if c not in r'\/:*?"<>|')
        if not clean or clean.startswith("_"):
            self.report({'WARNING'}, i18n.t("err_invalid_cat", context))
            return {'CANCELLED'}
        base_dir = face_library.get_dir_for_kind(self.kind, context)
        old_p = os.path.join(base_dir, cur)
        new_p = os.path.join(base_dir, clean)
        if not os.path.isdir(old_p) or os.path.exists(new_p):
            self.report({'WARNING'}, i18n.t("err_cat_rename_fail", context))
            return {'CANCELLED'}
        os.rename(old_p, new_p)
        face_library.reload_all_libraries(context)
        setattr(context.scene, cat_prop, clean)
        head, owner = face_library.resolve_target_rig(context)
        if head and owner and head.get("rbx_face_setup"):
            shader_setup.setup_head_face_shader(head, owner, mode=head.get("rbx_face_mode", 'FULL'), keep_rig=True, context=context)
        self.report({'INFO'}, i18n.t("cat_renamed", context, old=cur, new=clean))
        return {'FINISHED'}


_move_catalog_items_cache = {}


def _move_catalog_items(self, context):
    is_en = (i18n.get_lang(context) == "EN")
    items = []
    # List ALL main library folders (Faces, Eyes, Mouths, Extras, Packs) + their subfolders so cross-folder moves work!
    all_kinds = [
        ('FACE',  "faces/"),
        ('EYE',   "eyes/"),
        ('MOUTH', "mouths/"),
        ('EXTRA', "extras/"),
        ('PACK',  "pack/"),
    ]
    # Put active kind first for convenience
    ordered = [x for x in all_kinds if x[0] == self.kind] + [x for x in all_kinds if x[0] != self.kind]
    for k_id, f_lbl in ordered:
        bdir = face_library.get_dir_for_kind(k_id, context)
        items.append((f"{k_id}::__ROOT__", f"{f_lbl} ({'Root' if is_en else 'Ana Klasör'})", f"Move into {f_lbl}"))
        for cat in face_library.list_catalogs(bdir):
            items.append((f"{k_id}::{cat}", f"  └─ {f_lbl}{cat}", f"Move into {f_lbl}{cat}"))
    cur_lbl = next((x[1] for x in all_kinds if x[0] == self.kind), "faces/")
    items.append(("__NEW__", f"+ {'New Subfolder in' if is_en else 'Yeni Alt Klasör'} ({cur_lbl})...", i18n.t("move_new_desc", context)))
    _move_catalog_items_cache[f"{self.kind}_{i18n.get_lang(context)}"] = items
    return items


class RBXFA_OT_MoveToCatalog(bpy.types.Operator):
    bl_idname = "rbxfa.move_to_catalog"
    bl_label = "Move to Catalog"
    bl_description = "Move the active face/eye/mouth PNG file into the selected catalog folder"

    kind: EnumProperty(items=[('FACE', "Face", ""), ('EYE', "Eye", ""), ('MOUTH', "Mouth", ""), ('EXTRA', "Extra", "")], default='FACE')
    target_catalog: EnumProperty(name="Target Catalog", items=_move_catalog_items)
    new_catalog_name: StringProperty(name="New Catalog Name", default="NewCatalog")

    def invoke(self, context, event):
        head, owner = face_library.resolve_target_rig(context)
        if not owner or getattr(owner, _get_index_prop_name(self.kind), 0) == 0:
            self.report({'WARNING'}, i18n.t("err_slot0_move", context))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        head, owner = face_library.resolve_target_rig(context)
        if owner:
            slot = getattr(owner, _get_index_prop_name(self.kind), 0)
            entries = face_library.scan_kind_library(self.kind, context)
            ent = next((e for e in entries if e["slot"] == slot), None)
            if ent:
                cur_loc = f"{self.kind.lower()}s/{ent['catalog']}" if ent["catalog"] else f"{self.kind.lower()}s/"
                layout.label(text=f"{ent['filename']}  ({cur_loc})", icon='IMAGE_DATA')
        layout.prop(self, "target_catalog", text=i18n.t("target_catalog_lbl", context))
        if self.target_catalog == '__NEW__':
            layout.prop(self, "new_catalog_name", text=i18n.t("new_catalog_lbl", context))

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if not head or not owner:
            return {'CANCELLED'}
        idx_prop = _get_index_prop_name(self.kind)
        slot = getattr(owner, idx_prop, 0)
        entries = face_library.scan_kind_library(self.kind, context)
        entry = next((e for e in entries if e["slot"] == slot), None)
        if entry is None:
            self.report({'WARNING'}, i18n.t("err_file_missing", context))
            return {'CANCELLED'}

        base_dir = face_library.get_dir_for_kind(self.kind, context)
        dst_kind = self.kind
        if self.target_catalog == '__NEW__':
            clean = "".join(c for c in self.new_catalog_name.strip() if c not in r'\/:*?"<>|')
            if not clean or clean.startswith("_"):
                self.report({'WARNING'}, i18n.t("err_invalid_cat", context))
                return {'CANCELLED'}
            dst_dir = os.path.join(base_dir, clean)
            os.makedirs(dst_dir, exist_ok=True)
            dst_label = clean
        elif "::" in self.target_catalog:
            dst_kind, sub_cat = self.target_catalog.split("::", 1)
            t_base = face_library.get_dir_for_kind(dst_kind, context)
            if sub_cat == "__ROOT__":
                dst_dir = t_base
                dst_label = os.path.basename(t_base.rstrip("\\/")) + "/"
            else:
                dst_dir = os.path.join(t_base, sub_cat)
                os.makedirs(dst_dir, exist_ok=True)
                dst_label = f"{os.path.basename(t_base.rstrip(chr(92) + '/'))}/{sub_cat}"
        elif self.target_catalog == '__ROOT__':
            dst_dir, dst_label = base_dir, i18n.t("move_root", context)
        else:
            dst_dir = os.path.join(base_dir, self.target_catalog)
            os.makedirs(dst_dir, exist_ok=True)
            dst_label = self.target_catalog

        old_maps = _snapshot_slot_maps(context)
        used_by_kind = _find_used_filenames_by_kind(context, old_maps)
        src_path = entry["path"]
        dst_path = os.path.join(dst_dir, entry["filename"])
        if os.path.normpath(src_path) != os.path.normpath(dst_path):
            if dst_kind != self.kind and entry["filename"] in used_by_kind.get(self.kind, ()):
                shutil.copy2(src_path, dst_path)
            else:
                shutil.move(src_path, dst_path)

        face_library.reload_all_libraries(context)
        _remap_slots_after_move(context, old_maps)
        if head.get("rbx_face_setup"):
            shader_setup.setup_head_face_shader(
                head, owner, mode=head.get("rbx_face_mode", 'FULL'), keep_rig=True, context=context,
                display_mode=head.get("rbx_face_display_mode", 'PLANE'),
                dual_eyes=bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))),
            )

        self.report({'INFO'}, i18n.t("moved_ok", context, fname=entry["filename"], dst=dst_label))
        return {'FINISHED'}


class RBXFA_OT_RefreshLibrary(bpy.types.Operator):
    bl_idname = "rbxfa.refresh_library"
    bl_label = "Refresh Library"
    bl_description = "Rescan faces/, eyes/, and mouths/ folders for new PNGs and catalogs"

    def execute(self, context):
        faces, eyes, mouths = face_library.reload_all_libraries(context)
        head, owner = face_library.resolve_target_rig(context)
        if head and owner and head.get("rbx_face_setup"):
            shader_setup.setup_head_face_shader(head, owner, mode=head.get("rbx_face_mode", 'FULL'), keep_rig=True, context=context)
        self.report({'INFO'}, i18n.t("refreshed_ok", context, faces=len(faces), eyes=len(eyes), mouths=len(mouths)))
        return {'FINISHED'}


class RBXFA_OT_OpenFolder(bpy.types.Operator):
    bl_idname = "rbxfa.open_folder"
    bl_label = "Open Folder"
    bl_description = "Open the PNG library folder in your OS file explorer"

    kind: EnumProperty(items=[('FACE', "Faces", ""), ('EYE', "Eyes", ""), ('MOUTH', "Mouths", ""), ('EXTRA', "Extras", ""), ('PACK', "Packs", ""), ('PRESET', "Presets", "")], default='FACE')

    def execute(self, context):
        _open_folder_in_os(face_library.get_dir_for_kind(self.kind, context))
        return {'FINISHED'}


class RBXFA_OT_PickLibraryFolder(bpy.types.Operator):
    bl_idname = "rbxfa.pick_library_folder"
    bl_label = "Select Library Folder"
    bl_description = "Pick a custom face library folder (root folder containing faces/ or faces/ directly)"

    directory: StringProperty(subtype='DIR_PATH')

    def invoke(self, context, event):
        self.directory = os.path.dirname(face_library.get_faces_dir(context))
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        picked = os.path.normpath(bpy.path.abspath(self.directory))
        if not picked or not os.path.isdir(picked):
            self.report({'WARNING'}, i18n.t("err_invalid_folder", context))
            return {'CANCELLED'}
        prefs = face_library.get_addon_prefs(context)
        if prefs is not None:
            sub_faces = os.path.join(picked, "faces")
            if os.path.basename(picked).lower() != "faces" and os.path.isdir(sub_faces):
                prefs.faces_dir = sub_faces
            else:
                prefs.faces_dir = picked
        face_library.ensure_default_library_dirs(context)
        face_library.reload_all_libraries(context)
        self.report({'INFO'}, i18n.t("lib_folder_set", context, path=face_library.get_faces_dir(context)))
        return {'FINISHED'}


class RBXFA_OT_ResetLibraryFolder(bpy.types.Operator):
    bl_idname = "rbxfa.reset_library_folder"
    bl_label = "Auto (Add-on Built-in)"
    bl_description = "Reset custom folder and use the add-on's built-in faces/eyes/mouths folders"

    def execute(self, context):
        prefs = face_library.get_addon_prefs(context)
        if prefs is not None:
            prefs.faces_dir = ""
        face_library.ensure_default_library_dirs(context)
        face_library.reload_all_libraries(context)
        self.report({'INFO'}, i18n.t("lib_folder_auto", context, path=face_library.get_faces_dir(context)))
        return {'FINISHED'}


class RBXFA_OT_SaveOriginalFace(bpy.types.Operator):
    bl_idname = "rbxfa.save_original_face"
    bl_label = "Save Original Face"
    bl_description = "Export the character's original Roblox face PNG to faces/_originals/"

    def execute(self, context):
        head, _owner = face_library.resolve_target_rig(context)
        if head is None:
            return {'CANCELLED'}
        orig_img = shader_setup.ensure_original_face_captured(head)
        if orig_img is None:
            self.report({'WARNING'}, i18n.t("err_orig_missing", context))
            return {'CANCELLED'}
        out_dir = os.path.join(face_library.get_faces_dir(context), "_originals")
        os.makedirs(out_dir, exist_ok=True)
        safe_name = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in head.name)
        out_path = os.path.join(out_dir, f"{safe_name}_original.png")
        copy_img = orig_img.copy()
        try:
            copy_img.filepath_raw = out_path
            copy_img.file_format = 'PNG'
            copy_img.save()
        finally:
            bpy.data.images.remove(copy_img)
        self.report({'INFO'}, i18n.t("orig_saved", context, path=out_path))
        return {'FINISHED'}


class RBXFA_OT_AutoFixDuplicatedRig(bpy.types.Operator):
    bl_idname = "rbxfa.auto_fix_duplicated_rig"
    bl_label = "Auto-Fix Duplicated Rig"
    bl_description = "Isolate shared head/plane materials, face rig & drivers on a duplicated (Ctrl+D / Duplicate Collection) character"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        total_mats = 0
        total_drvs = 0
        total_rigs = 0
        processed = set()

        # Always isolate the active character first (if any), then EVERY other rbx_face_setup character in the scene
        # so cross-linked materials/drivers on Character 1 are ALWAYS repaired even when Character 2 is selected!
        candidates = []
        if head is not None and owner is not None and head.get("rbx_face_setup"):
            candidates.append((head, owner))
        for obj in list(bpy.data.objects):
            if obj.type == 'MESH' and obj.get("rbx_face_setup") and obj.name not in {h.name for h, _ in candidates}:
                ow = face_library._find_armature_for_part(obj) or getattr(obj, "rbx_ref_owner", None) or obj
                candidates.append((obj, ow))

        if not candidates:
            self.report({'WARNING'}, i18n.t("err_target_missing", context))
            return {'CANCELLED'}

        for ch_head, ch_owner in candidates:
            if ch_head.name in processed:
                continue
            processed.add(ch_head.name)
            m, d, r = shader_setup.isolate_duplicated_rig(ch_head, ch_owner, context=context)
            total_mats += m
            total_drvs += d
            total_rigs += r

        self.report({'INFO'}, i18n.t("dup_fix_full_ok", context, rigs=total_rigs, mats=total_mats, drvs=total_drvs))
        return {'FINISHED'}


def _create_export_bake_session(context, head, owner, target_fps=None):
    """Prepare a 1-pass chunked bone-transform & keyframe bake session (zero UI freeze!).
    If `target_fps` is provided and differs from scene FPS, resamples non-destructively
    using Blender subframes while keeping exact animation duration and leaving the scene untouched."""
    scene = context.scene
    src_fps = scene.render.fps / max(scene.render.fps_base, 1e-6)
    out_fps = src_fps
    resampled = False
    if target_fps is not None:
        try:
            tf = float(target_fps)
            if 1.0 <= tf <= 240.0 and abs(tf - src_fps) > 0.05:
                out_fps = tf
                resampled = True
        except Exception:
            pass
    fps = out_fps
    frame_start = int(scene.frame_start)
    frame_end = int(scene.frame_end)
    dur_sec = max(0.0, frame_end - frame_start) / src_fps
    out_ticks = max(0, int(round(dur_sec * out_fps))) if resampled else max(0, frame_end - frame_start)
    mode = head.get("rbx_face_mode", 'FULL')

    def _src_frame_to_out_tick(src_f):
        if not resampled:
            return max(0, int(round(src_f)) - frame_start)
        t_s = max(0.0, (float(src_f) - frame_start) / src_fps)
        return max(0, min(out_ticks, int(round(t_s * out_fps))))

    inc_face = bool(getattr(scene, "rbx_export_face", True))
    inc_eye = bool(getattr(scene, "rbx_export_eye", True))
    inc_mouth = bool(getattr(scene, "rbx_export_mouth", True))
    inc_transforms = bool(getattr(scene, "rbx_export_transforms", True))
    inc_scale = bool(getattr(scene, "rbx_export_scale", False))
    inc_extra = bool(getattr(scene, "rbx_export_extra", True))

    def read_slot_track(prop_name, manifest_key, allow_pre_extrapolate=False):
        manifest = get_manifest_dict(head, manifest_key)
        raw = []
        for fc in iter_object_fcurves(owner):
            if fc.data_path == prop_name:
                for kp in fc.keyframe_points:
                    frame = int(round(kp.co.x))
                    slot = int(round(kp.co.y))
                    raw.append((frame, slot))
        raw.sort(key=lambda x: x[0])

        # Filter stray keyframes outside [frame_start, frame_end]:
        # If there are keys before frame_start and none at frame_start itself,
        # carry the last pre-start slot cleanly to frame_start (tick 0).
        last_pre_slot = None
        filtered = []
        has_at_start = False
        for frame, slot in raw:
            if frame < frame_start:
                last_pre_slot = slot
            elif frame <= frame_end:
                if frame == frame_start:
                    has_at_start = True
                filtered.append((frame, slot))
        if last_pre_slot is not None and not has_at_start:
            filtered.insert(0, (frame_start, last_pre_slot))
        elif not filtered:
            # No keyframes on this channel at all: if user picked a static non-zero slot, export it at frame_start!
            cur_slot = int(getattr(owner, prop_name, 0))
            if cur_slot > 0:
                filtered = [(frame_start, cur_slot)]
        elif allow_pre_extrapolate and not has_at_start and filtered[0][1] > 0:
            # Match Blender's constant pre-extrapolation for HYBRID split channels (gated by layer_switch / dual_eyes!)
            filtered.insert(0, (frame_start, filtered[0][1]))

        out = []
        last_slot = None
        for frame, slot in filtered:
            tick = _src_frame_to_out_tick(frame)
            if out and out[-1]["tick"] == tick:
                # Multiple source frames collapsed to the same downsampled tick: keep latest slot
                info = manifest.get(slot, {})
                aid = info.get("asset_id", "")
                out[-1]["slot"] = slot
                out[-1]["name"] = info.get("name", f"Slot_{slot}")
                out[-1]["filename"] = info.get("filename", "")
                out[-1]["roblox_asset_id"] = aid
                out[-1]["roblox_texture_url"] = f"rbxassetid://{aid}" if aid else ""
                last_slot = slot
                continue
            if out and slot == last_slot:
                continue
            last_slot = slot
            info = manifest.get(slot, {})
            aid = info.get("asset_id", "")
            out.append({
                "frame": frame_start + tick,
                "tick": tick,
                "time_sec": round(tick / out_fps, 4),
                "slot": slot,
                "name": info.get("name", f"Slot_{slot}"),
                "filename": info.get("filename", ""),
                "roblox_asset_id": aid,
                "roblox_texture_url": f"rbxassetid://{aid}" if aid else "",
            })
        return out

    def _thin_transform_samples(samples):
        """Simplify densely sampled transform frames with a strict max-error bound.
        Drops intermediate frames only when EVERY skipped frame stays within tight
        linear tolerance of the chord between anchor and next sample — preserving
        Bezier/Bounce/Elastic curves and 1-frame Constant snaps while keeping
        flat/linear stretches compact."""
        n = len(samples)
        if n <= 2:
            return samples
        out = [samples[0]]
        anchor_idx = 0
        eps_xy = 0.0012
        eps_rot = 0.002
        eps_scl = 0.002
        i = 2
        while i < n:
            a = samples[anchor_idx]
            b = samples[i]
            dt = b["time_sec"] - a["time_sec"]
            ok = True
            if dt > 1e-6:
                for j in range(anchor_idx + 1, i):
                    m = samples[j]
                    alpha = (m["time_sec"] - a["time_sec"]) / dt
                    if (
                        abs((a["x"] + (b["x"] - a["x"]) * alpha) - m["x"]) > eps_xy
                        or abs((a["y"] + (b["y"] - a["y"]) * alpha) - m["y"]) > eps_xy
                        or abs((a["rot"] + (b["rot"] - a["rot"]) * alpha) - m["rot"]) > eps_rot
                        or abs((a["sx"] + (b["sx"] - a["sx"]) * alpha) - m["sx"]) > eps_scl
                        or abs((a["sy"] + (b["sy"] - a["sy"]) * alpha) - m["sy"]) > eps_scl
                    ):
                        ok = False
                        break
            if not ok:
                out.append(samples[i - 1])
                anchor_idx = i - 1
            else:
                i += 1
        out.append(samples[-1])
        return out

    rig_obj = face_library.get_face_rig_object(head)
    head_scale = rig_resolver.compute_head_frame(head, owner).head_scale
    lim_x = shader_setup.ROBLOX_LIMIT_X_FACTOR
    lim_y = shader_setup.ROBLOX_LIMIT_Y_FACTOR

    def _plan_bone(bone_name, master_bone_name=None):
        if not inc_transforms or rig_obj is None or rig_obj.type != 'ARMATURE' or bone_name not in rig_obj.pose.bones:
            return None

        def _has_active_lookat(bn):
            if not bn or bn not in rig_obj.pose.bones:
                return False
            c = rig_obj.pose.bones[bn].constraints.get(shader_setup.LOOKAT_CON_NAME)
            return bool(c is not None and not c.mute)

        use_lookat_eval = bool(getattr(owner, "rbx_lookat_enabled", False)) and (
            _has_active_lookat(bone_name) or _has_active_lookat(master_bone_name)
        )

        frames = set()  # stores output ticks [0..out_ticks] when resampled, or source frames [frame_start..frame_end]
        has_pre = False
        has_baked_curves = False
        target_bones = [bone_name]
        if master_bone_name:
            target_bones.append(master_bone_name)
        valid_paths = set()
        for bn in target_bones:
            valid_paths.add(f'pose.bones["{bn}"].location')
            valid_paths.add(f'pose.bones["{bn}"].rotation_euler')
            valid_paths.add(f'pose.bones["{bn}"].rotation_quaternion')
            valid_paths.add(f'pose.bones["{bn}"].scale')
        def _add_range_src(lo_src, hi_src):
            if not resampled:
                for f in range(lo_src, hi_src + 1):
                    frames.add(f)
            else:
                lo_t = max(0, min(out_ticks, int(math.floor(max(0.0, lo_src - frame_start) / src_fps * out_fps))))
                hi_t = max(0, min(out_ticks, int(math.ceil(max(0.0, hi_src - frame_start) / src_fps * out_fps))))
                for tk in range(lo_t, hi_t + 1):
                    frames.add(tk)
        if rig_obj.animation_data and rig_obj.animation_data.action:
            for fc in iter_object_fcurves(rig_obj):
                if fc.data_path not in valid_paths or getattr(fc, "mute", False):
                    continue
                kps = sorted(fc.keyframe_points, key=lambda k: k.co.x)
                for kp in kps:
                    f = int(round(kp.co.x))
                    if f < frame_start:
                        has_pre = True
                    elif f <= frame_end:
                        frames.add(_src_frame_to_out_tick(kp.co.x) if resampled else f)
                has_active_mod = any(not getattr(m, "mute", False) for m in getattr(fc, "modifiers", ()))
                has_lin_extrap = (getattr(fc, "extrapolation", 'CONSTANT') == 'LINEAR') and len(kps) >= 2
                if has_active_mod or has_lin_extrap:
                    has_baked_curves = True
                    _add_range_src(frame_start, frame_end)
                elif len(kps) >= 2:
                    clamp_on = bool(getattr(owner, "rbx_face_limit_enabled", False))
                    lim_con = None
                    if fc.data_path.endswith(".location"):
                        for bn_chk in target_bones:
                            if fc.data_path == f'pose.bones["{bn_chk}"].location' and bn_chk in rig_obj.pose.bones:
                                c_tmp = rig_obj.pose.bones[bn_chk].constraints.get("RBXFA_LimitLoc")
                                if c_tmp is not None and not c_tmp.mute:
                                    lim_con = c_tmp
                                break
                    for idx_k in range(len(kps) - 1):
                        kp_a = kps[idx_k]
                        kp_b = kps[idx_k + 1]
                        hits_wall = False
                        if lim_con is not None and fc.array_index in (0, 1):
                            c_min = lim_con.min_x if fc.array_index == 0 else lim_con.min_y
                            c_max = lim_con.max_x if fc.array_index == 0 else lim_con.max_y
                            if kp_a.co.y < c_min or kp_a.co.y > c_max or kp_b.co.y < c_min or kp_b.co.y > c_max:
                                hits_wall = True
                        if kp_a.interpolation != 'LINEAR' or clamp_on or hits_wall or resampled:
                            lo = max(frame_start, int(math.floor(kp_a.co.x)))
                            hi = min(frame_end, int(math.ceil(kp_b.co.x)))
                            if hi > lo:
                                has_baked_curves = True
                                _add_range_src(lo, hi)
        start_key = 0 if resampled else frame_start
        if has_pre and start_key not in frames:
            frames.add(start_key)
        if use_lookat_eval:
            _add_range_src(frame_start, frame_end)
        if not frames:
            return None
        return {
            "bone": bone_name,
            "master": master_bone_name,
            "frames": frames,
            "use_lookat": use_lookat_eval,
            "thin": bool(use_lookat_eval or has_baked_curves),
            "samples": [],
        }

    limit_enabled = bool(getattr(owner, "rbx_face_limit_enabled", False))
    dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))) and (mode != 'PUPIL_EYE')
    payload = {
        "schema": "rbx_face_animator.v3",
        "mode": mode,
        "dual_eyes": dual_eyes,
        "limit_enabled": limit_enabled,
        "head_object": head.name,
        "driver_owner": owner.name,
        "face_rig_object": head.get("rbx_facerig_obj", ""),
        "fps": round(out_fps, 3),
        "frame_start": frame_start,
        "frame_end": frame_start + out_ticks,
        "duration_ticks": out_ticks,
        "duration_sec": round(dur_sec, 4),
        "included_channels": {
            "face": inc_face if mode in ('FULL', 'HYBRID') else False,
            "eye": inc_eye if mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID') else False,
            "dual_eyes": dual_eyes if mode in ('SPLIT', 'HYBRID') else False,
            "mouth": inc_mouth if mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID') else False,
            "extra": inc_extra,
            "transforms": inc_transforms,
            "scale": inc_scale,
        },
    }
    if resampled:
        payload["source_fps"] = round(src_fps, 3)

    def read_switch_track():
        raw = []
        for fc in iter_object_fcurves(owner):
            if fc.data_path == "rbx_face_layer_switch":
                for kp in fc.keyframe_points:
                    raw.append((int(round(kp.co.x)), max(0, min(2, int(round(kp.co.y))))))
        raw.sort(key=lambda x: x[0])
        pre_mode = None
        in_range = []
        for f, m in raw:
            if f < frame_start:
                pre_mode = m
            elif f <= frame_end:
                in_range.append((f, m))
        if pre_mode is not None and (not in_range or in_range[0][0] > frame_start):
            in_range.insert(0, (frame_start, pre_mode))
        if not in_range:
            cur_sw = max(0, min(2, int(getattr(owner, "rbx_face_layer_switch", 0))))
            in_range = [(frame_start, cur_sw)]
        out = []
        for f, m in in_range:
            tick = _src_frame_to_out_tick(f)
            if out and out[-1]["tick"] == tick:
                out[-1]["mode"] = m
                continue
            out.append({"frame": frame_start + tick, "tick": tick, "time_sec": round(tick / out_fps, 4), "mode": m})
        return out

    def read_bool_track(prop_name):
        raw = []
        for fc in iter_object_fcurves(owner):
            if fc.data_path == prop_name:
                for kp in fc.keyframe_points:
                    raw.append((int(round(kp.co.x)), bool(int(round(kp.co.y)) >= 1)))
        if not raw:
            return []
        raw.sort(key=lambda x: x[0])
        pre_val = None
        in_range = []
        for f, val in raw:
            if f < frame_start:
                pre_val = val
            elif f <= frame_end:
                in_range.append((f, val))
        if pre_val is not None and (not in_range or in_range[0][0] > frame_start):
            in_range.insert(0, (frame_start, pre_val))
        out = []
        last_v = None
        for f, val in in_range:
            tick = _src_frame_to_out_tick(f)
            if out and out[-1]["tick"] == tick:
                out[-1]["enabled"] = val
                last_v = val
                continue
            if out and val == last_v:
                continue
            last_v = val
            out.append({"frame": frame_start + tick, "tick": tick, "time_sec": round(tick / out_fps, 4), "enabled": val})
        return out

    bone_plans = []

    def _schedule_bone(target_dict, key_name, bone_name, master_bone_name=None, enabled=True):
        target_dict[key_name] = []
        if not enabled:
            return
        pl = _plan_bone(bone_name, master_bone_name=master_bone_name)
        if pl is not None:
            bone_plans.append((target_dict, key_name, pl))

    sw_track = []
    if mode == 'HYBRID':
        sw_track = read_switch_track()
        payload["layer_switch_keyframes"] = sw_track

    if mode in ('FULL', 'HYBRID'):
        payload["face_keyframes"] = read_slot_track("rbx_face_index", "rbx_face_manifest") if inc_face else []
        _schedule_bone(payload, "face_transforms", "Face_Ctrl", enabled=inc_face)
    if mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
        is_hyb = (mode == 'HYBRID')
        dual_track = read_bool_track("rbx_face_dual_eyes") if (inc_eye and mode != 'PUPIL_EYE') else []
        if dual_track:
            payload["dual_eyes_keyframes"] = dual_track
        has_dual_switch = len(dual_track) > 0
        if has_dual_switch:
            payload["eye_keyframes"] = read_slot_track("rbx_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=is_hyb) if inc_eye else []
            _schedule_bone(payload, "eye_transforms", "Eye_Ctrl", enabled=inc_eye)
            payload["left_eye_keyframes"] = read_slot_track("rbx_left_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=True) if inc_eye else []
            payload["right_eye_keyframes"] = read_slot_track("rbx_right_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=True) if inc_eye else []
            _schedule_bone(payload, "left_eye_transforms", "LeftEye_Ctrl", enabled=inc_eye)
            _schedule_bone(payload, "right_eye_transforms", "RightEye_Ctrl", enabled=inc_eye)
        elif dual_eyes:
            if is_hyb:
                payload["eye_keyframes"] = read_slot_track("rbx_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=True) if inc_eye else []
                _schedule_bone(payload, "eye_transforms", "Eye_Ctrl", enabled=inc_eye)
            payload["left_eye_keyframes"] = read_slot_track("rbx_left_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=is_hyb) if inc_eye else []
            payload["right_eye_keyframes"] = read_slot_track("rbx_right_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=is_hyb) if inc_eye else []
            _schedule_bone(payload, "left_eye_transforms", "LeftEye_Ctrl", enabled=inc_eye)
            _schedule_bone(payload, "right_eye_transforms", "RightEye_Ctrl", enabled=inc_eye)
        else:
            payload["eye_keyframes"] = read_slot_track("rbx_eye_index", "rbx_eye_manifest", allow_pre_extrapolate=is_hyb) if inc_eye else []
            _schedule_bone(payload, "eye_transforms", "Eye_Ctrl", enabled=inc_eye)

        hyb_has_pupil = any(k.get("mode") == 2 for k in sw_track)
        pupil_on = (mode == 'PUPIL_EYE') or (mode == 'HYBRID' and hyb_has_pupil)
        if inc_eye and pupil_on:
            payload["pupil_enabled"] = True
            payload["pupil_keyframes"] = read_slot_track("rbx_pupil_index", "rbx_eye_manifest", allow_pre_extrapolate=True)
            _schedule_bone(payload, "pupil_transforms", "Pupil_Ctrl", enabled=bool(payload["pupil_keyframes"]))
            payload["left_pupil_keyframes"] = read_slot_track("rbx_left_pupil_index", "rbx_eye_manifest", allow_pre_extrapolate=True)
            payload["right_pupil_keyframes"] = read_slot_track("rbx_right_pupil_index", "rbx_eye_manifest", allow_pre_extrapolate=True)
            _schedule_bone(payload, "left_pupil_transforms", "LeftPupil_Ctrl", master_bone_name="Pupil_Ctrl", enabled=bool(payload["left_pupil_keyframes"]))
            _schedule_bone(payload, "right_pupil_transforms", "RightPupil_Ctrl", master_bone_name="Pupil_Ctrl", enabled=bool(payload["right_pupil_keyframes"]))

        payload["mouth_keyframes"] = read_slot_track("rbx_mouth_index", "rbx_mouth_manifest", allow_pre_extrapolate=is_hyb) if inc_mouth else []
        _schedule_bone(payload, "mouth_transforms", "Mouth_Ctrl", enabled=inc_mouth)

    extra_en_track = read_bool_track("rbx_face_extra_enabled") if inc_extra else []
    extra_on = bool(getattr(owner, "rbx_face_extra_enabled", False)) or any(k["enabled"] for k in extra_en_track)
    if inc_extra and extra_on:
        payload["extra_enabled"] = True
        if extra_en_track:
            payload["extra_enabled_keyframes"] = extra_en_track
        extra_cnt = max(1, min(shader_setup.MAX_EXTRA_LAYERS, int(getattr(owner, "rbx_extra_layer_count", 1))))
        extra_layers = []
        for ei in range(1, extra_cnt + 1):
            e_prop = shader_setup.extra_prop_name(ei)
            e_bone = shader_setup.extra_bone_name(ei)
            e_kfs = read_slot_track(e_prop, "rbx_extra_manifest", allow_pre_extrapolate=True)
            lyr_dict = {
                "index": ei,
                "name": f"Extra {ei}",
                "keyframes": e_kfs,
                "transforms": [],
            }
            extra_layers.append(lyr_dict)
            _schedule_bone(lyr_dict, "transforms", e_bone, enabled=True)
        payload["extra_layer_count"] = extra_cnt
        payload["extra_layers"] = extra_layers

    all_frames_set = set()
    for _, _, pl in bone_plans:
        all_frames_set.update(pl["frames"])
    sorted_frames = sorted(all_frames_set)

    return {
        "scene": scene,
        "head": head,
        "owner": owner,
        "rig_obj": rig_obj,
        "fps": out_fps,
        "src_fps": src_fps,
        "resampled": resampled,
        "frame_start": frame_start,
        "prev_frame": int(scene.frame_current),
        "head_scale": head_scale,
        "lim_x": lim_x,
        "lim_y": lim_y,
        "inc_scale": inc_scale,
        "payload": payload,
        "bone_plans": bone_plans,
        "sorted_frames": sorted_frames,
        "cursor": 0,
        "thin_fn": _thin_transform_samples,
    }


def _step_export_bake_session(context, sess, batch_size=8):
    """Bake up to `batch_size` frames in a single depsgraph pass. Returns True when finished."""
    sorted_frames = sess["sorted_frames"]
    total = len(sorted_frames)
    cur = sess["cursor"]
    if cur >= total:
        return True

    scene = sess["scene"]
    rig_obj = sess["rig_obj"]
    owner = sess["owner"]
    head_scale = sess["head_scale"]
    lim_x = sess["lim_x"]
    lim_y = sess["lim_y"]
    fps = sess["fps"]
    frame_start = sess["frame_start"]
    inc_scale = sess["inc_scale"]
    bone_plans = sess["bone_plans"]

    def _eval_bone_local_delta(eval_rig, bn, use_lookat):
        epb = eval_rig.pose.bones.get(bn)
        if epb is None:
            return 0.0, 0.0, 0.0, 1.0, 1.0
        if epb.parent is not None:
            rest_rel = epb.parent.bone.matrix_local.inverted() @ epb.bone.matrix_local
            pose_rel = epb.parent.matrix.inverted() @ epb.matrix
            local_mat = rest_rel.inverted() @ pose_rel
        else:
            local_mat = epb.bone.matrix_local.inverted() @ epb.matrix
        loc = local_mat.to_translation()
        if not use_lookat:
            rz = float(epb.rotation_euler.z) if epb.rotation_mode != 'QUATERNION' else float(epb.rotation_quaternion.to_euler('XYZ').z)
            return float(loc.x), float(loc.y), rz, abs(float(epb.scale.x)), abs(float(epb.scale.y))
        _, rot_q, scl = local_mat.decompose()
        return float(loc.x), float(loc.y), float(rot_q.to_euler('XYZ').z), abs(float(scl.x)), abs(float(scl.y))

    end_idx = min(total, cur + max(1, int(batch_size)))
    resampled = bool(sess.get("resampled", False))
    src_fps = float(sess.get("src_fps", fps))
    for idx in range(cur, end_idx):
        f = sorted_frames[idx]
        if resampled:
            tick = int(f)
            t_sec_exact = tick / fps
            src_f = frame_start + t_sec_exact * src_fps
            f_int = int(math.floor(src_f))
            f_sub = max(0.0, min(0.999999, src_f - f_int))
            scene.frame_set(f_int, subframe=f_sub)
            out_frame_num = frame_start + tick
            t_sec = round(t_sec_exact, 4)
        else:
            scene.frame_set(f)
            tick = max(0, f - frame_start)
            out_frame_num = f
            t_sec = round(tick / fps, 4)
        eval_rig = rig_obj.evaluated_get(context.evaluated_depsgraph_get())
        cur_lim = bool(getattr(owner, "rbx_face_limit_enabled", False))
        for _, _, pl in bone_plans:
            if f not in pl["frames"]:
                continue
            bn = pl["bone"]
            if bn not in eval_rig.pose.bones:
                continue
            lx, ly, rz, sx_b, sy_b = _eval_bone_local_delta(eval_rig, bn, pl["use_lookat"])
            mbn = pl["master"]
            if mbn:
                mlx, mly, mrz, msx, msy = _eval_bone_local_delta(eval_rig, mbn, pl["use_lookat"])
                lx += mlx
                ly += mly
                rz += mrz
                sx_b *= msx
                sy_b *= msy
            nx = float(-lx / head_scale)
            ny = float(ly / head_scale)
            if cur_lim:
                nx = max(-lim_x, min(lim_x, nx))
                ny = max(-lim_y, min(lim_y, ny))
            sx_val = round(max(0.15, abs(sx_b)), 4) if inc_scale else 1.0
            sy_val = round(max(0.15, abs(sy_b)), 4) if inc_scale else 1.0
            pl["samples"].append({
                "frame": out_frame_num,
                "tick": tick,
                "time_sec": t_sec,
                "x": round(nx, 4),
                "y": round(ny, 4),
                "rot": round(rz, 4),
                "sx": sx_val,
                "sy": sy_val,
            })

    sess["cursor"] = end_idx
    return end_idx >= total


def _finalize_export_bake_session(sess, compact=False):
    try:
        sess["scene"].frame_set(sess["prev_frame"])
    except Exception:
        pass
    thin_fn = sess["thin_fn"]
    for target_dict, key_name, pl in sess["bone_plans"]:
        samples = pl["samples"]
        target_dict[key_name] = thin_fn(samples) if pl["thin"] else samples
    payload = sess["payload"]
    extra_layers = payload.get("extra_layers")
    if extra_layers:
        payload["extra_keyframes"] = extra_layers[0]["keyframes"]
        payload["extra_transforms"] = extra_layers[0]["transforms"]
    if compact:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(payload, indent=2, ensure_ascii=False)


def build_export_payload_json(context, head, owner, compact=False, target_fps=None):
    sess = _create_export_bake_session(context, head, owner, target_fps=target_fps)
    try:
        while not _step_export_bake_session(context, sess, batch_size=64):
            pass
    except Exception:
        try:
            sess["scene"].frame_set(sess["prev_frame"])
        except Exception:
            pass
        raise
    return _finalize_export_bake_session(sess, compact=compact)


class RBXFA_OT_CopyKeyframesClipboard(bpy.types.Operator):
    bl_idname = "rbxfa.copy_keyframes_clipboard"
    bl_label = "Copy for Studio"
    bl_description = "Bake & copy face animation JSON smoothly to clipboard (paste with Ctrl+V in Roblox Studio)"

    _timer = None
    _sess = None

    def _cleanup(self, context, reset_frame=False):
        scene = context.scene
        if self._timer is not None:
            try:
                context.window_manager.event_timer_remove(self._timer)
            except Exception:
                pass
            self._timer = None
        if reset_frame and self._sess is not None:
            try:
                self._sess["scene"].frame_set(self._sess["prev_frame"])
            except Exception:
                pass
        self._sess = None
        scene.rbx_export_busy = False
        scene.rbx_export_progress = 0.0
        scene.rbx_export_status = ""
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

    def invoke(self, context, event):
        try:
            scene = context.scene
            if getattr(scene, "rbx_export_busy", False):
                return {'CANCELLED'}
            head, owner = face_library.resolve_target_rig(context)
            if head is None or owner is None or not head.get("rbx_face_setup"):
                self.report({'WARNING'}, i18n.t("setup_first", context))
                return {'CANCELLED'}
            self._sess = _create_export_bake_session(context, head, owner)
            total = len(self._sess["sorted_frames"])
            if total <= 12:
                while not _step_export_bake_session(context, self._sess, batch_size=16):
                    pass
                json_str = _finalize_export_bake_session(self._sess, compact=True)
                context.window_manager.clipboard = json_str
                fps = int(getattr(scene.render, "fps", 30))
                ex_cnt = int(getattr(owner, "rbx_extra_layer_count", 1))
                diag_log("ExportClipboard", f"OK head={head.name} fps={fps} bytes={len(json_str)} extraLayers={ex_cnt}")
                self._sess = None
                self.report({'INFO'}, i18n.t("copied_ok", context))
                return {'FINISHED'}

            scene.rbx_export_busy = True
            scene.rbx_export_progress = 0.0
            scene.rbx_export_status = i18n.t("export_baking_step", context, cur=0, total=total, pct=0)
            wm = context.window_manager
            self._timer = wm.event_timer_add(0.01, window=context.window)
            wm.modal_handler_add(self)
            if context.screen:
                for area in context.screen.areas:
                    area.tag_redraw()
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._cleanup(context, reset_frame=True)
            diag_log("ExportClipboard", f"FAIL: {exc}\n{traceback.format_exc()}", level="ERROR")
            self.report({'ERROR'}, f"[KanirFace Export Error] {exc}")
            return {'CANCELLED'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self._cleanup(context, reset_frame=True)
            self.report({'WARNING'}, i18n.t("export_cancelled", context))
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        try:
            sess = self._sess
            if sess is None:
                self._cleanup(context, reset_frame=False)
                return {'CANCELLED'}
            done = _step_export_bake_session(context, sess, batch_size=8)
            total = max(1, len(sess["sorted_frames"]))
            cur = sess["cursor"]
            pct = int(min(100, round((cur / total) * 100.0)))
            scene = context.scene
            scene.rbx_export_progress = float(pct)
            scene.rbx_export_status = i18n.t("export_baking_step", context, cur=cur, total=total, pct=pct)
            if context.screen:
                for area in context.screen.areas:
                    area.tag_redraw()
            if done:
                head = sess["head"]
                owner = sess["owner"]
                json_str = _finalize_export_bake_session(sess, compact=True)
                context.window_manager.clipboard = json_str
                fps = int(getattr(scene.render, "fps", 30))
                ex_cnt = int(getattr(owner, "rbx_extra_layer_count", 1))
                diag_log("ExportClipboard", f"OK head={head.name} fps={fps} bytes={len(json_str)} extraLayers={ex_cnt} frames={total}")
                self._cleanup(context, reset_frame=False)
                self.report({'INFO'}, i18n.t("copied_ok", context))
                return {'FINISHED'}
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self._cleanup(context, reset_frame=True)
            diag_log("ExportClipboard", f"FAIL: {exc}\n{traceback.format_exc()}", level="ERROR")
            self.report({'ERROR'}, f"[KanirFace Export Error] {exc}")
            return {'CANCELLED'}

    def execute(self, context):
        try:
            head, owner = face_library.resolve_target_rig(context)
            if head is None or owner is None or not head.get("rbx_face_setup"):
                self.report({'WARNING'}, i18n.t("setup_first", context))
                return {'CANCELLED'}
            json_str = build_export_payload_json(context, head, owner, compact=True)
            context.window_manager.clipboard = json_str
            fps = int(getattr(context.scene.render, "fps", 30))
            ex_cnt = int(getattr(owner, "rbx_extra_layer_count", 1))
            diag_log("ExportClipboard", f"OK head={head.name} fps={fps} bytes={len(json_str)} extraLayers={ex_cnt}")
            self.report({'INFO'}, i18n.t("copied_ok", context))
            return {'FINISHED'}
        except Exception as exc:
            diag_log("ExportClipboard", f"FAIL: {exc}\n{traceback.format_exc()}", level="ERROR")
            self.report({'ERROR'}, f"[KanirFace Export Error] {exc}")
            return {'CANCELLED'}


class RBXFA_OT_ExportKeyframesJSON(bpy.types.Operator, ExportHelper):
    bl_idname = "rbxfa.export_keyframes_json"
    bl_label = "Save JSON File"
    bl_description = "Save face / eye / mouth keyframes to a JSON file on disk (and copy to clipboard)"

    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    def invoke(self, context, event):
        head, _owner = face_library.resolve_target_rig(context)
        if head:
            safe = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in head.name)
            self.filepath = f"{safe}_face_keyframes.json"
        return super().invoke(context, event)

    def execute(self, context):
        try:
            head, owner = face_library.resolve_target_rig(context)
            if head is None or owner is None or not head.get("rbx_face_setup"):
                self.report({'WARNING'}, i18n.t("setup_first", context))
                return {'CANCELLED'}

            json_str = build_export_payload_json(context, head, owner, compact=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                f.write(json_str)

            context.window_manager.clipboard = json_str
            fps = int(getattr(context.scene.render, "fps", 30))
            ex_cnt = int(getattr(owner, "rbx_extra_layer_count", 1))
            diag_log("ExportJSON", f"OK head={head.name} fps={fps} bytes={len(json_str)} extraLayers={ex_cnt}")
            self.report({'INFO'}, i18n.t("json_saved", context, path=self.filepath))
            return {'FINISHED'}
        except Exception as exc:
            diag_log("ExportJSON", f"FAIL: {exc}\n{traceback.format_exc()}", level="ERROR")
            self.report({'ERROR'}, f"[KanirFace Export Error] {exc}")
            return {'CANCELLED'}


class RBXFA_OT_SetUiTab(bpy.types.Operator):
    bl_idname = "rbxfa.set_ui_tab"
    bl_label = "Switch Page"
    bl_description = "Switch active Kanır RBX Face Animator page"

    tab: StringProperty(default="FACE")

    def execute(self, context):
        context.scene.rbx_ui_tab = self.tab
        return {'FINISHED'}


class RBXFA_OT_BlinkSetFrame(bpy.types.Operator):
    bl_idname = "rbxfa.blink_set_frame"
    bl_label = "Set Blink Frame"
    bl_description = "Set Auto-Blink start or end frame to current timeline frame"

    which: EnumProperty(
        items=[
            ('START', "Start", ""),
            ('END', "End", ""),
            ('IDLE_START', "Idle Start", ""),
            ('IDLE_END', "Idle End", ""),
        ],
        default='START',
    )

    def execute(self, context):
        scene = context.scene
        if self.which == 'START':
            scene.rbx_blink_start_frame = int(scene.frame_current)
            if scene.rbx_blink_end_frame <= scene.rbx_blink_start_frame:
                scene.rbx_blink_end_frame = scene.rbx_blink_start_frame + 60
        elif self.which == 'END':
            scene.rbx_blink_end_frame = int(scene.frame_current)
        elif self.which == 'IDLE_START':
            scene.rbx_idle_use_timeline = False
            scene.rbx_idle_start_frame = int(scene.frame_current)
            if scene.rbx_idle_end_frame <= scene.rbx_idle_start_frame:
                scene.rbx_idle_end_frame = scene.rbx_idle_start_frame + 60
        elif self.which == 'IDLE_END':
            scene.rbx_idle_use_timeline = False
            scene.rbx_idle_end_frame = int(scene.frame_current)
        return {'FINISHED'}


def get_gen_history(owner):
    """Return list of auto-generated Blink / Idle keyframe groups saved on owner."""
    if owner is None:
        return []
    raw = owner.get("rbx_gen_history", "")
    if not raw:
        return []
    try:
        arr = json.loads(raw)
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def _save_gen_history(owner, items):
    if owner is None:
        return
    owner["rbx_gen_history"] = json.dumps(items[-30:])


def append_gen_history(owner, entry):
    items = get_gen_history(owner)
    items.append(entry)
    _save_gen_history(owner, items)


def _remove_gen_entry_keyframes(owner, entry):
    """
    Remove keyframes belonging to a generated Blink/Idle group.
    1) First removes exact recorded frames.
    2) If user shifted keyframes left/right on timeline and exact match found 0 keys,
       falls back to matching blink_slot pairs (slot + restore after dur) or keys inside [start, end]!
    """
    recorded = entry.get("recorded") or {}
    slots_map = entry.get("slots") or {}
    dur_f = int(entry.get("dur", 0))
    f_start = int(entry.get("start", 0))
    f_end = int(entry.get("end", 0))
    kind = entry.get("kind", "BLINK")
    removed = 0

    for data_path, frame_list in recorded.items():
        target_set = set(int(f) for f in frame_list)
        for fc in iter_object_fcurves(owner):
            if fc.data_path != data_path:
                continue
            kps = fc.keyframe_points
            hit_exact = 0
            for i in range(len(kps) - 1, -1, -1):
                if int(round(kps[i].co.x)) in target_set:
                    kps.remove(kps[i])
                    removed += 1
                    hit_exact += 1

            # Fallback if user dragged keyframes in timeline: match blink slot + restore pair (or range for IDLE)
            if hit_exact == 0 and len(kps) > 0:
                slot_set = set(int(s) for s in (slots_map.get(data_path) or []) if int(s) > 0)
                if kind == "BLINK" and slot_set:
                    to_del = set()
                    n_kps = len(kps)
                    for i in range(n_kps):
                        val = int(round(kps[i].co.y))
                        if val in slot_set:
                            to_del.add(i)
                            if dur_f > 0 and i + 1 < n_kps:
                                dx = kps[i + 1].co.x - kps[i].co.x
                                if abs(dx - dur_f) <= 1.5:
                                    to_del.add(i + 1)
                    for i in sorted(to_del, reverse=True):
                        kps.remove(kps[i])
                        removed += 1
                else:
                    for i in range(len(kps) - 1, -1, -1):
                        fx = kps[i].co.x
                        if f_start - 0.25 <= fx <= f_end + 0.25:
                            kps.remove(kps[i])
                            removed += 1
            fc.update()
    return removed


def _eval_prop_at_frame(owner_obj, data_path, frame, fallback_val):
    for fc in iter_object_fcurves(owner_obj):
        if fc.data_path == data_path and len(fc.keyframe_points) > 0:
            return int(round(fc.evaluate(frame)))
    return int(fallback_val)


class RBXFA_OT_GenerateAutoBlink(bpy.types.Operator):
    bl_idname = "rbxfa.generate_auto_blink"
    bl_label = "Generate Auto-Blink"
    bl_description = "Insert automatic natural eye blink keyframes across the chosen frame range"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            self.report({'WARNING'}, i18n.t("setup_first", context))
            return {'CANCELLED'}

        active_mode = head.get("rbx_face_mode", "FULL")
        if active_mode not in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
            self.report({'WARNING'}, i18n.t("blink_need_split", context))
            return {'CANCELLED'}

        dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))
        if dual_eyes:
            b_left = int(scene.rbx_blink_left_slot)
            b_right = int(scene.rbx_blink_right_slot)
            if b_left <= 0 and b_right <= 0:
                self.report({'WARNING'}, i18n.t("blink_pick_slot", context))
                return {'CANCELLED'}
            channels = []
            if b_left > 0:
                channels.append(("rbx_left_eye_index", b_left))
            if b_right > 0:
                channels.append(("rbx_right_eye_index", b_right))
        else:
            b_slot = int(scene.rbx_blink_eye_slot)
            if b_slot <= 0:
                self.report({'WARNING'}, i18n.t("blink_pick_slot", context))
                return {'CANCELLED'}
            channels = [("rbx_eye_index", b_slot)]

        fps = float(scene.render.fps) / float(scene.render.fps_base or 1.0)
        start_f = int(scene.rbx_blink_start_frame)
        end_f = int(scene.rbx_blink_end_frame) if scene.rbx_blink_use_end_frame else int(scene.frame_end)
        if end_f <= start_f:
            end_f = start_f + max(int(fps * 2), 30)

        interval_f = max(4, int(round(scene.rbx_blink_interval_sec * fps)))
        rand_f = max(0, int(round(scene.rbx_blink_random_sec * fps)))
        dur_f = max(1, int(scene.rbx_blink_duration_frames))

        blink_starts = []
        cur = start_f
        while cur + dur_f <= end_f:
            blink_starts.append(cur)
            step = interval_f + (random.randint(-rand_f, rand_f) if rand_f > 0 else 0)
            step = max(dur_f + 3, step)
            cur += step

        recorded = {}
        orig_frame = scene.frame_current
        try:
            for data_path, blink_slot in channels:
                cur_fallback = int(getattr(owner, data_path, 0))
                plan_pairs = []
                for bf in blink_starts:
                    restore_val = _eval_prop_at_frame(owner, data_path, bf, cur_fallback)
                    plan_pairs.append((bf, restore_val))

                frames_written = []
                for bf, restore_val in plan_pairs:
                    setattr(owner, data_path, blink_slot)
                    insert_prop_keyframe(owner, data_path, bf, 'CONSTANT')
                    frames_written.append(bf)

                    rf = bf + dur_f
                    setattr(owner, data_path, restore_val)
                    insert_prop_keyframe(owner, data_path, rf, 'CONSTANT')
                    frames_written.append(rf)
                recorded[data_path] = frames_written

            # Hide pupils during blinks in Hybrid / Pupil Eye mode (switches layer 2 -> 1 -> 2, 1:1 Studio export!)
            if getattr(scene, "rbx_blink_hide_pupil", True) and active_mode in ('HYBRID', 'PUPIL_EYE'):
                sw_prop = "rbx_face_layer_switch"
                sw_fallback = int(getattr(owner, sw_prop, 2 if active_mode == 'PUPIL_EYE' else 1))
                sw_frames = []
                for bf in blink_starts:
                    sw_at_bf = int(_eval_prop_at_frame(owner, sw_prop, bf, sw_fallback))
                    if sw_at_bf == 2:
                        setattr(owner, sw_prop, 1)
                        insert_prop_keyframe(owner, sw_prop, bf, 'CONSTANT')
                        sw_frames.append(bf)

                        rf = bf + dur_f
                        setattr(owner, sw_prop, 2)
                        insert_prop_keyframe(owner, sw_prop, rf, 'CONSTANT')
                        sw_frames.append(rf)
                if sw_frames:
                    recorded[sw_prop] = sw_frames
        finally:
            scene.frame_set(orig_frame)

        owner["rbx_last_blink_meta"] = json.dumps(recorded)
        slots_map = {dp: [int(bs)] for dp, bs in channels}
        preview_slot = int(channels[0][1]) if channels else 0
        append_gen_history(owner, {
            "id": f"blk_{int(time.time() * 1000)}",
            "kind": "BLINK",
            "start": start_f,
            "end": end_f,
            "count": len(blink_starts),
            "dur": dur_f,
            "preview_slot": preview_slot,
            "preview_lib": "EYE",
            "recorded": recorded,
            "slots": slots_map,
        })
        head.update_tag()
        owner.update_tag()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        self.report({'INFO'}, i18n.t("blink_ok", context, count=len(blink_starts), start=start_f, end=end_f))
        return {'FINISHED'}


class RBXFA_OT_UndoAutoBlink(bpy.types.Operator):
    bl_idname = "rbxfa.undo_auto_blink"
    bl_label = "Undo Last Auto-Blink"
    bl_description = "Remove keyframes created by the last Auto-Blink generation (works even if keyframes were shifted)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            return {'CANCELLED'}

        hist = get_gen_history(owner)
        last_idx = -1
        for i in range(len(hist) - 1, -1, -1):
            if hist[i].get("kind") == "BLINK":
                last_idx = i
                break

        removed = 0
        if last_idx >= 0:
            entry = hist.pop(last_idx)
            removed = _remove_gen_entry_keyframes(owner, entry)
            _save_gen_history(owner, hist)
            if "rbx_last_blink_meta" in owner:
                del owner["rbx_last_blink_meta"]
        else:
            raw = owner.get("rbx_last_blink_meta", "")
            if not raw:
                self.report({'WARNING'}, i18n.t("blink_undo_none", context))
                return {'CANCELLED'}
            try:
                recorded = json.loads(raw)
            except Exception:
                self.report({'WARNING'}, i18n.t("blink_undo_none", context))
                return {'CANCELLED'}
            removed = _remove_gen_entry_keyframes(owner, {"kind": "BLINK", "recorded": recorded})
            del owner["rbx_last_blink_meta"]

        head.update_tag()
        owner.update_tag()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        self.report({'INFO'}, i18n.t("blink_undo_ok", context, count=removed))
        return {'FINISHED'}


class RBXFA_OT_DeleteGenHistoryItem(bpy.types.Operator):
    """Delete keyframes belonging to a specific Auto-Blink or Idle Loop history entry."""
    bl_idname = "rbxfa.delete_gen_history_item"
    bl_label = "Delete Generated Group"
    bl_description = "Remove keyframes from this Auto-Blink / Idle Loop group (works even if shifted on timeline)"
    bl_options = {'REGISTER', 'UNDO'}

    entry_id: StringProperty(default="")

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            return {'CANCELLED'}
        hist = get_gen_history(owner)
        idx = next((i for i, it in enumerate(hist) if it.get("id") == self.entry_id), -1)
        if idx < 0:
            return {'CANCELLED'}
        entry = hist.pop(idx)
        removed = _remove_gen_entry_keyframes(owner, entry)
        _save_gen_history(owner, hist)
        head.update_tag()
        owner.update_tag()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        self.report({'INFO'}, i18n.t("blink_undo_ok", context, count=removed))
        return {'FINISHED'}


class RBXFA_OT_JumpGenHistoryItem(bpy.types.Operator):
    """Jump playhead to the start frame of a generated Auto-Blink / Idle Loop group."""
    bl_idname = "rbxfa.jump_gen_history_item"
    bl_label = "Jump to Frame"
    bl_description = "Jump timeline to the start frame of this generated group"

    frame: IntProperty(default=1)

    def execute(self, context):
        context.scene.frame_set(int(self.frame))
        return {'FINISHED'}


_BRIDGE_PROC = None
_BRIDGE_LOG_LINES = deque(maxlen=30)
_BRIDGE_LOG_LOCK = threading.Lock()
_BRIDGE_LAST_STATE = False
_BRIDGE_LAST_CHECK = 0.0
_BRIDGE_PROBING = False


def _tag_view3d_redraw():
    try:
        wm = getattr(bpy.context, "window_manager", None)
        if wm:
            for win in wm.windows:
                for area in win.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()
    except Exception:
        pass
    return None


def _append_bridge_log(line):
    text = (line or "").rstrip("\r\n")
    if not text:
        return
    with _BRIDGE_LOG_LOCK:
        _BRIDGE_LOG_LINES.append(text)
    try:
        if not bpy.app.timers.is_registered(_tag_view3d_redraw):
            bpy.app.timers.register(_tag_view3d_redraw, first_interval=0.05)
    except Exception:
        pass


def get_bridge_log_lines(limit=12):
    with _BRIDGE_LOG_LOCK:
        lines = list(_BRIDGE_LOG_LINES)
    return lines[-limit:] if limit else lines


def _bridge_stdout_reader(proc):
    try:
        if proc.stdout:
            for line in iter(proc.stdout.readline, ""):
                _append_bridge_log(line)
    except Exception:
        pass


def _probe_bridge_socket():
    try:
        with socket.create_connection(("127.0.0.1", 28765), timeout=0.12):
            return True
    except OSError:
        return False


def _bg_probe_bridge():
    global _BRIDGE_LAST_STATE, _BRIDGE_LAST_CHECK, _BRIDGE_PROBING
    try:
        res = _probe_bridge_socket()
        changed = (res != _BRIDGE_LAST_STATE)
        _BRIDGE_LAST_STATE = res
        _BRIDGE_LAST_CHECK = time.monotonic()
        if changed:
            try:
                if not bpy.app.timers.is_registered(_tag_view3d_redraw):
                    bpy.app.timers.register(_tag_view3d_redraw, first_interval=0.05)
            except Exception:
                pass
    finally:
        _BRIDGE_PROBING = False


def is_png_bridge_running(force_probe=False):
    global _BRIDGE_PROC, _BRIDGE_LAST_STATE, _BRIDGE_LAST_CHECK, _BRIDGE_PROBING
    if _BRIDGE_PROC is not None and _BRIDGE_PROC.poll() is None:
        _BRIDGE_LAST_STATE = True
        return True
    if force_probe:
        _BRIDGE_LAST_STATE = _probe_bridge_socket()
        _BRIDGE_LAST_CHECK = time.monotonic()
        return _BRIDGE_LAST_STATE
    now = time.monotonic()
    if (now - _BRIDGE_LAST_CHECK) > 3.0 and not _BRIDGE_PROBING:
        _BRIDGE_PROBING = True
        threading.Thread(target=_bg_probe_bridge, daemon=True).start()
    return _BRIDGE_LAST_STATE


class RBXFA_OT_ClearBridgeLog(bpy.types.Operator):
    bl_idname = "rbxfa.clear_bridge_log"
    bl_label = "Clear Log"
    bl_description = "Clear the embedded PNG Bridge console log"

    def execute(self, context):
        with _BRIDGE_LOG_LOCK:
            _BRIDGE_LOG_LINES.clear()
        return {'FINISHED'}


class RBXFA_OT_TogglePngBridge(bpy.types.Operator):
    bl_idname = "rbxfa.toggle_png_bridge"
    bl_label = "Start / Stop PNG Bridge"
    bl_description = "Launch or stop the local Roblox Studio Facepack PNG Exporter Bridge (127.0.0.1:28765)"

    def execute(self, context):
        global _BRIDGE_PROC, _BRIDGE_LAST_STATE, _BRIDGE_LAST_CHECK
        if _BRIDGE_PROC is not None and _BRIDGE_PROC.poll() is None:
            try:
                _BRIDGE_PROC.terminate()
                _BRIDGE_PROC.wait(timeout=1.5)
            except Exception:
                pass
            _BRIDGE_PROC = None
            _BRIDGE_LAST_STATE = False
            _BRIDGE_LAST_CHECK = time.monotonic()
            _append_bridge_log("[Bridge] Stopped.")
            self.report({'INFO'}, i18n.t("bridge_stopped", context))
            return {'FINISHED'}

        if is_png_bridge_running(force_probe=True):
            # Bridge is running from an earlier session/reload — stop it cleanly via localhost /shutdown
            stopped = False
            try:
                import urllib.request
                with urllib.request.urlopen("http://127.0.0.1:28765/shutdown", timeout=1.2):
                    stopped = True
            except Exception:
                pass
            if not stopped and sys.platform == "win32":
                try:
                    kwargs_k = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
                    subprocess.run(
                        [
                            "powershell", "-NoProfile", "-Command",
                            "Get-NetTCPConnection -LocalPort 28765 -State Listen -ErrorAction SilentlyContinue | "
                            "ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
                        ],
                        timeout=3, **kwargs_k
                    )
                    stopped = True
                except Exception:
                    pass
            _BRIDGE_PROC = None
            _BRIDGE_LAST_STATE = False
            _BRIDGE_LAST_CHECK = time.monotonic()
            _append_bridge_log("[Bridge] Stopped (port 28765 closed).")
            self.report({'INFO'}, i18n.t("bridge_stopped", context))
            return {'FINISHED'}

        addon_dir = os.path.dirname(os.path.abspath(__file__))
        script_path = os.path.join(addon_dir, "face_downloader.py")
        if not os.path.isfile(script_path):
            fallback = os.path.abspath(os.path.join(addon_dir, "..", "..", "roblox_studio_plugin", "face_downloader.py"))
            if os.path.isfile(fallback):
                script_path = fallback
            else:
                self.report({'ERROR'}, i18n.t("bridge_missing", context))
                return {'CANCELLED'}

        with _BRIDGE_LOG_LOCK:
            _BRIDGE_LOG_LINES.clear()

        kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        _BRIDGE_PROC = subprocess.Popen([sys.executable, "-u", script_path], **kwargs)
        _BRIDGE_LAST_STATE = True
        _BRIDGE_LAST_CHECK = time.monotonic()
        threading.Thread(target=_bridge_stdout_reader, args=(_BRIDGE_PROC,), daemon=True).start()
        self.report({'INFO'}, i18n.t("bridge_started", context))
        return {'FINISHED'}


# =============================================================================
# EXPRESSION PRESETS CATALOG & SHAREABLE CODE OPERATORS
# =============================================================================

_PRESET_CATALOG_CACHE = []


class RBXFA_OT_SavePreset(bpy.types.Operator):
    bl_idname = "rbxfa.save_preset"
    bl_label = "Save Expression Preset"
    bl_description = "Save current face/eye/pupil/mouth/extra expression & bone poses into the Preset Catalog with thumbnail"
    bl_options = {'REGISTER', 'UNDO'}

    preset_name: StringProperty(name="Preset Name", default="My Expression")
    catalog_name: StringProperty(name="Catalog (Optional)", default="")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "preset_name", text=i18n.t("preset_name_lbl", context))
        layout.prop(self, "catalog_name", text=i18n.t("preset_cat_lbl", context))

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            self.report({'WARNING'}, i18n.t("err_setup_first_btn", context))
            return {'CANCELLED'}
        pdict = presets.capture_preset_from_rig(context, head, owner, self.preset_name, self.catalog_name)
        jpath, _ppath = presets.save_preset_file(pdict, context=context)
        self.report({'INFO'}, i18n.t("preset_saved_ok", context, name=pdict["name"]))
        return {'FINISHED'}


class RBXFA_OT_ApplyPreset(bpy.types.Operator):
    bl_idname = "rbxfa.apply_preset"
    bl_label = "Apply Expression Preset"
    bl_description = "Apply this saved expression preset (1-click, auto-keys if Auto-Key is ON)"
    bl_options = {'REGISTER', 'UNDO'}

    json_path: StringProperty(default="")
    apply_transforms: BoolProperty(default=True)

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            self.report({'WARNING'}, i18n.t("err_setup_first_btn", context))
            return {'CANCELLED'}
        if not self.json_path or not os.path.isfile(self.json_path):
            self.report({'ERROR'}, "Preset file not found")
            return {'CANCELLED'}
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            applied, missing = presets.apply_preset_to_rig(
                context, head, owner, raw, apply_transforms=self.apply_transforms, keyframe_if_autokey=True
            )
            if missing:
                self.report({'WARNING'}, i18n.t("preset_applied_warn", context, count=applied, miss=", ".join(missing[:3])))
            else:
                self.report({'INFO'}, i18n.t("preset_applied_ok", context, name=raw.get("name", "Preset")))
        except Exception as ex:
            self.report({'ERROR'}, f"Preset error: {ex}")
            return {'CANCELLED'}
        if context.view_layer:
            context.view_layer.update()
        return {'FINISHED'}


class RBXFA_OT_CopyPresetCode(bpy.types.Operator):
    bl_idname = "rbxfa.copy_preset_code"
    bl_label = "Copy Preset Code"
    bl_description = "Copy portable KANIR_PRESET_V1:... code to clipboard to share across PCs"

    json_path: StringProperty(default="")

    def execute(self, context):
        if not self.json_path or not os.path.isfile(self.json_path):
            self.report({'ERROR'}, "Preset file not found")
            return {'CANCELLED'}
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            code = presets.encode_preset_code(raw)
            context.window_manager.clipboard = code
            self.report({'INFO'}, i18n.t("preset_code_copied", context, name=raw.get("name", "Preset"), chars=len(code)))
        except Exception as ex:
            self.report({'ERROR'}, f"Encode error: {ex}")
            return {'CANCELLED'}
        return {'FINISHED'}


class RBXFA_OT_ImportPresetCode(bpy.types.Operator):
    bl_idname = "rbxfa.import_preset_code"
    bl_label = "Import Preset Code"
    bl_description = "Import a shared KANIR_PRESET_V1:... code (or JSON) from clipboard into your Preset Catalog"
    bl_options = {'REGISTER', 'UNDO'}

    code_text: StringProperty(name="Preset Code", default="")
    apply_now: BoolProperty(name="Apply Immediately", default=True)

    def invoke(self, context, event):
        clip = (context.window_manager.clipboard or "").strip()
        if clip.startswith("KANIR_PRESET_V") or clip.startswith("{"):
            self.code_text = clip
        else:
            self.code_text = ""
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        layout = self.layout
        layout.label(text=i18n.t("preset_import_hint", context), icon='PASTEDOWN')
        layout.prop(self, "code_text", text="")
        layout.prop(self, "apply_now", text=i18n.t("preset_apply_now", context))

    def execute(self, context):
        raw_txt = (self.code_text or context.window_manager.clipboard or "").strip()
        if not raw_txt:
            self.report({'WARNING'}, i18n.t("preset_code_empty", context))
            return {'CANCELLED'}
        try:
            pdict = presets.decode_preset_code(raw_txt)
            presets.save_preset_file(pdict, context=context)
            if self.apply_now:
                head, owner = face_library.resolve_target_rig(context)
                if head and owner and head.get("rbx_face_setup"):
                    presets.apply_preset_to_rig(context, head, owner, pdict, apply_transforms=True, keyframe_if_autokey=True)
            self.report({'INFO'}, i18n.t("preset_imported_ok", context, name=pdict["name"]))
        except Exception as ex:
            self.report({'ERROR'}, i18n.t("preset_import_err", context, err=str(ex)))
            return {'CANCELLED'}
        return {'FINISHED'}


class RBXFA_OT_DeletePreset(bpy.types.Operator):
    bl_idname = "rbxfa.delete_preset"
    bl_label = "Delete Preset"
    bl_description = "Delete this saved expression preset"
    bl_options = {'REGISTER', 'UNDO'}

    json_path: StringProperty(default="")

    def execute(self, context):
        if self.json_path:
            presets.delete_preset_file(self.json_path)
            self.report({'INFO'}, i18n.t("preset_deleted_ok", context))
        return {'FINISHED'}


class RBXFA_OT_OpenPresetCatalog(bpy.types.Operator):
    bl_idname = "rbxfa.open_preset_catalog"
    bl_label = "Expression Preset Catalog"
    bl_description = "Open the visual Expression Presets catalog (1-click apply, save, share codes)"

    search: StringProperty(name="Search", default="")
    active_catalog: StringProperty(name="Catalog", default="__ALL__")

    def invoke(self, context, event):
        global _PRESET_CATALOG_CACHE
        _PRESET_CATALOG_CACHE = presets.scan_presets(context)
        bg_mode, bg_col = face_library.get_thumb_bg_settings(context)
        for p in _PRESET_CATALOG_CACHE:
            if p.get("thumb_path"):
                face_library.ensure_preview_icon(f"preset::{p['thumb_path']}", p["thumb_path"], bg_mode, bg_col)
        return context.window_manager.invoke_popup(self, width=540)

    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        tr = lambda k, **kw: i18n.t(k, context, **kw)

        hdr = layout.row(align=True)
        hdr.label(text=tr("preset_catalog_title"), icon='PRESET')
        hdr.operator("rbxfa.save_preset", text=tr("preset_save_btn"), icon='ADD')
        hdr.operator("rbxfa.import_preset_code", text=tr("preset_import_btn"), icon='PASTEDOWN')
        op_of = hdr.operator("rbxfa.open_folder", text="", icon='FILE_FOLDER')
        op_of.kind = 'PRESET'

        # Search + Catalog filter bar
        srow = layout.row(align=True)
        srow.prop(self, "search", text="", icon='VIEWZOOM')

        cats = sorted({p["catalog"] for p in _PRESET_CATALOG_CACHE if p.get("catalog")})
        if cats:
            crow = layout.row(align=True)
            for cid, clbl in [("__ALL__", tr("cat_all")), ("", tr("cat_root"))] + [(c, c) for c in cats]:
                op_c = crow.operator("rbxfa.open_preset_catalog", text=clbl, depress=(self.active_catalog == cid))
                op_c.active_catalog = cid
                op_c.search = self.search

        q = self.search.strip().lower()
        filtered = []
        for p in _PRESET_CATALOG_CACHE:
            if self.active_catalog != "__ALL__" and p.get("catalog", "") != self.active_catalog:
                continue
            if q and q not in p["name"].lower() and q not in p.get("catalog", "").lower():
                continue
            filtered.append(p)

        if not filtered:
            box = layout.box()
            box.label(text=tr("preset_empty_hint"), icon='INFO')
            return

        bg_mode, bg_col = face_library.get_thumb_bg_settings(context)
        grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=False, align=False)
        for p in filtered:
            card = grid.box()
            col = card.column(align=True)
            icon_id = 0
            if p.get("thumb_path"):
                icon_id = face_library.ensure_preview_icon(f"preset::{p['thumb_path']}", p["thumb_path"], bg_mode, bg_col)
            if icon_id:
                col.template_icon(icon_value=icon_id, scale=5.0)
            else:
                col.label(text="", icon='PRESET')
            col.label(text=p["name"][:20])
            if p.get("catalog"):
                col.label(text=p["catalog"], icon='FILE_FOLDER')
            brow = col.row(align=True)
            op_ap = brow.operator("rbxfa.apply_preset", text=tr("preset_apply_btn"), icon='CHECKMARK')
            op_ap.json_path = p["json_path"]
            op_cp = brow.operator("rbxfa.copy_preset_code", text="", icon='COPYDOWN')
            op_cp.json_path = p["json_path"]
            op_dl = brow.operator("rbxfa.delete_preset", text="", icon='TRASH')
            op_dl.json_path = p["json_path"]


class RBXFA_OT_ModifyExtraLayers(bpy.types.Operator):
    bl_idname = "rbxfa.modify_extra_layers"
    bl_label = "Add/Remove Extra FX Layer"
    bl_description = "Add or remove a Pro Extra / FX layer (up to 8 independent overlay layers)"
    bl_options = {'REGISTER', 'UNDO'}

    delta: IntProperty(default=1)

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        cur = max(1, min(shader_setup.MAX_EXTRA_LAYERS, int(getattr(owner, "rbx_extra_layer_count", 1))))
        new_cnt = max(1, min(shader_setup.MAX_EXTRA_LAYERS, cur + int(self.delta)))
        if new_cnt == cur:
            return {'CANCELLED'}
        owner.rbx_extra_layer_count = new_cnt
        mode = head.get("rbx_face_mode", getattr(context.scene, "rbx_face_setup_mode", 'HYBRID'))
        disp = head.get("rbx_face_display_mode", getattr(context.scene, "rbx_face_display_mode", 'PLANE'))
        dual = bool(getattr(owner, "rbx_face_dual_eyes", False)) and not bool(getattr(owner, "rbx_face_pupil_enabled", False))
        shader_setup.setup_head_face_shader(
            head, owner, mode=mode, keep_rig=True, context=context, display_mode=disp, dual_eyes=dual,
        )
        head.update_tag()
        owner.update_tag()
        self.report({'INFO'}, f"Extra / FX Layers: {new_cnt}")
        return {'FINISHED'}


class RBXFA_OT_SetLookAtInfluence(bpy.types.Operator):
    bl_idname = "rbxfa.set_lookat_influence"
    bl_label = "Set 3D Look-At Influence"
    bl_description = "Set 3D Look-At Influence (0 = Free Manual, 1 = Target Lock) and auto-keyframe as CONSTANT when Auto-Key is ON"
    bl_options = {'REGISTER', 'UNDO'}

    value: bpy.props.FloatProperty(name="Value", default=1.0, min=0.0, max=1.0)

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        owner.rbx_lookat_influence = float(self.value)
        return {'FINISHED'}


class RBXFA_OT_SelectLookAtTarget(bpy.types.Operator):
    bl_idname = "rbxfa.select_lookat_target"
    bl_label = "Select 3D Look-At Target"
    bl_description = "Select the 3D Look-At Target bone (LookAt_Target) in Pose Mode alongside your character rigs"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        if not bool(getattr(owner, "rbx_lookat_enabled", False)):
            owner.rbx_lookat_enabled = True
        target = shader_setup.sync_lookat_rig(head, owner, context=context)
        if target is None:
            return {'CANCELLED'}

        target.hide_viewport = False
        vl = context.view_layer

        if target.type == 'ARMATURE' and shader_setup.LOOKAT_TARGET_BONE in target.data.bones:
            cur_active = context.active_object
            in_pose = bool(cur_active and cur_active.mode == 'POSE')
            objs_in_mode = list(getattr(context, "objects_in_mode", []) or [])

            if in_pose and target in objs_in_mode:
                # Already in Multi-Object Pose Mode with target included: zero mode switch!
                pass
            else:
                # Keep existing selected Armatures (Body + FaceRig) AND add target, then enter Pose Mode!
                keep_arms = [o for o in vl.objects if o.type == 'ARMATURE' and (o.select_get() or o in objs_in_mode)]
                if owner.type == 'ARMATURE' and owner not in keep_arms:
                    keep_arms.append(owner)
                rig_obj = face_library.get_face_rig_object(head)
                if rig_obj is not None and rig_obj.type == 'ARMATURE' and rig_obj not in keep_arms:
                    keep_arms.append(rig_obj)
                if target not in keep_arms:
                    keep_arms.append(target)

                if cur_active and cur_active.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                bpy.ops.object.select_all(action='DESELECT')
                for a in keep_arms:
                    if not a.hide_viewport:
                        a.select_set(True)
                target.select_set(True)
                vl.objects.active = target
                bpy.ops.object.mode_set(mode='POSE')

            # Deselect other pose bones across all pose-mode armatures and select LookAt_Target
            try:
                bpy.ops.pose.select_all(action='DESELECT')
            except Exception:
                pass
            vl.objects.active = target
            pb = target.pose.bones.get(shader_setup.LOOKAT_TARGET_BONE)
            if pb is not None:
                try:
                    pb.select = True
                except Exception:
                    pass
                try:
                    pb.bone.select = True
                    pb.bone.select_head = True
                    pb.bone.select_tail = True
                except Exception:
                    pass
                target.data.bones.active = pb.bone
            return {'FINISHED'}

        # Legacy Empty fallback
        if context.active_object and context.active_object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        target.select_set(True)
        vl.objects.active = target
        return {'FINISHED'}


class RBXFA_OT_SnapLookAtToCamera(bpy.types.Operator):
    bl_idname = "rbxfa.snap_lookat_to_camera"
    bl_label = "Lock Look-At to Camera"
    bl_description = "Lock the 3D Look-At Target live to the active Scene Camera (COPY_LOCATION constraint + CONSTANT keyframe)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        cam = context.scene.camera
        if cam is None:
            cam = next((o for o in context.scene.objects if o.type == 'CAMERA'), None)
        if cam is None:
            self.report({'WARNING'}, i18n.t("lookat_no_cam", context))
            return {'CANCELLED'}
        if not bool(getattr(owner, "rbx_lookat_enabled", False)):
            owner.rbx_lookat_enabled = True
        target = shader_setup.sync_lookat_rig(head, owner, context=context)
        if target is None:
            return {'CANCELLED'}

        frame = context.scene.frame_current
        if target.type == 'ARMATURE' and shader_setup.LOOKAT_TARGET_BONE in target.pose.bones:
            pb = target.pose.bones[shader_setup.LOOKAT_TARGET_BONE]
            con = pb.constraints.get(shader_setup.LOOKAT_CAMLOCK_NAME)
            if con is None:
                con = pb.constraints.new('COPY_LOCATION')
                con.name = shader_setup.LOOKAT_CAMLOCK_NAME
            con.target = cam
            con.use_x = True
            con.use_y = True
            con.use_z = True
            con.use_offset = False
            con.owner_space = 'WORLD'
            con.target_space = 'WORLD'
            con.mute = False

            dp = f'pose.bones["{shader_setup.LOOKAT_TARGET_BONE}"].constraints["{shader_setup.LOOKAT_CAMLOCK_NAME}"].influence'
            # Preserve all earlier LookAt animation before `frame` by anchoring 0.0 at frame_start if no prior keyframe exists!
            has_prior_kf = False
            for fc in iter_object_fcurves(target):
                if fc.data_path == dp:
                    if any(kp.co.x < frame - 0.5 for kp in fc.keyframe_points):
                        has_prior_kf = True
                    break
            if not has_prior_kf and frame > context.scene.frame_start:
                con.influence = 0.0
                insert_prop_keyframe(target, dp, context.scene.frame_start, 'CONSTANT')

            con.influence = 1.0
            insert_prop_keyframe(target, dp, frame, 'CONSTANT')
            set_fcurve_keyframe_interp(target, dp, frame=None, interpolation='CONSTANT')
        else:
            target.location = cam.matrix_world.translation.copy()

        target.update_tag()
        rig_obj = face_library.get_face_rig_object(head)
        if rig_obj is not None:
            rig_obj.update_tag()
        context.view_layer.update()
        self.report({'INFO'}, i18n.t("lookat_cam_ok", context))
        return {'FINISHED'}


class RBXFA_OT_UnlockLookAtCamera(bpy.types.Operator):
    bl_idname = "rbxfa.unlock_lookat_camera"
    bl_label = "Unlock Look-At from Camera"
    bl_description = "Unlock 3D Look-At Target from Camera cleanly at current frame (bakes camera position + keyframes unlock so zero jump occurs)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        target = shader_setup.get_lookat_target_object(head)
        if target is None or target.type != 'ARMATURE' or shader_setup.LOOKAT_TARGET_BONE not in target.pose.bones:
            return {'CANCELLED'}

        frame = context.scene.frame_current
        pb = target.pose.bones[shader_setup.LOOKAT_TARGET_BONE]
        con = pb.constraints.get(shader_setup.LOOKAT_CAMLOCK_NAME)
        # Bake current evaluated world position into pb.location BEFORE unlocking so there is ZERO teleport!
        context.view_layer.update()
        deps = context.evaluated_depsgraph_get()
        etgt = target.evaluated_get(deps)
        epb = etgt.pose.bones[shader_setup.LOOKAT_TARGET_BONE]
        world_pos = (etgt.matrix_world @ epb.head).copy()
        local_in_arm = target.matrix_world.inverted() @ world_pos
        pb.location = pb.bone.matrix_local.inverted() @ local_in_arm
        try:
            pb.keyframe_insert(data_path="location", frame=frame)
            set_fcurve_keyframe_interp(
                target,
                f'pose.bones["{shader_setup.LOOKAT_TARGET_BONE}"].location',
                frame=frame,
                interpolation='CONSTANT',
            )
        except Exception:
            pass

        if con is not None:
            con.influence = 0.0
            dp = f'pose.bones["{shader_setup.LOOKAT_TARGET_BONE}"].constraints["{shader_setup.LOOKAT_CAMLOCK_NAME}"].influence'
            insert_prop_keyframe(target, dp, frame, 'CONSTANT')
            set_fcurve_keyframe_interp(target, dp, frame=None, interpolation='CONSTANT')

        target.update_tag()
        rig_obj = face_library.get_face_rig_object(head)
        if rig_obj is not None:
            rig_obj.update_tag()
        context.view_layer.update()
        self.report({'INFO'}, i18n.t("lookat_cam_unlock_ok", context))
        return {'FINISHED'}


class RBXFA_OT_BakeLookAtPose(bpy.types.Operator):
    bl_idname = "rbxfa.bake_lookat_pose"
    bl_label = "Bake Look-At Pose to Keyframe"
    bl_description = "Copy the current 3D Look-At eye/pupil pose into keyframed bone locations so disabling Look-At causes zero jump"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            return {'CANCELLED'}
        rig_obj = face_library.get_face_rig_object(head)
        if rig_obj is None or rig_obj.type != 'ARMATURE':
            return {'CANCELLED'}

        frame = context.scene.frame_current
        baked = hold_lookat_pose_on_bones(owner, head, context, insert_kf=True, frame=frame, record_auto_bake=True)
        rig_obj.update_tag()
        context.view_layer.update()
        self.report({'INFO'}, i18n.t("lookat_bake_ok", context, frame=frame, bones=", ".join(baked)))
        return {'FINISHED'}


class RBXFA_OT_IdleModifySteps(bpy.types.Operator):
    bl_idname = "rbxfa.idle_modify_steps"
    bl_label = "Modify Idle Sequence Steps"
    bl_description = "Add or remove a step in the custom Eye or Mouth Idle Face Loop sequence"
    bl_options = {'REGISTER', 'UNDO'}

    channel: EnumProperty(items=[('EYE', "Eye", ""), ('MOUTH', "Mouth", "")], default='EYE')
    action: EnumProperty(items=[('ADD', "Add", ""), ('REMOVE', "Remove", "")], default='ADD')
    index: IntProperty(default=-1)

    def execute(self, context):
        scene = context.scene
        col = scene.rbx_idle_eye_steps if self.channel == 'EYE' else scene.rbx_idle_mouth_steps
        order_prop = "rbx_idle_eye_order" if self.channel == 'EYE' else "rbx_idle_mouth_order"
        if self.action == 'ADD':
            item = col.add()
            head, owner = face_library.resolve_target_rig(context)
            cur_slot = int(getattr(owner, "rbx_eye_index" if self.channel == 'EYE' else "rbx_mouth_index", 1)) if owner else 1
            item.slot = max(0, cur_slot)
            item.hold_frames = 18
            # Auto-append new step number to order string if order was empty or default
            cur_ord = (getattr(scene, order_prop, "") or "").strip()
            nums = [n for n in cur_ord.replace(",", " ").split() if n.isdigit()]
            if not nums or len(nums) == len(col) - 1:
                nums.append(str(len(col)))
                setattr(scene, order_prop, " ".join(nums))
        else:
            idx = self.index if 0 <= self.index < len(col) else (len(col) - 1)
            if 0 <= idx < len(col):
                col.remove(idx)
        return {'FINISHED'}


def _parse_idle_order(order_str, max_step):
    """Parse '1 3 2' or '1,3,2' into 0-based indices valid for [0..max_step-1]."""
    if max_step <= 0:
        return []
    tokens = (order_str or "").replace(",", " ").replace(";", " ").split()
    out = []
    for tok in tokens:
        if tok.isdigit():
            n = int(tok)
            if 1 <= n <= max_step:
                out.append(n - 1)
    if not out:
        out = list(range(max_step))
    return out


class RBXFA_OT_GenerateIdleLoop(bpy.types.Operator):
    bl_idname = "rbxfa.generate_idle_loop"
    bl_label = "Generate Idle Loop Keyframes"
    bl_description = "Generate Constant slot keyframes following your custom Eye & Mouth step order (e.g. 1 3 2)"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None or not head.get("rbx_face_setup"):
            self.report({'WARNING'}, i18n.t("err_target_missing", context))
            return {'CANCELLED'}
        scene = context.scene
        f_start = int(scene.frame_start if scene.rbx_idle_use_timeline else scene.rbx_idle_start_frame)
        f_end = int(scene.frame_end if scene.rbx_idle_use_timeline else scene.rbx_idle_end_frame)
        if f_end <= f_start:
            f_end = f_start + 30
        loop_fill = bool(scene.rbx_idle_loop_fill)

        total_keys = 0
        prev_eye = int(getattr(owner, "rbx_eye_index", 0))
        prev_mouth = int(getattr(owner, "rbx_mouth_index", 0))
        recorded = {}
        slots_map = {}
        preview_slot = 0
        preview_lib = "EYE"

        def _write_seq(steps_col, order_str, prop_name, lib_k):
            nonlocal total_keys, preview_slot, preview_lib
            order = _parse_idle_order(order_str, len(steps_col))
            if not order:
                return
            cur_f = f_start
            oi = 0
            frames_w = []
            slots_w = []
            while cur_f <= f_end:
                st = steps_col[order[oi]]
                sl = int(st.slot)
                setattr(owner, prop_name, sl)
                insert_prop_keyframe(owner, prop_name, cur_f, 'CONSTANT')
                frames_w.append(cur_f)
                if sl > 0:
                    slots_w.append(sl)
                    if preview_slot == 0:
                        preview_slot = sl
                        preview_lib = lib_k
                total_keys += 1
                cur_f += max(1, int(st.hold_frames))
                oi += 1
                if oi >= len(order):
                    if not loop_fill:
                        break
                    oi = 0
            if frames_w:
                recorded[prop_name] = frames_w
                slots_map[prop_name] = list(set(slots_w))

        if scene.rbx_idle_apply_eye and len(scene.rbx_idle_eye_steps) > 0:
            _write_seq(scene.rbx_idle_eye_steps, scene.rbx_idle_eye_order, "rbx_eye_index", "EYE")
        if scene.rbx_idle_apply_mouth and len(scene.rbx_idle_mouth_steps) > 0:
            _write_seq(scene.rbx_idle_mouth_steps, scene.rbx_idle_mouth_order, "rbx_mouth_index", "MOUTH")

        if total_keys == 0:
            owner.rbx_eye_index = prev_eye
            owner.rbx_mouth_index = prev_mouth
            self.report({'WARNING'}, i18n.t("idle_gen_empty", context))
            return {'CANCELLED'}

        append_gen_history(owner, {
            "id": f"idl_{int(time.time() * 1000)}",
            "kind": "IDLE",
            "start": f_start,
            "end": f_end,
            "count": total_keys,
            "dur": 0,
            "preview_slot": preview_slot,
            "preview_lib": preview_lib,
            "recorded": recorded,
            "slots": slots_map,
        })
        enforce_constant_slot_keyframes(owner)
        scene.frame_set(scene.frame_current)
        self.report({'INFO'}, i18n.t("idle_gen_ok", context, keys=total_keys, s=f_start, e=f_end))
        return {'FINISHED'}


class RBXFA_OT_ClearIdleLoop(bpy.types.Operator):
    bl_idname = "rbxfa.clear_idle_loop"
    bl_label = "Clear Idle Keyframes in Range"
    bl_description = "Remove Eye and/or Mouth slot keyframes inside the selected Idle frame range"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            return {'CANCELLED'}
        scene = context.scene
        f_start = int(scene.frame_start if scene.rbx_idle_use_timeline else scene.rbx_idle_start_frame)
        f_end = int(scene.frame_end if scene.rbx_idle_use_timeline else scene.rbx_idle_end_frame)
        targets = set()
        if scene.rbx_idle_apply_eye:
            targets.add("rbx_eye_index")
        if scene.rbx_idle_apply_mouth:
            targets.add("rbx_mouth_index")
        removed = 0
        for fc in iter_object_fcurves(owner):
            if fc.data_path in targets:
                for i in range(len(fc.keyframe_points) - 1, -1, -1):
                    fx = fc.keyframe_points[i].co.x
                    if f_start - 0.1 <= fx <= f_end + 0.1:
                        fc.keyframe_points.remove(fc.keyframe_points[i])
                        removed += 1
                fc.update()
        owner.update_tag()
        self.report({'INFO'}, i18n.t("idle_clr_ok", context, removed=removed, s=f_start, e=f_end))
        return {'FINISHED'}


class RBXFA_OT_ClearRigOverride(bpy.types.Operator):
    bl_idname = "rbxfa.clear_rig_override"
    bl_label = "Reset Rig Override"
    bl_description = "Clear manual Head Mesh / Head Bone override and return to automatic detection"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        targets = set()
        if context.active_object is not None:
            targets.add(context.active_object)
        head, owner = face_library.resolve_target_rig(context)
        if head is not None:
            targets.add(head)
        if owner is not None:
            targets.add(owner)
        for obj in targets:
            if hasattr(obj, "rbx_override_head"):
                obj.rbx_override_head = None
            if hasattr(obj, "rbx_override_bone"):
                obj.rbx_override_bone = ""
        self.report({'INFO'}, i18n.t("rig_override_cleared", context))
        return {'FINISHED'}


class RBXFA_OT_CopyRigDiagnostic(bpy.types.Operator):
    bl_idname = "rbxfa.copy_rig_diagnostic"
    bl_label = "Copy Rig Diagnostic"
    bl_description = "Copy technical rig & head-frame diagnostic summary to clipboard for debugging"
    bl_options = {'REGISTER'}

    def execute(self, context):
        report = rig_resolver.format_rig_diagnostic(context)
        context.window_manager.clipboard = report
        self.report({'INFO'}, i18n.t("rig_diag_copied", context))
        return {'FINISHED'}


_ALL_TEST_CONTROL_BONES = (
    "Face_Ctrl",
    "Eye_Ctrl",
    "LeftEye_Ctrl",
    "RightEye_Ctrl",
    "Pupil_Ctrl",
    "LeftPupil_Ctrl",
    "RightPupil_Ctrl",
    "Mouth_Ctrl",
    "Extra_Ctrl",
    "Extra_Ctrl_2",
    "Extra_Ctrl_3",
    "Extra_Ctrl_4",
    "Extra_Ctrl_5",
    "Extra_Ctrl_6",
    "Extra_Ctrl_7",
    "Extra_Ctrl_8",
)


def _clear_all_face_test_data(owner, rig_obj):
    removed = clear_object_fcurves(owner, DISCRETE_FACE_PROPS)
    if rig_obj is not None and rig_obj.type == 'ARMATURE':
        bone_paths = []
        for bn in _ALL_TEST_CONTROL_BONES:
            bone_paths.append(f'pose.bones["{bn}"].location')
            bone_paths.append(f'pose.bones["{bn}"].rotation_euler')
            bone_paths.append(f'pose.bones["{bn}"].rotation_quaternion')
            bone_paths.append(f'pose.bones["{bn}"].scale')
        removed += clear_object_fcurves(rig_obj, bone_paths)
        for bn in _ALL_TEST_CONTROL_BONES:
            pb = rig_obj.pose.bones.get(bn)
            if pb is not None:
                pb.rotation_mode = 'XYZ'
                pb.location = (0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                pb.scale = (1.0, 1.0, 1.0)
        rig_obj.update_tag()
    return removed


class RBXFA_OT_ClearFullTestAnim(bpy.types.Operator):
    bl_idname = "rbxfa.clear_full_test_anim"
    bl_label = "Clear Face Keyframes"
    bl_description = "Clear all face slot, switch, and control bone keyframes and reset bones to neutral"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            self.report({'WARNING'}, i18n.t("test_gen_no_rig", context))
            return {'CANCELLED'}
        rig_obj = face_library.get_face_rig_object(head)
        removed = _clear_all_face_test_data(owner, rig_obj)
        owner.update_tag()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        self.report({'INFO'}, i18n.t("test_clear_ok", context, count=removed))
        return {'FINISHED'}


def _classify_lr_side(filename):
    """Return ('L' | 'R' | None, pair_key) for Left/Right eye or pupil filenames."""
    import re
    stem = os.path.splitext(filename)[0]
    # Strip trailing _<assetId> before pairing so E10L_1_17875453438 <-> E10R_1_1787545xxxx match!
    base = re.sub(r"[_\-]\d{6,}$", "", stem)
    # Pattern 1: E10L_1 / E10R_1 / EBL1 / EBR1
    m1 = re.match(r"^(E(?:B)?\d*)([LR])(\b|_.*|\d*)$", base, re.IGNORECASE)
    if m1:
        side = m1.group(2).upper()
        key = (m1.group(1).lower() + "|" + m1.group(3).lower())
        return side, key
    # Pattern 2: EP1_L / EP1_R / anything_L / anything_R
    m2 = re.match(r"^(.+?)[_\-\s]([LR])(?:[_\-\s](\d+))?$", base, re.IGNORECASE)
    if m2:
        side = m2.group(2).upper()
        key = m2.group(1).lower() + "|" + (m2.group(3) or "")
        return side, key
    # Pattern 3: Left_* / Right_* / *_Left / *_Right
    low = base.lower()
    if re.search(r"(?:^|[_\-\s])left(?:[_\-\s]|$)", low):
        key = re.sub(r"(?:^|[_\-\s])left(?:[_\-\s]|$)", "|", low)
        return "L", key
    if re.search(r"(?:^|[_\-\s])right(?:[_\-\s]|$)", low):
        key = re.sub(r"(?:^|[_\-\s])right(?:[_\-\s]|$)", "|", low)
        return "R", key
    return None, base.lower()


def _pair_lr_paths(left_paths, right_paths):
    """Pair matching Left and Right PNG paths (e.g., E10L_1 with E10R_1, EP1_L with EP1_R)."""
    l_map = {}
    for p in left_paths:
        _, k = _classify_lr_side(os.path.basename(p))
        l_map.setdefault(k, []).append(p)
    r_map = {}
    for p in right_paths:
        _, k = _classify_lr_side(os.path.basename(p))
        r_map.setdefault(k, []).append(p)
    pairs = []
    for k in sorted(l_map.keys()):
        if k in r_map:
            for lp, rp in zip(l_map[k], r_map[k]):
                pairs.append((lp, rp))
    return pairs


def _scan_organized_pack_pools(context):
    """
    Scan pack/ (and built-in faces/eyes/mouths/extras/) and categorize PNGs accurately by role:
      full_faces, single_eyes, dual_eye_pairs, left_eyes, right_eyes,
      pupil_bg_eyes, master_pupils, lr_pupil_pairs, left_pupils, right_pupils,
      mouths, extras.
    """
    pools = {
        "full_faces": [],
        "single_eyes": [],
        "left_eyes": [],
        "right_eyes": [],
        "dual_eye_pairs": [],
        "pupil_bg_eyes": [],
        "master_pupils": [],
        "left_pupils": [],
        "right_pupils": [],
        "lr_pupil_pairs": [],
        "mouths": [],
        "extras": [],
    }
    pack_dir = face_library.get_pack_dir(context)
    if os.path.isdir(pack_dir):
        for root, dirs, files in os.walk(pack_dir):
            dirs[:] = sorted(d for d in dirs if not d.startswith("_") and not d.startswith("."))
            rel = os.path.relpath(root, pack_dir).replace("\\", "/")
            parts = [p for p in rel.split("/") if p and p != "."]
            # Classify by subfolder path INSIDE the pack (ignoring top-level pack title like "(eye,mouth,fullface,FX)")
            sub_low = "/".join(parts[1:]).lower() if len(parts) > 1 else rel.lower()
            pngs = [os.path.join(root, f) for f in sorted(files) if f.lower().endswith(".png")]
            if not pngs:
                continue

            # Classify folder by its semantic subfolder path
            if "eyebrow" in sub_low:
                # Skip eyebrows from eyes so Dual Eyes / Split Eyes only get actual eyes
                continue
            elif "fx" in sub_low or "addition" in sub_low or "blush" in sub_low or "extra" in sub_low:
                pools["extras"].extend(pngs)
            elif "mouth" in sub_low:
                pools["mouths"].extend(pngs)
            elif "eye background" in sub_low or "sclera" in sub_low or "eye_bg" in sub_low:
                pools["pupil_bg_eyes"].extend(pngs)
            elif "pupil" in sub_low:
                # Distinguish combined 2-dot pupils vs Left/Right individual pupils
                for p in pngs:
                    side, _ = _classify_lr_side(os.path.basename(p))
                    if side == "L":
                        pools["left_pupils"].append(p)
                    elif side == "R":
                        pools["right_pupils"].append(p)
                    else:
                        pools["master_pupils"].append(p)
            elif "full face" in sub_low or "fullface" in sub_low:
                pools["full_faces"].extend(pngs)
            elif "eye" in sub_low:
                for p in pngs:
                    side, _ = _classify_lr_side(os.path.basename(p))
                    if side == "L":
                        pools["left_eyes"].append(p)
                    elif side == "R":
                        pools["right_eyes"].append(p)
                    else:
                        pools["single_eyes"].append(p)
            else:
                # General full face packs (e.g. playtime face pack: Silly cute, Simple, funny misc, Alternates)
                pools["full_faces"].extend(pngs)

    # Also include built-in root folders (skip TestPack to avoid duplicating already-copied pack files)
    def _add_builtin(kind_name, target_key):
        for e in face_library.scan_kind_library(kind_name, context):
            cat = str(e.get("catalog", "")).lower()
            if cat == "testpack" or cat.startswith("testpack/"):
                continue
            pools[target_key].append(e["path"])

    _add_builtin('FACE', "full_faces")
    _add_builtin('EYE', "single_eyes")
    _add_builtin('MOUTH', "mouths")
    _add_builtin('EXTRA', "extras")

    pools["dual_eye_pairs"] = _pair_lr_paths(pools["left_eyes"], pools["right_eyes"])
    pools["lr_pupil_pairs"] = _pair_lr_paths(pools["left_pupils"], pools["right_pupils"])
    return pools


def _ensure_paths_in_channel(context, kind_name, src_paths):
    """
    Ensure each PNG path in src_paths exists inside kind_name's folder (reusing existing files
    by filename, or copying missing pack PNGs cleanly into <kind_dir>/TestPack/).
    Returns (list_of_dst_paths, copied_any_bool).
    """
    kind_dir = face_library.get_dir_for_kind(kind_name, context)
    os.makedirs(kind_dir, exist_ok=True)
    existing_by_name = {}
    for e in face_library.scan_kind_library(kind_name, context):
        existing_by_name[os.path.basename(e["path"]).lower()] = e["path"]

    test_sub = os.path.join(kind_dir, "TestPack")
    copied_any = False
    resolved = []
    for sp in src_paths:
        if not sp or not os.path.isfile(sp):
            continue
        fname = os.path.basename(sp)
        ex = existing_by_name.get(fname.lower())
        if ex and os.path.isfile(ex):
            resolved.append(ex)
            continue
        os.makedirs(test_sub, exist_ok=True)
        dst = os.path.join(test_sub, fname)
        if os.path.normpath(sp) != os.path.normpath(dst):
            shutil.copy2(sp, dst)
            copied_any = True
        existing_by_name[fname.lower()] = dst
        resolved.append(dst)
    return resolved, copied_any


class RBXFA_OT_GenerateFullTestAnim(bpy.types.Operator):
    bl_idname = "rbxfa.generate_full_test_anim"
    bl_label = "Generate Full Test Animation"
    bl_description = (
        "Automatically build a smart multi-stage test animation using organized packs (Full Face, "
        "Split Eye+Mouth, matched Dual Left/Right Eyes, Pupil Eye, Extra FX) with local motion, "
        "squash/stretch scale, rotation, and 360° head orbit"
    )
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        try:
            return self._execute_impl(context)
        except Exception as exc:
            diag_log("StressTest", f"FAIL: {exc}\n{traceback.format_exc()}", level="ERROR")
            self.report({'ERROR'}, f"[KanirFace StressTest Error] {exc}")
            return {'CANCELLED'}

    def _execute_impl(self, context):
        scene = context.scene
        head, owner = face_library.resolve_target_rig(context)
        if head is None or owner is None:
            self.report({'WARNING'}, i18n.t("test_gen_no_rig", context))
            return {'CANCELLED'}

        order_mode = getattr(scene, "rbx_test_order_mode", 'RANDOM')
        step = max(4, int(getattr(scene, "rbx_test_step_frames", 12)))
        inc_motion = bool(getattr(scene, "rbx_test_include_motion", True))
        inc_orbit = bool(getattr(scene, "rbx_test_include_orbit", True))
        use_packs = bool(getattr(scene, "rbx_test_use_packs", True))
        inc_extra = bool(getattr(scene, "rbx_test_include_extra", True))
        target_extra_layers = max(1, min(3, int(getattr(scene, "rbx_test_extra_layers", 3)))) if inc_extra else 1

        rng = random.Random()

        def _pick_n(items, n):
            if not items:
                return []
            if order_mode == 'RANDOM':
                pool = list(items)
                rng.shuffle(pool)
                out = []
                while len(out) < n:
                    if not pool:
                        pool = list(items)
                        rng.shuffle(pool)
                    out.append(pool.pop(0))
                return out
            return [items[i % len(items)] for i in range(n)]

        # 1. Pick organized assets (from pack/ when enabled, else existing library folders)
        chosen_face_paths = []
        chosen_single_eye_paths = []
        chosen_dual_pairs = []      # list of (left_path, right_path)
        chosen_pupil_bg_paths = []
        chosen_master_pupil_paths = []
        chosen_lr_pupil_pairs = []  # list of (left_path, right_path)
        chosen_mouth_paths = []
        chosen_extra_paths = []

        copied_any = False
        if use_packs:
            pools = _scan_organized_pack_pools(context)
            chosen_face_paths = _pick_n(pools["full_faces"], 7)

            # Single eyes: prefer classic combined eyes (eyes/ or non-L/R pack eyes), else eye backgrounds
            single_pool = pools["single_eyes"] or pools["pupil_bg_eyes"]
            chosen_single_eye_paths = _pick_n(single_pool, 6)

            # Dual Eyes: prefer genuine matched (L, R) pairs from AltiWyres/Eyes (left right)
            if pools["dual_eye_pairs"]:
                chosen_dual_pairs = _pick_n(pools["dual_eye_pairs"], 4)
            elif pools["left_eyes"] and pools["right_eyes"]:
                ls = _pick_n(pools["left_eyes"], 4)
                rs = _pick_n(pools["right_eyes"], 4)
                chosen_dual_pairs = list(zip(ls, rs))
            elif single_pool:
                es = _pick_n(single_pool, 8)
                chosen_dual_pairs = [(es[i * 2], es[i * 2 + 1]) for i in range(4)]

            # Pupil mode: Zill eye backgrounds + Zill EYES_* master pupils + EP*_L/R or Left_/Right_ pairs
            pbg_pool = pools["pupil_bg_eyes"] or single_pool
            chosen_pupil_bg_paths = _pick_n(pbg_pool, 4)

            mp_pool = pools["master_pupils"] or pools["single_eyes"]
            chosen_master_pupil_paths = _pick_n(mp_pool, 3)

            if pools["lr_pupil_pairs"]:
                chosen_lr_pupil_pairs = _pick_n(pools["lr_pupil_pairs"], 3)
            elif pools["left_pupils"] and pools["right_pupils"]:
                lps = _pick_n(pools["left_pupils"], 3)
                rps = _pick_n(pools["right_pupils"], 3)
                chosen_lr_pupil_pairs = list(zip(lps, rps))
            elif mp_pool:
                mps = _pick_n(mp_pool, 6)
                chosen_lr_pupil_pairs = [(mps[i * 2], mps[i * 2 + 1]) for i in range(3)]

            chosen_mouth_paths = _pick_n(pools["mouths"], 14)
            if inc_extra and pools["extras"]:
                chosen_extra_paths = _pick_n(pools["extras"], max(4, target_extra_layers * 3))

            # Also pick a closed/blink eye PNG if available for rapid micro-blink stress test
            blink_eye_candidates = [
                p for p in single_pool
                if any(tok in os.path.basename(p).lower() for tok in ("closed", "blink", "wink", "sleep"))
            ]
            chosen_blink_eye_paths = _pick_n(blink_eye_candidates, 1) if blink_eye_candidates else []

            # Copy ONLY the picked pack PNGs into <kind>/TestPack/ (no duplicates)
            chosen_face_paths, c1 = _ensure_paths_in_channel(context, 'FACE', chosen_face_paths)
            all_eye_picks = (
                list(chosen_single_eye_paths)
                + list(chosen_blink_eye_paths)
                + [p for pair in chosen_dual_pairs for p in pair]
                + list(chosen_pupil_bg_paths)
                + list(chosen_master_pupil_paths)
                + [p for pair in chosen_lr_pupil_pairs for p in pair]
            )
            _, c2 = _ensure_paths_in_channel(context, 'EYE', all_eye_picks)
            chosen_mouth_paths, c3 = _ensure_paths_in_channel(context, 'MOUTH', chosen_mouth_paths)
            chosen_extra_paths, c4 = _ensure_paths_in_channel(context, 'EXTRA', chosen_extra_paths)
            copied_any = c1 or c2 or c3 or c4
            if copied_any:
                face_library.reload_all_libraries(context)
        else:
            chosen_blink_eye_paths = []

        # Ensure HYBRID mode & Multi-FX layer count are set up & shader manifests reflect any newly imported pack PNGs
        is_setup = bool(head.get("rbx_face_setup", False))
        cur_mode = head.get("rbx_face_mode", "")
        cur_extra_cnt = max(1, min(shader_setup.MAX_EXTRA_LAYERS, int(getattr(owner, "rbx_extra_layer_count", 1))))
        extra_cnt_changed = False
        if inc_extra and target_extra_layers > cur_extra_cnt:
            owner.rbx_extra_layer_count = target_extra_layers
            extra_cnt_changed = True
        if not is_setup or cur_mode != 'HYBRID' or copied_any or extra_cnt_changed:
            scene.rbx_face_setup_mode = 'HYBRID'
            shader_setup.setup_head_face_shader(
                head, owner,
                mode='HYBRID',
                keep_rig=is_setup,
                context=context,
                display_mode=scene.rbx_face_display_mode,
                dual_eyes=False,
            )

        rig_obj = face_library.get_face_rig_object(head)
        if rig_obj is None or rig_obj.type != 'ARMATURE':
            self.report({'WARNING'}, i18n.t("err_setup_first_btn", context))
            return {'CANCELLED'}

        # Build filename -> slot maps from live channel libraries
        def _slot_map(lib_kind):
            entries = face_library.scan_kind_library(lib_kind, context)
            by_name = {os.path.basename(e["path"]).lower(): int(e["slot"]) for e in entries if int(e["slot"]) > 0}
            all_slots = sorted(int(e["slot"]) for e in entries if int(e["slot"]) > 0)
            return by_name, all_slots

        face_by_name, all_face_slots = _slot_map('FACE')
        eye_by_name, all_eye_slots = _slot_map('EYE')
        mouth_by_name, all_mouth_slots = _slot_map('MOUTH')
        extra_by_name, all_extra_slots = _slot_map('EXTRA')

        def _paths_to_slots(paths, by_name, fallback_slots, count):
            out = []
            for p in paths:
                s = by_name.get(os.path.basename(p).lower(), 0)
                if s > 0:
                    out.append(s)
            if not out and fallback_slots:
                out = _pick_n(fallback_slots, count)
            return out

        def _pairs_to_slots(pairs, by_name, fallback_slots, count):
            out = []
            for lp, rp in pairs:
                ls = by_name.get(os.path.basename(lp).lower(), 0)
                rs = by_name.get(os.path.basename(rp).lower(), 0)
                if ls > 0 and rs > 0:
                    out.append((ls, rs))
            if not out and fallback_slots:
                es = _pick_n(fallback_slots, count * 2)
                out = [(es[i * 2], es[i * 2 + 1]) for i in range(count)]
            return out

        face_seq = _paths_to_slots(chosen_face_paths, face_by_name, all_face_slots, 7)
        single_eye_seq = _paths_to_slots(chosen_single_eye_paths, eye_by_name, all_eye_slots, 6)
        dual_pair_seq = _pairs_to_slots(chosen_dual_pairs, eye_by_name, all_eye_slots, 4)
        pupil_bg_seq = _paths_to_slots(chosen_pupil_bg_paths, eye_by_name, all_eye_slots, 4)
        master_pupil_seq = _paths_to_slots(chosen_master_pupil_paths, eye_by_name, all_eye_slots, 3)
        lr_pupil_pair_seq = _pairs_to_slots(chosen_lr_pupil_pairs, eye_by_name, all_eye_slots, 3)
        mouth_seq = _paths_to_slots(chosen_mouth_paths, mouth_by_name, all_mouth_slots, 14)
        extra_seq = _paths_to_slots(chosen_extra_paths, extra_by_name, all_extra_slots, max(4, target_extra_layers * 3)) if inc_extra else []
        blink_eye_slot = 0
        if chosen_blink_eye_paths:
            blink_eye_slot = eye_by_name.get(os.path.basename(chosen_blink_eye_paths[0]).lower(), 0)
        if blink_eye_slot <= 0:
            for fname, sl in eye_by_name.items():
                if any(tok in fname for tok in ("closed", "blink", "wink")):
                    blink_eye_slot = sl
                    break
        if blink_eye_slot <= 0 and len(single_eye_seq) >= 2:
            blink_eye_slot = single_eye_seq[-1]

        def _at(seq, idx):
            return seq[idx % len(seq)] if seq else 0

        # Head scale: bone-local X/Y use exact Roblox/Blender normalized coordinates (lx = -nx * head_scale, ly = ny * head_scale)
        # Front face subtle shift: nx in [-0.26, +0.26] (~±22°), wide cheek peek: ±0.75 (~±64°),
        # 90° side profile: ±1.06, 180° back of head: ±2.12!
        head_scale = rig_resolver.compute_head_frame(head, owner).head_scale
        max_free_x = shader_setup.FREE360_LIMIT_X_FACTOR * 0.96
        max_free_y = shader_setup.FREE360_LIMIT_Y_FACTOR * 0.80

        prev_autokey = bool(getattr(scene, "rbx_face_autokey", True))
        prev_bl_autokey = bool(scene.tool_settings.use_keyframe_insert_auto)
        start_f = int(scene.frame_start)
        total_keys = 0
        stages_done = 0
        m_cursor = 0

        def _next_mouth():
            nonlocal m_cursor
            val = _at(mouth_seq, m_cursor)
            m_cursor += 1
            return val

        def _key_prop(prop_name, val, frame):
            nonlocal total_keys
            setattr(owner, prop_name, val)
            insert_prop_keyframe(owner, prop_name, frame, 'CONSTANT')
            total_keys += 1

        def _key_bone(bone_name, frame, nx=0.0, ny=0.0, rot=0.0, sx=1.0, sy=1.0):
            nonlocal total_keys
            pb = rig_obj.pose.bones.get(bone_name)
            if pb is None:
                return
            pb.rotation_mode = 'XYZ'
            if inc_motion:
                cx = max(-max_free_x, min(max_free_x, float(nx)))
                cy = max(-max_free_y, min(max_free_y, float(ny)))
                pb.location = (-cx * head_scale, cy * head_scale, 0.0)
                pb.rotation_euler = (0.0, 0.0, float(rot))
                pb.scale = (float(sx), float(sy), 1.0)
            else:
                pb.location = (0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                pb.scale = (1.0, 1.0, 1.0)
            insert_bone_keyframe(rig_obj, bone_name, frame)
            total_keys += 1

        def _reset_bones(frame, bones=None):
            for bn in (bones or _ALL_TEST_CONTROL_BONES):
                _key_bone(bn, frame, 0.0, 0.0, 0.0, 1.0, 1.0)

        def _jitter(val, spread=0.04):
            if order_mode != 'RANDOM' or not inc_motion:
                return val
            return val + rng.uniform(-spread, spread)

        try:
            scene.rbx_face_autokey = False
            scene.tool_settings.use_keyframe_insert_auto = False

            _clear_all_face_test_data(owner, rig_obj)

            # Unlock 360° head orbit so wide sweeps & full wrap-around are never clamped!
            owner.rbx_face_limit_enabled = False
            shader_setup.apply_rig_bone_limits(rig_obj, head, roblox_limit_enabled=False, driver_owner=owner)

            f = start_f

            # Initial clean anchor on all bones & switches at start_f
            _reset_bones(f)
            _key_prop("rbx_face_limit_enabled", False, f)
            _key_prop("rbx_face_dual_eyes", False, f)
            _key_prop("rbx_face_pupil_enabled", False, f)
            _key_prop("rbx_face_extra_enabled", False, f)
            _key_prop("rbx_face_layer_switch", 0, f)
            _key_prop("rbx_face_index", 0, f)
            _key_prop("rbx_eye_index", 0, f)
            _key_prop("rbx_left_eye_index", 0, f)
            _key_prop("rbx_right_eye_index", 0, f)
            _key_prop("rbx_pupil_index", 0, f)
            _key_prop("rbx_left_pupil_index", 0, f)
            _key_prop("rbx_right_pupil_index", 0, f)
            _key_prop("rbx_mouth_index", 0, f)
            _key_prop("rbx_extra_index", 0, f)
            for _ei in range(2, shader_setup.MAX_EXTRA_LAYERS + 1):
                if hasattr(owner, f"rbx_extra_index_{_ei}"):
                    _key_prop(f"rbx_extra_index_{_ei}", 0, f)

            # -----------------------------------------------------------------
            # STAGE 1: FULL FACE (Front subtle shifts + squash/stretch + 360° Head Orbit!)
            # -----------------------------------------------------------------
            if face_seq:
                stages_done += 1
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_extra_enabled", False, f)
                _key_prop("rbx_face_layer_switch", 0, f)

                # Local expressive front poses (staying near front, vertical edge extremes, extreme scale pop, 180°/360° roll!)
                front_full = (
                    (0.0, 0.0, 0.0, 1.0, 1.0),
                    (-0.24, 0.42, 0.28, 1.72, 0.50),       # High Forehead Edge + Tilt + Extreme Wide Squash
                    (0.26, -0.40, -0.28, 0.50, 1.76),      # Low Chin Edge + Tilt + Extreme Tall Stretch
                    (0.0, 0.04, math.pi, 0.22, 0.22),      # 180° Upside-Down + Tiny Micro-Shrink (0.22x)!
                    (0.0, 0.04, math.pi * 2.0, 2.15, 2.15),# 360° Full Roll Spin + Giant Pop (2.15x)!
                    (0.0, 0.0, 0.0, 1.0, 1.0),
                )
                for idx_f, (nx, ny, rot, sx, sy) in enumerate(front_full):
                    _key_prop("rbx_face_index", _at(face_seq, idx_f), f)
                    _key_bone("Face_Ctrl", f, _jitter(nx), _jitter(ny, 0.03), _jitter(rot, 0.05), sx, sy)
                    f += step

                # 360° Head Orbit Sweep (Right side -> Back of head -> Left side -> Front!)
                if inc_orbit and inc_motion:
                    orbit_full = (
                        (4, 1.06, 0.08, 0.14, 1.12, 0.92),   # 90° Right Side Profile
                        (5, 2.12, 0.00, 0.00, 1.00, 1.00),   # 180° Back of Head!
                        (5, 0.85, -0.08, -0.14, 0.92, 1.12), # Smooth sweep back past right cheek
                        (6, -1.06, 0.08, -0.18, 1.16, 0.88), # 90° Left Side Profile
                        (6, 0.0, 0.0, 0.0, 1.0, 1.0),        # Return cleanly to Front Center
                    )
                    for idx_f, nx, ny, rot, sx, sy in orbit_full:
                        _key_prop("rbx_face_index", _at(face_seq, idx_f), f)
                        _key_bone("Face_Ctrl", f, nx, ny, rot, sx, sy)
                        f += step
                else:
                    _key_bone("Face_Ctrl", f, 0.0, 0.0, 0.0, 1.0, 1.0)

            # -----------------------------------------------------------------
            # STAGE 2: SPLIT EYE + MOUTH (Local shifts + cheek-peek wrap + scale/rot)
            # -----------------------------------------------------------------
            if single_eye_seq or mouth_seq:
                stages_done += 1
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_layer_switch", 1, f)

                split_choreo = [
                    ((0.0, 0.0, 0.0, 1.0, 1.0), (0.0, 0.0, 0.0, 1.0, 1.0)),
                    ((-0.24, 0.12, 0.22, 1.65, 0.52), (0.14, -0.10, -0.20, 0.52, 1.72)),
                    ((0.24, -0.08, -0.24, 0.54, 1.68), (-0.14, 0.10, 0.22, 1.75, 0.48)),
                    ((0.0, 0.06, 0.0, 0.55, 0.55), (0.0, -0.06, 0.0, 1.62, 1.58)),
                ]
                if inc_orbit and inc_motion:
                    split_choreo.extend([
                        ((0.92, 0.06, 0.12, 1.12, 0.92), (0.92, -0.04, -0.10, 1.15, 0.88)),   # Side peek Right
                        ((-0.92, 0.06, -0.12, 0.92, 1.12), (-0.92, -0.04, 0.10, 0.88, 1.15)), # Side peek Left
                    ])
                for idx_s, (e_pose, m_pose) in enumerate(split_choreo):
                    if single_eye_seq:
                        _key_prop("rbx_eye_index", _at(single_eye_seq, idx_s), f)
                    if mouth_seq:
                        _key_prop("rbx_mouth_index", _next_mouth(), f)
                    _key_bone("Eye_Ctrl", f, _jitter(e_pose[0]), _jitter(e_pose[1], 0.03), _jitter(e_pose[2], 0.04), e_pose[3], e_pose[4])
                    _key_bone("Mouth_Ctrl", f, _jitter(m_pose[0]), _jitter(m_pose[1], 0.03), _jitter(m_pose[2], 0.04), m_pose[3], m_pose[4])
                    f += step
                _reset_bones(f, ("Eye_Ctrl", "Mouth_Ctrl"))

                # Rapid 2-3 frame Micro-Blink double-pulse (stress-tests sub-step delta-frame timing!)
                if single_eye_seq and blink_eye_slot > 0:
                    open_eye_s = _at(single_eye_seq, 0)
                    if open_eye_s == blink_eye_slot and len(single_eye_seq) > 1:
                        open_eye_s = _at(single_eye_seq, 1)
                    _key_prop("rbx_eye_index", open_eye_s, f)
                    f += 3
                    _key_prop("rbx_eye_index", blink_eye_slot, f)       # Blink 1 (2 frames)
                    _key_bone("Eye_Ctrl", f, 0.0, -0.04, 0.0, 1.42, 0.44)
                    f += 2
                    _key_prop("rbx_eye_index", open_eye_s, f)           # Open (3 frames)
                    _key_bone("Eye_Ctrl", f, 0.0, 0.02, 0.0, 0.86, 1.32)
                    f += 3
                    _key_prop("rbx_eye_index", blink_eye_slot, f)       # Blink 2 (2 frames)
                    _key_bone("Eye_Ctrl", f, 0.0, -0.04, 0.0, 1.42, 0.44)
                    f += 2
                    _key_prop("rbx_eye_index", open_eye_s, f)           # Recover cleanly
                    _key_bone("Eye_Ctrl", f, 0.0, 0.0, 0.0, 1.0, 1.0)
                    f += max(4, step // 2)

                # Single-Frame Ultra-Fast Expression Spike (3 consecutive 1-frame swaps — tests frame rounding!)
                if len(single_eye_seq) >= 3 and len(mouth_seq) >= 3:
                    for sp_i in range(3):
                        _key_prop("rbx_eye_index", _at(single_eye_seq, sp_i + 1), f)
                        _key_prop("rbx_mouth_index", _next_mouth(), f)
                        f += 1
                    f += max(3, step // 3)

            # -----------------------------------------------------------------
            # STAGE 3: MID-ANIMATION BLANK GAP (Tests Original Head.face Restore & Re-Hide!)
            # -----------------------------------------------------------------
            stages_done += 1
            _reset_bones(f, ("Face_Ctrl", "Eye_Ctrl", "Mouth_Ctrl"))
            _key_prop("rbx_face_dual_eyes", False, f)
            _key_prop("rbx_face_pupil_enabled", False, f)
            _key_prop("rbx_face_extra_enabled", False, f)
            _key_prop("rbx_face_layer_switch", 0, f)
            _key_prop("rbx_face_index", 0, f)
            _key_prop("rbx_eye_index", 0, f)
            _key_prop("rbx_mouth_index", 0, f)
            f += step

            # -----------------------------------------------------------------
            # STAGE 3: DUAL EYES (Matched Real L/R Pairs + Wink Mix + Cheek Wrap)
            # -----------------------------------------------------------------
            if dual_pair_seq:
                stages_done += 1
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_layer_switch", 1, f)
                _key_prop("rbx_face_dual_eyes", True, f)

                dual_choreo = [
                    # (pair_l_idx, pair_r_idx, L_pose, R_pose, M_pose)
                    (0, 0, (0.0, 0.0, 0.0, 1.0, 1.0), (0.0, 0.0, 0.0, 1.0, 1.0), (0.0, 0.0, 0.0, 1.0, 1.0)),
                    (1, 1, (-0.18, 0.12, 0.28, 1.65, 0.48), (0.18, -0.08, -0.28, 0.50, 1.68), (-0.10, -0.06, 0.14, 1.56, 0.58)),
                    (2, 3, (0.12, -0.08, -0.22, 0.52, 1.64), (-0.12, 0.12, 0.24, 1.66, 0.50), (0.10, 0.06, -0.14, 0.58, 1.60)),  # Funny mixed L/R wink!
                ]
                if inc_orbit and inc_motion:
                    dual_choreo.append(
                        (3, 3, (0.80, 0.06, 0.10, 1.15, 0.90), (0.80, 0.06, -0.10, 1.15, 0.90), (0.80, -0.04, 0.0, 1.10, 1.10))
                    )
                for p_li, p_ri, l_pose, r_pose, m_pose in dual_choreo:
                    le_s = _at(dual_pair_seq, p_li)[0]
                    re_s = _at(dual_pair_seq, p_ri)[1]
                    _key_prop("rbx_left_eye_index", le_s, f)
                    _key_prop("rbx_right_eye_index", re_s, f)
                    if mouth_seq:
                        _key_prop("rbx_mouth_index", _next_mouth(), f)
                    _key_bone("LeftEye_Ctrl", f, _jitter(l_pose[0], 0.03), _jitter(l_pose[1], 0.03), l_pose[2], l_pose[3], l_pose[4])
                    _key_bone("RightEye_Ctrl", f, _jitter(r_pose[0], 0.03), _jitter(r_pose[1], 0.03), r_pose[2], r_pose[3], r_pose[4])
                    _key_bone("Mouth_Ctrl", f, m_pose[0], m_pose[1], m_pose[2], m_pose[3], m_pose[4])
                    f += step
                _reset_bones(f, ("LeftEye_Ctrl", "RightEye_Ctrl", "Mouth_Ctrl"))
                _key_prop("rbx_face_dual_eyes", False, f)

            # -----------------------------------------------------------------
            # STAGE 4: PUPIL EYE MODE (Real Zill Eye Background + Master & L/R Pupils!)
            # -----------------------------------------------------------------
            if pupil_bg_seq and (master_pupil_seq or lr_pupil_pair_seq):
                stages_done += 1
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_layer_switch", 2, f)
                _key_prop("rbx_face_pupil_enabled", True, f)

                # Beats 1-3: Combined Master Pupil (Zill eye background + Zill EYES_* master pupil)
                if master_pupil_seq:
                    _key_prop("rbx_left_pupil_index", 0, f)
                    _key_prop("rbx_right_pupil_index", 0, f)
                    master_pupil_choreo = [
                        (0, 0, (0.0, 0.0, 0.0, 1.0, 1.0), (0.16, 0.10, 0.18, 1.54, 1.54)),
                        (1, 1, (-0.16, 0.08, -0.12, 1.48, 0.60), (-0.18, -0.10, -0.22, 0.56, 1.60)),
                    ]
                    if inc_orbit and inc_motion:
                        master_pupil_choreo.append(
                            (1, 2, (0.78, 0.04, 0.08, 1.08, 0.94), (0.16, 0.06, 0.12, 1.18, 1.18))
                        )
                    for bg_i, pu_i, e_pose, p_pose in master_pupil_choreo:
                        _key_prop("rbx_eye_index", _at(pupil_bg_seq, bg_i), f)
                        _key_prop("rbx_pupil_index", _at(master_pupil_seq, pu_i), f)
                        if mouth_seq:
                            _key_prop("rbx_mouth_index", _next_mouth(), f)
                        _key_bone("Eye_Ctrl", f, e_pose[0], e_pose[1], e_pose[2], e_pose[3], e_pose[4])
                        _key_bone("Pupil_Ctrl", f, p_pose[0], p_pose[1], p_pose[2], p_pose[3], p_pose[4])
                        f += step

                # Beats 4-5: Individual Left + Right Pupils (EP*_L/R or Left_/Right_)
                if lr_pupil_pair_seq:
                    _key_prop("rbx_pupil_index", 0, f)
                    _key_bone("Pupil_Ctrl", f, 0.0, 0.0, 0.0, 1.0, 1.0)
                    indiv_pupil_choreo = (
                        (2, 0, (-0.14, 0.10, 0.20, 1.62, 0.56), (0.14, -0.08, -0.20, 0.56, 1.62)),
                        (3, 1, (0.12, -0.10, -0.18, 0.58, 0.58), (-0.12, 0.10, 0.18, 1.58, 1.58)),
                    )
                    for bg_i, pair_i, lp_pose, rp_pose in indiv_pupil_choreo:
                        lp_s, rp_s = _at(lr_pupil_pair_seq, pair_i)
                        _key_prop("rbx_eye_index", _at(pupil_bg_seq, bg_i), f)
                        _key_prop("rbx_left_pupil_index", lp_s, f)
                        _key_prop("rbx_right_pupil_index", rp_s, f)
                        if mouth_seq:
                            _key_prop("rbx_mouth_index", _next_mouth(), f)
                        _key_bone("Eye_Ctrl", f, 0.0, 0.0, 0.0, 1.0, 1.0)
                        _key_bone("LeftPupil_Ctrl", f, lp_pose[0], lp_pose[1], lp_pose[2], lp_pose[3], lp_pose[4])
                        _key_bone("RightPupil_Ctrl", f, rp_pose[0], rp_pose[1], rp_pose[2], rp_pose[3], rp_pose[4])
                        f += step

                _reset_bones(f, ("Eye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl"))
                _key_prop("rbx_pupil_index", 0, f)
                _key_prop("rbx_left_pupil_index", 0, f)
                _key_prop("rbx_right_pupil_index", 0, f)
                _key_prop("rbx_face_pupil_enabled", False, f)

            # -----------------------------------------------------------------
            # STAGE 6: MULTI-FX STACK (1-3 Concurrent Extra Layers + Split & Full Finale!)
            # -----------------------------------------------------------------
            if inc_extra and extra_seq:
                stages_done += 1
                active_fx_cnt = max(1, min(target_extra_layers, int(getattr(owner, "rbx_extra_layer_count", 1))))
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_layer_switch", 1, f)
                _key_prop("rbx_face_extra_enabled", True, f)

                # Each beat: (layer_switch, base_pose, per_layer_list[(fx_idx, (nx, ny, rot, sx, sy))])
                fx_choreo = (
                    (
                        1,
                        (-0.10, 0.04, 0.08, 1.32, 0.72),
                        [
                            (0, (-0.24, 0.16, 0.24, 1.56, 1.56)),     # FX #1: Left-Up Giant Pop
                            (1, (0.24, 0.14, -0.22, 1.58, 0.56)),     # FX #2: Right-Up Wide Squash
                            (-1, (0.0, 0.0, 0.0, 1.0, 1.0)),          # FX #3: Off on Beat 1 (staggered entry)
                        ],
                    ),
                    (
                        1,
                        (0.65 if inc_orbit else 0.16, -0.04, -0.10, 0.68, 1.42),
                        [
                            (2, (0.22, -0.12, -0.26, 1.68, 0.50)),    # FX #1: Right-Down Extreme Squash
                            (3, (-0.22, -0.10, 0.28, 0.52, 1.68)),    # FX #2: Left-Down Extreme Stretch
                            (4, (0.0, 0.22, 0.16, 1.52, 1.52)),       # FX #3: Top-Center Simultaneous 3rd Layer!
                        ],
                    ),
                    (
                        0,
                        (-0.75 if inc_orbit else 0.10, 0.04, 0.10, 1.42, 0.68),
                        [
                            (5, (-0.75 if inc_orbit else -0.18, 0.12, 0.18, 0.58, 1.58)),  # FX #1: Orbit Wrap Left
                            (1, (0.0, 0.08, -0.18, 1.62, 1.62)),                            # FX #2: Front Center Giant Pop
                            (2, (0.75 if inc_orbit else 0.20, -0.10, 0.22, 1.52, 0.58)),   # FX #3: Orbit Wrap Right
                        ],
                    ),
                )
                for beat_i, (sw_val, base_pose, fx_layers_beat) in enumerate(fx_choreo):
                    _key_prop("rbx_face_layer_switch", sw_val, f)
                    if sw_val == 0 and face_seq:
                        _key_prop("rbx_face_index", _at(face_seq, 6), f)
                        _key_bone("Face_Ctrl", f, base_pose[0], base_pose[1], base_pose[2], base_pose[3], base_pose[4])
                    else:
                        if single_eye_seq:
                            _key_prop("rbx_eye_index", _at(single_eye_seq, beat_i + 3), f)
                        if mouth_seq:
                            _key_prop("rbx_mouth_index", _next_mouth(), f)
                        _key_bone("Eye_Ctrl", f, base_pose[0], base_pose[1], base_pose[2], base_pose[3], base_pose[4])
                        _key_bone("Mouth_Ctrl", f, base_pose[0], -base_pose[1], -base_pose[2], 1.0, 1.0)
                    for ei in range(1, active_fx_cnt + 1):
                        fx_idx, fx_pose = fx_layers_beat[ei - 1]
                        prop_n = "rbx_extra_index" if ei == 1 else f"rbx_extra_index_{ei}"
                        bone_n = shader_setup.extra_bone_name(ei)
                        slot_val = _at(extra_seq, fx_idx) if fx_idx >= 0 else 0
                        if hasattr(owner, prop_n):
                            _key_prop(prop_n, slot_val, f)
                        _key_bone(bone_n, f, fx_pose[0], fx_pose[1], fx_pose[2], fx_pose[3], fx_pose[4])
                    f += step

                fx_reset_bones = ["Face_Ctrl", "Eye_Ctrl", "Mouth_Ctrl"] + [
                    shader_setup.extra_bone_name(ei) for ei in range(1, active_fx_cnt + 1)
                ]
                _reset_bones(f, tuple(fx_reset_bones))
                for ei in range(1, active_fx_cnt + 1):
                    prop_n = "rbx_extra_index" if ei == 1 else f"rbx_extra_index_{ei}"
                    if hasattr(owner, prop_n):
                        _key_prop(prop_n, 0, f)
                _key_prop("rbx_face_extra_enabled", False, f)

            # -----------------------------------------------------------------
            # STAGE 7: HARD-CUT GHOSTING STRESS (Full -> Dual -> Pupil -> Multi-FX @ 4F)
            # Tests simultaneous mode + texture + CFrame + scale hard cuts for 1F ghosting!
            # -----------------------------------------------------------------
            hc_step = max(3, min(4, step // 2))
            if face_seq and dual_pair_seq and pupil_bg_seq:
                stages_done += 1
                # Hard Cut 1: Full Face extreme left/wide
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_extra_enabled", False, f)
                _key_prop("rbx_face_layer_switch", 0, f)
                _key_prop("rbx_face_index", _at(face_seq, 2), f)
                _key_bone("Face_Ctrl", f, -0.35, 0.15, 0.45, 1.65, 0.55)
                f += hc_step
                # Hard Cut 2: Instant Dual Eyes extreme right/tall
                _key_prop("rbx_face_layer_switch", 1, f)
                _key_prop("rbx_face_dual_eyes", True, f)
                _key_prop("rbx_left_eye_index", _at(dual_pair_seq, 0)[0], f)
                _key_prop("rbx_right_eye_index", _at(dual_pair_seq, 1)[1], f)
                if mouth_seq:
                    _key_prop("rbx_mouth_index", _next_mouth(), f)
                _key_bone("LeftEye_Ctrl", f, 0.25, -0.12, -0.35, 0.55, 1.65)
                _key_bone("RightEye_Ctrl", f, -0.25, 0.12, 0.35, 1.65, 0.55)
                f += hc_step
                # Hard Cut 3: Instant Pupil + Multi-FX burst
                _key_prop("rbx_face_dual_eyes", False, f)
                _key_prop("rbx_face_layer_switch", 2, f)
                _key_prop("rbx_face_pupil_enabled", True, f)
                _key_prop("rbx_eye_index", _at(pupil_bg_seq, 0), f)
                if master_pupil_seq:
                    _key_prop("rbx_pupil_index", _at(master_pupil_seq, 0), f)
                _key_bone("Eye_Ctrl", f, 0.0, 0.0, 0.0, 1.40, 0.70)
                _key_bone("Pupil_Ctrl", f, 0.20, -0.15, 0.50, 1.50, 1.50)
                if inc_extra and extra_seq:
                    _key_prop("rbx_face_extra_enabled", True, f)
                    _key_prop("rbx_extra_index", _at(extra_seq, 0), f)
                    _key_bone("Extra_Ctrl", f, 0.0, 0.24, -0.50, 1.60, 1.60)
                f += hc_step
                # Clean zero-out after hard-cut burst
                _key_prop("rbx_face_pupil_enabled", False, f)
                _key_prop("rbx_face_extra_enabled", False, f)
                _key_prop("rbx_pupil_index", 0, f)
                _key_prop("rbx_extra_index", 0, f)
                _key_prop("rbx_face_layer_switch", 0, f)
                _key_prop("rbx_face_index", _at(face_seq, 0), f)
                _reset_bones(f)
                f += max(4, step // 2)

            # Clean resting tail frame
            end_f = max(start_f + step, f)
            _reset_bones(end_f)

            # Automatically enable all export channels (including Scale!) so immediate JSON export includes everything
            scene.rbx_export_face = True
            scene.rbx_export_eye = True
            scene.rbx_export_mouth = True
            scene.rbx_export_extra = True
            scene.rbx_export_transforms = True
            scene.rbx_export_scale = True
            scene.frame_end = end_f

            enforce_constant_slot_keyframes(owner)
        finally:
            scene.rbx_face_autokey = prev_autokey
            scene.tool_settings.use_keyframe_insert_auto = prev_bl_autokey

        scene.frame_set(start_f)
        owner.update_tag()
        rig_obj.update_tag()
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()

        diag_log(
            "StressTest",
            f"OK head={head.name} fps={int(getattr(scene.render, 'fps', 30))} stages={stages_done} keys={total_keys} range=F{start_f}..F{end_f} extraLayers={int(getattr(owner, 'rbx_extra_layer_count', 1))}",
        )
        self.report(
            {'INFO'},
            i18n.t("test_gen_ok", context, stages=stages_done, keys=total_keys, s=start_f, e=end_f),
        )
        return {'FINISHED'}


class RBXFA_OT_ToggleLiveBridge(bpy.types.Operator):
    bl_idname = "rbxfa.toggle_live_bridge"
    bl_label = "Start / Stop Live Studio Bridge"
    bl_description = "Start or stop the local Kanır Live Studio Bridge (127.0.0.1:28766) for 1-click pulling from Roblox Studio"
    bl_options = {'REGISTER'}

    def execute(self, context):
        if live_bridge.is_running():
            live_bridge.stop_bridge()
            self.report({'INFO'}, "Kanır Live Bridge stopped.")
        else:
            ok, msg = live_bridge.start_bridge()
            if ok:
                self.report({'INFO'}, f"Kanır Live Bridge active ({msg})")
            else:
                self.report({'ERROR'}, f"Kanır Live Bridge error: {msg}")
                return {'CANCELLED'}
        if context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
        return {'FINISHED'}


CLASSES = (
    RBXFA_OT_SetupHead,
    RBXFA_OT_ToggleLiveBridge,
    RBXFA_OT_ClearRigOverride,
    RBXFA_OT_CopyRigDiagnostic,
    RBXFA_OT_CopyDiagLog,
    RBXFA_OT_GenerateFullTestAnim,
    RBXFA_OT_ClearFullTestAnim,
    RBXFA_OT_SetLayerSwitch,
    RBXFA_OT_SelectSlot,
    RBXFA_OT_ToggleSelectPng,
    RBXFA_OT_BatchSelectAction,
    RBXFA_OT_SetGalleryPage,
    RBXFA_OT_PickPngForDrop,
    RBXFA_OT_DropPngIntoFolder,
    RBXFA_OT_ToggleCatalogTreeFolder,
    RBXFA_OT_SelectCatalogTreeNode,
    RBXFA_OT_CopyPngToKindAndSelect,
    RBXFA_OT_OpenPickerPopup,
    RBXFA_OT_ModifyExtraLayers,
    RBXFA_OT_SetLookAtInfluence,
    RBXFA_OT_SelectLookAtTarget,
    RBXFA_OT_SnapLookAtToCamera,
    RBXFA_OT_UnlockLookAtCamera,
    RBXFA_OT_BakeLookAtPose,
    RBXFA_OT_IdleModifySteps,
    RBXFA_OT_GenerateIdleLoop,
    RBXFA_OT_ClearIdleLoop,
    RBXFA_OT_SetUiTab,
    RBXFA_OT_BlinkSetFrame,
    RBXFA_OT_GenerateAutoBlink,
    RBXFA_OT_UndoAutoBlink,
    RBXFA_OT_DeleteGenHistoryItem,
    RBXFA_OT_JumpGenHistoryItem,
    RBXFA_OT_ClearBridgeLog,
    RBXFA_OT_TogglePngBridge,
    RBXFA_OT_SelectControlBone,
    RBXFA_OT_ResetControlBone,
    RBXFA_OT_InsertKeyframe,
    RBXFA_OT_DeleteKeyframe,
    RBXFA_OT_ClearAllKeyframes,
    RBXFA_OT_CopyAssetID,
    RBXFA_OT_CreateCatalog,
    RBXFA_OT_RenameCatalog,
    RBXFA_OT_MoveToCatalog,
    RBXFA_OT_RefreshLibrary,
    RBXFA_OT_OpenFolder,
    RBXFA_OT_PickLibraryFolder,
    RBXFA_OT_ResetLibraryFolder,
    RBXFA_OT_SaveOriginalFace,
    RBXFA_OT_AutoFixDuplicatedRig,
    RBXFA_OT_CopyKeyframesClipboard,
    RBXFA_OT_ExportKeyframesJSON,
    RBXFA_OT_SavePreset,
    RBXFA_OT_ApplyPreset,
    RBXFA_OT_CopyPresetCode,
    RBXFA_OT_ImportPresetCode,
    RBXFA_OT_DeletePreset,
    RBXFA_OT_OpenPresetCatalog,
)
