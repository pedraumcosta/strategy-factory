"""Build the packet for the registration reviewer (PLAN §17 topic 30).

The packet is the fixed prompt, the registration's text and the code that will
run it — nothing else. With --rev everything is read from that git revision,
which is how a past registration is replayed as it stood before its run.

Usage: python tools/review_packet.py TOPIC FILE [FILE ...] [--rev REV] [--out PATH]
         FILE may be PATH or PATH@REV to take one file from another revision.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "factory" / "stages" / "prompts" / "registration_review.md"


def read(path: str, rev: str | None) -> str:
    if rev:
        return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"],
                              capture_output=True, text=True, check=True).stdout
    return (ROOT / path).read_text()


def topic_text(plan: str, topic: int) -> str:
    """The numbered §17 entry, from its heading line to the next entry's."""
    lines = plan.split("\n")
    start = next(i for i, l in enumerate(lines) if re.match(rf"{topic}\. \*\*", l))
    end = next((i for i in range(start + 1, len(lines))
                if re.match(r"\d+\. \*\*", lines[i]) or lines[i].startswith("## ")),
               len(lines))
    return "\n".join(lines[start:end]).rstrip() + "\n"


def build(topic: int, files: list[str], rev: str | None) -> str:
    parts = [PROMPT.read_text(), "# The registration\n",
             topic_text(read("docs/PLAN.md", rev), topic), "\n# The code\n"]
    for f in files:
        path, _, frev = f.partition("@")
        parts.append(f"\n## `{path}`\n\n```python\n{read(path, frev or rev)}```\n")
    return "\n".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("topic", type=int)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--rev")
    ap.add_argument("--out")
    a = ap.parse_args()
    text = build(a.topic, a.files, a.rev)
    if a.out:
        Path(a.out).write_text(text)
        print(f"{a.out}: {len(text.splitlines())} lines")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
