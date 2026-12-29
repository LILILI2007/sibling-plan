import json
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from sibling_plan import LIMIT, plan


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def add(self, name, text=""):
        folder = self.root / name
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(text.encode())
        return folder

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("sibling_plan.py")),
                               self.root, *args], capture_output=True)

    def test_existing_category(self):
        self.add("tools")
        dest = self.root / "installed"
        category = dest / "Tools"
        category.mkdir(parents=True)
        marker = category / "notes"
        marker.write_bytes(b"keep")
        result = self.cli("tools", "--destination", dest)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"tools -> tools", result.stdout)
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertEqual(self.cli("tools", "--destination", dest,
                                  "--rename", "tools=other").returncode, 0)

    def test_candidate_destination(self):
        self.add("a", "../b/SKILL.md")
        self.add("b")
        dest = self.root / "installed"
        dest.mkdir()
        (dest / "taken").touch()
        (dest / "private").mkdir()
        result = self.cli("a", "--rename", "b=taken", "--destination", dest, "--json")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(b"private", result.stdout)
        self.assertEqual(json.loads(result.stdout)["occupied"], [
            {"source": "b", "destination": "taken", "existing": "taken"}])

    def test_destination_must_exist(self):
        folder = self.add("a")
        for dest in [folder / "SKILL.md", folder / "absent"]:
            self.assertEqual(self.cli("a", "--destination", dest).returncode, 2)
        self.assertFalse((folder / "absent").exists())

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "optional PyYAML")
    def test_declared_chain(self):
        self.add("a", "---\nname: a\n---\n../b/SKILL.md")
        self.add("b", "\ufeff---\nname: 'Shared  Docs' # comment\n---\n../a/SKILL.md")
        dest = self.root / "dest"
        dest.mkdir()
        (dest / "shared-docs").touch()
        result = self.cli("a", "--declared-names", "--destination", dest, "--json")
        self.assertEqual(result.returncode, 1)
        data = json.loads(result.stdout)
        self.assertEqual(data["destinations"], {"a": "a", "b": "shared-docs"})
        self.assertEqual(data["references"][0]["issue"], "renamed")
        self.assertEqual(data["occupied"][0]["source"], "b")
        self.assertEqual(self.cli("a", "b", "--declared-names", "--rename", "b=b").returncode, 0)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "optional PyYAML")
    def test_declared_collision(self):
        self.add("a", "---\nname: Test-Docs\n---")
        self.add("b", "---\nname: test docs\n---")
        result = self.cli("a", "b", "--declared-names")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"Destination collision: a, b", result.stdout)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "optional PyYAML")
    def test_invalid_headers(self):
        for i, text in enumerate(["", "name: []", "name: a\nname: b", "name: ../x",
                                  "name: [", "name: null", "name: '...'"]):
            self.add(str(i), "---\n" + text + "\n---")
            with self.assertRaises(ValueError):
                plan(self.root, [str(i)], declared_names=True)

    def test_cycle(self):
        self.add("a", "\ufeffSee\n[b](../b/SKILL.md#usage)")
        self.add("b", "Read \x60../c/SKILL.md\x60")
        self.add("c", "../a/SKILL.md.")
        result = plan(self.root, ["a"])
        self.assertEqual(result["via"], {"a": None, "b": "a", "c": "b"})
        self.assertEqual(result["candidates"], ["b", "c"])
        self.assertEqual(result["references"][0]["line"], 2)
        self.assertEqual(len(result["references"]), 3)
        self.assertEqual(self.cli("a", "b", "c").returncode, 0)

    def test_shortest(self):
        self.add("a", "../b/SKILL.md ../c/SKILL.md")
        self.add("b", "../c/SKILL.md")
        self.add("c")
        self.assertEqual(plan(self.root, ["a"])["via"]["c"], "a")

    def test_rename(self):
        self.add("a", "../b/SKILL.md")
        self.add("b")
        report = plan(self.root, ["a", "b"], ["b=B2"])
        self.assertEqual(report["references"][0]["issue"], "renamed")

    def test_collision(self):
        self.add("a", "../b/SKILL.md")
        self.add("b")
        self.assertEqual(plan(self.root, ["a"], ["b=A"])["collisions"], [["a", "b"]])

    def test_nested(self):
        self.add("a", "../b/data/ok.txt ../b/data/MISSING ../other/guide.md")
        folder = self.add("b") / "data"
        folder.mkdir()
        (folder / "ok.txt").touch()
        refs = plan(self.root, ["a", "b"])["references"]
        self.assertEqual([e["issue"] for e in refs], [None, "missing-file", "no-skill"])

    def test_exact_case(self):
        self.add("a", "../B/SKILL.md")
        self.add("b")
        self.assertEqual(plan(self.root, ["a"])["references"][0]["issue"], "no-skill")

    def test_skip(self):
        self.add("a", "../../b/SKILL.md https://example.org/../c/path ./same/file")
        self.assertFalse(plan(self.root, ["a"])["references"])

    def test_bad_name(self):
        self.add("a")
        for value in ("..", "../x", "/a", "a:b", "b.", "dir\\b"):
            with self.assertRaises(ValueError):
                plan(self.root, [value])

    def test_duplicate_rename(self):
        self.add("a")
        with self.assertRaises(ValueError):
            plan(self.root, ["a"], ["a=b", "a=c"])

    def test_unread(self):
        self.add("a")
        (self.add("bad") / "SKILL.md").write_bytes(b"\xff")
        self.assertEqual(self.cli("a").returncode, 0)
        self.assertEqual(self.cli("bad").returncode, 2)

    def test_limit(self):
        self.add("a", "x" * (LIMIT + 1))
        with self.assertRaises(ValueError):
            plan(self.root, ["a"])

    def test_cli(self):
        self.add("a", "private note ../b/SKILL.md")
        self.add("b")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        result = self.cli("a", "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["candidates"], ["b"])
        self.assertNotIn(b"private note", result.stdout)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertEqual(self.cli("absent").returncode, 2)


    def installed_pair(self):
        import shutil
        self.add("one", "../two/data.bin ../two/data.bin")
        (self.add("two") / "data.bin").write_bytes(b"A" * 65536 + b"B")
        target = self.root / "target"
        for name in ("one", "two"):
            shutil.copytree(self.root / name, target / name)
        return target

    def test_installed(self):
        target = self.installed_pair()
        result = self.cli("one", "two", "--verify-installed", target, "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(json.loads(result.stdout)["installed"]), 3)

    def test_mismatch(self):
        target = self.installed_pair()
        (target / "two/data.bin").write_bytes(b"A" * 65536 + b"C")
        (target / "one/SKILL.md").unlink()
        result = self.cli("one", "two", "--verify-installed", target)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"changed two/data.bin", result.stdout)
        self.assertIn(b"missing one/SKILL.md", result.stdout)

    def test_destination_mapping(self):
        target = self.installed_pair()
        (target / "one").rename(target / "new")
        self.assertEqual(self.cli("one", "two", "--rename", "one=new",
                                 "--verify-installed", target).returncode, 0)

    def test_invalid_destination(self):
        target = self.installed_pair()
        self.assertEqual(self.cli("one", "--verify-installed", target / "absent").returncode, 2)

    def test_truncated(self):
        target = self.installed_pair()
        (target / "two/data.bin").write_bytes(b"A" * 65536)
        self.assertEqual(self.cli("one", "two", "--verify-installed", target).returncode, 1)


    def test_resources(self):
        target = self.installed_pair()
        for folder in ("scripts", "assets", "references"):
            path = self.root / "two" / folder / "nested"
            path.mkdir(parents=True)
            (path / "an example.txt").touch()
        result = self.cli("one", "two", "--verify-installed", target, "--resources", "--json")
        self.assertEqual(result.returncode, 1)
        obj = json.loads(result.stdout)
        self.assertEqual(len(obj["resources"]), 3)
        self.assertEqual(sum(r["status"] == "missing" for r in obj["installed"]), 3)
        self.assertEqual(self.cli("one", "two", "--verify-installed", target).returncode, 0)

    def test_resource_dedup(self):
        self.add("a", "../b/scripts/run.py")
        folder = self.add("b") / "scripts"
        folder.mkdir()
        (folder / "run.py").touch()
        report = plan(self.root, ["a", "b"], installed=self.root, resources=True)
        self.assertEqual(len(report["installed"]), 3)
        self.assertEqual(len(report["resources"]), 1)

    def test_resource_link(self):
        from unittest.mock import patch
        folder = self.add("a") / "scripts"
        folder.mkdir()
        with patch("sibling_plan.stat.S_ISLNK", return_value=True):
            from sibling_plan import inventory
            rows = inventory(self.root, ["a"], lambda p: {"scripts"})
        self.assertEqual(rows, [dict(source="a", path="scripts", kind="linked")])

    def test_no_resources(self):
        self.add("a")
        self.assertEqual(plan(self.root, ["a"], resources=True)["resources"], [])


if __name__ == "__main__":
    unittest.main()
