import json
import os
import re
import time
import bpy
import bpy.utils.previews

DEFAULT_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FACES_DIR = os.path.join(DEFAULT_ROOT_DIR, "faces")

_preview_collections = {}
_cache = {}
_dir_sig_cache = {}
_last_sig_check = {}
_enum_caches = {}
_AUTO_SCAN_INTERVAL_SEC = 0.6


def get_addon_prefs(context=None):
    ctx = context or getattr(bpy, "context", None)
    if ctx is None or not getattr(ctx, "preferences", None):
        return None
    for addon_key in (__package__, "kanir_rbx_face_animator", "rbx_face_animator"):
        if addon_key and addon_key in ctx.preferences.addons:
            return ctx.preferences.addons[addon_key].preferences
    return None


def get_faces_dir(context=None):
    prefs = get_addon_prefs(context)
    if prefs and getattr(prefs, "faces_dir", ""):
        p = os.path.normpath(bpy.path.abspath(prefs.faces_dir))
        if p and os.path.isdir(p):
            # If user picked the root addon/library folder that contains a 'faces' subfolder, use it cleanly
            sub_faces = os.path.join(p, "faces")
            if os.path.basename(p).lower() != "faces" and os.path.isdir(sub_faces):
                return sub_faces
            return p
    os.makedirs(DEFAULT_FACES_DIR, exist_ok=True)
    return DEFAULT_FACES_DIR


def ensure_default_library_dirs(context=None):
    """Ensure faces/, eyes/, mouths/, extras/, pack/, presets/ folders exist so the library is ready immediately."""
    f = get_faces_dir(context)
    os.makedirs(f, exist_ok=True)
    base = os.path.dirname(f)
    os.makedirs(os.path.join(base, "eyes"), exist_ok=True)
    os.makedirs(os.path.join(base, "mouths"), exist_ok=True)
    os.makedirs(os.path.join(base, "extras"), exist_ok=True)
    os.makedirs(os.path.join(base, "pack"), exist_ok=True)
    os.makedirs(os.path.join(base, "presets"), exist_ok=True)
    return f


def get_eyes_dir(context=None):
    d = os.path.join(os.path.dirname(get_faces_dir(context)), "eyes")
    os.makedirs(d, exist_ok=True)
    return d


def get_mouths_dir(context=None):
    d = os.path.join(os.path.dirname(get_faces_dir(context)), "mouths")
    os.makedirs(d, exist_ok=True)
    return d


def get_extras_dir(context=None):
    d = os.path.join(os.path.dirname(get_faces_dir(context)), "extras")
    os.makedirs(d, exist_ok=True)
    return d


def get_presets_dir(context=None):
    d = os.path.join(os.path.dirname(get_faces_dir(context)), "presets")
    os.makedirs(d, exist_ok=True)
    return d


def get_pack_dir(context=None):
    d = os.path.join(os.path.dirname(get_faces_dir(context)), "pack")
    os.makedirs(d, exist_ok=True)
    return d


def get_dir_for_kind(kind, context=None):
    if kind == 'EYE':
        return get_eyes_dir(context)
    if kind == 'MOUTH':
        return get_mouths_dir(context)
    if kind == 'EXTRA':
        return get_extras_dir(context)
    if kind == 'PRESET':
        return get_presets_dir(context)
    if kind == 'PACK':
        return get_pack_dir(context)
    return get_faces_dir(context)


def parse_filename_metadata(filename):
    """
    Parse name_id.png automatically:
      'angry_144075659.png'       -> ('angry', '144075659')
      'super_angry_144075659.png' -> ('super_angry', '144075659')
      '144075659.png'             -> ('144075659', '144075659')
      'scared.png'                -> ('scared', '')
    """
    stem = os.path.splitext(filename)[0]
    m_only = re.fullmatch(r"(\d+)", stem)
    if m_only:
        return m_only.group(1), m_only.group(1)

    m_suffix = re.match(r"^(.+?)[_\-](\d+)$", stem)
    if m_suffix:
        return m_suffix.group(1).strip(), m_suffix.group(2)

    m_prefix = re.match(r"^(\d+)[_\-](.+)$", stem)
    if m_prefix:
        return m_prefix.group(2).strip(), m_prefix.group(1)

    return stem.strip(), ""


def _scan_folder_tree_recursive(base_dir, rel_prefix=""):
    """Return nested folder tree [{'name', 'rel_path', 'children'}] skipping _ and . dirs."""
    nodes = []
    if not os.path.isdir(base_dir):
        return nodes
    try:
        entries = sorted(os.scandir(base_dir), key=lambda e: e.name.lower())
    except OSError:
        return nodes
    for ent in entries:
        name = ent.name
        if name.startswith("_") or name.startswith("."):
            continue
        if ent.is_dir():
            rel = f"{rel_prefix}/{name}" if rel_prefix else name
            nodes.append({
                "name": name,
                "rel_path": rel,
                "children": _scan_folder_tree_recursive(ent.path, rel),
            })
    return nodes


def get_folder_tree(base_dir):
    """Return recursive folder tree under base_dir (unlimited depth, skips _ and . folders)."""
    return _scan_folder_tree_recursive(base_dir, "")


def _flatten_folder_tree(nodes, out):
    for n in nodes:
        out.append(n["rel_path"])
        if n["children"]:
            _flatten_folder_tree(n["children"], out)


def list_catalogs(base_dir):
    if not os.path.isdir(base_dir):
        return []
    cats = []
    _flatten_folder_tree(get_folder_tree(base_dir), cats)
    return cats


def _load_json_overrides(folder):
    meta_path = os.path.join(folder, "faces.json")
    if not os.path.isfile(meta_path):
        return {}
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _compute_dir_signature(base_dir, include_subfolders=True):
    """Ultra-fast recursive os.scandir signature to auto-detect added/removed/edited PNGs at any depth."""
    if not os.path.isdir(base_dir):
        return ()
    sig = []

    def _walk(cur_dir, rel_prefix):
        try:
            with os.scandir(cur_dir) as it:
                subdirs = []
                for ent in it:
                    name = ent.name
                    if name.startswith("_") or name.startswith("."):
                        continue
                    if ent.is_file():
                        low = name.lower()
                        if low.endswith(".png") or (not rel_prefix and low == "faces.json"):
                            st = ent.stat()
                            sig.append((rel_prefix, name, st.st_mtime_ns, st.st_size))
                    elif include_subfolders and ent.is_dir():
                        subdirs.append((name, ent.path))
            for sub_name, sub_path in sorted(subdirs, key=lambda x: x[0].lower()):
                sub_rel = f"{rel_prefix}/{sub_name}" if rel_prefix else sub_name
                sig.append((sub_rel, "", 0, 0))
                _walk(sub_path, sub_rel)
        except OSError:
            pass

    _walk(base_dir, "")
    sig.sort()
    return tuple(sig)


def check_library_changed(kind, context=None):
    """Return True if PNG files or catalog folders for 'kind' changed on disk since last scan."""
    base_dir = get_dir_for_kind(kind, context)
    cache_key = (base_dir, True)
    cur_sig = _compute_dir_signature(base_dir, True)
    _last_sig_check[cache_key] = time.monotonic()
    return _dir_sig_cache.get(cache_key) != cur_sig


def scan_library(base_dir, include_subfolders=True, force=False):
    cache_key = (base_dir, include_subfolders)
    now = time.monotonic()
    if not force and cache_key in _cache:
        # Auto-check disk signature at most every 0.6s so newly dropped PNGs appear immediately!
        if (now - _last_sig_check.get(cache_key, 0.0)) < _AUTO_SCAN_INTERVAL_SEC:
            return _cache[cache_key]
        _last_sig_check[cache_key] = now
        cur_sig = _compute_dir_signature(base_dir, include_subfolders)
        if cur_sig == _dir_sig_cache.get(cache_key):
            return _cache[cache_key]
        _dir_sig_cache[cache_key] = cur_sig
    else:
        _last_sig_check[cache_key] = now
        _dir_sig_cache[cache_key] = _compute_dir_signature(base_dir, include_subfolders)

    entries = []
    overrides = _load_json_overrides(base_dir)
    collected = []

    if os.path.isdir(base_dir):
        def _collect_recursive(cur_dir, rel_prefix):
            try:
                with os.scandir(cur_dir) as it:
                    cur_pngs = []
                    subdirs = []
                    for ent in it:
                        name = ent.name
                        if name.startswith("_") or name.startswith("."):
                            continue
                        if ent.is_file() and name.lower().endswith(".png"):
                            cur_pngs.append((name, ent.path))
                        elif include_subfolders and ent.is_dir():
                            subdirs.append((name, ent.path))
                for fname, fpath in sorted(cur_pngs, key=lambda x: x[0].lower()):
                    collected.append((rel_prefix, fname, fpath))
                for sub_name, sub_path in sorted(subdirs, key=lambda x: x[0].lower()):
                    sub_rel = f"{rel_prefix}/{sub_name}" if rel_prefix else sub_name
                    _collect_recursive(sub_path, sub_rel)
            except OSError:
                pass

        _collect_recursive(base_dir, "")

    for idx, (cat, fname, fpath) in enumerate(collected, start=1):
        name, asset_id = parse_filename_metadata(fname)
        ov = overrides.get(fname) or overrides.get(os.path.splitext(fname)[0]) or {}
        if isinstance(ov, dict):
            name = ov.get("name", name)
            asset_id = str(ov.get("roblox_asset_id", ov.get("asset_id", asset_id)))
        entries.append({
            "slot": idx,
            "filename": fname,
            "path": fpath,
            "name": name,
            "asset_id": asset_id,
            "catalog": cat,
        })

    _cache[cache_key] = entries
    return entries


def scan_kind_library(kind, context=None, force=False):
    return scan_library(get_dir_for_kind(kind, context), include_subfolders=True, force=force)


def scan_face_library(context=None, force=False):
    return scan_kind_library('FACE', context, force=force)


def scan_eye_library(context=None, force=False):
    return scan_kind_library('EYE', context, force=force)


def scan_mouth_library(context=None, force=False):
    return scan_kind_library('MOUTH', context, force=force)


def scan_extra_library(context=None, force=False):
    return scan_kind_library('EXTRA', context, force=force)


def get_preview_collection():
    pcoll = _preview_collections.get("faces")
    if pcoll is None:
        pcoll = bpy.utils.previews.new()
        _preview_collections["faces"] = pcoll
    return pcoll


def clear_previews():
    for pcoll in _preview_collections.values():
        bpy.utils.previews.remove(pcoll)
    _preview_collections.clear()
    _cache.clear()
    _dir_sig_cache.clear()
    _last_sig_check.clear()


def _decode_png_rgba_pure(filepath):
    """Fast, pure-Python+NumPy PNG decoder (ZERO bpy.data.images usage — 100% safe inside Panel.draw()!)."""
    import struct
    import zlib
    import numpy as np

    with open(filepath, "rb") as f:
        raw = f.read()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None

    pos = 8
    w = h = bit_depth = color_type = interlace = 0
    idat = bytearray()
    plte = None
    trns = None
    n = len(raw)
    while pos + 12 <= n:
        clen, ctype = struct.unpack(">I4s", raw[pos:pos + 8])
        cdata = raw[pos + 8:pos + 8 + clen]
        pos += 12 + clen
        if ctype == b"IHDR":
            w, h, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", cdata)
        elif ctype == b"PLTE":
            plte = cdata
        elif ctype == b"tRNS":
            trns = cdata
        elif ctype == b"IDAT":
            idat.extend(cdata)
        elif ctype == b"IEND":
            break

    if w <= 0 or h <= 0 or bit_depth != 8 or interlace != 0:
        return None
    bpp_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    bpp = bpp_map.get(color_type)
    if bpp is None:
        return None

    decomp = zlib.decompress(bytes(idat))
    stride = w * bpp
    if len(decomp) < h * (stride + 1):
        return None

    rows = np.frombuffer(decomp, dtype=np.uint8, count=h * (stride + 1)).reshape((h, stride + 1))
    ftypes = rows[:, 0]
    data = rows[:, 1:].astype(np.int32)

    out = np.zeros((h, stride), dtype=np.int32)
    for y in range(h):
        ft = int(ftypes[y])
        row = data[y]
        prev = out[y - 1] if y > 0 else None
        if ft == 0:
            out[y] = row
        elif ft == 1:
            r = row.copy()
            for x in range(bpp, stride):
                r[x] = (r[x] + r[x - bpp]) & 255
            out[y] = r
        elif ft == 2:
            out[y] = (row + prev) & 255 if prev is not None else row
        elif ft == 3:
            r = row.copy()
            for x in range(stride):
                a = r[x - bpp] if x >= bpp else 0
                b = prev[x] if prev is not None else 0
                r[x] = (r[x] + ((a + b) >> 1)) & 255
            out[y] = r
        elif ft == 4:
            r = row.copy()
            for x in range(stride):
                a = r[x - bpp] if x >= bpp else 0
                b = prev[x] if prev is not None else 0
                c = prev[x - bpp] if (prev is not None and x >= bpp) else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                r[x] = (r[x] + pr) & 255
            out[y] = r
        else:
            return None

    pix = out.astype(np.uint8)
    if color_type == 6:
        rgba = pix.reshape((h, w, 4))
    elif color_type == 2:
        rgb = pix.reshape((h, w, 3))
        rgba = np.concatenate([rgb, np.full((h, w, 1), 255, dtype=np.uint8)], axis=-1)
    elif color_type == 4:
        ga = pix.reshape((h, w, 2))
        rgba = np.stack([ga[:, :, 0], ga[:, :, 0], ga[:, :, 0], ga[:, :, 1]], axis=-1)
    elif color_type == 0:
        g = pix.reshape((h, w))
        rgba = np.stack([g, g, g, np.full((h, w), 255, dtype=np.uint8)], axis=-1)
    elif color_type == 3 and plte is not None:
        pal = np.frombuffer(plte, dtype=np.uint8).reshape((-1, 3))
        idx = np.clip(pix.reshape((h, w)), 0, len(pal) - 1)
        rgb = pal[idx]
        if trns is not None:
            alpha_lut = np.full(len(pal), 255, dtype=np.uint8)
            tlen = min(len(trns), len(pal))
            alpha_lut[:tlen] = np.frombuffer(trns[:tlen], dtype=np.uint8)
            a = alpha_lut[idx][:, :, None]
        else:
            a = np.full((h, w, 1), 255, dtype=np.uint8)
        rgba = np.concatenate([rgb, a], axis=-1)
    else:
        return None
    return rgba.astype(np.float32) / 255.0


def _encode_png_rgba_pure(rgba_u8, filepath):
    """Write an 8-bit RGBA numpy array (H, W, 4) to PNG using pure Python zlib+struct (no bpy.data.images)."""
    import struct
    import zlib
    import numpy as np

    h, w, _ = rgba_u8.shape
    raw_rows = np.concatenate([np.zeros((h, 1), dtype=np.uint8), rgba_u8.reshape((h, w * 4))], axis=1)
    comp = zlib.compress(raw_rows.tobytes(), level=1)

    def _chunk(ctype, data):
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", comp) + _chunk(b"IEND", b"")
    with open(filepath, "wb") as f:
        f.write(png_bytes)


_small_rgba_cache = {}


def _get_small_rgba_cached(filepath, mtime, tw=128, th=128):
    """Decode & downsample a PNG ONCE into RAM (128x128 float32 RGBA, top-down) using Blender's C++ imbuf (<1ms!)."""
    ck = (os.path.basename(filepath), mtime, tw, th)
    cached = _small_rgba_cache.get(ck)
    if cached is not None:
        return cached
    import numpy as np
    # 1) Blender built-in C++ imbuf (0.8ms/PNG, ZERO bpy.data.images usage — 100% safe inside Panel.draw()!)
    try:
        import imbuf
        ib = imbuf.load(filepath)
        if ib is not None:
            try:
                ib.resize((tw, th), method='FAST')
                with ib.with_buffer() as buf:
                    ch = getattr(ib, "channels", 4)
                    raw = np.frombuffer(buf, dtype=np.uint8).reshape((th, tw, ch))
                    if ch == 4:
                        # imbuf is bottom-up; flip vertically to top-down for PNG encoding
                        small = raw[::-1].astype(np.float32) * (1.0 / 255.0)
                    elif ch == 3:
                        rgb = raw[::-1].astype(np.float32) * (1.0 / 255.0)
                        small = np.concatenate([rgb, np.ones((th, tw, 1), dtype=np.float32)], axis=-1)
                    else:
                        g = raw[::-1, :, 0:1].astype(np.float32) * (1.0 / 255.0)
                        small = np.concatenate([g, g, g, np.ones((th, tw, 1), dtype=np.float32)], axis=-1)
                _small_rgba_cache[ck] = small
                return small
            finally:
                try:
                    ib.free()
                except Exception:
                    pass
    except Exception:
        pass
    # 2) Fallback: Pillow if installed
    try:
        from PIL import Image as _PILImage
        with _PILImage.open(filepath) as im:
            im = im.convert("RGBA").resize((tw, th), _PILImage.BILINEAR)
            small = np.asarray(im, dtype=np.float32) / 255.0
            _small_rgba_cache[ck] = small
            return small
    except Exception:
        pass
    # 3) Last resort: pure-Python+NumPy PNG decoder
    src = _decode_png_rgba_pure(filepath)
    if src is None:
        return None
    h, w, _ = src.shape
    yy = np.linspace(0, h - 1, th).astype(np.int32)
    xx = np.linspace(0, w - 1, tw).astype(np.int32)
    small = src[yy][:, xx].copy()
    _small_rgba_cache[ck] = small
    return small


def ensure_preview_icon(key, filepath, bg_mode='CHECKER', bg_color=(0.75, 0.75, 0.75)):
    """
    Composite transparent PNG over a configurable background (CHECKER / LIGHT / DARK / CUSTOM),
    save to a tiny _thumb_cache PNG using RAM-cached 128x128 RGBA + pure Python PNG encoder
    (NEVER touches bpy.data.images — 100% safe inside Panel.draw() and instant even on CUSTOM color!).
    """
    if not filepath or not os.path.isfile(filepath):
        return 0
    try:
        mtime = int(os.path.getmtime(filepath))
    except OSError:
        return 0

    pcoll = get_preview_collection()
    if bg_mode == 'CUSTOM':
        # Quantize custom color to 24-step buckets so dragging the color wheel stays instant (zero lag)
        qr = (int(max(0.0, min(1.0, bg_color[0])) * 255) // 24) * 24
        qg = (int(max(0.0, min(1.0, bg_color[1])) * 255) // 24) * 24
        qb = (int(max(0.0, min(1.0, bg_color[2])) * 255) // 24) * 24
        color_tag = f"CUSTOM_{qr:02x}{qg:02x}{qb:02x}"
        eff_bg = (qr / 255.0, qg / 255.0, qb / 255.0)
    else:
        color_tag = bg_mode
        eff_bg = bg_color

    full_key = f"{color_tag}::{mtime}::{key}"
    if full_key in pcoll:
        return pcoll[full_key].icon_id

    try:
        import hashlib
        import numpy as np

        cache_dir = os.path.join(get_faces_dir(), "_thumb_cache")
        os.makedirs(cache_dir, exist_ok=True)
        h_name = hashlib.md5(f"{filepath}|{mtime}|{color_tag}".encode("utf-8")).hexdigest()[:16]
        cache_png = os.path.join(cache_dir, f"{h_name}.png")

        if not os.path.isfile(cache_png):
            tw, th = 128, 128
            small = _get_small_rgba_cached(filepath, mtime, tw, th)
            if small is None:
                thumb = pcoll.load(full_key, filepath, 'IMAGE')
                return thumb.icon_id

            bg = np.ones((th, tw, 3), dtype=np.float32)
            if bg_mode == 'CHECKER':
                cy, cx = np.mgrid[0:th, 0:tw]
                chk = (((cx // 16) + (cy // 16)) % 2 == 0)
                bg[chk] = (0.82, 0.82, 0.84)
                bg[~chk] = (0.60, 0.60, 0.62)
            elif bg_mode == 'LIGHT':
                bg[:, :] = (0.88, 0.88, 0.90)
            elif bg_mode == 'DARK':
                bg[:, :] = (0.14, 0.14, 0.16)
            else:
                bg[:, :] = eff_bg

            a = small[:, :, 3:4]
            comp_rgb = np.clip(small[:, :, :3] * a + bg * (1.0 - a), 0.0, 1.0)
            comp = np.concatenate([comp_rgb, np.ones((th, tw, 1), dtype=np.float32)], axis=-1)
            rgba_u8 = np.clip(comp * 255.0 + 0.5, 0, 255).astype(np.uint8)
            _encode_png_rgba_pure(rgba_u8, cache_png)

        thumb = pcoll.load(full_key, cache_png, 'IMAGE')
        return thumb.icon_id
    except Exception:
        try:
            thumb = pcoll.load(full_key, filepath, 'IMAGE')
            return thumb.icon_id
        except Exception:
            return 0


def get_thumb_bg_settings(context=None):
    sc = getattr(context, "scene", None) if context else getattr(bpy.context, "scene", None)
    if sc is None:
        return 'CHECKER', (0.75, 0.75, 0.75)
    mode = getattr(sc, "rbx_thumb_bg_mode", 'CHECKER')
    col = tuple(getattr(sc, "rbx_thumb_bg_color", (0.75, 0.75, 0.75)))
    return mode, col


def reload_all_libraries(context=None, force_clear=False):
    if force_clear:
        clear_previews()
    ctx = context or bpy.context
    faces = scan_face_library(ctx, force=True)
    eyes = scan_eye_library(ctx, force=True)
    mouths = scan_mouth_library(ctx, force=True)
    scan_extra_library(ctx, force=True)
    return faces, eyes, mouths


def format_label(entry):
    if entry["asset_id"] and entry["asset_id"] != entry["name"]:
        return f"{entry['name']} [{entry['asset_id']}]"
    return entry["name"]


def _make_catalog_enum_items(kind, context):
    from . import i18n
    base_dir = get_dir_for_kind(kind, context)
    items = [
        ("__ALL__", i18n.t("cat_all", context), i18n.t("cat_all_desc", context)),
        ("__ROOT__", i18n.t("cat_root", context), i18n.t("cat_root_desc", context)),
    ]
    for cat in list_catalogs(base_dir):
        items.append((cat, f"[{cat}]", i18n.t("cat_desc", context, cat=cat)))
    _enum_caches[f"cat_{kind}_{i18n.get_lang(context)}"] = items
    return items


def get_face_catalog_items(self, context):
    return _make_catalog_enum_items('FACE', context)


def get_eye_catalog_items(self, context):
    return _make_catalog_enum_items('EYE', context)


def get_mouth_catalog_items(self, context):
    return _make_catalog_enum_items('MOUTH', context)


def get_extra_catalog_items(self, context):
    return _make_catalog_enum_items('EXTRA', context)


def find_original_face_image(head_obj):
    if not head_obj or head_obj.type != 'MESH' or not head_obj.data.materials:
        return None
    for mat in head_obj.data.materials:
        if not mat or not mat.use_nodes:
            continue
        tex = mat.node_tree.nodes.get("RBX TextureInstance")
        if tex and tex.type == 'TEX_IMAGE' and tex.image:
            return tex.image
        for n in mat.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image and "face" in n.image.name.lower():
                return n.image
    return None


def _find_armature_for_part(mesh_obj):
    if not mesh_obj or mesh_obj.type != 'MESH':
        return None
    for c in mesh_obj.constraints:
        if c.type == 'CHILD_OF' and c.target and c.target.type == 'ARMATURE':
            return c.target
    if mesh_obj.parent and mesh_obj.parent.type == 'ARMATURE':
        return mesh_obj.parent
    return None


def _find_head_for_armature(arm_obj, scene):
    if not arm_obj or arm_obj.type != 'ARMATURE':
        return None
    # 1. Native PointerProperty (auto-remapped by Blender on duplication!)
    ref_head = getattr(arm_obj, "rbx_ref_head", None)
    if ref_head is not None and ref_head.name in bpy.data.objects:
        return ref_head

    # 2. If it's a FaceRig/LookTarget on a legacy .blend, check Follow_RBX_Head first (Blender remaps constraint targets!)
    c_follow = arm_obj.constraints.get("Follow_RBX_Head")
    if c_follow is not None and c_follow.target is not None:
        if c_follow.target.type == 'MESH' and (c_follow.target.get("rbx_face_setup") or "head" in c_follow.target.name.lower()):
            return c_follow.target
        if c_follow.target.type == 'ARMATURE' and c_follow.target != arm_obj:
            h_from_main = _find_head_for_armature(c_follow.target, scene)
            if h_from_main is not None:
                return h_from_main

    # 3. Search Heads whose native PointerProperty rbx_ref_owner == arm_obj
    if scene is not None:
        for obj in scene.objects:
            if obj.type == 'MESH' and getattr(obj, "rbx_ref_owner", None) == arm_obj:
                return obj

    # 4. Standard R6/R15 Armature -> Head CHILD_OF / parent lookup (Blender remaps these natively on duplication!)
    fallback = None
    if scene is not None:
        for obj in scene.objects:
            if obj.type != 'MESH':
                continue
            for c in obj.constraints:
                if c.type == 'CHILD_OF' and c.target == arm_obj:
                    if c.subtarget and c.subtarget.lower() == "head":
                        return obj
                    if "head" in obj.name.lower():
                        fallback = obj
            if obj.parent == arm_obj:
                if obj.parent_bone and obj.parent_bone.lower() == "head":
                    return obj
                if "head" in obj.name.lower():
                    fallback = obj
    if fallback is not None:
        return fallback

    # 5. Legacy string fallback for old .blend files
    linked_head_name = arm_obj.get("rbx_facerig_head", "")
    if linked_head_name and linked_head_name in bpy.data.objects:
        return bpy.data.objects[linked_head_name]
    return None


def _resolve_linked_face_helper(obj, scene):
    """Resolve (head, owner) for an RBX_FaceRig or RBX_LookTarget armature/empty (PointerProperty + constraint-safe fallback)."""
    ref_head = getattr(obj, "rbx_ref_head", None)
    ref_owner = getattr(obj, "rbx_ref_owner", None)
    if ref_head is not None and ref_head.name in bpy.data.objects:
        owner = ref_owner if (ref_owner is not None and ref_owner.name in bpy.data.objects) else (_find_armature_for_part(ref_head) or ref_head)
        return ref_head, owner

    # Legacy .blend safety: Follow_RBX_Head constraint target IS remapped by Blender on Duplicate Collection / Shift+D!
    c_follow = obj.constraints.get("Follow_RBX_Head")
    if c_follow is not None and c_follow.target is not None:
        if c_follow.target.type == 'ARMATURE':
            main_arm = c_follow.target
            head = _find_head_for_armature(main_arm, scene)
            if head is not None:
                return head, main_arm
        elif c_follow.target.type == 'MESH':
            head = c_follow.target
            arm = _find_armature_for_part(head)
            return head, (arm or head)

    # Legacy .blend safety for RBX_LookTarget: find which RBX_FaceRig tracks THIS target!
    if obj.get("rbx_is_lookat_target") or obj.name.startswith("RBX_LookTarget_"):
        for cand in bpy.data.objects:
            if cand.type == 'ARMATURE' and cand != obj and "LookAt_Aim" in cand.pose.bones:
                tr = cand.pose.bones["LookAt_Aim"].constraints.get("RBX_LookAt_Track")
                if tr is not None and tr.target == obj:
                    return _resolve_linked_face_helper(cand, scene)

    # Final legacy string fallback
    head = bpy.data.objects.get(obj.get("rbx_facerig_head", ""))
    main_arm_name = obj.get("rbx_facerig_main_arm", "")
    main_arm = bpy.data.objects.get(main_arm_name) if main_arm_name else None
    if head is not None:
        return head, (main_arm or _find_armature_for_part(head) or head)
    return None, None


def resolve_target_rig(context):
    """
    Returns (head_obj, r6_armature_or_head).
    Works whether the user selects:
      - The R6/R15 Armature (Object or Pose mode)
      - Our RBX_FaceRig Armature (Object or Pose mode!)
      - Our RBX_LookTarget Armature/Empty
      - The Head mesh (or any body part constrained to the R6 Armature)
    """
    if context is None or context.active_object is None:
        return None, None
    obj = context.active_object
    scene = context.scene

    if obj.type == 'ARMATURE':
        if getattr(obj, "rbx_ref_head", None) is not None or obj.get("rbx_facerig_head") or obj.get("rbx_is_lookat_target"):
            return _resolve_linked_face_helper(obj, scene)
        head = _find_head_for_armature(obj, scene)
        return head, (obj if head is not None else None)

    if obj.type == 'MESH':
        # If user clicked a 2D face plane, resolve its owning Head & Armature!
        ref_h = getattr(obj, "rbx_ref_head", None)
        if ref_h is not None and ref_h.name in bpy.data.objects:
            arm = getattr(ref_h, "rbx_ref_owner", None) or _find_armature_for_part(ref_h)
            return ref_h, (arm if arm is not None else ref_h)
        arm = _find_armature_for_part(obj)
        if obj.get("rbx_face_setup") or "head" in obj.name.lower():
            owner = arm or getattr(obj, "rbx_ref_owner", None) or obj
            return obj, owner
        if arm is not None:
            head = _find_head_for_armature(arm, scene)
            return head, (arm if head is not None else None)

    if getattr(obj, "rbx_ref_head", None) is not None or obj.get("rbx_facerig_head") or obj.get("rbx_is_lookat_target"):
        return _resolve_linked_face_helper(obj, scene)

    return None, None


def get_face_rig_object(head_obj):
    if not head_obj:
        return None
    ref = getattr(head_obj, "rbx_ref_facerig", None)
    if ref is not None and ref.name in bpy.data.objects and ref.type == 'ARMATURE':
        return ref
    name = head_obj.get("rbx_facerig_obj", "")
    return bpy.data.objects.get(name) if name else None
