import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest

from tree_brief import Entry, build_lines, filter_entries, index_entries, read_entries, report


class ReportTests(unittest.TestCase):
    def test_exact_budget_and_directory_count(self):
        paths = ["src/core/a.py", "src/core/b.py", "src/cli.py", "checks/test.py", "README.md"]
        root = index_entries(Entry(path, "file", 45) for path in paths)
        self.assertEqual(build_lines(root, 1, 4, False), [". … (5 entries)"])
        self.assertEqual(build_lines(root, 3, 4, False),
                         [".", "├── checks/ … (1 entry)", "└── … (4 more entries)"])
        self.assertEqual(build_lines(root, 7, 4, True),
                         [".", "├── checks/", "│   └── test.py (45 B)", "├── src/",
                          "│   ├── core/ … (2 entries)", "│   └── cli.py (45 B)", "└── README.md (45 B)"])
        self.assertEqual(len(build_lines(root, 90, 1, False)), 4)

    def test_filters_and_controls(self):
        candidates = [Entry("src/app.py", "file", None), Entry("src/vendor/lib.py", "file", None),
                      Entry("README.md", "file", None), Entry("src/line\nbreak.py", "file", None)]
        chosen = list(filter_entries(candidates, ["src/*"], ["*/vendor/*"]))
        self.assertEqual(chosen, [candidates[0], candidates[3]])
        self.assertIn("line\\nbreak.py", "\n".join(build_lines(index_entries(chosen), 7, 4, False)))

    @unittest.skipUnless(shutil.which("git"), "Git is required for integration test")
    def test_committed_paths_and_sizes_without_worktree_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def run(*args):
                return subprocess.run(["git", "-C", directory, *args], capture_output=True, check=True).stdout

            run("init")
            (root / "draft file.md").write_bytes(b"test contents\n")
            run("add", "--", "draft file.md")
            tree = run("write-tree").decode().strip()
            (root / "draft file.md").unlink()
            (root / "private.txt").write_text("untracked", encoding="utf-8")
            self.assertEqual(list(read_entries(directory, tree, True)), [Entry("draft file.md", "file", 14)])
            built = report(directory, tree, [], [], 2, 3, False)
            self.assertEqual(built, {"format_version": 1, "matched_entries": 1,
                                     "lines": [".", "└── draft file.md"]})


if __name__ == "__main__":
    unittest.main()
