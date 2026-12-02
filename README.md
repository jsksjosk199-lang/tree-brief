# Tree Brief

Turn a Git snapshot into a directory tree small enough to paste in a README, pull request, or onboarding note. Give it a line budget and it collapses directories with counts so readers can see how much was left out.

```text
.
├── src/
│   ├── util/ … (2 entries)
│   └── main.py
├── tests/ … (1 entry)
└── README.md
```

## Try it

Requires Git and Python 3.10+ with no third-party runtime packages.

```sh
python examples/demo.py
python tree_brief.py path/to/repo --max-lines 12 --format markdown
```

Install locally with `python -m pip install .`, then run `tree-brief path/to/repo`.

```sh
tree-brief path/to/repo --ref main --include 'src/*' --exclude '*/generated/*' --max-lines 18
tree-brief path/to/repo --ref v1.0.0 --max-depth 2 --sizes --format json
```

The input defaults to the repository's `HEAD`. Working copy changes and untracked files are outside the snapshot. Paths, Git entry type, and optional committed sizes are the only file metadata shown. Symlinks and submodules are leaf entries. Git can read object metadata in the local repository for `--sizes`.

Directory entries are ordered first, then names are sorted lexicographically. The renderer expands whole folders breadth-first as the budget allows. `--max-lines` counts the tree itself, including the root and any collapse marker. Markdown adds two fence lines outside that budget. Globs are case-sensitive, act on repository-relative paths, and match across `/`, so `src/*` matches everything under `src/`. Exclusions win over inclusions. Avoid sharing trees that include private names.

Standard output is a text tree, a Markdown block, or JSON with the tree lines and the number of tracked entries matching the filters. Exit status is **0** on success and **2** for an input or Git error.

## Development

```sh
python -m unittest discover -s tests -v
```
