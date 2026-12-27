"""Spells the saved text of all answers the way it is said (see spoken.py). Text the owner has checked is left alone.

Usage: python workers/tidy_text.py <data folder>
"""
import json
import os
import sys
from pathlib import Path

from spoken import spoken


def main(data):
    changed = 0
    for file in sorted((Path(data) / "lines").glob("*.json")):
        raw = file.read_bytes()
        item = json.loads(raw)
        line = item["line"]
        new = spoken(line["text"])
        if line["text_checked"] or new == line["text"]:
            continue
        print(f"{file.stem[-10:]}  {line['text'][:70]}\n        ->  {new[:70]}")
        line["text"] = new
        part = file.with_suffix(".tidy")
        part.write_text(json.dumps(item, indent=2, ensure_ascii=False), encoding="utf-8")
        if file.read_bytes() != raw:  # the hub has just saved it
            part.unlink()
            continue
        os.replace(part, file)
        changed += 1
    print(changed, "answers changed")


if __name__ == "__main__":
    main(sys.argv[1])
