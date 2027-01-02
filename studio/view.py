"""A piece in the browser, without any engine: turn it, play it, spread its parts, and go to each fault.

python3 studio/view.py piece.json                  opens it, and shows every change as soon as the file is saved
python3 studio/view.py piece.json --html out.html  one file with everything inside, to send or to keep
Also any .glb with one material, with its skin, clips and expressions"""
import argparse
import base64
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

import forge

PAGE = Path(__file__).resolve().parent / "viewer.html"
KINDS = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}


def data(piece, picture=None, name=None):
    """What the page needs: the piece with its parts loose, and what is wrong with it"""
    if Path(piece).suffix.lower() == ".glb":      # made elsewhere: it is seen and played, but only cubes can be checked
        out = {"name": name or Path(piece).stem, "glb": base64.b64encode(Path(piece).read_bytes()).decode(), "report": {"fix": [], "notes": ["Made without cubes: its faults are not measured here"], "unmeasured": True}}
        return picture_of(out, picture)
    with tempfile.TemporaryDirectory() as d:
        glb = Path(d) / "piece.glb"
        forge.run(forge.tool("forge"), "export", piece, glb, "--loose", "--most", 100000000, "--side", 8192)
        out = {"name": name or Path(piece).stem, "glb": base64.b64encode(glb.read_bytes()).decode(), "report": forge.run(forge.tool("forge"), "check", piece)}
    return picture_of(out, picture)


def picture_of(out, picture):
    if picture:
        p = Path(picture)
        if p.suffix.lower() not in KINDS:
            raise forge.Trouble("the picture has to be png, jpg or webp")
        out["picture"] = f"data:image/{KINDS[p.suffix.lower()]};base64,{base64.b64encode(p.read_bytes()).decode()}"
    return out


def page(what, live=False):
    # a name with </script> inside would close the program of the page
    text = json.dumps(what).replace("<", "\\u003c")
    return PAGE.read_text(encoding="utf-8").replace("/*DATA*/null", text, 1).replace("/*LIVE*/false", "true" if live else "false", 1)


def serve(piece, picture=None, port=0, show=True):
    """Only for this computer. It looks at the file each time the page asks"""
    piece, lock, kept = Path(piece).resolve(), threading.Lock(), {}

    def now():
        with lock:
            try:
                v = str(piece.stat().st_mtime_ns)
                if kept.get("version") != v:
                    kept.update(version=v, error=None)
                    try:
                        kept["data"] = data(piece, picture)
                    except OSError:
                        raise
                    except Exception as e:      # the page has to say it, whatever it is
                        kept["error"] = str(e) if isinstance(e, forge.Trouble) else f"{type(e).__name__}: {e}"
            except OSError as e:
                kept.update(version="gone", error=str(e))
            return dict(kept)

    class Answer(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            # another page of the browser cannot read it by giving this address another name
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)
            k = now() if self.path in ("/version", "/data") else {}
            if self.path == "/":
                body, kind = page(None, True).encode(), "text/html; charset=utf-8"
            elif self.path == "/version":
                body, kind = json.dumps({"version": k["version"], "error": k["error"]}).encode(), "application/json"
            elif self.path == "/data" and "data" in k:
                body, kind = json.dumps(k["data"]).encode(), "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    door = http.server.ThreadingHTTPServer(("127.0.0.1", port), Answer)
    where = f"http://127.0.0.1:{door.server_port}/"
    print(f"{piece.name} at {where} . Save the file and it changes there. Ctrl+C ends", flush=True)
    if show:
        webbrowser.open(where)
    try:
        door.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        door.server_close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("piece")
    p.add_argument("--picture", help="its reference, to have both side by side")
    p.add_argument("--html", help="write one file instead of serving")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--quiet", action="store_true", help="do not open the browser")
    a = p.parse_args()
    try:
        if a.html:
            Path(a.html).write_text(page(data(a.piece, a.picture)), encoding="utf-8")
            print(f"{a.html}: open it with any browser")
        else:
            serve(a.piece, a.picture, a.port, not a.quiet)
    except (forge.Trouble, OSError, subprocess.TimeoutExpired) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
