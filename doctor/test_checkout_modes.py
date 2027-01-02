"""Synthetic tempdir tests for the doctor's checkout-mode check (no network, no subprocess)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gwt_install_doctor as d  # noqa: E402

PYPROJECT = """
[project]
name = "x"
[project.scripts]
t-one = "tone:main"
[project.optional-dependencies]
mh = ["playwright>=1.40"]
[tool.hatch.build.targets.wheel.force-include]
"b/tone.py" = "tone.py"
"""

EXEC = 0o100755
PLAIN = 0o100644


def _pad(n: int) -> bytes:
    return b"\0" * ((8 - n % 8) % 8)


def index_v2(entries, version=2, extended=()):
    """A git index as bytes: (mode, path) pairs, each record 62 bytes plus the path and its padding."""
    body = b""
    for i, (mode, path) in enumerate(entries):
        name = path.encode()
        flags = 0x4000 if i in extended else 0
        rec = b"\0" * 24 + mode.to_bytes(4, "big") + b"\0" * 12 + b"\0" * 20 + flags.to_bytes(2, "big")
        rec += b"\0\0" if flags else b""
        full = rec + name
        body += full + _pad(len(full))
    return b"DIRC" + version.to_bytes(4, "big") + len(entries).to_bytes(4, "big") + body


def _varint(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        n -= 1
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def index_v4(paths):
    """Version 4: each path is the length to strip from the previous one, then the suffix."""
    body, prev = b"", b""
    for mode, path in paths:
        name = path.encode()
        keep = 0
        while keep < min(len(prev), len(name)) and prev[keep] == name[keep]:
            keep += 1
        strip = len(prev) - keep
        rec = b"\0" * 24 + mode.to_bytes(4, "big") + b"\0" * 12 + b"\0" * 20 + (0).to_bytes(2, "big")
        body += rec + _varint(strip) + name[keep:] + b"\0"
        prev = name
    return b"DIRC" + (4).to_bytes(4, "big") + len(paths).to_bytes(4, "big") + body


def build(root: Path, entries=((EXEC, "pkg/t-one"),), modes=None, filemode="true", git=True, index=None):
    (root / "b").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(PYPROJECT)
    (root / "b" / "tone.py").write_text("def main():\n    pass\n")
    for i, (_mode, path) in enumerate(entries):
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("#!/usr/bin/env python3\n")
        f.chmod((modes or [0o644] * len(entries))[i])
    if git:
        (root / ".git").mkdir(exist_ok=True)
        (root / ".git" / "config").write_text(f"[core]\n\tfilemode = {filemode}\n")
        (root / ".git" / "index").write_bytes(index if index is not None else index_v2(entries))


class CheckoutModesTests(unittest.TestCase):
    def check(self, root: Path) -> dict:
        return d.check_checkout_modes(root)

    def test_stripped_exec_bit_is_named_with_the_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, entries=((EXEC, "pkg/t-one"), (PLAIN, "pkg/data.txt")))
            rep = self.check(root)
        self.assertEqual(rep["executables"], 1)
        self.assertEqual(rep["checked"], 1)
        self.assertEqual([i["code"] for i in rep["issues"]], ["exec-bit-stripped"])
        self.assertIn("git config core.fileMode false", rep["issues"][0]["message"])
        self.assertNotIn("data.txt", rep["issues"][0]["message"])

    def test_executable_wrappers_are_fine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, modes=[0o755])
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["stripped"], [])

    def test_partial_loss_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, entries=((EXEC, "pkg/t-one"), (EXEC, "pkg/t-two")), modes=[0o644, 0o755])
            rep = self.check(root)
        self.assertEqual([i["code"] for i in rep["issues"]], ["exec-bit-stripped"])
        self.assertEqual(rep["stripped"], ["pkg/t-one"])
        self.assertIn("1 of the 2", rep["issues"][0]["message"])

    def test_filemode_false_is_not_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, filemode="false")
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertIn("core.fileMode=false", rep["note"])

    def test_no_git_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, git=False)
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["checked"], 0)

    def test_missing_index_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root)
            (root / ".git" / "index").unlink()
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertIn("no git index", rep["note"])

    def test_index_of_another_version_is_an_unknown_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, index=b"DIRC" + (9).to_bytes(4, "big") + (0).to_bytes(4, "big"))
            rep = self.check(root)
        self.assertEqual([i["code"] for i in rep["issues"]], ["index-unreadable"])
        self.assertEqual(rep["issues"][0]["level"], "unknown")
        self.assertIn("version 9", rep["issues"][0]["message"])
        self.assertIn("NOT checked", rep["issues"][0]["message"])

    def test_truncated_index_is_an_unknown_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, index=b"DIRC" + (2).to_bytes(4, "big") + (2).to_bytes(4, "big") + b"\0" * 10)
            rep = self.check(root)
        self.assertEqual([i["code"] for i in rep["issues"]], ["index-unreadable"])
        self.assertIn("truncated", rep["issues"][0]["message"])

    def test_oversized_index_is_an_unknown_not_a_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, index=b"DIRC" + (2).to_bytes(4, "big") + (0).to_bytes(4, "big"))
            (root / ".git" / "index").write_bytes(b"DIRC" + b"\0" * (2 * 1024 * 1024))
            old = d.INDEX_MAX_BYTES
            d.INDEX_MAX_BYTES = 1024 * 1024
            try:
                rep = self.check(root)
            finally:
                d.INDEX_MAX_BYTES = old
        self.assertEqual([i["code"] for i in rep["issues"]], ["index-unreadable"])
        self.assertIn("larger than 1 MB", rep["issues"][0]["message"])

    def test_an_unknown_index_leaves_the_report_unknown_and_not_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, index=b"DIRC" + (9).to_bytes(4, "big") + (0).to_bytes(4, "big"))
            rep = d.diagnose(root)
            human = d.render_human(rep)
        self.assertEqual(rep["status"], "unknown")
        self.assertTrue(rep["ok"])
        self.assertGreaterEqual(rep["summary"]["unknown"], 1)
        self.assertIn("[unknown] checkout: ", human)
        self.assertIn("result: OK with 2 unverifiable", human)

    def test_extras_left_unprobed_also_stop_the_line_from_saying_plain_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, modes=[0o755])
            rep = d.diagnose(root)
            human = d.render_human(rep)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["summary"]["unknown"], 0)
        self.assertGreaterEqual(rep["summary"]["unknown_extras"], 1)
        self.assertIn("result: OK with 1 unverifiable", human)

    def test_a_clean_tree_still_says_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, modes=[0o755])
            rep = d.diagnose(root)
            rep["extras"] = []
            rep["summary"]["unknown"] = 0
            rep["summary"]["unknown_extras"] = 0
            human = d.render_human(rep)
        self.assertTrue(human.endswith("result: OK"), human[-40:])

    def test_two_entries_with_padding_are_both_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = ((EXEC, "a/t-one"), (EXEC, "pkg/deeper/t-two"))
            build(root, entries=entries, modes=[0o644, 0o644])
            rep = self.check(root)
        self.assertEqual(rep["checked"], 2)
        self.assertEqual(sorted(rep["stripped"]), ["a/t-one", "pkg/deeper/t-two"])

    def test_version_3_extended_flags_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = ((EXEC, "pkg/t-one"), (EXEC, "pkg/t-two"))
            build(root, entries=entries, modes=[0o644, 0o644],
                  index=index_v2(entries, version=3, extended=(0, 1)))
            rep = self.check(root)
        self.assertEqual(rep["checked"], 2)
        self.assertEqual(sorted(rep["stripped"]), ["pkg/t-one", "pkg/t-two"])

    def test_version_4_compressed_paths_are_expanded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = ((EXEC, "pkg/t-one"), (EXEC, "pkg/t-two"), (PLAIN, "pkg/data.txt"))
            build(root, entries=entries, modes=[0o644, 0o644, 0o644], index=index_v4(entries))
            rep = self.check(root)
        self.assertEqual(rep["executables"], 2)
        self.assertEqual(sorted(rep["stripped"]), ["pkg/t-one", "pkg/t-two"])

    def test_worktree_config_is_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "wt"
            main = Path(tmp) / "main"
            build(root, git=False)
            (root / ".git").write_text(f"gitdir: {main / 'worktrees' / 'wt'}\n")
            (main / "worktrees" / "wt").mkdir(parents=True)
            (main / "config").write_text("[core]\n\tfilemode = false\n")
            (main / "worktrees" / "wt" / "commondir").write_text("../..\n")
            (main / "worktrees" / "wt" / "index").write_bytes(index_v2([(EXEC, "pkg/t-one")]))
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertIn("core.fileMode=false", rep["note"])

    def test_worktree_without_commondir_reads_its_own_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "wt"
            gdir = Path(tmp) / "gdir"
            build(root, git=False)
            (root / ".git").write_text(f"gitdir: {gdir}\n")
            gdir.mkdir()
            (gdir / "config").write_text("[core]\n\tfilemode = true\n")
            (gdir / "index").write_bytes(index_v2([(EXEC, "pkg/t-one")]))
            rep = self.check(root)
        self.assertEqual([i["code"] for i in rep["issues"]], ["exec-bit-stripped"])

    def test_relative_gitdir_pointer_is_resolved_from_the_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "wt"
            build(root, git=False)
            (root / ".git").write_text("gitdir: ../gdir\n")
            gdir = Path(tmp) / "gdir"
            gdir.mkdir()
            (gdir / "config").write_text("[core]\n\tfilemode = true\n")
            (gdir / "index").write_bytes(index_v2([(EXEC, "pkg/t-one")]))
            rep = self.check(root)
        self.assertEqual([i["code"] for i in rep["issues"]], ["exec-bit-stripped"])

    def test_report_counts_the_warning_and_the_human_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root)
            rep = d.diagnose(root)
            human = d.render_human(rep)
        self.assertIn("checkout", rep)
        self.assertGreaterEqual(rep["summary"]["warnings"], 1)
        self.assertIn("[warning] checkout: ", human)
        self.assertIn("core.fileMode false", human)


if __name__ == "__main__":
    unittest.main()
