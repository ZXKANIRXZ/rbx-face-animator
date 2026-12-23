bl_info = {
    "name": "Kanır RBX Face Animator",
    "author": "Kanır (ZXKANIRXZ)",
    "version": (3, 28, 0),
    "blender": (4, 2, 0),
    "location": "View3D > N-Panel > Kanır Face",
    "description": "360° seam-free 2D face animator for Roblox rigs with Eye/Pupil/Mouth/Extra Control Rigs, Presets & Catalogs",
    "category": "Animation",
}

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, PointerProperty, StringProperty

from . import face_library, i18n, live_bridge, operators, presets, rig_resolver, shader_setup, ui_panel

class RBXFA_IdleStepItem(bpy.types.PropertyGroup):
    slot: IntProperty(
        name="PNG Slot",
        description="Expression PNG slot for this sequence step (0 = None)",
        default=1,
        min=0,
    )
    hold_frames: IntProperty(
        name="Hold (F)",
        description="How many frames to hold this expression before moving to the next step",
        default=18,
        min=1,
        max=600,
    )


def _on_lookat_update(self, context):
    if context is None:
        return
    head, owner = face_library.resolve_target_rig(context)
    if head is not None and owner is not None and head.get("rbx_face_setup"):
        shader_setup.sync_lookat_rig(head, owner, context=context)


def _on_lookat_influence_update(self, context):
    # Lightweight update only: NEVER rebuild drivers/constraints here or keyframed values snap back!
    # When user drops Influence to 0.0, hold the current Look-At pose on the bone (and keyframe it
    # if Auto-Key is ON or the rig/influence already has keyframes) so it never snaps back!
    # When Auto-Key is ON, automatically insert a CONSTANT keyframe on rbx_lookat_influence.
    global _in_lookat_influence_guard
    if _in_lookat_influence_guard:
        return
    _in_lookat_influence_guard = True
    try:
        scene = getattr(context, "scene", None) if context else None
        cur_frame = int(scene.frame_current) if scene is not None else 1
        autokey = bool(
            scene is not None and (
                getattr(scene, "rbx_face_autokey", False)
                or getattr(scene.tool_settings, "use_keyframe_insert_auto", False)
            )
        )
        if float(getattr(self, "rbx_lookat_influence", 1.0)) <= 0.001 and bool(getattr(self, "rbx_lookat_enabled", False)):
            head = self if self.get("rbx_face_setup") else getattr(self, "rbx_ref_head", None)
            if head is None and context is not None:
                h_ctx, o_ctx = face_library.resolve_target_rig(context)
                if h_ctx is not None and o_ctx == self:
                    head = h_ctx
            if head is None and context is not None and context.scene is not None:
                head = face_library._find_head_for_armature(self, context.scene)
            if head is not None:
                has_infl_keys = any(
                    fc.data_path == "rbx_lookat_influence" and len(fc.keyframe_points) > 0
                    for fc in operators.iter_object_fcurves(self)
                )
                rig_obj = face_library.get_face_rig_object(head)
                has_eye_keys = bool(
                    rig_obj is not None and any(
                        any(bn in fc.data_path for bn in ("Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl"))
                        and "location" in fc.data_path
                        and len(fc.keyframe_points) > 0
                        for fc in operators.iter_object_fcurves(rig_obj)
                    )
                )
                lt_obj = shader_setup.get_lookat_target_object(head)
                has_lt_keys = bool(
                    lt_obj is not None and any(
                        len(fc.keyframe_points) > 0 for fc in operators.iter_object_fcurves(lt_obj)
                    )
                )
                operators.hold_lookat_pose_on_bones(
                    self, head, context,
                    insert_kf=(autokey or has_infl_keys or has_eye_keys or has_lt_keys),
                    frame=cur_frame,
                    record_auto_bake=True,
                )
        if autokey and bool(getattr(self, "rbx_lookat_enabled", False)):
            operators.insert_prop_keyframe(self, "rbx_lookat_influence", cur_frame, 'CONSTANT')
        self.update_tag()
    except Exception:
        pass
    finally:
        _in_lookat_influence_guard = False
    if context is not None and getattr(context, "screen", None):
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


ALL_CLASSES = (RBXFA_IdleStepItem,) + operators.CLASSES + ui_panel.CLASSES

_enum_items_cache = {}
_in_constant_guard = False
_in_mode_update = False
_in_dual_eyes_guard = False
_in_layer_switch_guard = False
_in_lookat_influence_guard = False


def _get_setup_mode_items(self, context):
    lang = i18n.get_lang(context)
    items = [
        ('HYBRID', i18n.t("mode_hybrid", context), i18n.t("mode_hybrid_desc", context)),
        ('SPLIT', i18n.t("mode_split", context), i18n.t("mode_split_desc", context)),
        ('PUPIL_EYE', i18n.t("mode_pupil_eye", context), i18n.t("mode_pupil_eye_desc", context)),
        ('FULL', i18n.t("mode_full", context), i18n.t("mode_full_desc", context)),
    ]
    _enum_items_cache[f"setup_mode_{lang}"] = items
    return items


def _get_display_mode_items(self, context):
    lang = i18n.get_lang(context)
    items = [
        ('PLANE', i18n.t("disp_plane", context), i18n.t("disp_plane_desc", context)),
        ('SHADER', i18n.t("disp_shader", context), i18n.t("disp_shader_desc", context)),
    ]
    _enum_items_cache[f"display_mode_{lang}"] = items
    return items


def _get_thumb_bg_items(self, context):
    lang = i18n.get_lang(context)
    items = [
        ('CHECKER', i18n.t("bg_checker", context), i18n.t("bg_checker_desc", context)),
        ('LIGHT', i18n.t("bg_light", context), i18n.t("bg_light_desc", context)),
        ('DARK', i18n.t("bg_dark", context), i18n.t("bg_dark_desc", context)),
        ('CUSTOM', i18n.t("bg_custom", context), i18n.t("bg_custom_desc", context)),
    ]
    _enum_items_cache[f"thumb_bg_{lang}"] = items
    return items


def _on_discrete_prop_update(self, context):
    global _in_constant_guard
    if _in_constant_guard:
        return
    _in_constant_guard = True
    try:
        operators.enforce_constant_slot_keyframes(self)
        self.update_tag()
        if context and context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
    finally:
        _in_constant_guard = False


def _sync_owner_rig_vis(owner, context=None):
    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    head = None
    if owner.type == 'ARMATURE' and scene is not None:
        head = face_library._find_head_for_armature(owner, scene)
    elif owner.get("rbx_face_setup"):
        head = owner
    if head is None:
        return None
    mode = head.get("rbx_face_mode", getattr(scene, "rbx_face_setup_mode", 'HYBRID'))
    sw = int(getattr(owner, "rbx_face_layer_switch", 0))
    pupil_on = (mode == 'PUPIL_EYE') or (mode == 'HYBRID' and sw == 2)
    dual = bool(getattr(owner, "rbx_face_dual_eyes", False)) and not pupil_on
    head["rbx_face_dual_eyes"] = dual
    head["rbx_face_last_layer_switch"] = sw
    rig_obj = face_library.get_face_rig_object(head)
    main_arm = owner if owner.type == 'ARMATURE' else None
    shader_setup.sync_face_rig_visibility(rig_obj, mode, main_arm, dual_eyes=dual, layer_switch=sw)
    head.update_tag()
    return head


def _on_layer_switch_update(self, context):
    global _in_constant_guard, _in_layer_switch_guard
    if _in_layer_switch_guard:
        return
    _in_layer_switch_guard = True
    try:
        _sync_owner_rig_vis(self, context)
        if not _in_constant_guard:
            _in_constant_guard = True
            try:
                operators.enforce_constant_slot_keyframes(self)
            finally:
                _in_constant_guard = False
        self.update_tag()
        if context and context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
    finally:
        _in_layer_switch_guard = False


def _copy_bone_pose(rig_obj, src_name, dst_names, autokey=False, frame=1):
    if rig_obj is None or rig_obj.type != 'ARMATURE':
        return
    src = rig_obj.pose.bones.get(src_name)
    if src is None:
        return
    for dname in dst_names:
        dst = rig_obj.pose.bones.get(dname)
        if dst is None:
            continue
        dst.location = src.location.copy()
        dst.rotation_euler = src.rotation_euler.copy()
        dst.rotation_quaternion = src.rotation_quaternion.copy()
        dst.scale = src.scale.copy()
        if autokey:
            operators.insert_bone_keyframe(rig_obj, dname, frame)
    rig_obj.update_tag()


def _on_obj_extra_update(self, context):
    """Toggle Pro Extra / FX Layer cleanly and sync rig bone visibility."""
    global _in_constant_guard
    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    autokey = bool(scene is not None and getattr(scene, "rbx_face_autokey", False))
    cur_frame = int(scene.frame_current) if scene is not None else 1
    _sync_owner_rig_vis(self, context)
    if autokey:
        operators.insert_prop_keyframe(self, "rbx_face_extra_enabled", cur_frame, 'CONSTANT')
    if not _in_constant_guard:
        _in_constant_guard = True
        try:
            operators.enforce_constant_slot_keyframes(self)
        finally:
            _in_constant_guard = False
    self.update_tag()
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_obj_pupil_clip_update(self, context):
    """Toggle Eye-Alpha clipping on Pupil Layer (supports both 2D Plane and Cylindrical 360° without resetting keyframes)."""
    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    head, owner = face_library.resolve_target_rig(context)
    if head is not None and head.get("rbx_face_setup"):
        disp = head.get("rbx_face_display_mode", getattr(scene, "rbx_face_display_mode", 'PLANE') if scene else 'PLANE')
        has_clip_node = False
        if disp == 'SHADER':
            for mat in (head.data.materials or []):
                if mat and mat.use_nodes and mat.node_tree.nodes.get(shader_setup.NODE_PREFIX + "CylPupilClip"):
                    has_clip_node = True
                    break
        else:
            for ch in head.children:
                if "EyePlane" in ch.name and ch.type == 'MESH' and ch.data.materials:
                    mat = ch.data.materials[0]
                    if mat and mat.use_nodes and mat.node_tree.nodes.get(shader_setup.NODE_PREFIX + "PupilClip"):
                        has_clip_node = True
                        break
        if not has_clip_node and owner is not None:
            mode = head.get("rbx_face_mode", getattr(scene, "rbx_face_setup_mode", 'HYBRID'))
            dual = bool(getattr(owner, "rbx_face_dual_eyes", False)) and mode not in ('PUPIL_EYE',)
            shader_setup.setup_head_face_shader(
                head, owner, mode=mode, keep_rig=True, context=context,
                display_mode=disp, dual_eyes=dual,
            )
        head.update_tag()
    if scene is not None and getattr(scene, "rbx_face_autokey", False):
        operators.insert_prop_keyframe(self, "rbx_face_pupil_clip", int(scene.frame_current), 'CONSTANT')
    self.update_tag()
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_obj_pupil_update(self, context):
    """Toggle Pupil Layer cleanly — automatically turns Dual Eyes OFF when Pupil is enabled."""
    global _in_constant_guard, _in_dual_eyes_guard
    if _in_dual_eyes_guard:
        return
    _in_dual_eyes_guard = True
    try:
        scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
        cur_pu = bool(self.rbx_face_pupil_enabled)
        autokey = bool(scene is not None and getattr(scene, "rbx_face_autokey", False))
        cur_frame = int(scene.frame_current) if scene is not None else 1

        if cur_pu and bool(getattr(self, "rbx_face_dual_eyes", False)):
            # Pupil is Single-Eye only for now: automatically disable Dual Eyes & carry Eye pose/slot over
            head, _owner = face_library.resolve_target_rig(context)
            rig_obj = face_library.get_face_rig_object(head) if head is not None else None
            if rig_obj is not None:
                _copy_bone_pose(rig_obj, "LeftEye_Ctrl", ("Eye_Ctrl",), autokey=autokey, frame=cur_frame)
            if int(getattr(self, "rbx_eye_index", 0)) == 0:
                fallback_e = int(getattr(self, "rbx_left_eye_index", 0)) or int(getattr(self, "rbx_right_eye_index", 0))
                if fallback_e > 0:
                    self.rbx_eye_index = fallback_e
            if autokey:
                has_de_keys = any(
                    fc.data_path == "rbx_face_dual_eyes" and len(fc.keyframe_points) > 0
                    for fc in operators.iter_object_fcurves(self)
                )
                if not has_de_keys and cur_frame > scene.frame_start:
                    _in_constant_guard = True
                    try:
                        self.rbx_face_dual_eyes = True
                        operators.insert_prop_keyframe(self, "rbx_face_dual_eyes", scene.frame_start, 'CONSTANT')
                    finally:
                        _in_constant_guard = False
            self.rbx_face_dual_eyes = False
            if autokey:
                operators.insert_prop_keyframe(self, "rbx_face_dual_eyes", cur_frame, 'CONSTANT')
                operators.insert_prop_keyframe(self, "rbx_eye_index", cur_frame, 'CONSTANT')

        _sync_owner_rig_vis(self, context)

        if autokey:
            has_pu_keys = any(
                fc.data_path == "rbx_face_pupil_enabled" and len(fc.keyframe_points) > 0
                for fc in operators.iter_object_fcurves(self)
            )
            if not has_pu_keys and cur_frame > scene.frame_start:
                _in_constant_guard = True
                try:
                    self.rbx_face_pupil_enabled = not cur_pu
                    operators.insert_prop_keyframe(self, "rbx_face_pupil_enabled", scene.frame_start, 'CONSTANT')
                    self.rbx_face_pupil_enabled = cur_pu
                finally:
                    _in_constant_guard = False
            operators.insert_prop_keyframe(self, "rbx_face_pupil_enabled", cur_frame, 'CONSTANT')

        if not _in_constant_guard:
            _in_constant_guard = True
            try:
                operators.enforce_constant_slot_keyframes(self)
            finally:
                _in_constant_guard = False
        self.update_tag()
        if context and context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
    finally:
        _in_dual_eyes_guard = False


def _on_obj_dual_eyes_update(self, context):
    """Toggle Dual Eye Rigs seamlessly — locked OFF while Pupil Layer is active."""
    global _in_constant_guard, _in_dual_eyes_guard
    if _in_dual_eyes_guard:
        return
    _in_dual_eyes_guard = True
    try:
        scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
        cur_val = bool(self.rbx_face_dual_eyes)
        head_chk, _ = face_library.resolve_target_rig(context)
        active_mode = head_chk.get("rbx_face_mode", getattr(scene, "rbx_face_setup_mode", 'HYBRID')) if head_chk else (getattr(scene, "rbx_face_setup_mode", 'HYBRID') if scene else 'HYBRID')
        cur_sw = int(getattr(self, "rbx_face_layer_switch", 0))
        pupil_active = (active_mode == 'PUPIL_EYE') or (active_mode == 'HYBRID' and cur_sw == 2)
        if cur_val and pupil_active:
            # Dual Eye Rigs cannot be enabled while Pupil Eye mode/layer is active
            self.rbx_face_dual_eyes = False
            if context and context.screen:
                for area in context.screen.areas:
                    area.tag_redraw()
            return
        autokey = bool(scene is not None and getattr(scene, "rbx_face_autokey", False))
        cur_frame = int(scene.frame_current) if scene is not None else 1

        # Seamlessly carry over Eye + Pupil bone transforms & PNG slots on Single <-> Dual transition
        head, _owner = face_library.resolve_target_rig(context)
        rig_obj = face_library.get_face_rig_object(head) if head is not None else None
        if rig_obj is not None:
            if cur_val:
                # Single -> Dual: copy Eye_Ctrl -> Left/RightEye_Ctrl and Pupil_Ctrl -> Left/RightPupil_Ctrl
                _copy_bone_pose(rig_obj, "Eye_Ctrl", ("LeftEye_Ctrl", "RightEye_Ctrl"), autokey=autokey, frame=cur_frame)
                _copy_bone_pose(rig_obj, "Pupil_Ctrl", ("LeftPupil_Ctrl", "RightPupil_Ctrl"), autokey=autokey, frame=cur_frame)
                if int(getattr(self, "rbx_eye_index", 0)) > 0:
                    if int(getattr(self, "rbx_left_eye_index", 0)) == 0:
                        self.rbx_left_eye_index = int(self.rbx_eye_index)
                    if int(getattr(self, "rbx_right_eye_index", 0)) == 0:
                        self.rbx_right_eye_index = int(self.rbx_eye_index)
                if int(getattr(self, "rbx_pupil_index", 0)) > 0:
                    if int(getattr(self, "rbx_left_pupil_index", 0)) == 0:
                        self.rbx_left_pupil_index = int(self.rbx_pupil_index)
                    if int(getattr(self, "rbx_right_pupil_index", 0)) == 0:
                        self.rbx_right_pupil_index = int(self.rbx_pupil_index)
                if autokey:
                    operators.insert_prop_keyframe(self, "rbx_left_eye_index", cur_frame, 'CONSTANT')
                    operators.insert_prop_keyframe(self, "rbx_right_eye_index", cur_frame, 'CONSTANT')
                    if bool(getattr(self, "rbx_face_pupil_enabled", False)):
                        operators.insert_prop_keyframe(self, "rbx_left_pupil_index", cur_frame, 'CONSTANT')
                        operators.insert_prop_keyframe(self, "rbx_right_pupil_index", cur_frame, 'CONSTANT')
            else:
                # Dual -> Single: carry LeftEye/LeftPupil transforms & slots back to Eye_Ctrl/Pupil_Ctrl
                _copy_bone_pose(rig_obj, "LeftEye_Ctrl", ("Eye_Ctrl",), autokey=autokey, frame=cur_frame)
                _copy_bone_pose(rig_obj, "LeftPupil_Ctrl", ("Pupil_Ctrl",), autokey=autokey, frame=cur_frame)
                if int(getattr(self, "rbx_eye_index", 0)) == 0:
                    fallback_e = int(getattr(self, "rbx_left_eye_index", 0)) or int(getattr(self, "rbx_right_eye_index", 0))
                    if fallback_e > 0:
                        self.rbx_eye_index = fallback_e
                if int(getattr(self, "rbx_pupil_index", 0)) == 0:
                    fallback_p = int(getattr(self, "rbx_left_pupil_index", 0)) or int(getattr(self, "rbx_right_pupil_index", 0))
                    if fallback_p > 0:
                        self.rbx_pupil_index = fallback_p
                if autokey:
                    operators.insert_prop_keyframe(self, "rbx_eye_index", cur_frame, 'CONSTANT')
                    if bool(getattr(self, "rbx_face_pupil_enabled", False)):
                        operators.insert_prop_keyframe(self, "rbx_pupil_index", cur_frame, 'CONSTANT')

        _sync_owner_rig_vis(self, context)

        if autokey:
            has_de_keys = any(
                fc.data_path == "rbx_face_dual_eyes" and len(fc.keyframe_points) > 0
                for fc in operators.iter_object_fcurves(self)
            )
            if not has_de_keys and scene.frame_current > scene.frame_start:
                # Anchor previous eye mode at frame_start so earlier frames keep their original Single/Dual eye mode!
                _in_constant_guard = True
                try:
                    self.rbx_face_dual_eyes = not cur_val
                    operators.insert_prop_keyframe(self, "rbx_face_dual_eyes", scene.frame_start, 'CONSTANT')
                    self.rbx_face_dual_eyes = cur_val
                finally:
                    _in_constant_guard = False
            operators.insert_prop_keyframe(self, "rbx_face_dual_eyes", scene.frame_current, 'CONSTANT')
            operators.keyframe_switch_slots(self, scene.frame_current, scene.frame_start)

        if not _in_constant_guard:
            _in_constant_guard = True
            try:
                operators.enforce_constant_slot_keyframes(self)
            finally:
                _in_constant_guard = False

        self.update_tag()
        if context and context.screen:
            for area in context.screen.areas:
                area.tag_redraw()
    finally:
        _in_dual_eyes_guard = False


def _on_limit_toggle_update(self, context):
    head, _owner = face_library.resolve_target_rig(context)
    if head is None:
        return
    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    rig_obj = face_library.get_face_rig_object(head)
    lim_on = bool(self.rbx_face_limit_enabled)
    if rig_obj is not None:
        shader_setup.apply_rig_bone_limits(rig_obj, head, roblox_limit_enabled=lim_on, driver_owner=self)
        if lim_on:
            # Snap any bone currently outside the red front-face boundary right back inside!
            head_scale = rig_resolver.compute_head_frame(head, self).head_scale
            mx = head_scale * shader_setup.ROBLOX_LIMIT_X_FACTOR
            my = head_scale * shader_setup.ROBLOX_LIMIT_Y_FACTOR
            for bname in ("Face_Ctrl", "Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl", "LeftPupil_Ctrl", "RightPupil_Ctrl", "Mouth_Ctrl"):
                pb = rig_obj.pose.bones.get(bname)
                if pb is not None:
                    pb.location.x = max(-mx, min(mx, pb.location.x))
                    pb.location.y = max(-my, min(my, pb.location.y))
                    pb.location.z = 0.0
            rig_obj.update_tag()
    if scene is not None and getattr(scene, "rbx_face_autokey", False):
        operators.insert_prop_keyframe(self, "rbx_face_limit_enabled", int(scene.frame_current), 'CONSTANT')
    head.update_tag()
    self.update_tag()
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_show_bounds_update(self, context):
    scene = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    head, _owner = face_library.resolve_target_rig(context)
    if head is not None:
        head.update_tag()
    if scene is not None and getattr(scene, "rbx_face_autokey", False):
        operators.insert_prop_keyframe(self, "rbx_face_show_bounds", int(scene.frame_current), 'CONSTANT')
    self.update_tag()
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_display_mode_update(self, context):
    head, owner = face_library.resolve_target_rig(context)
    if head is None or owner is None or not head.get("rbx_face_setup"):
        return
    mode = head.get("rbx_face_mode", self.rbx_face_setup_mode)
    dual = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False)))
    shader_setup.setup_head_face_shader(
        head, owner, mode=mode, keep_rig=True, context=context,
        display_mode=self.rbx_face_display_mode,
        dual_eyes=dual,
    )
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_scene_dual_eyes_update(self, context):
    """Legacy Scene-level toggle compatibility: forward to active rig owner without frame_set."""
    head, owner = face_library.resolve_target_rig(context)
    if owner is not None and hasattr(owner, "rbx_face_dual_eyes"):
        if bool(owner.rbx_face_dual_eyes) != bool(self.rbx_face_dual_eyes):
            owner.rbx_face_dual_eyes = bool(self.rbx_face_dual_eyes)


def _has_channel_keys(owner, rig_obj, is_full):
    if is_full:
        if any(fc.data_path == "rbx_face_index" and len(fc.keyframe_points) > 0 for fc in operators.iter_object_fcurves(owner)):
            return True
        if rig_obj and any('pose.bones["Face_Ctrl"]' in fc.data_path and len(fc.keyframe_points) > 0 for fc in operators.iter_object_fcurves(rig_obj)):
            return True
    else:
        split_props = {"rbx_eye_index", "rbx_left_eye_index", "rbx_right_eye_index", "rbx_mouth_index"}
        if any(fc.data_path in split_props and len(fc.keyframe_points) > 0 for fc in operators.iter_object_fcurves(owner)):
            return True
        if rig_obj and any(
            any(bn in fc.data_path for bn in ("Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Mouth_Ctrl")) and len(fc.keyframe_points) > 0
            for fc in operators.iter_object_fcurves(rig_obj)
        ):
            return True
    return False


def _on_setup_mode_update(self, context):
    global _in_mode_update
    if _in_mode_update:
        return
    head, owner = face_library.resolve_target_rig(context)
    if head is None:
        return
    if owner is not None:
        new_m = self.rbx_face_setup_mode
        _in_dual_eyes_guard_prev = _in_dual_eyes_guard
        globals()["_in_dual_eyes_guard"] = True
        try:
            if new_m in ('FULL', 'SPLIT'):
                owner.rbx_face_pupil_enabled = False
                if new_m == 'FULL':
                    owner.rbx_face_dual_eyes = False
            elif new_m == 'PUPIL_EYE':
                owner.rbx_face_dual_eyes = False
                owner.rbx_face_pupil_enabled = True
            elif new_m == 'HYBRID':
                owner.rbx_face_pupil_enabled = False
        finally:
            globals()["_in_dual_eyes_guard"] = _in_dual_eyes_guard_prev
    dual = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))) if owner else False
    if owner is not None and head.get("rbx_face_setup"):
        old_mode = head.get("rbx_face_mode", "HYBRID")
        new_mode = self.rbx_face_setup_mode
        rig_obj = face_library.get_face_rig_object(head)

        # Smart non-destructive promotion: if user animated Full Face (or Split) and switches Mode
        # to the other side mid-animation, promote to HYBRID + auto-key Layer Switch (0 <-> 1)
        # so ZERO previous frames/keyframes are ever lost!
        promote_to_layer = None
        if old_mode == 'FULL' and new_mode == 'SPLIT' and _has_channel_keys(owner, rig_obj, is_full=True):
            promote_to_layer = (0, 1)
        elif old_mode == 'SPLIT' and new_mode == 'FULL' and _has_channel_keys(owner, rig_obj, is_full=False):
            promote_to_layer = (1, 0)

        if promote_to_layer is not None:
            old_sw, new_sw = promote_to_layer
            _in_mode_update = True
            try:
                self.rbx_face_setup_mode = 'HYBRID'
            finally:
                _in_mode_update = False
            has_sw_keys = any(
                fc.data_path == "rbx_face_layer_switch" and len(fc.keyframe_points) > 0
                for fc in operators.iter_object_fcurves(owner)
            )
            if not has_sw_keys:
                owner.rbx_face_layer_switch = old_sw
                operators.insert_prop_keyframe(owner, "rbx_face_layer_switch", self.frame_start, 'CONSTANT')
            owner.rbx_face_layer_switch = new_sw
            operators.insert_prop_keyframe(owner, "rbx_face_layer_switch", self.frame_current, 'CONSTANT')
            operators.keyframe_switch_rigs(rig_obj, dual, self.frame_current)
            shader_setup.setup_head_face_shader(
                head, owner, mode='HYBRID', keep_rig=True, context=context,
                display_mode=self.rbx_face_display_mode,
                dual_eyes=dual,
            )
        else:
            shader_setup.setup_head_face_shader(
                head, owner, mode=new_mode, keep_rig=True, context=context,
                display_mode=self.rbx_face_display_mode,
                dual_eyes=dual,
            )
    else:
        rig_obj = face_library.get_face_rig_object(head)
        main_arm = owner if (owner and owner.type == 'ARMATURE') else None
        shader_setup.sync_face_rig_visibility(
            rig_obj, self.rbx_face_setup_mode, main_arm, dual_eyes=dual
        )
    if context and context.view_layer:
        context.view_layer.update()
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_thumb_bg_update(self, context):
    # Lazy on-demand RAM-cached compositing inside draw() — zero 5-second freeze when picking CUSTOM colors!
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_lang_update(self, context):
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_tree_state_update(self, context):
    operators.save_gallery_state(self)
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def _on_autokey_update(self, context):
    if getattr(self, "rbx_face_autokey", False):
        operators.ensure_face_autokey_keyingset(self, enable_blender_autokey=True)
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


@persistent
def _rbxfa_depsgraph_handler(scene, depsgraph=None):
    """Automatically convert any newly keyed discrete face slot/switch keyframes (e.g. via 'I') to CONSTANT,
    and upgrade restrictive LocRot keying sets to LocRotScale whenever a FaceRig is being animated."""
    global _in_constant_guard
    if _in_constant_guard:
        return
    _in_constant_guard = True
    try:
        operators.enforce_constant_slot_keyframes()
        # Guard against community rigs (e.g. Aeresei R6) shipping with 'LocRot' keying set that drops Scale keys
        ctx = getattr(bpy, "context", None)
        vl = getattr(ctx, "view_layer", None) if ctx else None
        act = vl.objects.active if vl else None
        if act is not None and act.type == 'ARMATURE' and (act.get("rbx_facerig_head") or act.name.startswith("RBX_FaceRig_")):
            operators.ensure_face_autokey_keyingset(scene, enable_blender_autokey=False)
    except Exception:
        pass
    finally:
        _in_constant_guard = False


@persistent
def _rbxfa_frame_change_handler(scene, depsgraph=None):
    """Keep Full/Split Layer & Dual Eye Rig bone visibility synced live during timeline playback/scrubbing."""
    try:
        for obj in bpy.data.objects:
            if not obj.get("rbx_face_setup"):
                continue
            owner = getattr(obj, "rbx_ref_owner", None)
            if owner is None:
                owner_name = obj.get("rbx_face_driver_owner", "")
                owner = bpy.data.objects.get(owner_name) if owner_name else None
            if owner is None:
                continue
            cur_dual = bool(getattr(owner, "rbx_face_dual_eyes", False))
            cur_sw = int(getattr(owner, "rbx_face_layer_switch", 0))
            cur_pu = bool(getattr(owner, "rbx_face_pupil_enabled", False))
            cur_ex = bool(getattr(owner, "rbx_face_extra_enabled", False))
            if (
                bool(obj.get("rbx_face_dual_eyes", False)) != cur_dual
                or int(obj.get("rbx_face_last_layer_switch", -1)) != cur_sw
                or bool(obj.get("rbx_face_last_pupil", False)) != cur_pu
                or bool(obj.get("rbx_face_last_extra", False)) != cur_ex
            ):
                obj["rbx_face_dual_eyes"] = cur_dual
                obj["rbx_face_last_layer_switch"] = cur_sw
                obj["rbx_face_last_pupil"] = cur_pu
                obj["rbx_face_last_extra"] = cur_ex
                rig_obj = face_library.get_face_rig_object(obj)
                if rig_obj is not None:
                    mode = obj.get("rbx_face_mode", 'HYBRID')
                    main_arm = owner if owner.type == 'ARMATURE' else None
                    shader_setup.sync_face_rig_visibility(
                        rig_obj, mode, main_arm, dual_eyes=cur_dual, layer_switch=cur_sw
                    )
            # Live auto-hold for moving Look-At -> Influence 0.0 drop frames!
            # If LookAt_Target was moved/animated AFTER keying Influence=0 at cur_frame,
            # auto-refresh the unedited hold keyframe right as the timeline hits cur_frame.
            if bool(getattr(owner, "rbx_lookat_enabled", False)) and float(getattr(owner, "rbx_lookat_influence", 1.0)) <= 0.001:
                rig_obj = face_library.get_face_rig_object(obj)
                cur_f = int(scene.frame_current)
                if rig_obj is not None and rig_obj.type == 'ARMATURE':
                    # Check if cur_f is a 1->0 drop frame on owner.rbx_lookat_influence
                    is_drop_frame = False
                    for fc in operators.iter_object_fcurves(owner):
                        if fc.data_path == "rbx_lookat_influence":
                            kps = sorted(fc.keyframe_points, key=lambda k: k.co.x)
                            for idx_kp, kp in enumerate(kps):
                                if abs(kp.co.x - cur_f) < 0.01 and kp.co.y <= 0.001:
                                    if idx_kp > 0 and kps[idx_kp - 1].co.y > 0.5:
                                        is_drop_frame = True
                                    break
                            break
                    if is_drop_frame:
                        import json as _json
                        try:
                            auto_map = _json.loads(rig_obj.get("rbx_lookat_auto_baked", "") or "{}")
                        except Exception:
                            auto_map = {}
                        fkey = str(cur_f)
                        # Refresh if this frame was auto-baked (and not manually moved away by user) OR has no Eye_Ctrl key yet
                        entry = auto_map.get(fkey)
                        should_refresh = False
                        if isinstance(entry, dict) and entry:
                            still_auto = True
                            for bn, xy in entry.items():
                                pb = rig_obj.pose.bones.get(bn)
                                if pb is not None and (abs(pb.location.x - xy[0]) > 0.002 or abs(pb.location.y - xy[1]) > 0.002):
                                    still_auto = False
                                    break
                            if still_auto:
                                should_refresh = True
                            else:
                                auto_map.pop(fkey, None)
                                rig_obj["rbx_lookat_auto_baked"] = _json.dumps(auto_map)
                        else:
                            # If user keyed influence=0 via 'I' without an Eye_Ctrl key at cur_f, auto-bake it!
                            has_eye_kf_here = any(
                                any(bn in fc.data_path for bn in ("Eye_Ctrl", "LeftEye_Ctrl", "RightEye_Ctrl", "Pupil_Ctrl"))
                                and "location" in fc.data_path
                                and any(abs(kp.co.x - cur_f) < 0.01 for kp in fc.keyframe_points)
                                for fc in operators.iter_object_fcurves(rig_obj)
                            )
                            if not has_eye_kf_here:
                                should_refresh = True
                        if should_refresh and bpy.context is not None:
                            operators.hold_lookat_pose_on_bones(
                                owner, obj, bpy.context,
                                insert_kf=True, frame=cur_f, record_auto_bake=True,
                            )
    except Exception:
        pass


def register():
    face_library.ensure_default_library_dirs()
    for cls in ALL_CLASSES:
        bpy.utils.register_class(cls)

    # Native Blender ID PointerProperties (auto-remapped by Blender on Duplicate Collection / Shift+D / Ctrl+C-V!)
    bpy.types.Object.rbx_ref_head = PointerProperty(
        name="Linked RBX Head",
        type=bpy.types.Object,
        description="Native Object pointer to this rig/plane/target's Head mesh (auto-remaps on duplication)",
    )
    bpy.types.Object.rbx_ref_owner = PointerProperty(
        name="Linked RBX Driver Owner",
        type=bpy.types.Object,
        description="Native Object pointer to this character's main Armature/Owner (auto-remaps on duplication)",
    )
    bpy.types.Object.rbx_ref_facerig = PointerProperty(
        name="Linked RBX FaceRig",
        type=bpy.types.Object,
        description="Native Object pointer to this Head's RBX_FaceRig Armature (auto-remaps on duplication)",
    )
    bpy.types.Object.rbx_ref_lookat = PointerProperty(
        name="Linked RBX LookAt Target",
        type=bpy.types.Object,
        description="Native Object pointer to this Head's 3D Look-At Target (auto-remaps on duplication)",
    )

    # Object properties (stored on R6 Armature -> visible directly in Dope Sheet!)
    bpy.types.Object.rbx_face_index = IntProperty(
        name="Face Index",
        description="Full face slot number (0 = Original Face)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_eye_index = IntProperty(
        name="Eye Index",
        description="Eye slot number (0 = None / Original)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_left_eye_index = IntProperty(
        name="Left Eye Index",
        description="Left eye slot number (0 = None / Original)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_right_eye_index = IntProperty(
        name="Right Eye Index",
        description="Right eye slot number (0 = None / Original)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_pupil_index = IntProperty(
        name="Pupil Index",
        description="Pupil PNG slot number (0 = None, masked inside Eye PNG)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_left_pupil_index = IntProperty(
        name="Left Pupil Index",
        description="Left Pupil PNG slot number (0 = None, masked inside Left Eye PNG)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_right_pupil_index = IntProperty(
        name="Right Pupil Index",
        description="Right Pupil PNG slot number (0 = None, masked inside Right Eye PNG)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_face_pupil_enabled = BoolProperty(
        name="Pupil Layer (Göz Bebeği)",
        description="Enable movable Pupil layer (parented to Eye_Ctrl)",
        default=False,
        update=_on_obj_pupil_update,
    )
    bpy.types.Object.rbx_face_pupil_clip = BoolProperty(
        name="Pupil Eye-Bounds Mask",
        description="OFF = 1:1 Roblox Studio (pupil stays visible if it leaves the eye); ON = Clip pupil inside Eye PNG (Blender render only)",
        default=False,
        update=_on_obj_pupil_clip_update,
    )
    bpy.types.Object.rbx_mouth_index = IntProperty(
        name="Mouth Index",
        description="Mouth slot number (0 = None / Original)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    bpy.types.Object.rbx_extra_index = IntProperty(
        name="Extra / FX Index",
        description="Extra / FX #1 PNG slot number (0 = None)",
        default=0, min=0, max=500,
        update=_on_discrete_prop_update,
    )
    for _ei in range(2, shader_setup.MAX_EXTRA_LAYERS + 1):
        setattr(
            bpy.types.Object,
            f"rbx_extra_index_{_ei}",
            IntProperty(
                name=f"Extra / FX #{_ei} Index",
                description=f"Extra / FX #{_ei} PNG slot number (0 = None)",
                default=0, min=0, max=500,
                update=_on_discrete_prop_update,
            ),
        )
    bpy.types.Object.rbx_extra_layer_count = IntProperty(
        name="Extra FX Layer Count",
        description="Number of active Pro Extra / FX layers (1..8)",
        default=1, min=1, max=shader_setup.MAX_EXTRA_LAYERS,
    )
    bpy.types.Object.rbx_face_extra_enabled = BoolProperty(
        name="Extra / FX Layer (Pro)",
        description="Enable optional Pro Extra / FX overlay layer (blush, sweat, tears, glasses, stickers)",
        default=False,
        update=_on_obj_extra_update,
    )
    bpy.types.Object.rbx_face_layer_switch = IntProperty(
        name="Layer Switch (0=Full, 1=Split, 2=Pupil)",
        description="0 = Full Face, 1 = Eyes & Mouth, 2 = Pupil Eye (Master + Left/Right Pupils)",
        default=0, min=0, max=2,
        subtype='FACTOR',
        update=_on_layer_switch_update,
    )
    bpy.types.Object.rbx_face_dual_eyes = BoolProperty(
        name="Dual Eye Rigs (Left + Right)",
        description="When ON, switches eyes to separate LeftEye_Ctrl + RightEye_Ctrl rigs (keyframeable live during playback)",
        default=False,
        update=_on_obj_dual_eyes_update,
    )
    bpy.types.Object.rbx_face_limit_enabled = BoolProperty(
        name="Roblox Front Bounds",
        description="When ON, face/eye/mouth control bones stay within the Roblox front face boundary; when OFF, full 360° orbit",
        default=False,
        update=_on_limit_toggle_update,
    )
    bpy.types.Object.rbx_face_show_bounds = BoolProperty(
        name="Red Bounds Guide",
        description="Show red reference frame on the Head indicating the Roblox front face boundary",
        default=False,
        update=_on_show_bounds_update,
    )

    # Scene UI state
    bpy.types.Scene.rbx_face_lang = EnumProperty(
        name="Language / Dil",
        description="UI Language / Arayüz dili",
        items=[
            ('TR', "TR", "Türkçe arayüz"),
            ('EN', "EN", "English UI"),
        ],
        default='TR',
        update=_on_lang_update,
    )
    bpy.types.Scene.rbx_face_setup_mode = EnumProperty(
        name="Face Mode",
        description="Select the face rig setup mode",
        items=_get_setup_mode_items,
        update=_on_setup_mode_update,
    )
    bpy.types.Scene.rbx_face_dual_eyes = BoolProperty(
        name="Dual Eye Rigs (Left + Right)",
        description="Legacy scene property synced to the active rig's Dual Eye Rigs toggle",
        default=False,
        update=_on_scene_dual_eyes_update,
    )
    bpy.types.Scene.rbx_face_display_mode = EnumProperty(
        name="Face Display",
        description="Roblox 1:1 2D decal plane or 360° seamless cylindrical shader on Head",
        items=_get_display_mode_items,
        update=_on_display_mode_update,
    )
    bpy.types.Scene.rbx_face_catalog = EnumProperty(
        name="Face Catalog",
        items=face_library.get_face_catalog_items,
    )
    bpy.types.Scene.rbx_eye_catalog = EnumProperty(
        name="Eye Catalog",
        items=face_library.get_eye_catalog_items,
    )
    bpy.types.Scene.rbx_mouth_catalog = EnumProperty(
        name="Mouth Catalog",
        items=face_library.get_mouth_catalog_items,
    )
    bpy.types.Scene.rbx_extra_catalog = EnumProperty(
        name="Extra / FX Catalog",
        items=face_library.get_extra_catalog_items,
    )
    bpy.types.Scene.rbx_face_autokey = BoolProperty(
        name="Auto-Key",
        description="Automatically insert Constant expression keyframes and Location/Rotation/Scale bone keyframes",
        default=True,
        update=_on_autokey_update,
    )
    bpy.types.Scene.rbx_thumb_bg_mode = EnumProperty(
        name="Preview Background",
        description="Background contrast for transparent face thumbnails",
        items=_get_thumb_bg_items,
        update=_on_thumb_bg_update,
    )
    bpy.types.Scene.rbx_thumb_bg_color = FloatVectorProperty(
        name="Custom Background Color",
        subtype='COLOR',
        size=3,
        min=0.0, max=1.0,
        default=(0.75, 0.78, 0.82),
        update=_on_thumb_bg_update,
    )
    # Export channel filters
    bpy.types.Scene.rbx_export_face = BoolProperty(
        name="Full Face",
        description="Include Full Face channel in export",
        default=True,
    )
    bpy.types.Scene.rbx_export_eye = BoolProperty(
        name="Eyes",
        description="Include Eyes channel in export",
        default=True,
    )
    bpy.types.Scene.rbx_export_mouth = BoolProperty(
        name="Mouth",
        description="Include Mouth channel in export",
        default=True,
    )
    bpy.types.Scene.rbx_export_extra = BoolProperty(
        name="Extra FX",
        description="Include Pro Extra / FX layer in export",
        default=True,
    )
    bpy.types.Scene.rbx_export_transforms = BoolProperty(
        name="Motion",
        description="Include control bone location keyframes in export",
        default=True,
    )
    bpy.types.Scene.rbx_export_scale = BoolProperty(
        name="Scale",
        description="Include control bone scale keyframes in export (when OFF, scale stays 1.0)",
        default=False,
    )
    bpy.types.Scene.rbx_export_busy = BoolProperty(
        name="Export Busy",
        description="True while chunked JSON baking is running",
        default=False,
        options={'SKIP_SAVE'},
    )
    bpy.types.Scene.rbx_export_progress = FloatProperty(
        name="Export Progress",
        description="JSON baking progress percentage",
        default=0.0,
        min=0.0,
        max=100.0,
        subtype='PERCENTAGE',
        options={'SKIP_SAVE'},
    )
    bpy.types.Scene.rbx_export_status = StringProperty(
        name="Export Status",
        description="Live status message while baking JSON",
        default="",
        options={'SKIP_SAVE'},
    )
    # Collapsible UI sections & IK-Helper-style page tabs
    bpy.types.Scene.rbx_ui_tab = EnumProperty(
        name="Active Page",
        items=[
            ('FACE', "Face", "Face, Eyes & Mouth expression controls"),
            ('BLINK', "Auto-Blink", "Automatic blinking keyframe generator"),
            ('SETUP', "Rig & Setup", "Head setup, mode, display and library folders"),
            ('EXPORT', "Export", "Export to Kanır RBX Face Importer / JSON"),
            ('SETTINGS', "Settings", "Language and automated full test animation tools"),
        ],
        default='FACE',
    )
    bpy.types.Scene.rbx_test_order_mode = EnumProperty(
        name="Test Order",
        description="Choose whether expressions are picked randomly or sequentially during the full test animation",
        items=[
            ('RANDOM', "Random", "Pick fresh random expressions from each catalog"),
            ('SEQUENTIAL', "Sequential", "Walk through expressions in slot order (1, 2, 3...)"),
        ],
        default='RANDOM',
    )
    bpy.types.Scene.rbx_test_step_frames = IntProperty(
        name="Step Frames",
        description="Number of frames per animation beat in the generated full test animation",
        default=12,
        min=4,
        max=60,
    )
    bpy.types.Scene.rbx_test_include_motion = BoolProperty(
        name="Include Move/Rotate/Scale",
        description="Animate position sliding, 2D roll rotation, and squash & stretch scaling on all control bones",
        default=True,
    )
    bpy.types.Scene.rbx_test_include_orbit = BoolProperty(
        name="Include 360° Head Orbit",
        description="Sweep the face around the sides and back of the head (360° orbit) in addition to local front shifts",
        default=True,
    )
    bpy.types.Scene.rbx_test_use_packs = BoolProperty(
        name="Smart-Match Organized Packs",
        description="Automatically pull matching Full Faces, Left/Right Dual Eyes, Pupil Backgrounds, Pupils, Mouths & FX from pack/",
        default=True,
    )
    bpy.types.Scene.rbx_test_include_extra = BoolProperty(
        name="Include Extra / FX",
        description="Include a Multi-FX / Extra layer stage when Extra PNGs are available",
        default=True,
    )
    bpy.types.Scene.rbx_test_extra_layers = IntProperty(
        name="Multi-FX Layers",
        description="Number of concurrent Extra / FX layers (1-3) to animate simultaneously in the Multi-FX stage",
        default=3,
        min=1,
        max=3,
    )
    bpy.types.Scene.rbx_blink_start_frame = IntProperty(
        name="Start Frame",
        description="First frame where automatic blinking starts",
        default=1,
        min=0,
    )
    bpy.types.Scene.rbx_blink_end_frame = IntProperty(
        name="End Frame",
        description="Last frame where automatic blinking stops",
        default=120,
        min=1,
    )
    bpy.types.Scene.rbx_blink_use_end_frame = BoolProperty(
        name="Use End Frame",
        description="Blink strictly between Start and End frames (when OFF, blinks until Scene End Frame)",
        default=True,
    )
    bpy.types.Scene.rbx_blink_interval_sec = bpy.props.FloatProperty(
        name="Interval (sec)",
        description="Average time between blinks in seconds",
        default=2.5,
        min=0.3,
        max=15.0,
        step=10,
        precision=2,
    )
    bpy.types.Scene.rbx_blink_random_sec = bpy.props.FloatProperty(
        name="Randomness (±sec)",
        description="Natural random timing variation added/subtracted to each blink interval",
        default=0.6,
        min=0.0,
        max=5.0,
        step=10,
        precision=2,
    )
    bpy.types.Scene.rbx_blink_duration_frames = IntProperty(
        name="Closed Duration (frames)",
        description="How many frames the eyes stay closed during each blink",
        default=3,
        min=1,
        max=20,
    )
    bpy.types.Scene.rbx_blink_eye_slot = IntProperty(
        name="Blink Eye Slot",
        description="Eye PNG slot used when blinking (Single Eye mode)",
        default=0,
        min=0,
    )
    bpy.types.Scene.rbx_blink_left_slot = IntProperty(
        name="Left Blink Slot",
        description="Left Eye PNG slot used when blinking (Dual Eyes mode)",
        default=0,
        min=0,
    )
    bpy.types.Scene.rbx_blink_right_slot = IntProperty(
        name="Right Blink Slot",
        description="Right Eye PNG slot used when blinking (Dual Eyes mode)",
        default=0,
        min=0,
    )
    bpy.types.Scene.rbx_blink_hide_pupil = BoolProperty(
        name="Hide Pupils During Blink",
        description="Automatically hide pupils during eye blinks in Pupil Eye / Hybrid mode",
        default=True,
    )
    bpy.types.Scene.rbx_ui_sec_lang = BoolProperty(name="Language", default=False)
    bpy.types.Scene.rbx_ui_sec_setup = BoolProperty(name="Setup", default=True)
    bpy.types.Scene.rbx_ui_sec_rig = BoolProperty(name="Control Rig", default=True)
    bpy.types.Scene.rbx_ui_sec_lookat = BoolProperty(name="3D Look-At", default=False)
    bpy.types.Scene.rbx_ui_sec_idle = BoolProperty(name="Idle Sequencer", default=True)
    bpy.types.Scene.rbx_ui_sec_tools = BoolProperty(name="Tools", default=True)
    bpy.types.Scene.rbx_ui_sec_override = BoolProperty(name="Custom Rig Override", default=False)

    # --- Optional Manual Custom Rig Override (per-object fallback for non-standard rigs) ---
    bpy.types.Object.rbx_override_head = PointerProperty(
        name="Head Mesh Override",
        description="Optional manual Head mesh selection for custom rigs that cannot be auto-detected",
        type=bpy.types.Object,
        poll=lambda self, obj: obj is not None and obj.type == 'MESH',
    )
    bpy.types.Object.rbx_override_bone = StringProperty(
        name="Head Bone Override",
        description="Optional manual Head bone name inside the driving Armature (leave empty for Auto)",
        default="",
    )

    # --- 3D Look-At Constraint properties (per-character on owner) ---
    bpy.types.Object.rbx_lookat_enabled = BoolProperty(
        name="3D Look-At Target",
        description="Enable 60 FPS Blender Constraint 3D Look-At Target (RBX_LookTarget)",
        default=False,
        update=_on_lookat_update,
    )
    bpy.types.Object.rbx_lookat_channel = EnumProperty(
        name="Look-At Bone",
        description="Which face control bone tracks the 3D Look-At target",
        items=[
            ('PUPIL', "Pupil_Ctrl", "Move Master Pupil_Ctrl toward the 3D target"),
            ('EYE', "Eye_Ctrl", "Move Eye_Ctrl toward the 3D target"),
            ('BOTH', "Eye + Pupil", "Move both Eye_Ctrl and Pupil_Ctrl toward the 3D target"),
        ],
        default='PUPIL',
        update=_on_lookat_update,
    )
    bpy.types.Object.rbx_lookat_influence = FloatProperty(
        name="Look-At Influence",
        description="Blend strength of 3D Look-At (0 = free manual animation, 1 = locked to target). Keyframeable!",
        default=1.0,
        min=0.0,
        max=1.0,
        subtype='FACTOR',
        update=_on_lookat_influence_update,
    )
    bpy.types.Object.rbx_lookat_range_x = FloatProperty(
        name="Horizontal Range",
        description="Horizontal 3D Look-At tracking multiplier (1.0 = exact 1:1 target alignment across 360°)",
        default=1.0,
        min=0.10,
        max=1.50,
        step=5,
        precision=2,
        update=_on_lookat_update,
    )
    bpy.types.Object.rbx_lookat_range_y = FloatProperty(
        name="Vertical Range",
        description="Vertical 3D Look-At tracking multiplier (1.0 = exact 1:1 target alignment)",
        default=1.0,
        min=0.10,
        max=1.50,
        step=5,
        precision=2,
        update=_on_lookat_update,
    )

    # --- Custom Idle Face Loop Sequencer properties ---
    bpy.types.Scene.rbx_idle_eye_steps = CollectionProperty(type=RBXFA_IdleStepItem)
    bpy.types.Scene.rbx_idle_mouth_steps = CollectionProperty(type=RBXFA_IdleStepItem)
    bpy.types.Scene.rbx_idle_eye_order = StringProperty(
        name="Eye Order",
        description="Play order of Eye step numbers separated by spaces or commas (e.g. '1 3 2' or '1 2 1 3')",
        default="1 2",
    )
    bpy.types.Scene.rbx_idle_mouth_order = StringProperty(
        name="Mouth Order",
        description="Play order of Mouth step numbers separated by spaces or commas (e.g. '1 3 2')",
        default="1 2",
    )
    bpy.types.Scene.rbx_idle_start_frame = IntProperty(name="Start Frame", default=1, min=0)
    bpy.types.Scene.rbx_idle_end_frame = IntProperty(name="End Frame", default=120, min=1)
    bpy.types.Scene.rbx_idle_use_timeline = BoolProperty(
        name="Use Timeline Range",
        description="Generate Idle loop across the scene's Start..End timeline range",
        default=True,
    )
    bpy.types.Scene.rbx_idle_loop_fill = BoolProperty(
        name="Loop Until End",
        description="Repeat the custom order until End Frame (when OFF, plays the order once)",
        default=True,
    )
    bpy.types.Scene.rbx_idle_apply_eye = BoolProperty(name="Apply Eye Sequence", default=True)
    bpy.types.Scene.rbx_idle_apply_mouth = BoolProperty(name="Apply Mouth Sequence", default=True)

    # --- Reddit-style Collapsible Catalog Tree state (persisted across popups & restarts) ---
    bpy.types.Scene.rbx_tree_remember_last = BoolProperty(
        name="Remember Last Folder",
        description="Always reopen Face Gallery at the last clicked folder/page and remember open/closed tree branches",
        default=True,
        update=_on_tree_state_update,
    )
    bpy.types.Scene.rbx_tree_open_face = BoolProperty(name="Faces", default=True, update=_on_tree_state_update)
    bpy.types.Scene.rbx_tree_open_eye = BoolProperty(name="Eyes", default=True, update=_on_tree_state_update)
    bpy.types.Scene.rbx_tree_open_mouth = BoolProperty(name="Mouths", default=True, update=_on_tree_state_update)
    bpy.types.Scene.rbx_tree_open_extra = BoolProperty(name="Extras / FX", default=True, update=_on_tree_state_update)
    bpy.types.Scene.rbx_tree_open_pack = BoolProperty(name="Packs", default=False, update=_on_tree_state_update)
    bpy.types.Scene.rbx_tree_open_paths = StringProperty(name="Open Subfolder Paths (JSON)", default="[]")
    bpy.types.Scene.rbx_tree_browse_kind = StringProperty(name="Browse Kind", default="FACE")
    bpy.types.Scene.rbx_tree_browse_cat = StringProperty(name="Browse Catalog", default="__ALL__")
    bpy.types.Scene.rbx_tree_drag_path = StringProperty(name="Picked PNG Path for Drop", default="")
    bpy.types.Scene.rbx_tree_multi_paths = StringProperty(name="Selected PNG Paths (JSON)", default="[]")
    bpy.types.Scene.rbx_tree_last_idx = IntProperty(name="Last Selected Gallery Index", default=-1)
    bpy.types.Scene.rbx_tree_page = IntProperty(name="Gallery Page", default=0, min=0)

    if _rbxfa_depsgraph_handler not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_rbxfa_depsgraph_handler)
    if _rbxfa_frame_change_handler not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(_rbxfa_frame_change_handler)


def unregister():
    try:
        live_bridge.stop_bridge()
    except Exception:
        pass
    if _rbxfa_depsgraph_handler in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_rbxfa_depsgraph_handler)
    if _rbxfa_frame_change_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(_rbxfa_frame_change_handler)

    face_library.clear_previews()

    for prop in (
        "rbx_tree_page", "rbx_tree_last_idx", "rbx_tree_multi_paths",
        "rbx_tree_drag_path", "rbx_tree_browse_cat", "rbx_tree_browse_kind",
        "rbx_tree_open_paths",
        "rbx_tree_open_pack", "rbx_tree_open_extra", "rbx_tree_open_mouth", "rbx_tree_open_eye", "rbx_tree_open_face",
        "rbx_tree_remember_last",
        "rbx_idle_apply_mouth", "rbx_idle_apply_eye", "rbx_idle_loop_fill", "rbx_idle_use_timeline",
        "rbx_idle_end_frame", "rbx_idle_start_frame", "rbx_idle_mouth_order", "rbx_idle_eye_order",
        "rbx_idle_mouth_steps", "rbx_idle_eye_steps",
        "rbx_ui_sec_override", "rbx_ui_sec_tools", "rbx_ui_sec_idle", "rbx_ui_sec_lookat", "rbx_ui_sec_rig", "rbx_ui_sec_setup", "rbx_ui_sec_lang",
        "rbx_blink_hide_pupil", "rbx_blink_right_slot", "rbx_blink_left_slot", "rbx_blink_eye_slot",
        "rbx_blink_duration_frames", "rbx_blink_random_sec", "rbx_blink_interval_sec",
        "rbx_test_extra_layers", "rbx_test_include_extra", "rbx_test_use_packs", "rbx_test_include_orbit", "rbx_test_include_motion", "rbx_test_step_frames", "rbx_test_order_mode",
        "rbx_blink_use_end_frame", "rbx_blink_end_frame", "rbx_blink_start_frame", "rbx_ui_tab",
        "rbx_export_status", "rbx_export_progress", "rbx_export_busy",
        "rbx_export_scale", "rbx_export_transforms", "rbx_export_extra", "rbx_export_mouth", "rbx_export_eye", "rbx_export_face",
        "rbx_thumb_bg_color", "rbx_thumb_bg_mode",
        "rbx_face_autokey", "rbx_extra_catalog", "rbx_mouth_catalog", "rbx_eye_catalog",
        "rbx_face_catalog", "rbx_face_dual_eyes", "rbx_face_display_mode", "rbx_face_setup_mode", "rbx_face_lang",
    ):
        if hasattr(bpy.types.Scene, prop):
            delattr(bpy.types.Scene, prop)

    for prop in (
        "rbx_override_bone", "rbx_override_head",
        "rbx_ref_lookat", "rbx_ref_facerig", "rbx_ref_owner", "rbx_ref_head",
        "rbx_lookat_range_y", "rbx_lookat_range_x", "rbx_lookat_influence", "rbx_lookat_channel", "rbx_lookat_enabled",
        "rbx_face_show_bounds", "rbx_face_limit_enabled", "rbx_face_extra_enabled", "rbx_extra_layer_count",
        "rbx_face_pupil_clip", "rbx_face_pupil_enabled", "rbx_face_dual_eyes",
        "rbx_face_layer_switch", "rbx_extra_index", "rbx_mouth_index", "rbx_right_pupil_index",
        "rbx_left_pupil_index", "rbx_pupil_index", "rbx_right_eye_index", "rbx_left_eye_index",
        "rbx_eye_index", "rbx_face_index",
    ) + tuple(f"rbx_extra_index_{i}" for i in range(2, shader_setup.MAX_EXTRA_LAYERS + 1)):
        if hasattr(bpy.types.Object, prop):
            delattr(bpy.types.Object, prop)

    for cls in reversed(ALL_CLASSES):
        bpy.utils.unregister_class(cls)
