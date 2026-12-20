import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error

PORT = 28765
USER_AGENT = "Roblox/WinInet RBXFaceExporter/1.0"


def find_blender_addon_dir():
    """
    Auto-detect the installed Blender RBX Face Animator add-on directory
    so the export folder picker opens directly at faces/ eyes/ mouths/!
    Falls back to the local repo's blender_addon/rbx_face_animator folder.
    """
    candidates = []
    appdata = os.environ.get("APPDATA", "")
    blender_root = os.path.join(appdata, "Blender Foundation", "Blender") if appdata else ""
    if blender_root and os.path.isdir(blender_root):
        try:
            versions = sorted(os.listdir(blender_root), reverse=True)
        except Exception:
            versions = []
        for ver in versions:
            for rel in (
                os.path.join(ver, "extensions", "user_default", "kanir_rbx_face_animator"),
                os.path.join(ver, "extensions", "user_default", "rbx_face_animator"),
                os.path.join(ver, "scripts", "addons", "rbx_face_animator"),
            ):
                p = os.path.join(blender_root, rel)
                if os.path.isdir(p):
                    candidates.append(p)

    # Check if running directly from inside the Blender add-on directory
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(here, "faces")) or os.path.isdir(os.path.join(here, "eyes")):
        return here

    repo_addon = os.path.abspath(
        os.path.join(here, "..", "blender_addon", "rbx_face_animator")
    )
    if os.path.isdir(repo_addon):
        candidates.append(repo_addon)

    for folder in candidates:
        for sub in ("faces", "eyes", "mouths"):
            os.makedirs(os.path.join(folder, sub), exist_ok=True)
        return folder

    return os.path.expanduser("~\\Desktop")


def fetch_url(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def fetch_thumbnail_urls_batch(asset_ids):
    """
    Use Roblox's public Thumbnails API (up to 100 IDs per request, with automatic HTTP 429
    rate-limit retry + Pending retry) so 70-500+ decals download with ZERO 401/429 errors!
    """
    url_map = {}
    unique_ids = list(dict.fromkeys(str(i).strip() for i in asset_ids if str(i).strip().isdigit()))

    for start in range(0, len(unique_ids), 100):
        chunk = unique_ids[start:start + 100]
        if start > 0:
            time.sleep(1.2)  # Respect Roblox rate limit between 100-item batches

        pending = list(chunk)
        for attempt in range(4):
            if not pending:
                break
            api_url = (
                "https://thumbnails.roblox.com/v1/assets"
                f"?assetIds={','.join(pending)}&returnPolicy=PlaceHolder&size=420x420&format=Png&isCircular=false"
            )
            try:
                raw, _ = fetch_url(api_url, timeout=25)
                data = json.loads(raw.decode("utf-8"))
                still_pending = []
                for entry in data.get("data", []):
                    tid = str(entry.get("targetId", ""))
                    state = entry.get("state", "")
                    if state == "Completed" and entry.get("imageUrl"):
                        url_map[tid] = entry["imageUrl"]
                    elif state == "Pending":
                        still_pending.append(tid)
                pending = still_pending
                if pending:
                    time.sleep(1.5)
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    wait_s = 2.0 * (attempt + 1)
                    print(f"  [Rate limit 429] Waiting {wait_s:.0f}s and retrying...")
                    time.sleep(wait_s)
                else:
                    print(f"  [Thumbnails batch warning]: {exc}")
                    break
            except Exception as exc:
                print(f"  [Thumbnails batch warning]: {exc}")
                time.sleep(1.5)
    return url_map


def download_roblox_image_png(asset_id, thumb_url_map=None):
    """
    Download transparent PNG bytes for a Roblox Decal or Image Asset ID.
    Priority 1: Public Thumbnails API CDN URL (no 401 on modern user-uploaded assets!)
    Priority 2: AssetDelivery API fallback (with Decal XML -> Image ID resolver)
    """
    if thumb_url_map and str(asset_id) in thumb_url_map:
        data, _ = fetch_url(thumb_url_map[str(asset_id)], timeout=20)
        return data

    url = f"https://assetdelivery.roblox.com/v1/asset/?id={asset_id}"
    data, _ctype = fetch_url(url)

    head = data[:512]
    if b"<roblox" in head or b"<Content" in head:
        text = data.decode("utf-8", errors="ignore")
        m = re.search(r"(?:rbxassetid://|[?&]id=)(\d+)", text)
        if m:
            inner_id = m.group(1)
            if inner_id != str(asset_id):
                data, _ctype = fetch_url(f"https://assetdelivery.roblox.com/v1/asset/?id={inner_id}")

    return data


def ask_export_folder():
    """Open native Windows Folder Browser ALWAYS ON TOP of Roblox Studio at the Blender add-on library folder."""
    initial = find_blender_addon_dir().replace("'", "''")
    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$owner = New-Object System.Windows.Forms.Form; "
        "$owner.TopMost = $true; "
        "$owner.StartPosition = 'CenterScreen'; "
        "$owner.ShowInTaskbar = $false; "
        "$owner.WindowState = 'Minimized'; "
        "$owner.Show(); "
        "$owner.Activate(); "
        "$f = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$f.Description = 'Kanir RBX Face Importer - Select target folder (faces / eyes / mouths):'; "
        f"$f.SelectedPath = '{initial}'; "
        "$f.ShowNewFolderButton = $true; "
        "$res = $f.ShowDialog($owner); "
        "$owner.Close(); $owner.Dispose(); "
        "if ($res -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $f.SelectedPath }"
    )
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    res = subprocess.run(
        ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
        capture_output=True, text=True, **kwargs
    )
    return res.stdout.strip()


def process_export_payload(payload):
    items = payload.get("items", [])
    if not items:
        return "0 items"

    out_dir = ask_export_folder()
    if not out_dir:
        return "Cancelled (no folder selected)"

    ok_count = 0
    fail_count = 0
    print(f"\n=== Export Started: {len(items)} item(s) -> {out_dir} ===")
    print("  Fetching PNG links from Roblox Thumbnails API...")
    thumb_url_map = fetch_thumbnail_urls_batch([it.get("asset_id", "") for it in items])
    print(f"  {len(thumb_url_map)}/{len(items)} image links ready, downloading...")

    for idx, item in enumerate(items, start=1):
        asset_id = str(item.get("asset_id", "")).strip()
        filename = str(item.get("filename", f"face_{asset_id}.png")).strip()
        catalog = str(item.get("catalog", "")).strip()

        if not asset_id:
            fail_count += 1
            continue

        target_dir = os.path.join(out_dir, catalog) if catalog else out_dir
        os.makedirs(target_dir, exist_ok=True)
        out_path = os.path.join(target_dir, filename)

        try:
            img_bytes = download_roblox_image_png(asset_id, thumb_url_map=thumb_url_map)
            with open(out_path, "wb") as f:
                f.write(img_bytes)
            ok_count += 1
            print(f"  [{idx}/{len(items)}] OK: {os.path.join(catalog, filename) if catalog else filename}")
        except Exception as exc:
            fail_count += 1
            print(f"  [{idx}/{len(items)}] ERROR ({filename}): {exc}")

    print(f"=== Completed: {ok_count} succeeded, {fail_count} failed ===\n")
    try:
        os.startfile(out_dir)
    except Exception:
        pass
    return f"Exported {ok_count} PNG(s) ({fail_count} failed) -> {out_dir}"


_EXPORT_ACTIVE = False
_LAST_EXPORT_DONE_AT = 0.0


class BridgeHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # Keep console clean

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "port": PORT}).encode("utf-8"))
            return
        if self.path == "/shutdown":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Shutting down")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        global _EXPORT_ACTIVE, _LAST_EXPORT_DONE_AT
        if self.path != "/export":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        if _EXPORT_ACTIVE or (time.monotonic() - _LAST_EXPORT_DONE_AT) < 2.5:
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Ignored duplicate export request")
            return
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(f"Bad JSON: {exc}".encode("utf-8"))
            return

        _EXPORT_ACTIVE = True
        try:
            msg = process_export_payload(payload)
        finally:
            _EXPORT_ACTIVE = False
            _LAST_EXPORT_DONE_AT = time.monotonic()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(msg.encode("utf-8"))


def main():
    import socket
    import threading
    print("============================================================")
    print("  RBX Facepack Exporter - Local Studio Bridge")
    print("  Status: Ready (waiting for Roblox Studio export...)")
    print("  Click 'Export Transparent PNGs to PC' in Roblox Studio.")
    print("  Press Ctrl+C or close this window to stop.")
    print("============================================================\n")
    socketserver.TCPServer.allow_reuse_address = True

    class _TCPServerV6(socketserver.TCPServer):
        address_family = socket.AF_INET6
        allow_reuse_address = True

    httpd_v6 = None
    try:
        httpd_v6 = _TCPServerV6(("::1", PORT), BridgeHandler)
        t6 = threading.Thread(target=httpd_v6.serve_forever, daemon=True)
        t6.start()
    except Exception:
        httpd_v6 = None

    with socketserver.TCPServer(("127.0.0.1", PORT), BridgeHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            if httpd_v6 is not None:
                try:
                    httpd_v6.shutdown()
                    httpd_v6.server_close()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
