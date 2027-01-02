#!/usr/bin/env python3
"""native/sight, the reader of pictures that does not need Godot: it must write what studio.gd writes.

    python3 studio/test_sight.py      (build first: cargo build --release in native/sight; the comparison also needs Godot)
"""
import base64, json, os, random, shutil, struct, subprocess, sys, tempfile, unittest, zlib
from pathlib import Path

ROOM = tempfile.mkdtemp(prefix="sight-test-")
os.environ["XDG_CACHE_HOME"] = str(Path(ROOM) / "cache")      # what is marked on a picture is not kept in the user's folder
os.environ.pop("VOXEL_FORGE_PYTHON", None)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import studio

DOCS = HERE.parent / "docs"
SIGHT = studio.native("sight")
GODOT = shutil.which(os.environ.get("GODOT") or "godot") or shutil.which("godot4")
WEBP = "UklGRmYAAABXRUJQVlA4TFkAAAAvWcAdAB8gECCKHPC/I0ch2wiQ4CAP8EUQCBBV8ixK0TD/8R/AUgHbyLZSPYaM6lwrlOrowCXkSxLR/wmAxzuXOf5OhbQmvwavVExeqXgAVCkEVCkEX55bBwA="
JPG = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAoHBwgHBgoICAgLCgoLDhgQDg0NDh0VFhEYIx8lJCIfIiEmKzcvJik0KSEiMEExNDk7Pj4+JS5ESUM8SDc9Pjv/2wBDAQoLCw4NDhwQEBw7KCIoOzs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozv/wgARCAB4AFoDASIAAhEBAxEB/8QAGwABAAMBAQEBAAAAAAAAAAAAAAQFBgMBBwL/xAAYAQEAAwEAAAAAAAAAAAAAAAAAAQIEA//aAAwDAQACEAMQAAAB1ogPD1zHRz9P2AABHkR4mnGbUmQ5lq2g0ZgAEeRSy4obj3mTKeRNdI49uvEIkBiNviNHGONXADX2FfYYNYUsAxG3xGjjHGrgBr7CvsMGsKWAU1zVmG3mD+hxONk8JSdd+iagAKu0hnz76HmdVE4uVM7JvhNQAAAAAAP/xAAjEAABAwQBBAMAAAAAAAAAAAADAgQ0AAEFIDMQExQwERVA/9oACAEBAAEFAvfe/wAV3EV3EV3EVZSb+g/D1bcm5+Hq25Nz8PVtybnfDryUV5KK8lFBeDGoRLGHseRoxh7HkaMYex5GjGHseRoxh7ZAY7M6bhFds/TZL3FoStzZNk22yMGm0XIzsRK3yMGm0XIzsRK3diUdt9QegpuMLvHGO5YsStjfg//EACARAAAFAwUAAAAAAAAAAAAAAAECECAxAAMREyEwQVH/2gAIAQMBAT8BTDSyhoZkAHetUntGukxLLqlhbqlhg100eL//xAAiEQAABgEDBQAAAAAAAAAAAAABAgMQIDEAERIyEyEwQVH/2gAIAQIBAT8BbWI0xbhtEwds6KnzCon1qCFufkLoW5+QwDPcQ8X/xAAqEAABAgMHBAEFAAAAAAAAAAABAAIDESAhMDEycoGxEFFxkWESIkBBQv/aAAgBAQAGPwK/tWce1nHtZx7VhBuDQfFwaD4uDQfFw6HJ0wZLArArAqZDsEHtnI964mo0s35riajSzfmuJqNLN+a4mo0s35riODG/VZbL56QiYTMg/lRA0ACzDwnBzQ77P2pNAA+K4m3PSFoCibcJ2i4ibc9IWgKJtwnaLh0Nspnus8P2Uxhxa0BOiNcyR7oveWkFsrPwf//EACYQAAECBQMEAwEAAAAAAAAAAAEAESAhUWHwMDGxEEGh8UBxwdH/2gAIAQEAAT8h1wA5ACpgEIRViljocHnUng86k8HnUlr3+GDSP2vQr0K9CikmJJAf1DqDY7o89WHKujz1Ycq6PPVhyro89WHKujGNTGi+zoegJKSQnJCyqQAw2IVIcWB+4QuKtgDCPMs6Z+izLF5XkaGZZ0z9FmWLyvI0Cjg2x2bgrEPxMmEgawQBxtgRfYCiI5hNNRa3wf/aAAwDAQACAAMAAAAQCCBFCCCBAACCCAMKBCCDBBBCCDBBBCCWTACCCTDACCCCCCCC/8QAHhEBAAICAgMBAAAAAAAAAAAAAQAxEBEgcSEwUWH/2gAIAQMBAT8Qxt8mnhTi/gFKn5ohhA7NmaGaes0M09ZDzCNxOAuIZs16f//EAB4RAQACAgIDAQAAAAAAAAAAAAEAERAxICEwUaFh/9oACAECAQE/EMU9yzhvxr4WgLn7YEKoiNOdmfoc7M/Q5tCNHqW9uDqCU34f/8QAJRABAAEDAgYDAQEAAAAAAAAAAREAITBR8CAxYbHR8RBBoUBx/9oACAEBAAE/EM6cq5pAV6V5r0rzXpXmok4TBrGDfdHB+p3MG+6OD9TuYN90cH6ncwBvsLmlzV9aV695r17zXr3mlrhXRmR7KlGHAAIUvC6ce568gG568gG568gG568gDtMoBNmZiby/CoHAVJlWKtECIFywUCOgGB58P+tcoASB92DC/smnI+Xf2TTifL3XqyghkwLyNPhSoaNuRQGOlqsvdnEMmEczWjDxRTKn2LXfw//Z"      # progressive


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(w, h, pixels, colour=2):
    """pixels(x, y): a tuple of 3 (colour 2) or 4 (colour 6) bytes"""
    raw = b"".join(b"\0" + bytes(v for x in range(w) for v in pixels(x, y)) for y in range(h))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, colour, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def person(x, y, s=1.0, left=0):
    x, y = (x - left) / s, y / s
    for a, b, c, d, ink in ((115, 50, 190, 125, (200, 150, 110)), (100, 125, 200, 240, (40, 90, 160)), (70, 130, 100, 225, (200, 150, 110)),
                            (108, 240, 142, 360, (60, 45, 35)), (160, 240, 192, 360, (60, 45, 35)), (130, 75, 143, 88, (20, 20, 20))):
        if a <= x < c and b <= y < d:
            return ink
    return None


def pictures(room):
    """Synthetic ones: on plain paper with a soft shadow, two figures, noise, clear around, and much wider than tall"""
    noise = random.Random(7)

    def paper(x, y):
        shade = max(0, 30 - int(((x - 150) / 3) ** 2 + (y - 362) ** 2) // 4)
        return (240 - shade, 240 - shade, 238 - shade)
    made = {
        "one.png": png(300, 400, lambda x, y: person(x, y) or paper(x, y)),
        "two.png": png(700, 400, lambda x, y: person(x, y) or person(x, y, .8, 380) or (238, 238, 240)),
        "noise.png": png(450, 600, lambda x, y: tuple(min(255, max(0, v + noise.randint(-3, 3))) for v in (person(x, y, 1.5) or (225, 228, 230)))),
        "clear.png": png(300, 400, lambda x, y: (*(person(x, y) or (0, 0, 0)), 255 if person(x, y) else 0), 6),
        "wide.png": png(1600, 300, lambda x, y: person(x, y, .75, 600) or (30, 32, 36)),
        "small.webp": base64.b64decode(WEBP),
        "turns.jpg": base64.b64decode(JPG),
    }
    for name, data in made.items():
        (room / name).write_bytes(data)
    return [room / n for n in made]


def run(ask):
    r = subprocess.run(SIGHT, input=ask if isinstance(ask, str) else json.dumps(ask), capture_output=True, text=True, timeout=120)
    return r.returncode, json.loads(r.stdout.strip())


@unittest.skipUnless(SIGHT, "native/sight is not built")
class Alone(unittest.TestCase):
    """Without Godot"""

    @classmethod
    def setUpClass(cls):
        cls.room = Path(tempfile.mkdtemp(dir=ROOM))
        pictures(cls.room)

    def cli(self, *words, godot="/no/existe"):
        return subprocess.run([sys.executable, str(HERE / "studio.py"), *words], cwd=self.room, env={**os.environ, "GODOT": godot}, capture_output=True, text=True, timeout=120)

    def test_the_four_tools_without_godot_or_project(self):
        marks = {"reference": "one.png", "points": {"a": [70, 360], "b": [190, 360], "c": [190, 50], "d": [230, 340]},
                 "edges": [["a", "b", "x"], ["b", "c", "y"], ["b", "d", "z"]], "ground": ["a", "b", "d"], "from": [30, 10], "tall": 1.7}
        (self.room / "measure.json").write_text(json.dumps(marks))
        known = {"pictures": [{"reference": "one.png", "view": "front", "points": {"a": [108, 360], "b": [192, 360], "c": [152, 50]}}], "known": {"a": [-.2, 0, 0], "c": [0, 1.4, 0]}}
        (self.room / "camera.json").write_text(json.dumps(known))
        for words, said in ((("trace", "one.png"), "Outline from the ground up"), (("look", "one.png"), "Picture:"),
                            (("measure", "measure.json"), "Each corner, in metres"), (("camera", "camera.json"), "Points in metres")):
            with self.subTest(words[0]):
                out = self.room / f"{words[0]}.out.png"
                r = self.cli(*words, "--out", str(out))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(said, r.stdout)
                self.assertEqual(out.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_neither_of_the_two(self):
        env, studio.native = os.environ.get("GODOT"), lambda name: None
        os.environ["GODOT"] = "/no/existe"
        try:
            with self.assertRaises(studio.Trouble) as e:
                studio.Server().call("trace", {"reference": "one.png"})
            self.assertIn("GODOT is /no/existe", str(e.exception))
            self.assertIn(str(Path("native") / "sight"), str(e.exception))      # as the system writes its paths
        finally:
            studio.native = REAL
            os.environ.pop("GODOT") if env is None else os.environ.__setitem__("GODOT", env)

    def test_figure(self):
        out = self.room / "figure.bin"
        code, got = run({"op": "figure", "reference": str(self.room / "two.png"), "figure": 2, "out": str(out)})
        self.assertEqual((code, got["ok"]), (0, True), got)
        head, rest = out.read_bytes().split(b"\n", 1)
        head = json.loads(head)
        n = head["w"] * head["h"]
        self.assertEqual((len(rest), head["count"]), (n * 5, 2))
        x, y, w, h = head["box"]
        inside = [i for i in range(n) if rest[i]]
        self.assertEqual((min(i % head["w"] for i in inside), max(i // head["w"] for i in inside) + 1), (x, y + h))

    def refused(self, ask, said=""):
        code, got = run(ask)
        self.assertEqual((code, got["ok"], got["image"]), (1, False, None), got)
        self.assertIn(said, got["text"])

    def test_broken_files(self):
        good = (self.room / "one.png").read_bytes()
        files = {"empty": b"", "text": b"hello", "cut.png": good[:60], "head.png": good[:8], "cut.jpg": base64.b64decode(JPG)[:40],
                 "head.jpg": b"\xff\xd8\xff", "cut.webp": base64.b64decode(WEBP)[:30], "head.webp": b"RIFF\0\0\0\0WEBPVP8 "}
        for name, data in files.items():
            (self.room / name).write_bytes(data)
        for name in [*files, "missing.png", "."]:
            for op in ("trace", "look", "figure"):
                ref = str(self.room / name)
                ask = {"op": op, "reference": ref, "refs": [{"path": ref}], "out": str(self.room / "no.png")}
                with self.subTest(file=name, op=op):
                    self.refused(ask, "could not be read")

    def test_damaged_bytes_never_crash_it(self):
        spoil = random.Random(3)
        samples = [(self.room / "one.png").read_bytes(), base64.b64decode(JPG), base64.b64decode(WEBP)]
        for n in range(150):
            data = bytearray(samples[n % 3])
            for _ in range(spoil.randint(1, 6)):
                data[spoil.randrange(len(data))] = spoil.randrange(256)
            (self.room / "spoilt").write_bytes(bytes(data))
            code, got = run({"op": "trace", "reference": str(self.room / "spoilt"), "out": str(self.room / "spoilt.png")})
            self.assertIn(code, (0, 1), f"case {n}")
            self.assertEqual(got["ok"], code == 0)

    def test_huge_sizes(self):
        vast = lambda w, h: b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b"")
        jpg = bytearray(base64.b64decode(JPG))
        at = jpg.index(b"\xff\xc2") + 5
        jpg[at:at + 4] = struct.pack(">HH", 30000, 30000)
        webp = b"RIFF\x20\0\0\0WEBPVP8X\x0a\0\0\0\0\0\0\0" + (19999).to_bytes(3, "little") * 2 + b"VP8L\0\0\0\0"
        for name, data in (("a", vast(20000, 20000)), ("b", vast(100000, 2000)), ("c", vast(1, 90_000_000)), ("d", bytes(jpg)), ("e", webp)):
            (self.room / name).write_bytes(data)
            with self.subTest(name):
                self.refused({"op": "trace", "reference": str(self.room / name), "out": str(self.room / "no.png")}, "too large")
        self.refused({"op": "trace", "reference": str(self.room / "one.png"), "crop": [0, 0, 900, 900], "out": str(self.room / "no.png")}, "crop")

    def test_odd_questions(self):
        one, out = str(self.room / "one.png"), str(self.room / "odd.png")
        for ask in ("", "{", "[]", {"op": "nothing"}, {"op": "trace"}, {"op": "look", "out": out, "refs": []},
                    {"op": "look", "out": out, "refs": [{"path": one, "zone": [900, 900, 950, 950]}]},
                    {"op": "trace", "reference": one, "crop": [1], "out": out}, {"op": "trace", "reference": one, "out": str(self.room / "no/folder.png")}):
            with self.subTest(ask):
                self.refused(ask)
        for ask in ({"op": "trace", "reference": one, "tall": 1e-30}, {"op": "trace", "reference": one, "wide": 1e30},
                    {"op": "trace", "reference": one, "crop": [-1e300, -1e300, 0, 0]}, {"op": "look", "refs": [{"path": one, "zone": [-1e300, 0, 1e300, 1]}]}):
            with self.subTest(ask):
                self.assertIn(run({**ask, "out": out})[0], (0, 1))


REAL = studio.native


@unittest.skipUnless(SIGHT and GODOT, "it needs native/sight and Godot")
class AsGodot(unittest.TestCase):
    """The same question to both: the same words"""

    @classmethod
    def setUpClass(cls):
        cls.room = Path(tempfile.mkdtemp(dir=ROOM))
        (cls.room / "project.godot").write_text("")
        cls.made = pictures(cls.room)
        cls.server = studio.Server(str(cls.room))

    @classmethod
    def tearDownClass(cls):
        cls.server.end()

    def both(self, name, args):
        answers = []
        for old in (True, False):
            studio.native = (lambda n: None if n == "sight" else REAL(n)) if old else REAL
            try:
                text, pic, ok = self.server.call(name, dict(args))
            finally:
                studio.native = REAL
            answers.append((text.rsplit("\n(", 1)[0], ok, pic and struct.unpack(">II", pic[16:24])))
        self.assertEqual(answers[1], answers[0])      # words, verdict and size of the sheet
        return answers[0]

    def test_trace(self):
        for picture in [*sorted(DOCS.glob("*.jpg")), *self.made]:
            with self.subTest(picture.name):
                self.assertTrue(self.both("trace", {"reference": str(picture), "tall": 1.7})[1])

    def test_trace_options(self):
        for name, extra in (("two.png", {"figure": 2, "wide": .8}), ("one.png", {"crop": [.1, .05, .9, .6], "limit": 12}), ("one.png", {"crop": [-.2, -.1, 1.3, 1.1]})):
            with self.subTest(extra):
                self.both("trace", {"reference": str(self.room / name), **extra})
        self.assertFalse(self.both("trace", {"reference": str(self.room / "two.png"), "figure": 5})[1])

    def test_look_measure_camera(self):
        one = str(self.room / "one.png")
        self.both("look", {"pictures": [str(DOCS / "machine.jpg")], "zone": [100, 100, 420, 330]})
        self.both("look", {"pictures": [str(DOCS / "people.jpg"), one, str(self.room / "small.webp")]})
        self.both("measure", {"reference": one, "fresh": True, "points": {"a": [70, 360], "b": [190, 360], "c": [190, 50], "d": [230, 340]},
                              "edges": [["a", "b", "x"], ["b", "c", "y"], ["b", "d", "z"]], "ground": ["a", "b", "d"], "from": [30, 10], "tall": 1.7})
        self.both("camera", {"fresh": True, "pictures": [{"reference": one, "view": "front", "points": {"a": [108, 360], "b": [192, 360], "c": [152, 50]}}],
                             "known": {"a": [-.2, 0, 0], "c": [0, 1.4, 0]}})


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(ROOM, ignore_errors=True)
