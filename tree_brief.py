"""Turn a Git commit into a directory tree with a fixed line budget."""

import argparse
from collections import deque
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import json
import os
import subprocess
import sys
import unicodedata


VERSION = "0.1.0"


@dataclass(frozen=True)
class Entry:
    path: str
    kind: str
    bytes: int | None


@dataclass
class Node:
    name: str
    entry: Entry | None = None
    children: dict = field(default_factory=dict)
    entries: int = 0

    def ordered_children(self):
        return sorted(self.children.values(), key=lambda node: (node.entry is not None, node.name))


def git(repo, *arguments):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="")
    result = subprocess.run(["git", "-c", "protocol.allow=never", "-C", repo, *arguments],
                            env=env, capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def read_entries(repo, ref, show_size):
    tree = git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{tree}").decode("ascii").strip()
    arguments = ("ls-tree", "-rlz" if show_size else "-rz", "--full-tree", tree)
    for record in git(repo, *arguments).split(b"\x00"):
        if not record:
            continue
        header, raw_path = record.split(b"\t", 1)
        fields = header.split()
        mode = fields[0]
        kind = {b"120000": "symlink", b"160000": "submodule"}.get(mode, "file")
        size = int(fields[3]) if len(fields) == 4 and fields[3].isdigit() else None
        yield Entry(raw_path.decode("utf-8", "surrogateescape"), kind, size)


def filter_entries(entries, includes, excludes):
    for entry in entries:
        if includes and not any(fnmatchcase(entry.path, pattern) for pattern in includes):
            continue
        if any(fnmatchcase(entry.path, pattern) for pattern in excludes):
            continue
        yield entry


def index_entries(entries):
    root = Node(".")
    for entry in entries:
        node = root
        node.entries += 1
        for name in entry.path.split("/"):
            node = node.children.setdefault(name, Node(name))
            node.entries += 1
        node.entry = entry
    return root


def safe_name(value):
    """Prevent a control character in a path from adding or rewriting a line."""
    parts = []
    for character in value:
        if unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
            parts.append(ascii(character)[1:-1])
        else:
            parts.append(character)
    return "".join(parts)


def describe(node, expanded, show_size):
    name = safe_name(node.name)
    if node.entry is None:
        if expanded:
            return name + "/"
        return f"{name}/ … ({entry_count(node.entries)})"
    entry = node.entry
    if entry.kind != "file":
        name += f" [{entry.kind}]"
    if show_size and entry.bytes is not None:
        name += f" ({entry.bytes:,} B)"
    return name


def entry_count(amount, extra=""):
    noun = "entry" if amount == 1 else "entries"
    return f"{amount} {extra}{noun}"


def build_lines(root, max_lines, max_depth, show_size):
    """Expand directories breadth first when every immediate child will fit."""
    if max_lines == 1:
        return [f". … ({entry_count(root.entries)})"] if root.entries else ["."]
    top = root.ordered_children()
    omitted = []
    if len(top) > max_lines - 1:
        top, omitted = top[:max_lines - 2], top[max_lines - 2:]
    expanded = {}
    remaining = max_lines - 1 - len(top) - int(bool(omitted))
    queue = deque((node, 1) for node in top if node.children)
    while queue and remaining:
        node, depth = queue.popleft()
        if depth >= max_depth:
            continue
        children = node.ordered_children()
        if len(children) > remaining:
            continue
        remaining -= len(children)
        expanded[id(node)] = children
        queue.extend((child, depth + 1) for child in children if child.children)

    lines = ["."]
    pending = [(node, "", not omitted and i == len(top) - 1) for i, node in enumerate(top)]
    pending.reverse()
    while pending:
        node, prefix, last = pending.pop()
        children = expanded.get(id(node))
        branch = "└── " if last else "├── "
        lines.append(prefix + branch + describe(node, children is not None, show_size))
        if children:
            child_prefix = prefix + ("    " if last else "│   ")
            pending.extend((children[i], child_prefix, i == len(children) - 1)
                           for i in range(len(children) - 1, -1, -1))
    if omitted:
        lines.append(f"└── … ({entry_count(sum(node.entries for node in omitted), 'more ')})")
    return lines


def positive_int(value):
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def report(repo, ref, includes, excludes, max_lines, max_depth, show_size):
    indexed = index_entries(filter_entries(read_entries(repo, ref, show_size), includes, excludes))
    lines = build_lines(indexed, max_lines, max_depth, show_size)
    return {"format_version": 1, "matched_entries": indexed.entries, "lines": lines}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".", help="Git repository (default: current directory)")
    parser.add_argument("--ref", default="HEAD", help="Git ref, commit, or tree (default: HEAD)")
    parser.add_argument("--include", action="append", default=[], metavar="GLOB",
                        help="case-sensitive repository-path glob, repeatable")
    parser.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                        help="omit matching paths, repeatable")
    parser.add_argument("--max-lines", type=positive_int, default=30, help="tree line budget, including root")
    parser.add_argument("--max-depth", type=positive_int, default=4, help="maximum displayed path depth")
    parser.add_argument("--sizes", action="store_true", help="display committed blob sizes")
    parser.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = parser.parse_args(argv)
    try:
        payload = report(args.repo, args.ref, args.include, args.exclude,
                         args.max_lines, args.max_depth, args.sizes)
    except (OSError, ValueError) as error:
        print(f"tree-brief: {error}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    else:
        output = "\n".join(payload["lines"])
        if args.format == "markdown":
            output = "\x60\x60\x60text\n" + output + "\n\x60\x60\x60"
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
