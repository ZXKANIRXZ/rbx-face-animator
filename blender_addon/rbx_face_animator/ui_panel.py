import bpy
from bpy.props import StringProperty

from . import face_library, i18n, live_bridge, operators, shader_setup


class RBXFA_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    faces_dir: StringProperty(
        name="Custom Library Folder (Optional)",
        description="Leave empty to automatically use the built-in faces/, eyes/, mouths/ folders inside this Blender add-on",
        subtype='DIR_PATH',
        default="",
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "faces_dir")
        row = layout.row(align=True)
        row.operator("rbxfa.pick_library_folder", text="Select Folder...", icon='FILE_FOLDER')
        row.operator("rbxfa.reset_library_folder", text="Auto (Add-on Built-in)", icon='LOOP_BACK')
        layout.label(text=f"Active: {face_library.get_faces_dir(context)}", icon='INFO')


def _draw_active_preview_card(layout, context, head, owner, kind, title, manifest_key, idx_prop, prop_holder=None):
    """Draw a clean clickable thumbnail card that opens the custom Catalog+Gallery popup!"""
    if kind in ('EYE', 'LEFT_EYE', 'RIGHT_EYE', 'PUPIL', 'LEFT_PUPIL', 'RIGHT_PUPIL', 'BLINK_EYE', 'BLINK_LEFT', 'BLINK_RIGHT'):
        lib_kind = 'EYE'
    elif kind == 'EXTRA' or str(kind).startswith("EXTRA_"):
        lib_kind = 'EXTRA'
    else:
        lib_kind = kind
    box = layout.box()
    hdr = box.row(align=True)
    hdr_icon = 'IMAGE_DATA' if kind == 'FACE' else ('HIDE_OFF' if lib_kind == 'EYE' else ('SHADERFX' if lib_kind == 'EXTRA' else 'SPEAKER'))
    hdr.label(text=title, icon=hdr_icon)
    op_of = hdr.operator("rbxfa.open_folder", text="", icon='FILE_FOLDER')
    op_of.kind = lib_kind

    holder = prop_holder if prop_holder is not None else owner
    cur_slot = getattr(holder, idx_prop, 0)
    manifest = operators.get_manifest_dict(head, manifest_key)
    info = manifest.get(cur_slot, {})
    cur_name = info.get("name", i18n.t("orig_face", context) if kind == 'FACE' else i18n.t("none_orig", context))
    cur_id = info.get("asset_id", "")
    cur_cat = info.get("catalog", "")

    # Resolve preview icon for current slot with current background mode
    bg_mode, bg_col = face_library.get_thumb_bg_settings(context)
    icon_id = 0
    if cur_slot == 0 and kind == 'FACE':
        orig_path = head.get("rbx_face_orig_path", "")
        if orig_path:
            icon_id = face_library.ensure_preview_icon(f"orig::{orig_path}", orig_path, bg_mode, bg_col)
    elif cur_slot > 0:
        entries = face_library.scan_kind_library(lib_kind, context)
        e = next((x for x in entries if x["slot"] == cur_slot), None)
        if e:
            icon_id = face_library.ensure_preview_icon(e["path"], e["path"], bg_mode, bg_col)

    row = box.row(align=True)
    col_l = row.column()
    if icon_id:
        col_l.template_icon(icon_value=icon_id, scale=4.2)
    else:
        col_l.label(text="0", icon='USER' if kind == 'FACE' else 'HIDE_OFF')

    col_r = row.column(align=True)
    col_r.label(text=f"{i18n.t('name_lbl', context)}: {cur_name}")
    if cur_id:
        op_id = col_r.operator("rbxfa.copy_asset_id", text=f"ID: {cur_id}", icon='COPYDOWN', emboss=False)
        op_id.asset_id = str(cur_id)
    if cur_cat:
        col_r.label(text=f"{i18n.t('catalog_lbl', context)}: {cur_cat}", icon='FILE_FOLDER')

    btn_row = col_r.row(align=True)
    btn_row.scale_y = 1.25
    op_pick = btn_row.operator("rbxfa.open_picker_popup", text=i18n.t("pick_btn", context), icon='ASSET_MANAGER')
    op_pick.kind = kind

    op_mv = btn_row.operator("rbxfa.move_to_catalog", text="", icon='FILE_PARENT')
    op_mv.kind = lib_kind
    return box


def _draw_extra_fx_section(layout, context, head, owner, tr):
    """Draw dynamic multi-layer Pro Extra / FX controls (+Add / -Remove + per-layer cards)."""
    extra_cnt = max(1, min(shader_setup.MAX_EXTRA_LAYERS, int(getattr(owner, "rbx_extra_layer_count", 1))))
    hdr_row = layout.row(align=True)
    hdr_row.scale_y = 1.15
    op_add = hdr_row.operator("rbxfa.modify_extra_layers", text=tr("extra_add_btn"), icon='ADD')
    op_add.delta = 1
    if extra_cnt > 1:
        op_rem = hdr_row.operator("rbxfa.modify_extra_layers", text=tr("extra_rem_btn"), icon='REMOVE')
        op_rem.delta = -1

    for ei in range(1, extra_cnt + 1):
        ekind = "EXTRA" if ei == 1 else f"EXTRA_{ei}"
        eprop = shader_setup.extra_prop_name(ei)
        etitle = tr("extra_layer_card", idx=ei) if extra_cnt > 1 else tr("extra_card")
        exbox = _draw_active_preview_card(
            layout, context, head, owner, ekind,
            etitle, "rbx_extra_manifest", eprop
        )
        exbox.prop(owner, eprop, text=tr("slot_index"))
        exkf = exbox.row(align=True)
        op_exk2 = exkf.operator("rbxfa.insert_keyframe", text=tr("extra_kf_btn"), icon='KEY_HLT')
        op_exk2.channel = ekind
        op_exd2 = exkf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
        op_exd2.channel = ekind


def _draw_collapsible_box(layout, scene, prop_name, title, icon='NONE'):
    box = layout.box()
    is_open = bool(getattr(scene, prop_name, True))
    hdr = box.row(align=True)
    hdr.prop(
        scene, prop_name,
        text=title,
        icon='TRIA_DOWN' if is_open else 'TRIA_RIGHT',
        emboss=False,
    )
    return box, is_open


def _draw_live_bridge_box(layout, tr):
    """Draw the Kanır Live Studio Bridge (127.0.0.1:28766) control & RBXMonkey detection status."""
    lbox = layout.box()
    lbox.label(text=tr("live_bridge_title"), icon='LINKED')
    rbxm_ok, _rbxm_mod, _rbxm_run = live_bridge.detect_rbxmonkey()
    lbox.label(
        text=tr("live_bridge_rbxm_ok") if rbxm_ok else tr("live_bridge_rbxm_missing"),
        icon='CHECKMARK' if rbxm_ok else 'INFO',
    )
    lrow = lbox.row(align=True)
    lrow.scale_y = 1.3
    running = live_bridge.is_running()
    lrow.operator(
        "rbxfa.toggle_live_bridge",
        text=tr("live_bridge_stop") if running else tr("live_bridge_start"),
        icon='PAUSE' if running else 'PLAY',
        depress=running,
    )
    st = live_bridge.get_last_status()
    if running and st:
        lbox.label(text=st, icon='RADIOBUT_ON')


def _draw_png_bridge_box(layout, tr):
    """Draw the Studio PNG Exporter Bridge control & live console (works with or without a rig)."""
    br_box = layout.box()
    br_box.label(text=tr("bridge_sec_title"), icon='URL')
    br_row = br_box.row(align=True)
    br_row.scale_y = 1.25
    running = operators.is_png_bridge_running()
    br_row.operator(
        "rbxfa.toggle_png_bridge",
        text=tr("bridge_stop_btn") if running else tr("bridge_start_btn"),
        icon='PAUSE' if running else 'PLAY',
        depress=running,
    )
    log_lines = operators.get_bridge_log_lines(limit=12)
    if running or log_lines:
        log_box = br_box.box()
        lh = log_box.row(align=True)
        lh.label(text="Bridge Console", icon='CONSOLE')
        lh.operator("rbxfa.clear_bridge_log", text="", icon='TRASH')
        lcol = log_box.column(align=True)
        if not log_lines:
            lcol.label(text="Waiting for Studio export...", icon='INFO')
        else:
            for raw_line in log_lines:
                clean = raw_line.strip()
                if not clean or set(clean) <= {"="}:
                    continue
                ic = 'NONE'
                if "OK:" in clean or "Completed:" in clean:
                    ic = 'CHECKMARK'
                elif "ERROR" in clean or "429" in clean or "warning" in clean.lower():
                    ic = 'ERROR'
                elif "Export Started" in clean or "Status:" in clean or "[Bridge]" in clean:
                    ic = 'INFO'
                lcol.label(text=clean, icon=ic)


class RBXFA_PT_MainPanel(bpy.types.Panel):
    bl_label = "Kanır RBX Face Animator v3.26.0"
    bl_idname = "RBXFA_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Kanır Face"

    def _draw_settings_page(self, layout, context, scene, head, owner, tr):
        # 1. Language Selector (moved into Settings!)
        lbox = layout.box()
        lbox.label(text=tr("sec_lang"), icon='WORLD')
        lrow = lbox.row(align=True)
        lrow.scale_y = 1.2
        lrow.prop(scene, "rbx_face_lang", expand=True)

        # 2. One-Click Full Stress-Test Animation Generator
        tbox = layout.box()
        tbox.label(text=tr("test_gen_title"), icon='SHADERFX')
        tbox.label(text=tr("test_gen_desc"), icon='INFO')

        ord_row = tbox.row(align=True)
        ord_row.label(text=tr("test_order_lbl"))
        ord_row.prop(scene, "rbx_test_order_mode", expand=True)

        tbox.prop(scene, "rbx_test_step_frames", text=tr("test_step_frames"), slider=True)
        tbox.prop(scene, "rbx_test_use_packs", text=tr("test_use_packs"))
        tbox.prop(scene, "rbx_test_include_motion", text=tr("test_inc_motion"))
        tbox.prop(scene, "rbx_test_include_orbit", text=tr("test_inc_orbit"))
        tbox.prop(scene, "rbx_test_include_extra", text=tr("test_inc_extra"))
        if getattr(scene, "rbx_test_include_extra", True):
            tbox.prop(scene, "rbx_test_extra_layers", text=tr("test_extra_layers"), slider=True)

        gen_col = tbox.column(align=True)
        gen_col.enabled = (head is not None and owner is not None)
        gen_row = gen_col.row(align=True)
        gen_row.scale_y = 1.4
        gen_row.operator("rbxfa.generate_full_test_anim", text=tr("test_gen_btn"), icon='PLAY')

        act_row = gen_col.row(align=True)
        act_row.scale_y = 1.15
        act_row.operator("rbxfa.clear_full_test_anim", text=tr("test_clear_btn"), icon='TRASH')
        copy_sub = act_row.row(align=True)
        copy_sub.enabled = not bool(getattr(scene, "rbx_export_busy", False))
        copy_sub.operator("rbxfa.copy_keyframes_clipboard", text=tr("copy_studio"), icon='COPYDOWN')

        if getattr(scene, "rbx_export_busy", False):
            pbox = tbox.box()
            pbox.label(text=getattr(scene, "rbx_export_status", "") or tr("export_baking"), icon='TIME')
            prow = pbox.row()
            prow.enabled = False
            prow.prop(scene, "rbx_export_progress", text="", slider=True)

        dbg_row = tbox.row(align=True)
        dbg_row.operator("rbxfa.copy_diag_log", text=tr("copy_diag_log_btn"), icon='CONSOLE')

        if head is None or owner is None:
            tbox.label(text=tr("test_gen_no_rig"), icon='ERROR')

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        tr = lambda k, **kw: i18n.t(k, context, **kw)
        binding = face_library.resolve_rig_binding(context)
        head = binding.head_obj if binding else None
        owner = binding.owner_obj if binding else None

        if head is None or owner is None:
            is_settings_only = (scene.rbx_ui_tab == 'SETTINGS')
            s_row = layout.row(align=True)
            s_row.scale_y = 1.15
            op_st = s_row.operator(
                "rbxfa.set_ui_tab",
                text=tr("settings_back_btn") if is_settings_only else tr("tab_settings"),
                icon='BACK' if is_settings_only else 'PREFERENCES',
                depress=is_settings_only,
            )
            op_st.tab = 'SETUP' if is_settings_only else 'SETTINGS'
            if is_settings_only:
                self._draw_settings_page(layout, context, scene, None, None, tr)
                return

            box = layout.box()
            box.label(text=tr("no_char"), icon='INFO')
            box.label(text=tr("no_char_hint"))
            act = context.active_object
            if act is not None and act.type in ('ARMATURE', 'MESH'):
                ov_box = box.box()
                ov_box.label(text=tr("rig_override_title"), icon='TOOL_SETTINGS')
                ov_box.prop(act, "rbx_override_head", text=tr("rig_override_head"))
                if act.type == 'ARMATURE':
                    ov_box.prop_search(act, "rbx_override_bone", act.data, "bones", text=tr("rig_override_bone"))
                else:
                    ov_box.prop(act, "rbx_override_bone", text=tr("rig_override_bone"))
                drow = ov_box.row(align=True)
                drow.operator("rbxfa.clear_rig_override", text=tr("rig_override_reset"), icon='LOOP_BACK')
                drow.operator("rbxfa.copy_rig_diagnostic", text=tr("rig_diag_btn"), icon='COPYDOWN')
            f_box = layout.box()
            f_row = f_box.row(align=True)
            op_f = f_row.operator("rbxfa.open_folder", text="faces/", icon='FILE_FOLDER')
            op_f.kind = 'FACE'
            op_e = f_row.operator("rbxfa.open_folder", text="eyes/", icon='FILE_FOLDER')
            op_e.kind = 'EYE'
            op_m = f_row.operator("rbxfa.open_folder", text="mouths/", icon='FILE_FOLDER')
            op_m.kind = 'MOUTH'
            op_ex0 = f_row.operator("rbxfa.open_folder", text="extras/", icon='SHADERFX')
            op_ex0.kind = 'EXTRA'
            op_pk = f_row.operator("rbxfa.open_folder", text="pack/", icon='PACKAGE')
            op_pk.kind = 'PACK'
            p_row = f_box.row(align=True)
            p_row.operator("rbxfa.pick_library_folder", text=tr("pick_lib_folder"), icon='FILEBROWSER')
            p_row.operator("rbxfa.reset_library_folder", text="", icon='LOOP_BACK')
            _draw_live_bridge_box(layout, tr)
            _draw_png_bridge_box(layout, tr)
            return

        is_setup = bool(head.get("rbx_face_setup", False))
        active_mode = head.get("rbx_face_mode", "")
        cur_sw = int(getattr(owner, "rbx_face_layer_switch", 0))
        pupil_on = (active_mode == 'PUPIL_EYE') or (active_mode == 'HYBRID' and cur_sw == 2)
        dual_eyes = bool(getattr(owner, "rbx_face_dual_eyes", head.get("rbx_face_dual_eyes", False))) and (active_mode in ('SPLIT', 'HYBRID')) and not pupil_on
        extra_on = bool(getattr(owner, "rbx_face_extra_enabled", False))

        # --- Automatic Duplicate Collection / Multi-Character Isolation Warning ---
        has_dup_issue = False
        if is_setup and shader_setup.detect_duplicated_rig_issues(head, owner):
            has_dup_issue = True
        elif is_setup:
            for o in bpy.data.objects:
                if o != head and o.type == 'MESH' and o.get("rbx_face_setup"):
                    ow_other = getattr(o, "rbx_ref_owner", None) or face_library._find_armature_for_part(o) or o
                    if shader_setup.detect_duplicated_rig_issues(o, ow_other):
                        has_dup_issue = True
                        break
        if has_dup_issue:
            wbox = layout.box()
            wbox.alert = True
            wbox.label(text=tr("dup_warn_title"), icon='ERROR')
            wrow = wbox.row(align=True)
            wrow.scale_y = 1.25
            wrow.operator("rbxfa.auto_fix_duplicated_rig", text=tr("dup_warn_btn"), icon='MOD_DATA_TRANSFER')

        # --- IK-Helper-Style 2x2 Icon Page Switcher Grid + Settings Bar ---
        if scene.rbx_ui_tab == 'SETTINGS':
            active_tab = 'SETTINGS'
        else:
            active_tab = scene.rbx_ui_tab if is_setup else 'SETUP'
        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True, even_rows=True, align=True)
        grid.scale_y = 1.25
        for tab_id, label_key, icon_name in (
            ('FACE', "tab_face", 'USER'),
            ('BLINK', "tab_blink", 'HIDE_OFF'),
            ('SETUP', "tab_setup", 'MODIFIER'),
            ('EXPORT', "tab_export", 'EXPORT'),
        ):
            op_t = grid.operator(
                "rbxfa.set_ui_tab",
                text=tr(label_key),
                icon=icon_name,
                depress=(active_tab == tab_id),
            )
            op_t.tab = tab_id

        set_row = layout.row(align=True)
        set_row.scale_y = 1.15
        op_set = set_row.operator(
            "rbxfa.set_ui_tab",
            text=tr("tab_settings"),
            icon='PREFERENCES',
            depress=(active_tab == 'SETTINGS'),
        )
        op_set.tab = 'SETTINGS'

        layout.separator(factor=0.4)

        # =====================================================================
        # PAGE 5: SETTINGS & AUTO FULL TEST GENERATOR
        # =====================================================================
        if active_tab == 'SETTINGS':
            self._draw_settings_page(layout, context, scene, head, owner, tr)
            return

        # =====================================================================
        # PAGE 3: RIG & SETUP
        # =====================================================================
        if active_tab == 'SETUP':
            box = layout.box()
            prof_tag = f" [{binding.profile}]" if (binding and binding.profile != "STANDARD") else ""
            box.label(text=f"{tr('head')}: {head.name}{prof_tag}", icon='USER')
            box.label(text=f"{tr('dopesheet')}: {owner.name}", icon='ACTION')
            if binding and binding.deform_arm is not None and binding.deform_arm != owner:
                box.label(
                    text=f"{tr('rig_driver_lbl')}: {binding.deform_arm.name}.{binding.head_bone_name or 'Head'}",
                    icon='BONE_DATA',
                )
            ov_box, ov_open = _draw_collapsible_box(box, scene, "rbx_ui_sec_override", tr("rig_override_title"), icon='TOOL_SETTINGS')
            if ov_open:
                ov_box.prop(owner, "rbx_override_head", text=tr("rig_override_head"))
                drv_arm = (binding.deform_arm if (binding and binding.deform_arm is not None) else (owner if owner.type == 'ARMATURE' else None))
                if drv_arm is not None and drv_arm.type == 'ARMATURE':
                    ov_box.prop_search(owner, "rbx_override_bone", drv_arm.data, "bones", text=tr("rig_override_bone"))
                else:
                    ov_box.prop(owner, "rbx_override_bone", text=tr("rig_override_bone"))
                orow = ov_box.row(align=True)
                orow.operator("rbxfa.clear_rig_override", text=tr("rig_override_reset"), icon='LOOP_BACK')
                orow.operator("rbxfa.copy_rig_diagnostic", text=tr("rig_diag_btn"), icon='COPYDOWN')
            box.prop(scene, "rbx_face_setup_mode", text=tr("mode"))
            box.prop(scene, "rbx_face_display_mode", text=tr("display_mode"))
            if scene.rbx_face_setup_mode in ('SPLIT', 'HYBRID'):
                de_locked = bool(pupil_on) or (scene.rbx_face_setup_mode == 'PUPIL_EYE')
                de_on = bool(getattr(owner, "rbx_face_dual_eyes", False)) and not de_locked
                de_row = box.row(align=True)
                de_row.enabled = not de_locked
                de_lbl = f"{tr('dual_eyes')}: {tr('state_off')} (Pupil ON)" if de_locked else f"{tr('dual_eyes')}: {tr('state_on') if de_on else tr('state_off')}"
                de_row.prop(
                    owner, "rbx_face_dual_eyes",
                    text=de_lbl,
                    toggle=True,
                    icon='LOCKED' if de_locked else ('CHECKBOX_HLT' if de_on else 'CHECKBOX_DEHLT'),
                )
                if is_setup:
                    op_dek = de_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
                    op_dek.channel = 'DUAL_EYES'
                    op_ded = de_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_ded.channel = 'DUAL_EYES'
                    op_declr = de_row.operator("rbxfa.clear_all_keyframes", text="", icon='TRASH')
                    op_declr.channel = 'DUAL_EYES'

            # Pro Extra / FX Layer Toggle (available in ALL modes!)
            ex_row = box.row(align=True)
            ex_row.prop(
                owner, "rbx_face_extra_enabled",
                text=f"{tr('extra_toggle')}: {tr('state_on') if extra_on else tr('state_off')}",
                toggle=True,
                icon='CHECKBOX_HLT' if extra_on else 'CHECKBOX_DEHLT',
            )
            if is_setup:
                op_exk = ex_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
                op_exk.channel = 'EXTRA_ENABLED'
                op_exd = ex_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                op_exd.channel = 'EXTRA_ENABLED'
                op_exclr = ex_row.operator("rbxfa.clear_all_keyframes", text="", icon='TRASH')
                op_exclr.channel = 'EXTRA_ENABLED'
            btn_text = tr("setup_refresh") if is_setup else tr("setup_create")
            btn_row = box.row(align=True)
            btn_row.scale_y = 1.25
            btn_row.operator("rbxfa.setup_head", text=btn_text, icon='FILE_REFRESH' if is_setup else 'ADD')

            lib_box = layout.box()
            r1 = lib_box.row(align=True)
            r1.operator("rbxfa.refresh_library", text=tr("refresh"), icon='FILE_REFRESH')
            op_f = r1.operator("rbxfa.open_folder", text="faces/", icon='FILE_FOLDER')
            op_f.kind = 'FACE'
            r1b = lib_box.row(align=True)
            op_e = r1b.operator("rbxfa.open_folder", text="eyes/", icon='FILE_FOLDER')
            op_e.kind = 'EYE'
            op_m = r1b.operator("rbxfa.open_folder", text="mouths/", icon='FILE_FOLDER')
            op_m.kind = 'MOUTH'
            op_ex = r1b.operator("rbxfa.open_folder", text="extras/", icon='SHADERFX')
            op_ex.kind = 'EXTRA'
            op_pk2 = r1b.operator("rbxfa.open_folder", text="pack/", icon='PACKAGE')
            op_pk2.kind = 'PACK'
            r_lib = lib_box.row(align=True)
            r_lib.operator("rbxfa.pick_library_folder", text=tr("pick_lib_folder"), icon='FILEBROWSER')
            r_lib.operator("rbxfa.reset_library_folder", text="", icon='LOOP_BACK')
            if is_setup:
                r_fix = lib_box.row(align=True)
                r_fix.operator("rbxfa.auto_fix_duplicated_rig", text=tr("fix_dup_rig"), icon='MOD_DATA_TRANSFER')
                r_fix.operator("rbxfa.save_original_face", text=tr("save_orig"), icon='EXPORT')
            else:
                _draw_live_bridge_box(layout, tr)
            _draw_png_bridge_box(layout, tr)
            return

        # =====================================================================
        # PAGE 2: AUTO-BLINK (GÖZ KIRPMA)
        # =====================================================================
        if active_tab == 'BLINK':
            if active_mode not in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
                wbox = layout.box()
                wbox.label(text=tr("blink_need_split"), icon='ERROR')
                return

            # Blink PNG Selector Cards (Single Eye or Dual Left + Right)
            if dual_eyes:
                _draw_active_preview_card(
                    layout, context, head, owner, 'BLINK_LEFT',
                    tr("blink_left_png_lbl"), "rbx_eye_manifest", "rbx_blink_left_slot", prop_holder=scene
                )
                _draw_active_preview_card(
                    layout, context, head, owner, 'BLINK_RIGHT',
                    tr("blink_right_png_lbl"), "rbx_eye_manifest", "rbx_blink_right_slot", prop_holder=scene
                )
            else:
                _draw_active_preview_card(
                    layout, context, head, owner, 'BLINK_EYE',
                    tr("blink_png_lbl"), "rbx_eye_manifest", "rbx_blink_eye_slot", prop_holder=scene
                )

            # Frame Range Controls (Start / End Frame Markers)
            rng_box = layout.box()
            rng_box.label(text=tr("blink_range_lbl"), icon='PREVIEW_RANGE')
            sr = rng_box.row(align=True)
            sr.prop(scene, "rbx_blink_start_frame", text=tr("blink_start_lbl"))
            op_st = sr.operator("rbxfa.blink_set_frame", text=tr("blink_set_cur"), icon='KEYFRAME_HLT')
            op_st.which = 'START'

            rng_box.prop(scene, "rbx_blink_use_end_frame", text=tr("blink_use_end"))
            if scene.rbx_blink_use_end_frame:
                er = rng_box.row(align=True)
                er.prop(scene, "rbx_blink_end_frame", text=tr("blink_end_lbl"))
                op_en = er.operator("rbxfa.blink_set_frame", text=tr("blink_set_cur"), icon='KEYFRAME_HLT')
                op_en.which = 'END'

            # Timing Sliders
            tbox = layout.box()
            tbox.label(text=tr("blink_timing_lbl"), icon='TIME')
            tbox.prop(scene, "rbx_blink_interval_sec", text=tr("blink_interval"), slider=True)
            tbox.prop(scene, "rbx_blink_random_sec", text=tr("blink_random"), slider=True)
            tbox.prop(scene, "rbx_blink_duration_frames", text=tr("blink_duration"), slider=True)
            if active_mode in ('HYBRID', 'PUPIL_EYE'):
                tbox.prop(
                    scene,
                    "rbx_blink_hide_pupil",
                    text=tr("blink_hide_pupil"),
                    toggle=True,
                    icon='HIDE_ON' if scene.rbx_blink_hide_pupil else 'HIDE_OFF',
                )

            # Generate & Safe Undo Buttons
            act_col = layout.column(align=True)
            act_col.scale_y = 1.35
            act_col.operator("rbxfa.generate_auto_blink", text=tr("blink_generate_btn"), icon='SHADERFX')
            undo_row = layout.row(align=True)
            undo_row.scale_y = 1.15
            gen_hist = operators.get_gen_history(owner)
            has_blink_hist = any(it.get("kind") == "BLINK" for it in gen_hist) or bool(owner.get("rbx_last_blink_meta", ""))
            undo_row.enabled = has_blink_hist
            undo_row.operator("rbxfa.undo_auto_blink", text=tr("blink_undo_btn"), icon='LOOP_BACK')

            # --- GENERATED AUTO-BLINK & IDLE KEYFRAMES LIST ---
            is_en = (i18n.get_lang(context) == "EN")
            if gen_hist:
                hbox = layout.box()
                hbox.label(
                    text=(f"Generated Keyframes ({len(gen_hist)})" if is_en else f"Oluşturulanlar ({len(gen_hist)})"),
                    icon='PRESET',
                )
                bg_mode_h, bg_col_h = face_library.get_thumb_bg_settings(context)
                eye_by_slot = {e["slot"]: e for e in face_library.scan_kind_library('EYE', context)}
                mouth_by_slot = {e["slot"]: e for e in face_library.scan_kind_library('MOUTH', context)}
                for it in reversed(gen_hist[-10:]):
                    hrow = hbox.row(align=True)
                    plib = it.get("preview_lib", "EYE")
                    pslot = int(it.get("preview_slot", 0))
                    ent_h = (eye_by_slot if plib == "EYE" else mouth_by_slot).get(pslot)
                    icon_h = face_library.ensure_preview_icon(ent_h["path"], ent_h["path"], bg_mode_h, bg_col_h) if ent_h else 0
                    if icon_h:
                        hrow.template_icon(icon_value=icon_h, scale=1.35)
                    tag = "Blink" if it.get("kind") == "BLINK" else "Idle"
                    ename = ent_h["name"] if ent_h else f"#{pslot}"
                    s_f = int(it.get("start", 0))
                    e_f = int(it.get("end", 0))
                    cnt = int(it.get("count", 0))
                    hrow.label(text=f"[{tag}] F{s_f}–{e_f} ({cnt}× · {ename})")
                    op_jmp = hrow.operator("rbxfa.jump_gen_history_item", text="", icon='PLAY')
                    op_jmp.frame = s_f
                    op_del = hrow.operator("rbxfa.delete_gen_history_item", text="", icon='TRASH')
                    op_del.entry_id = it.get("id", "")

            layout.separator(factor=0.6)

            # --- CUSTOM SEQUENCE IDLE FACE LOOP GENERATOR ---
            idle_box, idle_open = _draw_collapsible_box(layout, scene, "rbx_ui_sec_idle", tr("sec_idle"), icon='LOOP_FORWARDS')
            if idle_open:
                bg_mode, bg_col = face_library.get_thumb_bg_settings(context)

                def _draw_idle_channel(parent_box, ch_kind, title_txt, add_txt, steps_col, order_prop, apply_prop, manifest_key, lib_kind):
                    cbox = parent_box.box()
                    ch_hdr = cbox.row(align=True)
                    ch_hdr.prop(scene, apply_prop, text=title_txt, toggle=True, icon='CHECKBOX_HLT' if getattr(scene, apply_prop, True) else 'CHECKBOX_DEHLT')
                    op_add = ch_hdr.operator("rbxfa.idle_modify_steps", text=add_txt, icon='ADD')
                    op_add.channel = ch_kind
                    op_add.action = 'ADD'

                    if getattr(scene, apply_prop, True):
                        manifest = operators.get_manifest_dict(head, manifest_key)
                        entries = face_library.scan_kind_library(lib_kind, context)
                        entry_by_slot = {e["slot"]: e for e in entries}
                        for idx, st in enumerate(steps_col):
                            srow = cbox.row(align=True)
                            e = entry_by_slot.get(int(st.slot))
                            icon_id = face_library.ensure_preview_icon(e["path"], e["path"], bg_mode, bg_col) if e else 0
                            if icon_id:
                                srow.template_icon(icon_value=icon_id, scale=1.5)
                            sname = manifest.get(int(st.slot), {}).get("name", f"Slot {st.slot}") if int(st.slot) > 0 else "None"
                            op_pk = srow.operator("rbxfa.open_picker_popup", text=f"#{idx + 1}: {sname}", icon='ASSET_MANAGER')
                            op_pk.kind = 'IDLE_EYE' if ch_kind == 'EYE' else 'IDLE_MOUTH'
                            op_pk.idle_index = idx
                            srow.prop(st, "hold_frames", text=tr("idle_hold_lbl"))
                            op_rm = srow.operator("rbxfa.idle_modify_steps", text="", icon='X')
                            op_rm.channel = ch_kind
                            op_rm.action = 'REMOVE'
                            op_rm.index = idx

                        ord_row = cbox.row(align=True)
                        ord_row.prop(scene, order_prop, text=tr("idle_order_lbl"))

                _draw_idle_channel(
                    idle_box, 'EYE', tr("idle_eye_sec"), tr("idle_add_eye"),
                    scene.rbx_idle_eye_steps, "rbx_idle_eye_order", "rbx_idle_apply_eye",
                    "rbx_eye_manifest", 'EYE',
                )
                _draw_idle_channel(
                    idle_box, 'MOUTH', tr("idle_mouth_sec"), tr("idle_add_mouth"),
                    scene.rbx_idle_mouth_steps, "rbx_idle_mouth_order", "rbx_idle_apply_mouth",
                    "rbx_mouth_manifest", 'MOUTH',
                )

                rng_box = idle_box.box()
                rng_box.label(text=tr("blink_range_lbl"), icon='PREVIEW_RANGE')
                rng_box.prop(scene, "rbx_idle_use_timeline", text=tr("idle_use_tl"))
                if not scene.rbx_idle_use_timeline:
                    sr_i = rng_box.row(align=True)
                    sr_i.prop(scene, "rbx_idle_start_frame", text=tr("blink_start_lbl"))
                    op_ist = sr_i.operator("rbxfa.blink_set_frame", text=tr("blink_set_cur"), icon='KEYFRAME_HLT')
                    op_ist.which = 'IDLE_START'
                    er_i = rng_box.row(align=True)
                    er_i.prop(scene, "rbx_idle_end_frame", text=tr("blink_end_lbl"))
                    op_ien = er_i.operator("rbxfa.blink_set_frame", text=tr("blink_set_cur"), icon='KEYFRAME_HLT')
                    op_ien.which = 'IDLE_END'
                else:
                    rng_box.label(text=f"Timeline: F{scene.frame_start} → F{scene.frame_end}", icon='INFO')
                rng_box.prop(scene, "rbx_idle_loop_fill", text=tr("idle_loop_fill"))

                g_row = idle_box.row(align=True)
                g_row.scale_y = 1.3
                g_row.operator("rbxfa.generate_idle_loop", text=tr("idle_gen_btn"), icon='KEY_HLT')
                g_row.operator("rbxfa.clear_idle_loop", text=tr("idle_clear_btn"), icon='TRASH')
            return

        # =====================================================================
        # PAGE 4: EXPORT
        # =====================================================================
        if active_tab == 'EXPORT':
            exp_box = layout.box()
            tgt_box = exp_box.box()
            tgt_box.label(
                text=f"{tr('export_target_rig')}: {owner.name}",
                icon='ARMATURE_DATA' if owner.type == 'ARMATURE' else 'USER',
            )
            if head != owner:
                tgt_box.label(text=f"{tr('head')}: {head.name}", icon='OUTLINER_OB_MESH')
            exp_box.label(text=tr("export_channels"), icon='EXPORT')
            ch_row = exp_box.row(align=True)
            if active_mode in ('FULL', 'HYBRID'):
                ch_row.prop(scene, "rbx_export_face", text=tr("exp_ch_face"), toggle=True)
            if active_mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
                ch_row.prop(scene, "rbx_export_eye", text=tr("exp_ch_eye"), toggle=True)
                ch_row.prop(scene, "rbx_export_mouth", text=tr("exp_ch_mouth"), toggle=True)
            if extra_on:
                ch_row.prop(scene, "rbx_export_extra", text=tr("exp_ch_extra"), toggle=True)
            ch_row2 = exp_box.row(align=True)
            ch_row2.prop(scene, "rbx_export_transforms", text=tr("exp_ch_transform"), toggle=True)
            ch_row2.prop(scene, "rbx_export_scale", text=tr("exp_ch_scale"), toggle=True)

            r2 = exp_box.row(align=True)
            r2.scale_y = 1.35
            r2.enabled = not bool(getattr(scene, "rbx_export_busy", False))
            r2.operator("rbxfa.copy_keyframes_clipboard", text=tr("copy_studio"), icon='COPYDOWN')
            if getattr(scene, "rbx_export_busy", False):
                pbox = exp_box.box()
                pbox.label(text=getattr(scene, "rbx_export_status", "") or tr("export_baking"), icon='TIME')
                prow = pbox.row()
                prow.enabled = False
                prow.prop(scene, "rbx_export_progress", text="", slider=True)
            r2b = exp_box.row(align=True)
            r2b.scale_y = 1.2
            r2b.operator("rbxfa.export_keyframes_json", text=tr("save_json"), icon='TEXT')

            _draw_live_bridge_box(layout, tr)
            _draw_png_bridge_box(layout, tr)
            return

        # =====================================================================
        # PAGE 1: FACE (PRESETS + CONTROL RIG + FULL / EYES / PUPILS / MOUTH / EXTRA)
        # =====================================================================
        layout.prop(scene, "rbx_face_autokey", text=tr("autokey"))

        # --- Expression Presets Bar (1-Click Catalog + Save + Import Share Code) ---
        pr_box = layout.box()
        pr_row = pr_box.row(align=True)
        pr_row.scale_y = 1.2
        pr_row.operator("rbxfa.open_preset_catalog", text=tr("preset_catalog_btn"), icon='PRESET')
        pr_row.operator("rbxfa.save_preset", text=tr("preset_save_btn"), icon='ADD')
        pr_row.operator("rbxfa.import_preset_code", text="", icon='PASTEDOWN')

        # =====================================================================
        # CONTROL RIG SECTION (FULL / SPLIT / PUPIL_EYE / HYBRID + EXTRA)
        # =====================================================================
        rig_obj = face_library.get_face_rig_object(head)
        rig_box, rig_open = _draw_collapsible_box(layout, scene, "rbx_ui_sec_rig", tr("sec_rig"))
        if rig_open:
            rr = rig_box.row(align=True)
            rr.scale_y = 1.2
            if active_mode in ('FULL', 'HYBRID'):
                op_fc = rr.operator("rbxfa.select_control_bone", text=tr("face_rig_btn"), icon='USER')
                op_fc.target = 'FACE'
            if active_mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
                if dual_eyes:
                    op_le = rr.operator("rbxfa.select_control_bone", text=tr("left_eye_rig_btn"), icon='HIDE_OFF')
                    op_le.target = 'LEFT_EYE'
                    op_re = rr.operator("rbxfa.select_control_bone", text=tr("right_eye_rig_btn"), icon='HIDE_OFF')
                    op_re.target = 'RIGHT_EYE'
                else:
                    op_e = rr.operator("rbxfa.select_control_bone", text=tr("eye_rig_btn"), icon='HIDE_OFF')
                    op_e.target = 'EYE'
                op_m = rr.operator("rbxfa.select_control_bone", text=tr("mouth_rig_btn"), icon='SPEAKER')
                op_m.target = 'MOUTH'
            if extra_on:
                op_exb = rr.operator("rbxfa.select_control_bone", text=tr("extra_rig_btn"), icon='SHADERFX')
                op_exb.target = 'EXTRA'
            op_r6 = rr.operator("rbxfa.select_control_bone", text=tr("r6_rig_btn"), icon='POSE_HLT')
            op_r6.target = 'R6'

            if active_mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID') and pupil_on:
                prig = rig_box.row(align=True)
                prig.scale_y = 1.15
                op_pm = prig.operator("rbxfa.select_control_bone", text=tr("pupil_master_rig_btn"), icon='RADIOBUT_ON')
                op_pm.target = 'PUPIL'
                op_pl = prig.operator("rbxfa.select_control_bone", text=tr("left_pupil_rig_btn"), icon='DOT')
                op_pl.target = 'LEFT_PUPIL'
                op_pr = prig.operator("rbxfa.select_control_bone", text=tr("right_pupil_rig_btn"), icon='DOT')
                op_pr.target = 'RIGHT_PUPIL'

            if extra_on:
                ex_cnt_r = max(1, min(shader_setup.MAX_EXTRA_LAYERS, int(getattr(owner, "rbx_extra_layer_count", 1))))
                ex_rig_row = rig_box.row(align=True)
                ex_rig_row.scale_y = 1.1
                for ei in range(1, ex_cnt_r + 1):
                    ekind = "EXTRA" if ei == 1 else f"EXTRA_{ei}"
                    op_exb = ex_rig_row.operator("rbxfa.select_control_bone", text=tr("extra_layer_rig_btn", idx=ei), icon='SHADERFX')
                    op_exb.target = ekind
            if rig_obj:
                rs = rig_box.row(align=True)
                if active_mode in ('FULL', 'HYBRID'):
                    op_rf = rs.operator("rbxfa.reset_control_bone", text=tr("reset_face"), icon='LOOP_BACK')
                    op_rf.target = 'FACE'
                if active_mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID'):
                    if dual_eyes:
                        op_rle = rs.operator("rbxfa.reset_control_bone", text=tr("reset_left_eye"), icon='LOOP_BACK')
                        op_rle.target = 'LEFT_EYE'
                        op_rre = rs.operator("rbxfa.reset_control_bone", text=tr("reset_right_eye"), icon='LOOP_BACK')
                        op_rre.target = 'RIGHT_EYE'
                    else:
                        op_re = rs.operator("rbxfa.reset_control_bone", text=tr("reset_eye"), icon='LOOP_BACK')
                        op_re.target = 'EYE'
                    op_rm = rs.operator("rbxfa.reset_control_bone", text=tr("reset_mouth"), icon='LOOP_BACK')
                    op_rm.target = 'MOUTH'
                if extra_on:
                    op_rex = rs.operator("rbxfa.reset_control_bone", text=tr("reset_extra"), icon='LOOP_BACK')
                    op_rex.target = 'EXTRA'
                if active_mode in ('SPLIT', 'PUPIL_EYE', 'HYBRID') and pupil_on:
                    rs_p = rig_box.row(align=True)
                    op_rpm = rs_p.operator("rbxfa.reset_control_bone", text=tr("reset_pupil_master"), icon='LOOP_BACK')
                    op_rpm.target = 'PUPIL'
                    op_rpl = rs_p.operator("rbxfa.reset_control_bone", text=tr("reset_left_pupil"), icon='LOOP_BACK')
                    op_rpl.target = 'LEFT_PUPIL'
                    op_rpr = rs_p.operator("rbxfa.reset_control_bone", text=tr("reset_right_pupil"), icon='LOOP_BACK')
                    op_rpr.target = 'RIGHT_PUPIL'

            lim_row = rig_box.row(align=True)
            lim_row.prop(owner, "rbx_face_limit_enabled", text=tr("rbx_limit"), toggle=True, icon='LOCKED' if owner.rbx_face_limit_enabled else 'UNLOCKED')
            op_lmk = lim_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
            op_lmk.channel = 'LIMIT'
            op_lmd = lim_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
            op_lmd.channel = 'LIMIT'

            bnd_row = rig_box.row(align=True)
            bnd_row.prop(owner, "rbx_face_show_bounds", text=tr("red_line"), toggle=True, icon='SHADING_BBOX')
            op_bnk = bnd_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
            op_bnk.channel = 'BOUNDS'
            op_bnd = bnd_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
            op_bnd.channel = 'BOUNDS'

        if active_mode == 'HYBRID':
            sw_box = layout.box()
            sw_box.label(text=tr("switch_title"), icon='UV_SYNC_SELECT')
            sw_btns = sw_box.row(align=True)
            sw_btns.scale_y = 1.25
            op_s0 = sw_btns.operator("rbxfa.set_layer_switch", text=tr("switch_full_btn"), depress=(cur_sw == 0), icon='USER')
            op_s0.value = 0
            op_s1 = sw_btns.operator("rbxfa.set_layer_switch", text=tr("switch_split_btn"), depress=(cur_sw == 1), icon='HIDE_OFF')
            op_s1.value = 1
            op_s2 = sw_btns.operator("rbxfa.set_layer_switch", text=tr("switch_pupil_btn"), depress=(cur_sw == 2), icon='RADIOBUT_ON')
            op_s2.value = 2

            sw_bar = sw_box.row(align=True)
            sw_bar.prop(owner, "rbx_face_layer_switch", text=tr("switch_bar_lbl"), slider=True)
            op_swk = sw_bar.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
            op_swk.channel = 'SWITCH'
            op_swd = sw_bar.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
            op_swd.channel = 'SWITCH'

        # =====================================================================
        # FULL FACE CARD (FULL, or HYBRID when Layer Switch == 0)
        # =====================================================================
        if active_mode == 'FULL' or (active_mode == 'HYBRID' and cur_sw == 0):
            fbox = _draw_active_preview_card(
                layout, context, head, owner, 'FACE',
                tr("full_face_card"), "rbx_face_manifest", "rbx_face_index"
            )
            fbox.prop(owner, "rbx_face_index", text=tr("slot_index"))

            kf_row = fbox.row(align=True)
            kf_row.scale_y = 1.2
            op_k = kf_row.operator("rbxfa.insert_keyframe", text=tr("keyframe_at", frame=scene.frame_current), icon='KEY_HLT')
            op_k.channel = 'FACE'
            op_d = kf_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
            op_d.channel = 'FACE'

        # =====================================================================
        # SPLIT / PUPIL_EYE / HYBRID (sw >= 1) CARDS: EYES + PUPILS + MOUTH
        # =====================================================================
        if active_mode in ('SPLIT', 'PUPIL_EYE') or (active_mode == 'HYBRID' and cur_sw >= 1):
            if dual_eyes:
                lebox = _draw_active_preview_card(
                    layout, context, head, owner, 'LEFT_EYE',
                    tr("left_eye_card"), "rbx_eye_manifest", "rbx_left_eye_index"
                )
                lebox.prop(owner, "rbx_left_eye_index", text=tr("slot_index"))
                lekf = lebox.row(align=True)
                op_lek = lekf.operator("rbxfa.insert_keyframe", text=tr("left_eye_kf_btn"), icon='KEY_HLT')
                op_lek.channel = 'LEFT_EYE'
                op_led = lekf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                op_led.channel = 'LEFT_EYE'

                rebox = _draw_active_preview_card(
                    layout, context, head, owner, 'RIGHT_EYE',
                    tr("right_eye_card"), "rbx_eye_manifest", "rbx_right_eye_index"
                )
                rebox.prop(owner, "rbx_right_eye_index", text=tr("slot_index"))
                rekf = rebox.row(align=True)
                op_rek = rekf.operator("rbxfa.insert_keyframe", text=tr("right_eye_kf_btn"), icon='KEY_HLT')
                op_rek.channel = 'RIGHT_EYE'
                op_red = rekf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                op_red.channel = 'RIGHT_EYE'
            else:
                ebox = _draw_active_preview_card(
                    layout, context, head, owner, 'EYE',
                    tr("eyes_card"), "rbx_eye_manifest", "rbx_eye_index"
                )
                ebox.prop(owner, "rbx_eye_index", text=tr("slot_index"))
                ekf = ebox.row(align=True)
                op_ek = ekf.operator("rbxfa.insert_keyframe", text=tr("eye_kf_btn"), icon='KEY_HLT')
                op_ek.channel = 'EYE'
                op_ed = ekf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                op_ed.channel = 'EYE'

                # Pupil Layer Cards (shown ONLY in PUPIL_EYE mode or HYBRID sw == 2)
                if pupil_on:
                    pu_clip_on = bool(getattr(owner, "rbx_face_pupil_clip", False))
                    clip_row = layout.row(align=True)
                    clip_row.prop(
                        owner, "rbx_face_pupil_clip",
                        text=tr("pupil_clip_on") if pu_clip_on else tr("pupil_clip_off"),
                        toggle=True,
                        icon='CLIPUV_HLT' if pu_clip_on else 'CLIPUV_DEHLT',
                    )
                    op_clk = clip_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
                    op_clk.channel = 'PUPIL_CLIP'
                    op_cld = clip_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_cld.channel = 'PUPIL_CLIP'
                    # Individual Left + Right Pupil Cards (both follow Master Pupil_Ctrl!)
                    lpbox = _draw_active_preview_card(
                        layout, context, head, owner, 'LEFT_PUPIL',
                        tr("left_pupil_card"), "rbx_eye_manifest", "rbx_left_pupil_index"
                    )
                    lpbox.prop(owner, "rbx_left_pupil_index", text=tr("slot_index"))
                    lpkf = lpbox.row(align=True)
                    op_lpk = lpkf.operator("rbxfa.insert_keyframe", text=tr("left_pupil_kf_btn"), icon='KEY_HLT')
                    op_lpk.channel = 'LEFT_PUPIL'
                    op_lpd = lpkf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_lpd.channel = 'LEFT_PUPIL'

                    rpbox = _draw_active_preview_card(
                        layout, context, head, owner, 'RIGHT_PUPIL',
                        tr("right_pupil_card"), "rbx_eye_manifest", "rbx_right_pupil_index"
                    )
                    rpbox.prop(owner, "rbx_right_pupil_index", text=tr("slot_index"))
                    rpkf = rpbox.row(align=True)
                    op_rpk = rpkf.operator("rbxfa.insert_keyframe", text=tr("right_pupil_kf_btn"), icon='KEY_HLT')
                    op_rpk.channel = 'RIGHT_PUPIL'
                    op_rpd = rpkf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_rpd.channel = 'RIGHT_PUPIL'

                    # Combined Master Pupil PNG Card (for 2-dot combined PNGs like EYES_xxx)
                    pubox = _draw_active_preview_card(
                        layout, context, head, owner, 'PUPIL',
                        tr("pupil_card"), "rbx_eye_manifest", "rbx_pupil_index"
                    )
                    pubox.prop(owner, "rbx_pupil_index", text=tr("slot_index"))
                    pukf = pubox.row(align=True)
                    op_pkf = pukf.operator("rbxfa.insert_keyframe", text=tr("pupil_kf_btn"), icon='KEY_HLT')
                    op_pkf.channel = 'PUPIL'
                    op_pkd = pukf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_pkd.channel = 'PUPIL'

            mbox = _draw_active_preview_card(
                layout, context, head, owner, 'MOUTH',
                tr("mouth_card"), "rbx_mouth_manifest", "rbx_mouth_index"
            )
            mbox.prop(owner, "rbx_mouth_index", text=tr("slot_index"))
            mkf = mbox.row(align=True)
            op_mk = mkf.operator("rbxfa.insert_keyframe", text=tr("mouth_kf_btn"), icon='KEY_HLT')
            op_mk.channel = 'MOUTH'
            op_md = mkf.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
            op_md.channel = 'MOUTH'

            if extra_on:
                _draw_extra_fx_section(layout, context, head, owner, tr)

            # --- 3D LOOK-AT TARGET (60 FPS Pure Blender Constraints) ---
            la_box, la_open = _draw_collapsible_box(layout, scene, "rbx_ui_sec_lookat", tr("sec_lookat"), icon='CON_TRACKTO')
            if la_open:
                la_on = bool(getattr(owner, "rbx_lookat_enabled", False))
                la_row = la_box.row(align=True)
                la_row.scale_y = 1.15
                la_row.prop(
                    owner, "rbx_lookat_enabled",
                    text=f"{tr('lookat_toggle')}: {tr('state_on') if la_on else tr('state_off')}",
                    toggle=True,
                    icon='CHECKBOX_HLT' if la_on else 'CHECKBOX_DEHLT',
                )
                if la_on:
                    la_box.prop(owner, "rbx_lookat_channel", text=tr("lookat_channel"))
                    inf_row = la_box.row(align=True)
                    inf_row.prop(owner, "rbx_lookat_influence", text=tr("lookat_influence"), slider=True)
                    cur_infl = float(getattr(owner, "rbx_lookat_influence", 1.0))
                    op_i0 = inf_row.operator("rbxfa.set_lookat_influence", text="0", depress=(cur_infl <= 0.001))
                    op_i0.value = 0.0
                    op_i1 = inf_row.operator("rbxfa.set_lookat_influence", text="1", depress=(cur_infl >= 0.999))
                    op_i1.value = 1.0
                    op_lk = inf_row.operator("rbxfa.insert_keyframe", text="", icon='KEY_HLT')
                    op_lk.channel = 'LOOKAT_INFLUENCE'
                    op_ld = inf_row.operator("rbxfa.delete_keyframe", text="", icon='KEY_DEHLT')
                    op_ld.channel = 'LOOKAT_INFLUENCE'
                    rng_r = la_box.row(align=True)
                    rng_r.prop(owner, "rbx_lookat_range_x", text=tr("lookat_range_x"))
                    rng_r.prop(owner, "rbx_lookat_range_y", text=tr("lookat_range_y"))
                    btn_r = la_box.row(align=True)
                    btn_r.scale_y = 1.15
                    btn_r.operator("rbxfa.select_lookat_target", text=tr("lookat_sel_btn"), icon='SPHERE')
                    btn_r.operator("rbxfa.bake_lookat_pose", text=tr("lookat_bake_btn"), icon='KEY_HLT')
                    cam_r = la_box.row(align=True)
                    cam_r.scale_y = 1.15
                    cam_r.operator("rbxfa.snap_lookat_to_camera", text=tr("lookat_cam_btn"), icon='CAMERA_DATA')
                    cam_r.operator("rbxfa.unlock_lookat_camera", text=tr("lookat_cam_unlock_btn"), icon='UNLOCKED')

            ak_row = layout.row(align=True)
            ak_row.scale_y = 1.25
            op_ak = ak_row.operator("rbxfa.insert_keyframe", text=tr("all_kf_btn", frame=scene.frame_current), icon='KEY_HLT')
            op_ak.channel = 'ALL_HYBRID' if active_mode == 'HYBRID' else 'ALL_SPLIT'
        elif extra_on:
            _draw_extra_fx_section(layout, context, head, owner, tr)


CLASSES = (
    RBXFA_Preferences,
    RBXFA_PT_MainPanel,
)
