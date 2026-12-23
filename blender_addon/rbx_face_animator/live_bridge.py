"""
Kanır Live Studio Bridge — Localhost HTTP bridge (127.0.0.1:28766)
Runs on Blender's main thread via bpy.app.timers (100% thread-safe, zero crashes).
Auto-detects installed RBXMonkey addon for Phase 2 Body + Face unified pulling.
"""

import http.server
import importlib
import json
import socket
import socketserver
import sys
import traceback
from urllib.parse import parse_qs, urlsplit
import bpy

from . import face_library

LIVE_BRIDGE_HOST = "127.0.0.1"
LIVE_BRIDGE_PORT = 28766

_server = None
_running = False
_last_status = ""


def detect_rbxmonkey():
    """Check if RBXMonkey (roblox_animations_importer_exporter) is installed in Blender."""
    mod_name = ""
    for k in sys.modules:
        if k == "roblox_animations_importer_exporter" or k.endswith(".roblox_animations_importer_exporter"):
            mod_name = k
            break
    if not mod_name:
        try:
            prefs = getattr(bpy.context, "preferences", None)
            if prefs is not None:
                for addon_key in prefs.addons.keys():
                    if addon_key == "roblox_animations_importer_exporter" or addon_key.endswith(".roblox_animations_importer_exporter"):
                        mod_name = addon_key
                        break
        except Exception:
            pass
    if not mod_name:
        return False, "", False

    srv_running = False
    try:
        srv_mod = sys.modules.get(mod_name + ".server.server")
        if srv_mod is not None and hasattr(srv_mod, "get_server_status"):
            srv_running = bool(srv_mod.get_server_status())
    except Exception:
        pass
    return True, mod_name, srv_running


def _resolve_active_or_any_face_rig():
    """Resolve currently selected face rig, or fallback to the first setup face rig in the scene."""
    ctx = bpy.context
    head, owner = face_library.resolve_target_rig(ctx)
    if head is not None and owner is not None and head.get("rbx_face_setup"):
        return head, owner
    scene = getattr(ctx, "scene", None)
    if scene is not None:
        for obj in scene.objects:
            if obj.get("rbx_face_setup"):
                ref_owner = getattr(obj, "rbx_ref_owner", None) or obj
                return obj, ref_owner
    return head, owner


def _get_addon_version_str():
    try:
        pkg = __package__
        m = sys.modules.get(pkg)
        v = getattr(m, "bl_info", {}).get("version", (3, 28, 0))
        return ".".join(str(x) for x in v)
    except Exception:
        return "3.28.0"


def _parse_target_fps(query_str):
    if not query_str:
        return None
    try:
        qs = parse_qs(query_str)
        raw = qs.get("target_fps") or qs.get("fps")
        if raw and raw[0]:
            val = float(raw[0])
            if 1.0 <= val <= 240.0:
                return val
    except Exception:
        pass
    return None


def _downsample_body_kfs_if_dense(serialized_body, src_fps, target_fps):
    """When pulling at a lower target_fps (e.g. 60 -> 30), thin densely-baked body keyframes
    onto the target_fps time grid while preserving first/last frames and non-dense authored keys."""
    if not target_fps or target_fps >= src_fps - 0.05:
        return serialized_body
    kfs = serialized_body.get("kfs")
    dur = float(serialized_body.get("t") or 0.0)
    if not isinstance(kfs, list) or len(kfs) <= 2 or dur <= 0.0:
        return serialized_body
    # Only thin if keyframes are denser than target_fps (e.g. dense 60fps bake)
    if len(kfs) <= int(dur * target_fps * 1.15) + 2:
        return serialized_body
    keep = [kfs[0]]
    min_dt = (1.0 / target_fps) * 0.85
    last_t = float(kfs[0].get("t") or 0.0)
    for kf in kfs[1:-1]:
        t = float(kf.get("t") or 0.0)
        if t - last_t >= min_dt:
            keep.append(kf)
            last_t = t
    if keep[-1] is not kfs[-1]:
        keep.append(kfs[-1])
    out = dict(serialized_body)
    out["kfs"] = keep
    return out


class _SafeLocalHTTPServer(socketserver.TCPServer):
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls):
        self.address_family = socket.AF_INET
        super().__init__(server_address, handler_cls)

    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        super().server_bind()


class _KanirLiveHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Keep Blender console clean; we log structured diag_log lines instead

    def _send_json(self, status_code, payload_dict):
        raw = json.dumps(payload_dict, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        global _last_status
        parsed_url = urlsplit(self.path or "")
        path = parsed_url.path
        target_fps = _parse_target_fps(parsed_url.query)
        try:
            if path == "/health":
                rbxm_ok, _rbxm_mod, rbxm_run = detect_rbxmonkey()
                head, owner = _resolve_active_or_any_face_rig()
                scene = getattr(bpy.context, "scene", None)
                fps = round(scene.render.fps / max(scene.render.fps_base, 1e-6), 3) if scene else 30.0
                has_rig = bool(head is not None and owner is not None and head.get("rbx_face_setup"))
                self._send_json(200, {
                    "ok": True,
                    "bridge": "kanir_live_bridge",
                    "version": _get_addon_version_str(),
                    "port": LIVE_BRIDGE_PORT,
                    "rbxmonkey_installed": rbxm_ok,
                    "rbxmonkey_running": rbxm_run,
                    "has_rig": has_rig,
                    "head": head.name if head else "",
                    "owner": owner.name if owner else "",
                    "mode": str(head.get("rbx_face_mode", "FULL")) if head else "",
                    "fps": fps,
                    "frame_start": int(scene.frame_start) if scene else 1,
                    "frame_end": int(scene.frame_end) if scene else 1,
                    "extra_layers": int(getattr(owner, "rbx_extra_layer_count", 1)) if owner else 1,
                })
                return

            if path == "/pull_face":
                from . import operators
                head, owner = _resolve_active_or_any_face_rig()
                if head is None or owner is None or not head.get("rbx_face_setup"):
                    self._send_json(400, {
                        "ok": False,
                        "error": "No setup Kanır Face rig found in Blender scene.",
                    })
                    return
                json_str = operators.build_export_payload_json(
                    bpy.context, head, owner, compact=True, target_fps=target_fps
                )
                scene = bpy.context.scene
                src_fps = round(scene.render.fps / max(scene.render.fps_base, 1e-6), 3)
                eff_fps = round(target_fps, 3) if (target_fps and abs(target_fps - src_fps) > 0.05) else src_fps
                resampled = bool(target_fps and abs(target_fps - src_fps) > 0.05)
                _last_status = f"Sent Face JSON ({head.name}, {eff_fps:g} FPS, {len(json_str)} bytes)"
                operators.diag_log("LiveBridge", f"GET /pull_face OK head={head.name} src_fps={src_fps} fps={eff_fps} resampled={resampled} bytes={len(json_str)}")
                self._send_json(200, {
                    "ok": True,
                    "head": head.name,
                    "owner": owner.name,
                    "fps": eff_fps,
                    "source_fps": src_fps,
                    "resampled": resampled,
                    "face_json": json_str,
                })
                return

            if path == "/pull_body_face":
                from . import operators
                rbxm_ok, rbxm_mod, _ = detect_rbxmonkey()
                if not rbxm_ok or not rbxm_mod:
                    self._send_json(400, {
                        "ok": False,
                        "error": "RBXMonkey add-on is not installed in Blender. Install RBXMonkey (Blender Animations Plugin) to pull Body + Face together.",
                    })
                    return

                head, owner = _resolve_active_or_any_face_rig()
                scene = bpy.context.scene

                # Resolve target body Armature
                body_ao = None
                if owner is not None and getattr(owner, "type", "") == "ARMATURE":
                    body_ao = owner
                elif getattr(bpy.context, "active_object", None) is not None and bpy.context.active_object.type == "ARMATURE":
                    body_ao = bpy.context.active_object
                elif scene is not None:
                    for obj in scene.objects:
                        if obj.type == "ARMATURE" and obj.animation_data is not None:
                            body_ao = obj
                            break
                    if body_ao is None:
                        for obj in scene.objects:
                            if obj.type == "ARMATURE":
                                body_ao = obj
                                break

                if body_ao is None:
                    self._send_json(400, {
                        "ok": False,
                        "error": "No Roblox Armature found in Blender scene for Body export.",
                    })
                    return

                orig_frame = scene.frame_current if scene else 1
                try:
                    ser_mod = importlib.import_module(rbxm_mod + ".animation.serialization")
                    serialized_body = ser_mod.serialize(body_ao)
                    if not serialized_body or not isinstance(serialized_body, dict) or not serialized_body.get("kfs"):
                        self._send_json(400, {
                            "ok": False,
                            "error": f"RBXMonkey could not serialize body keyframes for '{body_ao.name}'. Check that the armature has keyframes.",
                        })
                        return

                    face_json_str = ""
                    if head is not None and owner is not None and head.get("rbx_face_setup"):
                        face_json_str = operators.build_export_payload_json(
                            bpy.context, head, owner, compact=True, target_fps=target_fps
                        )
                finally:
                    if scene is not None:
                        try:
                            scene.frame_set(orig_frame)
                        except Exception:
                            pass

                src_fps = round(scene.render.fps / max(scene.render.fps_base, 1e-6), 3) if scene else 30.0
                resampled = bool(target_fps and abs(target_fps - src_fps) > 0.05)
                eff_fps = round(target_fps, 3) if resampled else src_fps
                if resampled:
                    serialized_body = _downsample_body_kfs_if_dense(serialized_body, src_fps, eff_fps)
                kf_count = len(serialized_body.get("kfs") or [])
                dur_sec = float(serialized_body.get("t") or 0.0)
                _last_status = f"Sent Body+Face ({body_ao.name}, {eff_fps:g} FPS, {kf_count} body KFs, {len(face_json_str)}B face)"
                operators.diag_log(
                    "LiveBridge",
                    f"GET /pull_body_face OK arm={body_ao.name} body_kfs={kf_count} dur={dur_sec:.3f}s src_fps={src_fps} fps={eff_fps} resampled={resampled} face_bytes={len(face_json_str)}",
                )
                self._send_json(200, {
                    "ok": True,
                    "armature": body_ao.name,
                    "head": head.name if head else "",
                    "owner": owner.name if owner else body_ao.name,
                    "fps": eff_fps,
                    "source_fps": src_fps,
                    "resampled": resampled,
                    "duration_sec": dur_sec,
                    "body_kf_count": kf_count,
                    "face_json": face_json_str,
                    "body": serialized_body,
                })
                return

            self._send_json(404, {"ok": False, "error": f"Unknown endpoint: {path}"})
        except Exception as exc:
            from . import operators
            operators.diag_log("LiveBridge", f"ERROR {path}: {exc}\n{traceback.format_exc()}", level="ERROR")
            _last_status = f"Error: {exc}"
            try:
                self._send_json(500, {"ok": False, "error": str(exc)})
            except Exception:
                pass


def _bridge_tick():
    global _running
    if not _running or _server is None:
        return None
    try:
        # Handle up to 4 queued requests per tick without blocking Blender UI
        for _ in range(4):
            _server.handle_request()
    except socket.timeout:
        pass
    except Exception:
        pass
    return 0.02


def is_running():
    return bool(_running and _server is not None)


def get_last_status():
    return _last_status


def start_bridge(port=LIVE_BRIDGE_PORT):
    global _server, _running, _last_status
    if is_running():
        return True, "Live Bridge is already active"
    try:
        srv = _SafeLocalHTTPServer((LIVE_BRIDGE_HOST, int(port)), _KanirLiveHandler)
        srv.timeout = 0.0
        _server = srv
        _running = True
        _last_status = "Active · Ready for Studio"
        if not bpy.app.timers.is_registered(_bridge_tick):
            bpy.app.timers.register(_bridge_tick, first_interval=0.02, persistent=True)
        from . import operators
        rbxm_ok, _, _ = detect_rbxmonkey()
        operators.diag_log("LiveBridge", f"STARTED port={port} | rbxmonkey={rbxm_ok}")
        return True, _last_status
    except Exception as exc:
        _running = False
        _server = None
        _last_status = f"Start failed: {exc}"
        return False, str(exc)


def stop_bridge():
    global _server, _running, _last_status
    _running = False
    try:
        if bpy.app.timers.is_registered(_bridge_tick):
            bpy.app.timers.unregister(_bridge_tick)
    except Exception:
        pass
    if _server is not None:
        try:
            _server.server_close()
        except Exception:
            pass
        _server = None
    _last_status = "Stopped"
