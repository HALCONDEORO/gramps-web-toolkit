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
t-two = "tone:main"
[tool.hatch.build.targets.wheel.force-include]
"b/tone.py" = "tone.py"
"""


def build(root: Path, modes=(0o644, 0o644), filemode="true", git=True) -> None:
    (root / "b").mkdir(parents=True)
    (root / "pyproject.toml").write_text(PYPROJECT)
    (root / "b" / "tone.py").write_text("def main():\n    pass\n")
    for name, mode in zip(("t-one", "t-two"), modes):
        wrapper = root / "pkg" / name
        wrapper.parent.mkdir(exist_ok=True)
        wrapper.write_text("#!/usr/bin/env python3\n")
        wrapper.chmod(mode)
    if git:
        (root / ".git").mkdir()
        (root / ".git" / "config").write_text(f'[core]\n\tfilemode = {filemode}\n')


class CheckoutModesTests(unittest.TestCase):
    def check(self, root: Path) -> dict:
        return d.check_checkout_modes(root, {"t-one": "tone:main", "t-two": "tone:main"})

    def test_stripped_exec_bit_is_named_with_the_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root)
            rep = self.check(root)
        self.assertEqual(rep["checked"], 2)
        self.assertEqual([i["code"] for i in rep["issues"]], ["exec-bit-stripped"])
        self.assertEqual(rep["issues"][0]["level"], "warning")
        self.assertIn("git config core.fileMode false", rep["issues"][0]["message"])

    def test_executable_wrappers_are_fine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, modes=(0o755, 0o755))
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["stripped"], [])

    def test_filemode_false_is_not_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, filemode="false")
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertIn("core.fileMode=false", rep["note"])

    def test_no_git_config_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, git=False)
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["checked"], 0)

    def test_one_stripped_file_is_not_a_filesystem_wide_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root, modes=(0o644, 0o755))
            rep = self.check(root)
        self.assertEqual(rep["issues"], [])
        self.assertEqual(rep["stripped"], ["pkg/t-one"])

    def test_worktree_config_is_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "wt"
            main = Path(tmp) / "main"
            build(root, git=False)
            (root / ".git").write_text(f"gitdir: {main / 'worktrees' / 'wt'}\n")
            (main / "worktrees" / "wt").mkdir(parents=True)
            (main / "config").write_text("[core]\n\tfilemode = false\n")
            (main / "worktrees" / "wt" / "commondir").write_text("../..\n")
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
