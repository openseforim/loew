"""Apply the corrections of a scan check to a finished chapter (chapters 5-17 of volume IV, which have no pieces).

  python scripts/apply_scan.py [--dry] iv-05-teile-der-pflanzen iv-14-gruppierung-der-pflanzen.a ...

Reads data/pieces/<slug>.scan.json (or <slug>.a.scan.json for a part of a chapter):
{"fixes": [{"para" or "note", "from", "to", "from_en", "to_en", "all", "seen"}], "open": [...]}.
The German fixes go into de.json and to the end of the section's list in data/german-corrections.json, the English
ones into en.json. Nothing is written for a chapter while one of its fixes does not fit.
"""

import json
import sys

import extract_itkin as X
import segments as S


def rows(d, fix):
    if "note" in fix:
        return [d["notes"][fix["note"] - 1]]
    return [r for r in d["main"] if r["para"] == fix["para"]]


def main():
    dry = "--dry" in sys.argv
    bad = 0
    for name in [a for a in sys.argv[1:] if a != "--dry"]:
        out = X.ENTRIES_DIR / name.split(".")[0]
        fixes = json.loads((S.PIECES / f"{name}.scan.json").read_text(encoding="utf-8"))["fixes"]
        d = {k: json.loads((out / f"{k}.json").read_text(encoding="utf-8")) for k in ("de", "en")}
        problems, new = [], []
        for f in fixes:
            for lang, a, b in (("de", "from", "to"), ("en", "from_en", "to_en")):
                if a not in f:
                    continue
                hits = [r for r in rows(d[lang], f) if f[a] and f[a] in r["text"]]
                count = sum(r["text"].count(f[a]) for r in hits)
                if f.get(b) is None or not (count == 1 or f.get("all") and count):
                    problems.append(f"{'note' if 'note' in f else 'para'} {f.get('note', f.get('para'))} {lang}: {f[a]!r} stands {count} times")
                    continue
                for r in hits:
                    r["text"] = r["text"].replace(f[a], f[b])
                if lang == "de" and f[a] != f[b]:
                    key = "note" if "note" in f else "para"
                    new.append({key: f[key], "from": f[a], "to": f[b],
                                "why": "by the sense" if f.get("seen") == "sense" else "read on the scan",
                                **({"all": True} if f.get("all") else {})})
        print(f"{name}: {len(fixes)} fixes, {len(new)} in the German, {len(problems)} problems")
        for p in problems:
            print("  PROBLEM", p)
        bad += len(problems)
        if dry or problems:
            continue
        for k in d:
            (out / f"{k}.json").write_text(json.dumps(d[k], ensure_ascii=False, indent=1), encoding="utf-8")
        corr = json.loads(S.CORRECTIONS.read_text(encoding="utf-8"))
        corr.setdefault(str(d["de"]["meta"]["section"]), []).extend(new)
        S.CORRECTIONS.write_text("{\n" + ",\n".join(
            f'"{k}": [\n' + ",\n".join(" " + json.dumps(x, ensure_ascii=False) for x in corr[k]) + "\n]"
            for k in sorted(corr, key=int)) + "\n}\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
