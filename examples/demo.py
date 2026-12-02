"""Render a tree from a synthetic Git snapshot in a temporary directory."""
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    script = Path(__file__).resolve().parents[1] / "tree_brief.py"
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for item in ("README.md", "src/main.py", "src/util/strings.py", "src/util/numbers.py", "tests/test_cli.py"):
            path = root / item
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("example\n", encoding="utf-8")

        def git(*args):
            return subprocess.check_output(["git", "-C", directory, *args], text=True)

        git("init")
        git("add", ".")
        tree = git("write-tree").strip()
        subprocess.run([sys.executable, str(script), directory, "--ref", tree,
                        "--max-lines", "6", "--format", "markdown"], check=True)


if __name__ == "__main__":
    main()
