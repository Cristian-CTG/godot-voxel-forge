#!/usr/bin/env python3
"""Checks install.py. Needs no Godot and nothing built; with cargo, also builds two tiny programs:   python3 studio/test_install.py"""
import json, os, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(KIT))
import install


class Install(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="install test "))      # with spaces
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def copy(self, **crates):
        """A kit with only the installer and these programs: name=main.rs, in a folder with spaces"""
        kit = self.dir / "my kit"
        kit.mkdir()
        shutil.copy(KIT / "install.py", kit)
        for name, code in crates.items():
            (kit / "native" / name / "src").mkdir(parents=True)
            (kit / "native" / name / "Cargo.toml").write_text(f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n\n[workspace]\n', encoding="utf-8")
            (kit / "native" / name / "src" / "main.rs").write_text(code, encoding="utf-8")
        return kit

    def run_(self, kit, *args, **env):
        away = self.dir / "other folder"
        away.mkdir(exist_ok=True)
        return subprocess.run([sys.executable, str(kit / "install.py"), *args], cwd=away, env={**os.environ, **env}, capture_output=True, text=True, errors="replace", timeout=600)

    def test_each_system_is_told_its_own_command(self):
        self.assertEqual((install.system("win32"), install.system("darwin")), ("windows", "macos"))
        for text, want in (('ID=cachyos\nID_LIKE="arch"\n', "arch"), ("ID=ubuntu\nID_LIKE=debian\n", "debian"), ("ID=fedora\n", "fedora"), ("ID=void\n", "linux")):
            (self.dir / "os-release").write_text(text, encoding="utf-8")
            self.assertEqual(install.system("linux", self.dir / "os-release"), want)
        self.assertEqual(install.system("linux", self.dir / "none"), "linux")
        for where in install.GET:
            for what in install.ANY:
                self.assertTrue(install.how(what, where))
        self.assertIn("winget", install.how("cargo", "windows"))
        self.assertIn("rustup", install.how("cargo", "debian"))      # its package is older than what is needed

    def test_names_of_the_programs(self):
        self.assertEqual(install.exe("soft", True).name, "soft.exe")
        self.assertEqual(install.exe("soft", False).name, "soft")
        self.assertEqual(install.crates(), sorted(p.name for p in (KIT / "native").iterdir() if (p / "Cargo.toml").is_file()))

    def test_check_builds_nothing_and_says_what_is_missing(self):
        kit = self.copy(one="fn main() {}")
        empty = self.dir / "empty"
        empty.mkdir()
        r = self.run_(kit, "--check", PATH=str(empty), HOME=str(empty), USERPROFILE=str(empty), GODOT="")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"MISSING +cargo")
        self.assertRegex(r.stdout, r"absent +godot")
        self.assertIn("Without Godot these work: trace, look, camera", r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertFalse((kit / "native/one/target").exists())

    def test_wrong_options_say_what_to_give(self):
        r = self.run_(KIT, "--only", "nothing")
        self.assertEqual(r.returncode, 2)
        self.assertIn("there is no program nothing. There are: forge, glance", r.stderr)
        self.assertIn("1 or more", self.run_(KIT, "--jobs", "0").stderr)

    @unittest.skipUnless(install.find_cargo()[0] and (os.name == "nt" or shutil.which("cc")), "needs cargo")
    def test_one_that_fails_is_named_and_the_others_are_built(self):
        kit = self.copy(bad="fn main() { nothing }", good="fn main() {}")
        r = self.run_(kit, "--jobs", "2", CARGO_TARGET_DIR=str(self.dir / "elsewhere"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"FAILED +bad +\d+\.\d s")
        self.assertRegex(r.stdout, r"ok +good +\d+\.\d s")
        self.assertIn("native/bad did not build", r.stdout)
        self.assertIn("Did not build: bad.", r.stdout)
        self.assertTrue((kit / "native/good/target/release" / ("good.exe" if os.name == "nt" else "good")).is_file())
        r = self.run_(kit, "--only", "good")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn(" bad ", r.stdout)
        self.assertIn("claude mcp add godot-studio -- ", r.stdout)
        self.assertIn(str(kit.resolve() / "studio" / "studio.py"), r.stdout)
        self.assertIn("no command for Codex", r.stdout)

    def test_trying_leaves_nothing_where_it_is_run(self):
        self.assertEqual(install.run([sys.executable, "-c", "open('sheet.png', 'w').close()"], self.dir)[0], 0)
        self.assertTrue((self.dir / "sheet.png").is_file())

    def test_the_command_is_the_one_of_the_readme(self):
        readme = (KIT / "README.md").read_text(encoding="utf-8")
        self.assertIn("claude mcp add godot-studio -- python3 ", readme)
        self.assertNotIn("codex mcp", readme.lower(), "the README has a command for Codex now: print it in install.py")

    def test_counts_the_triangles_of_a_glb(self):
        text = json.dumps({"accessors": [{"count": 4}, {"count": 6}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}]}).encode()
        (self.dir / "a.glb").write_bytes(b"glTF" + struct.pack("<III4s", 2, 20 + len(text), len(text), b"JSON") + text)
        self.assertEqual(install.triangles(self.dir / "a.glb"), 2)

    def test_an_old_cargo_or_python_is_said(self):
        with mock.patch.object(install, "version", lambda _: "1.75.0"), mock.patch.object(install, "find_cargo", lambda: ("cargo", True)), mock.patch.object(install.sys, "version_info", (3, 8, 0)), mock.patch("builtins.print") as said:
            missing = install.report("debian")
        text = "\n".join(str(c.args[0]) for c in said.call_args_list if c.args)
        self.assertIn("python", missing)
        self.assertIn("needs 3.9 or newer", text)
        self.assertIn("rustup update", text)


if __name__ == "__main__":
    unittest.main()
