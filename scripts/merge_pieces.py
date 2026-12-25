"""Make a finished chapter from its reviewed pieces: apply the letter corrections, number the notes, build the entry.

  python scripts/merge_pieces.py 133:iv-18-medizinische-schriftsteller [--dry]

Reads data/pieces/<slug>.<k>.json with .doubts.json and .tn.json, and leaves them as they are. Each "fix" of a doubt
("old -> new; old -> new") goes into data/german-corrections.json (the section's list is written anew) and into the
German rows ("all": true = at every place of the paragraph); "fix_en" goes into the English rows of the same paragraph; "drop_note": 3 takes out a false footnote,
"drop_para": 157 the last paragraph.
The joined piece is written to data/pieces/m/, and scripts/segments.py builds the entry from there.
Prints every correction that does not fit exactly once; nothing is written until all of them fit.
"""

import json
import re
import sys

import extract_itkin as X
import segments as S

SRC = S.PIECES
OUT = SRC / "m"


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def pairs(fix):
    if not fix:
        return []
    parts = [fix] if fix.count(" -> ") == 1 else re.split(r";\s+(?=[^;]* -> )", fix)
    return [tuple(x.strip() for x in part.split(" -> ")) for part in map(S.plain_pe, parts)]


def place(doubt):
    """("para", 8) or ("note", 3)"""
    s = str(doubt["para"])
    n = int(re.search(r"\d+", s).group(0))
    return ("note" if re.search("note|addend", s.lower()) else "para", n)


def letters(i):
    return (chr(96 + (i - 1) // 26) if i > 26 else "") + chr(97 + (i - 1) % 26)


def main():
    num, slug = sys.argv[1].split(":", 1)
    files = S.piece_files(slug)
    raw = S.corpus_section(int(num), corrected=False)
    text = {("para", i): b["text"] for i, b in enumerate(raw["main"], 1)} | {("note", i): b["text"] for i, b in enumerate(raw["notes"], 1)}
    rows, notes, fixes, problems, drop, last = [], [], [], [], [], []
    for f in files:
        part = load(f, [])
        base = f.name[: -len(".json")]
        tns = load(SRC / f"{base}.tn.json", [])
        new = {t["id"]: t["text"] for t in tns}

        def renumber(m):
            if m.group(1) not in new:
                problems.append(f"{base}: call {m.group(1)} without a text")
                return m.group(0)
            notes.append({"id": letters(len(notes) + 1), "text": new.pop(m.group(1))})
            return "{tn:%s}" % notes[-1]["id"]

        for r in part:
            r["de"], r["en"] = S.plain_pe(r["de"]), S.plain_pe(re.sub(r"\{tn:(\w+)\}", renumber, r["en"]))
        problems += [f"{base}: note {i} has no call" for i in new]
        rows += part
        for d in load(SRC / f"{base}.doubts.json", []):
            drop += [d["drop_note"]] if "drop_note" in d else []
            last += [d["drop_para"]] if "drop_para" in d else []
            for lang, key in (("de", "fix"), ("en", "fix_en")):
                for p in pairs(d.get(key)):
                    if len(p) != 2:
                        problems.append(f"{base}: cannot read {d[key]!r}")
                        continue
                    where = place(d)
                    if where not in text:  # an addendum named by its page: the one note that has the words
                        where = next((k for k, t in text.items() if k[0] == "note" and p[0] in t), where)
                    fixes.append((lang, where, *p, bool(d.get("all")), "read on the scan" if d.get("seen") != "sense" else "by the sense"))
    out = []
    for lang, (kind, n), a, b, every, why in fixes:
        hits = [r for r in rows if r.get(kind) == n and a in r[lang]]
        count = sum(r[lang].count(a) for r in hits)
        whole = text.get((kind, n), "").count(a) if lang == "de" else 1
        if not (count == whole == 1 or every and count and (lang == "en" or count == whole)):
            problems.append(f"{kind} {n} {lang}: {a!r} -> {b!r}: {count} times in the rows, {whole} in the source")
            continue
        for r in hits:
            r[lang] = r[lang].replace(a, b)
        if lang == "de":
            text[(kind, n)] = text[(kind, n)].replace(a, b)
            out.append({kind: n, "from": a, "to": b, "why": why, **({"all": True} if every else {})})
    for r in rows:  # a [?] that a correction settled goes from the English too
        if "[?]" not in r["de"]:
            r["en"] = re.sub(r"\s?\[\?\]", "", r["en"])
    if last:
        if sorted(last) != list(range(len(raw["main"]) - len(last) + 1, len(raw["main"]) + 1)):
            problems.append(f"drop_para {last}: not the last paragraphs")
        out.append({"drop_paras": sorted(last), "why": "the heading of the next part of the book"})
        rows = [r for r in rows if r.get("para") not in last]
    if drop:
        out.append({"drop_notes": sorted(drop), "why": "raised numbers of Löw's own lists, taken for footnotes; read on the scan"})
        rows = [r for r in rows if r.get("note") not in drop]
        for i, r in enumerate((r for r in rows if "note" in r), 1):
            r["note"] = i
    print(f"{slug}: {len(rows)} rows, {len(notes)} notes, {len(out)} corrections, {len(problems)} problems")
    for p in problems:
        print("  PROBLEM", p)
    if problems or "--dry" in sys.argv:
        return 1 if problems else 0
    corr = load(S.CORRECTIONS, {})
    corr[num] = out
    if not out:
        del corr[num]
    S.CORRECTIONS.write_text("{\n" + ",\n".join(
        f'"{k}": [\n' + ",\n".join(" " + json.dumps(x, ensure_ascii=False) for x in corr[k]) + "\n]" for k in sorted(corr, key=int)) + "\n}\n",
        encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    S.dump(rows, OUT / f"{slug}.1.json")
    (OUT / f"{slug}.notes.json").write_text(json.dumps({"trans_notes": notes, "warnings": []}, ensure_ascii=False, indent=1), encoding="utf-8")
    S.PIECES = OUT
    S.build(int(num), slug)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
