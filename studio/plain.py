"""The studio without Godot: native/forge stays open and answers the same questions, for a piece written in JSON."""
import json
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import forge

VIEWS = {"sheet": [[0, 0], [90, 0], [180, 0], [35, 20]], "front": [[0, 0]], "back": [[180, 0]], "left": [[90, 0]], "right": [[-90, 0]], "top": [[0, 89]], "iso": [[35, 25]], "iso_back": [[215, 25]]}


class Plain:
    program, mark = "forge", "forge"      # who answers, and how critique signs its numbers

    def __init__(self, piece):
        self.piece, self.proc, self.used = Path(piece), None, time.time()
        self.dir = Path(tempfile.mkdtemp(prefix=f"{self.program}-"))
        self.seen = None

    def start(self):
        self.stop()
        self.seen = self.piece.stat().st_mtime_ns
        self.noise = open(self.dir / f"{self.program}.log", "w+", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen([forge.tool(self.program), "serve", str(self.piece)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.noise, text=True, encoding="utf-8")

    def ask(self, what):
        """The same answers as the studio in Godot: ok, text, and the facts"""
        self.used = time.time()
        if self.proc is None or self.proc.poll() is not None or self.piece.stat().st_mtime_ns != self.seen:
            self.start()
        slow = threading.Timer(120, self.proc.kill)
        slow.start()
        try:
            self.proc.stdin.write(json.dumps(what) + "\n")
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
        except OSError:
            line = ""
        finally:
            slow.cancel()
        if not line:
            self.proc.wait()
            self.noise.seek(0)
            return {"ok": False, "text": self.noise.read().strip()[-900:] or f"{self.program} stopped: it took more than two minutes"}
        return json.loads(line)

    def stop(self, whole=False):
        """Resting keeps the folder: only end() deletes it"""
        if self.proc:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.noise.close()
            self.proc = None
        if whole:
            shutil.rmtree(self.dir, ignore_errors=True)

    def end(self):
        self.stop(True)

    def show(self, a):
        """(text, picture, ok) of show, for this piece"""
        began, out = time.time(), self.dir / "show.png"
        out.unlink(missing_ok=True)
        for k in ("piece", "state", "mode", "reference", "focus", "top"):
            if a.get(k) and (k, a[k]) != ("mode", "shaded"):
                raise forge.Trouble(f"{k} is not for a piece in JSON. There are: view ({', '.join([*VIEWS, 'joints'])}), only, clip and times. For the rest, view it in the browser (view) or export it and show the .glb")
        kind = a.get("view") or "sheet"
        if kind != "joints" and kind not in VIEWS:
            raise forge.Trouble(f"view of a piece in JSON can be: {', '.join([*VIEWS, 'joints'])}")
        ask = {"out": str(out), **({"only": a["only"]} if a.get("only") else {})}
        if a.get("clip"):
            times = a.get("times")
            if not times:
                long = next((c["long"] for c in facts(self.piece)["clips"] if c["name"] == a["clip"]), 1)
                times = [long * i / 6 for i in range(6)]
            got = self.ask({**ask, "op": "film", "clip": a["clip"], "times": times, **({"views": VIEWS[kind]} if a.get("view") and kind != "joints" else {})})
        elif kind == "joints":
            got = self.ask({**ask, "op": "film"})
        else:
            got = self.ask({**ask, "op": "show", "views": VIEWS[kind]})
        if not got["ok"]:
            return got["text"], None, False
        fix, size = got["fix"], got["size"]
        lines = [f"{self.piece.name}: {f'{len(fix)} TO FIX' if fix else 'OK'}", f"{size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} m (wide, tall, deep), {got['triangles']} triangles, {len(got['names'])} parts. Seen without any engine"]
        lines += [f"FIX {i + 1}: {f['text']}" for i, f in enumerate(fix)]
        if fix and kind != "joints" and not a.get("clip") and not a.get("only"):
            lines.append("Below, each one from near, in that order" + (" (the first 8)" if len(fix) > 8 else ""))
        lines += ["Note: " + n for n in got["notes"]]
        if got["closed"]:
            lines.append("Closed when bending: " + ", ".join(got["closed"]))
        lines.append("LOOK for what is not measured: proportions, empty zones, a part that goes through another, two parts that should be equal")
        return "\n".join(lines) + f"\n({time.time() - began:.1f} s)", out.read_bytes(), not fix


def facts(piece):
    """Clips and how long each one is"""
    d = json.loads(Path(piece).read_text(encoding="utf-8"))
    return {"name": d.get("name", "piece"), "clips": [{"name": c["name"], "long": max([t["times"][-1] for t in c.get("tracks", []) if t.get("times")] or [0])} for c in d.get("clips", [])]}
