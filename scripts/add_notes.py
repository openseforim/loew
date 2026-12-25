"""Add translator's notes to a finished chapter (the rule: data/pieces/NOTES-RULE.md).

    py -3.13 scripts/add_notes.py <slug> [...]        reads data/pieces/notes/<slug>.json: a list of
    {"para": 3 (or "note": 1, Löw's footnote), "after": "English words of that paragraph", "text": "the note"}

The call goes behind "after", which must stand exactly once in the English of the paragraph (as in en.json, with its tags). All calls of the
chapter get their letters again, in the order of the page. A note whose text is there already is left out, so a second run
changes nothing. Nothing is written when one entry has a problem, or with --test."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def letters(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(97 + r) + s
    return s


def add(slug: str) -> int:
    path = ROOT / "data/entries" / slug / "en.json"
    raw = path.read_bytes().decode("utf-8")
    d = json.loads(raw)
    texts = {t["id"]: t["text"] for t in d.get("trans_notes", [])}
    bad, new = [], 0
    for k, n in enumerate(json.loads((ROOT / "data/pieces/notes" / f"{slug}.json").read_text(encoding="utf-8")), 1):
        if n["text"] in texts.values():
            continue
        rows = [d["notes"][n["note"] - 1]] if "note" in n else [r for r in d["main"] if r["para"] == n["para"]]
        hits = [r for r in rows if n["after"] in r["text"]]
        if len(hits) != 1 or hits[0]["text"].count(n["after"]) != 1:
            bad.append(f"{slug}, entry {k}: {n['after']!r} stands {sum(r['text'].count(n['after']) for r in rows)} times")
            continue
        at = hits[0]["text"].index(n["after"]) + len(n["after"])
        t = hits[0]["text"]
        if t[:at].rfind("<") > t[:at].rfind(">") or t[:at].rfind("{") > t[:at].rfind("}"):
            bad.append(f"{slug}, entry {k}: the call would stand inside a tag")
            continue
        new += 1
        texts[f"NEW{new}"] = n["text"]
        hits[0]["text"] = t[:at] + "{tn:NEW%d}" % new + t[at:]
    order: list[str] = []

    def again(m):
        if m.group(1) not in order:
            order.append(m.group(1))
        return "{tn:%s}" % letters(order.index(m.group(1)) + 1)

    for r in d["main"] + d["notes"]:
        r["text"] = re.sub(r"\{tn:(\w+)\}", again, r["text"])
    bad += [f"{slug}: note {i} has no call" for i in texts if i not in order] + [f"{slug}: call {i} has no text" for i in order if i not in texts]
    if bad:
        print("\n".join(bad))
        return 1
    d["trans_notes"] = [{"id": letters(i), "text": texts[o]} for i, o in enumerate(order, 1)]
    if "--test" in sys.argv:
        print(f"{slug}: test, {new} new notes, {len(order)} in all, nothing written")
        return 0
    nl = "\r\n" if "\r\n" in raw else "\n"
    path.write_bytes((json.dumps(d, ensure_ascii=False, indent=1) + ("\n" if raw.endswith("\n") else "")).replace("\n", nl).encode("utf-8"))
    print(f"{slug}: {new} new notes, {len(order)} in all")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(max(add(s) for s in sys.argv[1:] if s != "--test"))
