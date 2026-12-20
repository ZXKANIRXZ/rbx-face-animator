"""
Universal Rig Resolver & Head-Frame Architecture for Kanır RBX Face Animator.

Single source of truth for:
  1. Discovering the Head mesh, Control Armature (owner), Deform/Driving Armature,
     driving Head bone, and safe target collection across ANY Roblox rig layout:
       - Standard rbxmonkey / Roblox Studio R6 & R15 rigs (CHILD_OF / Parent->Bone)
       - Dual-Armature Control -> Deform IK/FK rigs (e.g. Aeresei R6 IK+FK V2.5)
       - Single-Armature multi-layer IK/FK rigs (e.g. MrXen0 R15 v1.2)
       - Armature-Modifier / Vertex-Group / Bendy / Skinned rigs (PaintRig, Dogu15, etc.)
       - Manual Custom Rig Override (rbx_override_head / rbx_override_bone)
  2. Computing a clean orthonormal Z-Up (+Z=Up, +Y=Front, +X=Viewer-Left/Char-Right)
     HeadFrame in world space so unapplied 90°-X OBJ head rotations and arbitrary
     world scales/orientations work 1:1 with Blender planes, bones, shaders, and Studio.
  3. Pluggable RIG_ADAPTERS hook list & 1-click diagnostic formatting.
"""

from dataclasses import dataclass
import math

import bpy
from mathutils import Matrix, Vector


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

@dataclass
class RigBinding:
    head_obj: object
    owner_obj: object
    deform_arm: object
    head_bone_name: str
    rig_collection: object
    profile: str  # "STANDARD" | "DUAL_ARMATURE" | "ARMATURE_MOD" | "OVERRIDE" | "MESH_ONLY"


@dataclass
class HeadFrame:
    world_matrix: Matrix     # 4x4 rig_obj.matrix_world (Z-up, +Y front)
    rig_center: Vector       # Head center inside rig_obj local space
    size: Vector             # (width_X, depth_Y, height_Z) in rig_obj local space
    head_scale: float        # max(width_X, height_Z, 0.5)
    front_world: Vector      # World-space unit FRONT vector
    up_world: Vector         # World-space unit UP vector
    world_center: Vector     # World-space head bounding-box center
    front_yaw: float         # Legacy local Z yaw (for Z-up SHADER mode compat)
    is_non_zup_head: bool    # True when head_obj has unapplied rotation (e.g. 90° X OBJ)


# Optional hook registry for future specialized third-party rigs:
# Each entry is callable(active_obj, scene, context) -> RigBinding | None
RIG_ADAPTERS = []


# ---------------------------------------------------------------------------
# Name Heuristics & Visibility Helpers
# ---------------------------------------------------------------------------

HEAD_BONE_ALIASES = (
    "head",
    "def-head",
    "def_head",
    "org-head",
    "org_head",
    "fk_head",
    "fk-head",
    "head_ctrl",
    "head_deform",
    "mch_head",
    "mixamorig:head",
)

LEFT_ARM_ALIASES = (
    "left arm",
    "leftupperarm",
    "left_arm",
    "leftarm",
    "upperarm.l",
    "arm.l",
    "def-upper_arm.l",
    "def_upper_arm.l",
    "leftshoulder",
    "left upper arm",
)

RIGHT_ARM_ALIASES = (
    "right arm",
    "rightupperarm",
    "right_arm",
    "rightarm",
    "upperarm.r",
    "arm.r",
    "def-upper_arm.r",
    "def_upper_arm.r",
    "rightshoulder",
    "right upper arm",
)

WIDGET_NAME_PREFIXES = ("wgt_", "wgt-", "_shape_", "cs_", "customshape", "shape_")
WIDGET_COLLECTION_NAMES = ("wgts", "widgets", "rigshapes", "customshapes", "shapes")
CONSTRAINT_FOLLOW_TYPES = ('CHILD_OF', 'COPY_TRANSFORMS', 'COPY_LOCATION', 'COPY_ROTATION', 'ARMATURE')


def _is_rbx_addon_object(obj):
    if obj is None:
        return False
    if obj.get("rbx_facerig_head") or obj.get("rbx_is_lookat_target"):
        return True
    name = obj.name
    return (
        name.startswith("RBX_FaceRig_")
        or name.startswith("RBX_LookTarget_")
        or name.startswith("RBX_FullFacePlane_")
        or name.startswith("RBX_EyePlane_")
        or name.startswith("RBX_LeftEyePlane_")
        or name.startswith("RBX_RightEyePlane_")
        or name.startswith("RBX_MouthPlane_")
        or name.startswith("RBX_ExtraPlane_")
        or name.startswith("RBX_LookAtWidget")
    )


def _is_helper_or_widget(obj):
    if obj is None:
        return True
    if _is_rbx_addon_object(obj):
        return True
    nl = obj.name.lower()
    if any(nl.startswith(p) for p in WIDGET_NAME_PREFIXES):
        return True
    cols = list(obj.users_collection) if getattr(obj, "users_collection", None) else []
    if cols and all(c.name.lower() in WIDGET_COLLECTION_NAMES for c in cols):
        return True
    return False


def _iter_layer_collections(lc):
    if lc is None:
        return
    yield lc
    for ch in lc.children:
        yield from _iter_layer_collections(ch)


def _collection_is_visible(col, context=None):
    if col is None:
        return False
    if getattr(col, "hide_viewport", False):
        return False
    vl = getattr(context, "view_layer", None) if context is not None else getattr(bpy.context, "view_layer", None)
    if vl is None:
        return True
    for lc in _iter_layer_collections(vl.layer_collection):
        if lc.collection == col:
            return (not lc.exclude) and (not lc.hide_viewport)
    return True


def is_object_visible(obj, context=None):
    """Return True if object is visibly active in the viewport (not hidden and not only in hidden/excluded collections)."""
    if obj is None:
        return False
    if getattr(obj, "hide_viewport", False):
        return False
    try:
        if obj.hide_get():
            return False
    except Exception:
        pass
    cols = list(obj.users_collection) if getattr(obj, "users_collection", None) else []
    if cols and not any(_collection_is_visible(c, context) for c in cols):
        return False
    return True


def _is_head_bone_name(bname):
    if not bname:
        return False
    bl = bname.strip().lower()
    if bl in HEAD_BONE_ALIASES:
        return True
    # Avoid matching helper bones like MCH_IK_HAND_PARENT_HEAD.L
    if any(bad in bl for bad in ("hand", "arm", "leg", "pole", "foot", "parent_", "target", "ik_")):
        return False
    return bl == "head" or bl.endswith("_head") or bl.endswith("-head") or bl.endswith(".head")


def find_head_bone_in_armature(arm_obj):
    """Return the best Head bone name inside an Armature (or '' if none)."""
    if arm_obj is None or arm_obj.type != 'ARMATURE' or not arm_obj.data:
        return ""
    bones = arm_obj.data.bones
    # 1. Exact case-sensitive "Head" (Roblox standard deform bone — preferred over control "HEAD")
    if "Head" in bones:
        return "Head"
    # 2. Exact alias matches (prefer deform bones first)
    by_lower = {}
    for b in bones:
        by_lower.setdefault(b.name.lower(), []).append(b)
    for alias in HEAD_BONE_ALIASES:
        cands = by_lower.get(alias)
        if cands:
            cands.sort(key=lambda b: (not b.use_deform, b.name))
            return cands[0].name
    # 3. Clean fuzzy head match
    fuzzy = [b for b in bones if _is_head_bone_name(b.name)]
    if fuzzy:
        fuzzy.sort(key=lambda b: (not b.use_deform, len(b.name), b.name))
        return fuzzy[0].name
    return ""


def _find_arm_bones(arm_obj):
    """Find (left_arm_bone, right_arm_bone) inside an Armature."""
    if arm_obj is None or arm_obj.type != 'ARMATURE' or not arm_obj.data:
        return None, None
    bones = arm_obj.data.bones
    # Fast path: Roblox standard names
    lb = bones.get("Left Arm") or bones.get("LeftUpperArm")
    rb = bones.get("Right Arm") or bones.get("RightUpperArm")
    if lb and rb:
        return lb, rb
    by_lower = {b.name.lower(): b for b in bones}
    for alias in LEFT_ARM_ALIASES:
        if lb is None and alias in by_lower:
            lb = by_lower[alias]
    for alias in RIGHT_ARM_ALIASES:
        if rb is None and alias in by_lower:
            rb = by_lower[alias]
    return lb, rb


# ---------------------------------------------------------------------------
# Armature Relationship Graph (Single & Dual Armature)
# ---------------------------------------------------------------------------

def _mesh_armature_links(mesh_obj):
    """
    Return list of (arm_obj, bone_name, link_kind) for a MESH object.
    link_kind in ('CHILD_OF', 'PARENT_BONE', 'PARENT', 'ARMATURE_MOD').
    """
    links = []
    if mesh_obj is None or mesh_obj.type != 'MESH':
        return links
    for c in mesh_obj.constraints:
        if c.type in ('CHILD_OF', 'COPY_TRANSFORMS', 'COPY_LOCATION') and c.target and c.target.type == 'ARMATURE':
            if not _is_rbx_addon_object(c.target):
                links.append((c.target, c.subtarget or "", 'CHILD_OF'))
    if mesh_obj.parent and mesh_obj.parent.type == 'ARMATURE' and not _is_rbx_addon_object(mesh_obj.parent):
        kind = 'PARENT_BONE' if mesh_obj.parent_bone else 'PARENT'
        links.append((mesh_obj.parent, mesh_obj.parent_bone or "", kind))
    for m in mesh_obj.modifiers:
        if m.type == 'ARMATURE' and m.object and m.object.type == 'ARMATURE' and not _is_rbx_addon_object(m.object):
            # Look for a Head vertex group on this mesh
            vg_head = ""
            for vg in mesh_obj.vertex_groups:
                if _is_head_bone_name(vg.name):
                    vg_head = vg.name
                    break
            links.append((m.object, vg_head, 'ARMATURE_MOD'))
    return links


def find_armature_for_part(mesh_obj):
    """Return the direct Armature driving mesh_obj (CHILD_OF, Parent, or Armature Modifier)."""
    links = _mesh_armature_links(mesh_obj)
    return links[0][0] if links else None


def _armature_targets_other(follower_arm, master_arm):
    """Return True if follower_arm (or its pose bones) is constrained/parented to master_arm."""
    if follower_arm is None or master_arm is None or follower_arm == master_arm:
        return False
    if follower_arm.type != 'ARMATURE' or master_arm.type != 'ARMATURE':
        return False
    if _is_rbx_addon_object(follower_arm) or _is_rbx_addon_object(master_arm):
        return False
    if follower_arm.parent == master_arm:
        return True
    for c in follower_arm.constraints:
        if c.type in CONSTRAINT_FOLLOW_TYPES and getattr(c, "target", None) == master_arm:
            return True
    if follower_arm.pose:
        for pb in follower_arm.pose.bones:
            for c in pb.constraints:
                if c.type in CONSTRAINT_FOLLOW_TYPES and getattr(c, "target", None) == master_arm:
                    return True
    return False


def find_follower_armatures(control_arm, scene):
    """Find armatures driven by control_arm (e.g. __PrimaryArmature -> InternalArmature)."""
    if control_arm is None or control_arm.type != 'ARMATURE' or scene is None:
        return []
    out = []
    for obj in scene.objects:
        if obj.type == 'ARMATURE' and obj != control_arm and not _is_rbx_addon_object(obj):
            if _armature_targets_other(obj, control_arm):
                out.append(obj)
    return out


def find_controller_armature(deform_arm, scene, context=None):
    """
    Inverse lookup: if deform_arm (e.g. hidden InternalArmature) is driven by a master
    Control Armature (e.g. visible __PrimaryArmature), return that master armature.
    """
    if deform_arm is None or deform_arm.type != 'ARMATURE' or scene is None:
        return None
    if _is_rbx_addon_object(deform_arm):
        return None
    masters = []
    seen = set()
    if deform_arm.parent and deform_arm.parent.type == 'ARMATURE' and not _is_rbx_addon_object(deform_arm.parent):
        masters.append(deform_arm.parent)
        seen.add(deform_arm.parent)
    for c in deform_arm.constraints:
        t = getattr(c, "target", None)
        if c.type in CONSTRAINT_FOLLOW_TYPES and t and t.type == 'ARMATURE' and t != deform_arm and t not in seen and not _is_rbx_addon_object(t):
            masters.append(t)
            seen.add(t)
    if deform_arm.pose:
        # Prioritize what the Head bone follows first!
        pbs = list(deform_arm.pose.bones)
        pbs.sort(key=lambda pb: (0 if _is_head_bone_name(pb.name) else 1, pb.name))
        for pb in pbs:
            for c in pb.constraints:
                t = getattr(c, "target", None)
                if c.type in CONSTRAINT_FOLLOW_TYPES and t and t.type == 'ARMATURE' and t != deform_arm and t not in seen and not _is_rbx_addon_object(t):
                    masters.append(t)
                    seen.add(t)
    if not masters:
        return None
    # Prefer visible master armature
    masters.sort(key=lambda a: (0 if is_object_visible(a, context) else 1, a.name))
    return masters[0]


# ---------------------------------------------------------------------------
# Head Discovery & Rig Binding Resolution
# ---------------------------------------------------------------------------

def _score_head_candidate(mesh_obj, bone_name, link_kind, context=None):
    """Higher score = better Head mesh candidate."""
    score = 0
    if is_object_visible(mesh_obj, context):
        score += 1000
    if mesh_obj.get("rbx_face_setup"):
        score += 500
    bl = (bone_name or "").strip().lower()
    nl = mesh_obj.name.lower()
    if bl == "head":
        score += 300
    elif _is_head_bone_name(bl):
        score += 220
    if nl == "head":
        score += 200
    elif nl.startswith("head_") or nl.startswith("head.") or "head" in nl:
        score += 140
    if link_kind in ('CHILD_OF', 'PARENT_BONE'):
        score += 80
    elif link_kind == 'ARMATURE_MOD':
        score += 50
    elif link_kind == 'PARENT':
        score += 30
    # Slight preference for blocky/default meshes when multiple visible heads exist
    if "blocky" in nl:
        score += 10
    return score


def _find_direct_head_for_armature(arm_obj, scene, context=None):
    """Search meshes directly bound to arm_obj. Returns (mesh_obj, bone_name, link_kind) or (None, '', '')."""
    if arm_obj is None or scene is None:
        return None, "", ""
    candidates = []
    for obj in scene.objects:
        if obj.type != 'MESH' or _is_helper_or_widget(obj):
            continue
        for t_arm, bname, kind in _mesh_armature_links(obj):
            if t_arm != arm_obj:
                continue
            is_head_bone = _is_head_bone_name(bname)
            is_head_name = "head" in obj.name.lower() or bool(obj.get("rbx_face_setup"))
            if not (is_head_bone or is_head_name):
                continue
            sc = _score_head_candidate(obj, bname, kind, context)
            candidates.append((sc, obj, bname, kind))
    if not candidates:
        return None, "", ""
    candidates.sort(key=lambda item: (-item[0], item[1].name))
    _, best_obj, best_bone, best_kind = candidates[0]
    if not best_bone:
        best_bone = find_head_bone_in_armature(arm_obj)
    return best_obj, best_bone, best_kind


def resolve_safe_collection(head_obj, owner_obj=None, context=None):
    """
    Pick a stable collection for RBX_FaceRig, RBX_LookTarget, and 2D face planes.
    Prefers owner_obj's visible collection (e.g. Rig1 / RIG) over head_obj's sub-collection
    (e.g. MBlocky / MESH) so BodyType toggles never hide the face rig!
    """
    scene = getattr(context, "scene", None) if context is not None else getattr(bpy.context, "scene", None)
    if owner_obj is not None and owner_obj.type == 'ARMATURE' and not _is_rbx_addon_object(owner_obj):
        for col in getattr(owner_obj, "users_collection", ()):
            if _collection_is_visible(col, context) and col.name.lower() not in WIDGET_COLLECTION_NAMES:
                return col
    if head_obj is not None:
        for col in getattr(head_obj, "users_collection", ()):
            if _collection_is_visible(col, context) and col.name.lower() not in WIDGET_COLLECTION_NAMES:
                return col
        if getattr(head_obj, "users_collection", None):
            return head_obj.users_collection[0]
    return scene.collection if scene is not None else bpy.context.scene.collection


def resolve_head_driver_target(head_obj, owner_obj=None, scene=None):
    """
    Return (target_obj, subtarget_bone) that Follow_RBX_Head should track.
    Priority:
      1. Manual bone override on owner_obj or head_obj (rbx_override_bone)
      2. Direct CHILD_OF / PARENT_BONE / ARMATURE_MOD Armature + bone driving head_obj
         (e.g. InternalArmature.Head on Aeresei R6, Roblox_R15.Head on MrXen0 R15)
      3. owner_obj's Head bone (if owner_obj is an Armature)
      4. head_obj itself
    """
    if scene is None:
        scene = getattr(bpy.context, "scene", None)

    # 1. Explicit manual bone override
    for holder in (owner_obj, head_obj):
        if holder is None:
            continue
        ov_bone = str(getattr(holder, "rbx_override_bone", "") or "").strip()
        if ov_bone:
            if owner_obj is not None and owner_obj.type == 'ARMATURE' and ov_bone in owner_obj.data.bones:
                return owner_obj, ov_bone
            d_arm = find_armature_for_part(head_obj) if head_obj is not None else None
            if d_arm is not None and ov_bone in d_arm.data.bones:
                return d_arm, ov_bone

    # 2. Direct armature link on head_obj
    if head_obj is not None and head_obj.type == 'MESH':
        for t_arm, bname, _kind in _mesh_armature_links(head_obj):
            bn = bname if (bname and bname in t_arm.data.bones) else find_head_bone_in_armature(t_arm)
            if bn:
                return t_arm, bn

    # 3. Follower armature of owner_obj (dual-armature fallback)
    if owner_obj is not None and owner_obj.type == 'ARMATURE':
        if scene is not None:
            for fol in find_follower_armatures(owner_obj, scene):
                bn = find_head_bone_in_armature(fol)
                if bn:
                    return fol, bn
        bn = find_head_bone_in_armature(owner_obj)
        if bn:
            return owner_obj, bn

    return head_obj, ""


def find_head_for_armature(arm_obj, scene, context=None):
    """Find the Head mesh for arm_obj (supports standard, dual-armature, Armature Modifier, and manual override)."""
    if not arm_obj or arm_obj.type != 'ARMATURE':
        return None

    # 0. Explicit manual override
    ov_head = getattr(arm_obj, "rbx_override_head", None)
    if ov_head is not None and ov_head.name in bpy.data.objects and ov_head.type == 'MESH':
        return ov_head

    # 1. Native PointerProperty (auto-remapped by Blender on duplication!)
    ref_head = getattr(arm_obj, "rbx_ref_head", None)
    if ref_head is not None and ref_head.name in bpy.data.objects:
        return ref_head

    # 2. If it's a FaceRig/LookTarget on a legacy .blend, check Follow_RBX_Head first
    c_follow = arm_obj.constraints.get("Follow_RBX_Head")
    if c_follow is not None and c_follow.target is not None:
        if c_follow.target.type == 'MESH' and (c_follow.target.get("rbx_face_setup") or "head" in c_follow.target.name.lower()):
            return c_follow.target
        if c_follow.target.type == 'ARMATURE' and c_follow.target != arm_obj:
            h_from_main = find_head_for_armature(c_follow.target, scene, context)
            if h_from_main is not None:
                return h_from_main

    # 3. Search Heads whose native PointerProperty rbx_ref_owner == arm_obj (prefer visible)
    if scene is not None:
        owned = [
            obj for obj in scene.objects
            if obj.type == 'MESH' and getattr(obj, "rbx_ref_owner", None) == arm_obj
        ]
        if owned:
            owned.sort(key=lambda o: (0 if is_object_visible(o, context) else 1, o.name))
            return owned[0]

    # 4. Direct meshes bound to arm_obj (CHILD_OF, Parent->Bone, Armature Modifier)
    direct_head, _, _ = _find_direct_head_for_armature(arm_obj, scene, context)
    if direct_head is not None:
        return direct_head

    # 5. Dual-Armature traversal: check follower armatures (e.g. __PrimaryArmature -> InternalArmature)
    if scene is not None:
        for fol_arm in find_follower_armatures(arm_obj, scene):
            fol_head, _, _ = _find_direct_head_for_armature(fol_arm, scene, context)
            if fol_head is not None:
                return fol_head

    # 6. Legacy string fallback for old .blend files
    linked_head_name = arm_obj.get("rbx_facerig_head", "")
    if linked_head_name and linked_head_name in bpy.data.objects:
        return bpy.data.objects[linked_head_name]
    return None


def _resolve_linked_face_helper(obj, scene, context=None):
    """Resolve (head, owner) for an RBX_FaceRig or RBX_LookTarget armature/empty."""
    ref_head = getattr(obj, "rbx_ref_head", None)
    ref_owner = getattr(obj, "rbx_ref_owner", None)
    if ref_head is not None and ref_head.name in bpy.data.objects:
        if ref_owner is not None and ref_owner.name in bpy.data.objects:
            return ref_head, ref_owner
        d_arm = find_armature_for_part(ref_head)
        ctrl_arm = find_controller_armature(d_arm, scene, context) if d_arm else None
        return ref_head, (ctrl_arm or d_arm or ref_head)

    c_follow = obj.constraints.get("Follow_RBX_Head")
    if c_follow is not None and c_follow.target is not None:
        if c_follow.target.type == 'ARMATURE':
            drv_arm = c_follow.target
            ctrl_arm = find_controller_armature(drv_arm, scene, context)
            head = find_head_for_armature(ctrl_arm or drv_arm, scene, context)
            if head is not None:
                return head, (ctrl_arm or drv_arm)
        elif c_follow.target.type == 'MESH':
            head = c_follow.target
            d_arm = find_armature_for_part(head)
            ctrl_arm = find_controller_armature(d_arm, scene, context) if d_arm else None
            return head, (ctrl_arm or d_arm or head)

    if obj.get("rbx_is_lookat_target") or obj.name.startswith("RBX_LookTarget_"):
        for cand in bpy.data.objects:
            if cand.type == 'ARMATURE' and cand != obj and "LookAt_Aim" in cand.pose.bones:
                tr = cand.pose.bones["LookAt_Aim"].constraints.get("RBX_LookAt_Track")
                if tr is not None and tr.target == obj:
                    return _resolve_linked_face_helper(cand, scene, context)

    head = bpy.data.objects.get(obj.get("rbx_facerig_head", ""))
    main_arm_name = obj.get("rbx_facerig_main_arm", "")
    main_arm = bpy.data.objects.get(main_arm_name) if main_arm_name else None
    if head is not None:
        d_arm = find_armature_for_part(head)
        ctrl_arm = find_controller_armature(d_arm, scene, context) if d_arm else None
        return head, (main_arm or ctrl_arm or d_arm or head)
    return None, None


def _build_binding(head_obj, owner_obj, scene, context=None, profile=None):
    if head_obj is None or owner_obj is None:
        return None
    drv_target, drv_bone = resolve_head_driver_target(head_obj, owner_obj, scene=scene)
    deform_arm = drv_target if (drv_target is not None and drv_target.type == 'ARMATURE') else None
    if profile is None:
        if getattr(owner_obj, "rbx_override_head", None) == head_obj or getattr(head_obj, "rbx_override_head", None) == head_obj:
            profile = "OVERRIDE"
        elif owner_obj.type == 'ARMATURE' and deform_arm is not None and deform_arm != owner_obj:
            profile = "DUAL_ARMATURE"
        elif any(kind == 'ARMATURE_MOD' for _, _, kind in _mesh_armature_links(head_obj)):
            profile = "ARMATURE_MOD"
        elif owner_obj == head_obj:
            profile = "MESH_ONLY"
        else:
            profile = "STANDARD"
    col = resolve_safe_collection(head_obj, owner_obj, context=context)
    return RigBinding(
        head_obj=head_obj,
        owner_obj=owner_obj,
        deform_arm=deform_arm,
        head_bone_name=drv_bone,
        rig_collection=col,
        profile=profile,
    )


def resolve_rig_binding(context):
    """
    Resolve active Blender selection into a complete RigBinding (or None).
    Works whether the user selects:
      - Control Armature (e.g. __PrimaryArmature, Roblox_R15, standard rbxmonkey Armature)
      - Deform Armature (e.g. InternalArmature -> climbs up to __PrimaryArmature)
      - RBX_FaceRig / RBX_LookTarget / 2D Face Plane
      - Head mesh or any body part mesh (climbs up to master Control Armature)
    """
    if context is None:
        return None
    obj = getattr(context, "active_object", None)
    if obj is None and getattr(context, "view_layer", None) is not None:
        obj = context.view_layer.objects.active
    if obj is None:
        return None
    scene = getattr(context, "scene", None) or bpy.context.scene

    # 0. Pluggable third-party rig adapters (if any registered)
    for adapter in RIG_ADAPTERS:
        try:
            res = adapter(obj, scene, context)
            if res is not None:
                return res
        except Exception:
            pass

    if obj.type == 'ARMATURE':
        if _is_rbx_addon_object(obj) or getattr(obj, "rbx_ref_head", None) is not None:
            head, owner = _resolve_linked_face_helper(obj, scene, context)
            return _build_binding(head, owner, scene, context)
        # If user selected a hidden/deform follower armature, climb up to its master Control Armature
        master = find_controller_armature(obj, scene, context)
        owner = master if master is not None else obj
        head = find_head_for_armature(owner, scene, context)
        if head is None and owner != obj:
            head = find_head_for_armature(obj, scene, context)
        return _build_binding(head, owner, scene, context) if head is not None else None

    if obj.type == 'MESH':
        # 2D face plane -> resolve its owning Head & Armature
        ref_h = getattr(obj, "rbx_ref_head", None)
        if ref_h is not None and ref_h.name in bpy.data.objects:
            ref_o = getattr(ref_h, "rbx_ref_owner", None)
            if ref_o is None or ref_o.name not in bpy.data.objects:
                d_arm = find_armature_for_part(ref_h)
                ctrl_arm = find_controller_armature(d_arm, scene, context) if d_arm else None
                ref_o = ctrl_arm or d_arm or ref_h
            return _build_binding(ref_h, ref_o, scene, context)

        if _is_helper_or_widget(obj):
            return None

        d_arm = find_armature_for_part(obj)
        ctrl_arm = find_controller_armature(d_arm, scene, context) if d_arm else None
        master_arm = ctrl_arm or d_arm

        # Explicit manual override on mesh
        ov_head = getattr(obj, "rbx_override_head", None)
        if ov_head is not None and ov_head.name in bpy.data.objects and ov_head.type == 'MESH':
            return _build_binding(ov_head, master_arm or ov_head, scene, context, profile="OVERRIDE")

        if obj.get("rbx_face_setup") or "head" in obj.name.lower():
            owner = master_arm or getattr(obj, "rbx_ref_owner", None) or obj
            return _build_binding(obj, owner, scene, context)

        if master_arm is not None:
            head = find_head_for_armature(master_arm, scene, context)
            if head is not None:
                return _build_binding(head, master_arm, scene, context)

    if _is_rbx_addon_object(obj) or getattr(obj, "rbx_ref_head", None) is not None:
        head, owner = _resolve_linked_face_helper(obj, scene, context)
        return _build_binding(head, owner, scene, context)

    return None


def resolve_target_rig(context):
    """Backwards-compatible (head_obj, owner_obj) tuple wrapper around resolve_rig_binding."""
    binding = resolve_rig_binding(context)
    if binding is None:
        return None, None
    return binding.head_obj, binding.owner_obj


# ---------------------------------------------------------------------------
# Universal World-Space Head Frame Math
# ---------------------------------------------------------------------------

def head_local_bounds(head_obj):
    pts = [Vector(c) for c in head_obj.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    center = Vector(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, (min(zs) + max(zs)) * 0.5))
    size = Vector((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
    return center, size


def _detect_world_lr_vector(head_obj, owner_obj=None, deform_arm=None, scene=None):
    """
    Find world-space vector pointing from Right Arm -> Left Arm (Left - Right).
    Checks:
      1. Deform armature arm bones (e.g. InternalArmature Left Arm / Right Arm, Roblox_R15 LeftUpperArm / RightUpperArm)
      2. Control armature arm bones
      3. Visible arm meshes bound to deform_arm / owner_obj
    """
    arms_to_try = []
    for a in (deform_arm, owner_obj):
        if a is not None and a.type == 'ARMATURE' and a not in arms_to_try:
            arms_to_try.append(a)

    for arm in arms_to_try:
        lb, rb = _find_arm_bones(arm)
        if lb is not None and rb is not None:
            l_world = arm.matrix_world @ lb.head_local
            r_world = arm.matrix_world @ rb.head_local
            lr = l_world - r_world
            if lr.length > 1e-4:
                return lr

    # Mesh fallback: find visible Left/Right Arm meshes sharing the same armature
    if scene is None:
        scene = getattr(bpy.context, "scene", None)
    if scene is not None and arms_to_try:
        l_mesh = r_mesh = None
        arm_set = set(arms_to_try)
        for obj in scene.objects:
            if obj.type != 'MESH' or _is_helper_or_widget(obj) or not is_object_visible(obj):
                continue
            if not any(a in arm_set for a, _, _ in _mesh_armature_links(obj)):
                continue
            nl = obj.name.lower()
            if l_mesh is None and ("left arm" in nl or "leftupperarm" in nl or "left_arm" in nl):
                l_mesh = obj
            elif r_mesh is None and ("right arm" in nl or "rightupperarm" in nl or "right_arm" in nl):
                r_mesh = obj
        if l_mesh is not None and r_mesh is not None:
            lc, _ = head_local_bounds(l_mesh)
            rc, _ = head_local_bounds(r_mesh)
            lr = (l_mesh.matrix_world @ lc) - (r_mesh.matrix_world @ rc)
            if lr.length > 1e-4:
                return lr
    return None


def _compute_pose_delta(head_obj, owner_obj, deform_arm, scene=None):
    """
    Return the 4x4 world-space pose delta Matrix currently applied to head_obj by its driving bone
    (Identity at rest pose). Multiplying head_obj.matrix_world on the left by pose_delta.inverted()
    recovers head_obj's exact REST-POSE world matrix regardless of the current animation frame!
    """
    drv_target, drv_bone = resolve_head_driver_target(head_obj, owner_obj, scene=scene)
    if drv_target is not None and drv_target.type == 'ARMATURE' and drv_bone:
        b = drv_target.data.bones.get(drv_bone)
        pb = drv_target.pose.bones.get(drv_bone) if drv_target.pose else None
        if b is not None and pb is not None:
            rest_world = drv_target.matrix_world @ b.matrix_local
            pose_world = drv_target.matrix_world @ pb.matrix
            try:
                return pose_world @ rest_world.inverted()
            except ValueError:
                pass
    return Matrix.Identity(4)


def compute_head_frame(head_obj, owner_obj=None, deform_arm=None, scene=None):
    """
    Compute a clean Z-Up (+Z=Up, +Y=Front, +X=Viewer-Left/Char-Right) HeadFrame for head_obj.
    100% POSE-INVARIANT: strips the driving bone's current animation pose delta before computing
    rest-pose head orientation & dimensions (so head_scale NEVER inflates when the character's head
    is tilted/rotated in Pose Mode!), then re-applies the pose delta to world_matrix.

    - Standard Z-up heads (rbxmonkey R6/R15, where rest head local +Z aligns with world +Z):
      Preserves exact legacy matrix_world = head_obj.matrix_world @ rot_around_center
      and rig_center = local_center (100% zero regression on existing .blend scenes!).
    - Non-Z-up heads (e.g. Aeresei R6 V2.5 & MrXen0 R15 v1.2 with unapplied 90° X OBJ rotation):
      Builds a clean orthonormal world-aligned Z-Up / +Y-Front frame centered on world_center
      with rig_center = (0, 0, 0) and exact rest-pose (width_X, depth_Y, height_Z).
    """
    if scene is None:
        scene = getattr(bpy.context, "scene", None)
    if deform_arm is None and head_obj is not None:
        d_arm = find_armature_for_part(head_obj)
        if d_arm is not None:
            deform_arm = d_arm

    local_center, local_size = head_local_bounds(head_obj)
    mw = head_obj.matrix_world
    pose_delta = _compute_pose_delta(head_obj, owner_obj, deform_arm, scene=scene)
    try:
        rest_mw = pose_delta.inverted() @ mw
    except ValueError:
        pose_delta = Matrix.Identity(4)
        rest_mw = mw

    rest_world_center = rest_mw @ local_center
    world_center = mw @ local_center

    # World UP vector: Armature's world +Z if available and clean, else global +Z
    up_world = Vector((0.0, 0.0, 1.0))
    ref_arm = deform_arm if (deform_arm is not None and deform_arm.type == 'ARMATURE') else (
        owner_obj if (owner_obj is not None and owner_obj.type == 'ARMATURE') else None
    )
    if ref_arm is not None:
        arm_z = (ref_arm.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0)))
        if arm_z.length > 1e-4:
            up_world = arm_z.normalized()

    # World FRONT vector: Cross(Left - Right, Up) points directly out of the character's FRONT!
    front_world = Vector((0.0, 1.0, 0.0))
    lr_world = _detect_world_lr_vector(head_obj, owner_obj=owner_obj, deform_arm=deform_arm, scene=scene)
    if lr_world is not None:
        # Project lr onto horizontal plane perpendicular to up_world
        lr_horiz = lr_world - up_world * lr_world.dot(up_world)
        if lr_horiz.length > 1e-4:
            front_world = lr_horiz.cross(up_world).normalized()
    else:
        # No arm reference: project rest head's local +Y onto horizontal plane
        cand_y = rest_mw.to_3x3() @ Vector((0.0, 1.0, 0.0))
        cand_y_h = cand_y - up_world * cand_y.dot(up_world)
        if cand_y_h.length > 0.25:
            front_world = cand_y_h.normalized()

    # Determine if rest head_obj local space is already Z-up (standard rbxmonkey R6/R15)
    head_rot3 = rest_mw.to_3x3()
    local_z_world = head_rot3 @ Vector((0.0, 0.0, 1.0))
    local_x_len = (head_rot3 @ Vector((1.0, 0.0, 0.0))).length
    local_y_len = (head_rot3 @ Vector((0.0, 1.0, 0.0))).length
    local_z_len = local_z_world.length
    z_dot_up = (local_z_world.normalized().dot(up_world)) if local_z_len > 1e-4 else 0.0
    is_non_zup = (z_dot_up < 0.85) or (local_x_len < 1e-4) or (local_y_len < 1e-4) or (local_z_len < 1e-4)

    if not is_non_zup:
        # Legacy-exact Z-up path (zero regression on all existing rbxmonkey .blend files!)
        inv_head = rest_mw.inverted()
        front_local = (inv_head.to_3x3() @ front_world)
        front_local.z = 0.0
        front_yaw = math.atan2(-front_local.x, front_local.y) if front_local.length > 1e-4 else 0.0
        rot_around_center = (
            Matrix.Translation(local_center)
            @ Matrix.Rotation(front_yaw, 4, 'Z')
            @ Matrix.Translation(-local_center)
        )
        world_mat = mw @ rot_around_center
        head_scale = max(local_size.x, local_size.z, 0.5)
        return HeadFrame(
            world_matrix=world_mat,
            rig_center=local_center,
            size=local_size,
            head_scale=head_scale,
            front_world=front_world,
            up_world=up_world,
            world_center=world_center,
            front_yaw=front_yaw,
            is_non_zup_head=False,
        )

    # Universal orthonormal world-aligned Z-Up / +Y-Front path (e.g. 90°-X OBJ heads)
    # Right-handed basis: X = Y x Z = front x up (Viewer-Left / Char-Right), Y = front, Z = up
    x_axis = front_world.cross(up_world).normalized()
    y_axis = up_world.cross(x_axis).normalized()
    z_axis = up_world.normalized()

    rest_world_mat = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, rest_world_center.x),
        (x_axis.y, y_axis.y, z_axis.y, rest_world_center.y),
        (x_axis.z, y_axis.z, z_axis.z, rest_world_center.z),
        (0.0,      0.0,      0.0,      1.0),
    ))

    # Project all 8 REST-POSE bbox corners into the clean orthonormal rest frame (100% pose-invariant!)
    inv_frame = rest_world_mat.inverted()
    fpts = [inv_frame @ (rest_mw @ Vector(c)) for c in head_obj.bound_box]
    xs = [p.x for p in fpts]
    ys = [p.y for p in fpts]
    zs = [p.z for p in fpts]
    size = Vector((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
    rig_center = Vector(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, (min(zs) + max(zs)) * 0.5))
    head_scale = max(size.x, size.z, 0.5)

    # Re-apply current bone pose delta so Setup on any posed frame snaps flush to the head!
    world_mat = pose_delta @ rest_world_mat

    return HeadFrame(
        world_matrix=world_mat,
        rig_center=rig_center,
        size=size,
        head_scale=head_scale,
        front_world=y_axis,
        up_world=z_axis,
        world_center=world_center,
        front_yaw=0.0,
        is_non_zup_head=True,
    )


# ---------------------------------------------------------------------------
# Diagnostics (1-Click Copy for User/AI Debugging)
# ---------------------------------------------------------------------------

def format_rig_diagnostic(context):
    """Build a crisp diagnostic report for the current selection (zero personal paths)."""
    obj = getattr(context, "active_object", None) if context else None
    if obj is None and context is not None and getattr(context, "view_layer", None) is not None:
        obj = context.view_layer.objects.active
    lines = ["=== Kanir RBX Face Animator — Rig Diagnostic ==="]
    lines.append(f"Blender: {bpy.app.version_string}")
    lines.append(f"Active: {obj.name if obj else None} [{obj.type if obj else 'NONE'}]")
    binding = resolve_rig_binding(context)
    if binding is None:
        lines.append("Binding: NONE (no Roblox head/armature detected)")
        if obj is not None:
            lines.append(f"  constraints: {[(c.type, getattr(c, 'target', None).name if getattr(c, 'target', None) else None, getattr(c, 'subtarget', '')) for c in obj.constraints]}")
            lines.append(f"  modifiers:   {[(m.type, getattr(m, 'object', None).name if getattr(m, 'object', None) else None) for m in obj.modifiers]}")
            if obj.type == 'ARMATURE':
                lines.append(f"  bones({len(obj.data.bones)}): {[b.name for b in obj.data.bones[:15]]}")
                fols = find_follower_armatures(obj, context.scene)
                lines.append(f"  followers:   {[a.name for a in fols]}")
        return "\n".join(lines)

    lines.append(f"Profile:       {binding.profile}")
    lines.append(f"Head Mesh:     {binding.head_obj.name}")
    lines.append(f"Control Owner: {binding.owner_obj.name} [{binding.owner_obj.type}]")
    lines.append(f"Driver Arm:    {binding.deform_arm.name if binding.deform_arm else None} (bone={binding.head_bone_name!r})")
    lines.append(f"Safe Col:      {binding.rig_collection.name if binding.rig_collection else None}")

    hf = compute_head_frame(binding.head_obj, binding.owner_obj, binding.deform_arm, scene=context.scene)
    lines.append(f"Non-ZUp Head:  {hf.is_non_zup_head}")
    lines.append(f"World Center:  {[round(v, 3) for v in hf.world_center]}")
    lines.append(f"Rig Size XYZ:  {[round(v, 3) for v in hf.size]} (scale={hf.head_scale:.3f})")
    lines.append(f"Front World:   {[round(v, 3) for v in hf.front_world]}")
    lines.append(f"Up World:      {[round(v, 3) for v in hf.up_world]}")
    return "\n".join(lines)
