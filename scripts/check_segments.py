"""Check the sentence pairs of a chapter against the German of Itkin's edition.

  python scripts/check_segments.py                              # every chapter that scripts/segments.py built
  python scripts/check_segments.py iv-17-gaonen                 # one chapter (its section number is in de.json)
  python scripts/check_segments.py --piece data/pieces/iv-17-gaonen.2.json 132   # one piece, before the build

Errors (exit code 1):
  - the German segments of a paragraph, joined, differ from the extracted paragraph (whitespace apart);
  - the German and the English do not have the same number of blocks, or type, page or para differ in a pair;
  - a pair does not have the same page marks [p. N] and the same footnote marks, in the same order;
  - a pair does not have the same number of [?], or an English segment is empty or has unbalanced tags.
Warnings, to look at one by one (they do not fail the check):
  - a Hebrew-script word of the German is not in the English, or the other way round;
  - a number of the German is not in the English (Roman numerals count as Arabic ones).
"""

import argparse
import json
import re
import sys
from collections import Counter

import extract_itkin as X
import segments as S

PAGE = re.compile(r"\[p\.\s*[^\]\s]+\]")
NOTE = re.compile(r"(?:\*{1,3}|†{1,2}|\^\{\d{1,2}\})\)")
HEB = re.compile(r"[\u05d0-\u05ea\ufb1d-\ufb4f][\u0591-\u05ea\ufb1d-\ufb4f]*")
SUBSUP = str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹", "01234567890123456789")
ROMAN = re.compile(r"\b(?=[IVXLC])(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\b")


def squeeze(s: str) -> str:
    return re.sub(r"\s+", "", s)


def roman(m: re.Match) -> str:
    if not m.group(0):
        return ""
    val = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    ds = [val[c] for c in m.group(0)]
    return " %d " % sum(-d if any(d < e for e in ds[i + 1:i + 2]) else d for i, d in enumerate(ds))


def numbers(s: str, english: bool = False) -> Counter:
    s = re.sub(r"<[^>]+>|\{(?:tn|warn):\w+\}", "", PAGE.sub(" ", NOTE.sub(" ", s)))
    if english:
        s = re.sub(r"\bI\b", " ", s)  # the pronoun
    s = re.sub(r"[₀-₉⁰¹²³⁴-⁹]+", lambda m: " " + m.group(0).translate(SUBSUP) + " ", s)
    return Counter(int(n) for n in re.findall(r"\d+", ROMAN.sub(roman, s)))


def check_pair(where: str, de: str, en: str, errors: list, warnings: list) -> None:
    if not en.strip():
        errors.append(f"{where}: no English")
        return
    for name, pat in (("page marks", PAGE), ("footnote marks", NOTE)):
        a, b = pat.findall(de), pat.findall(en)
        if a != b:
            errors.append(f"{where}: {name} {a} in German, {b} in English")
    if de.count("[?]") != en.count("[?]"):
        errors.append(f"{where}: {de.count('[?]')} [?] in German, {en.count('[?]')} in English")
    for side, s in (("German", de), ("English", en)):
        if not S.balanced(re.sub(r"<span [^>]*>", "<span>", s)):
            errors.append(f"{where}: unbalanced tags in the {side}")
    a, b = Counter(HEB.findall(de)), Counter(HEB.findall(en))
    if a != b:
        warnings.append(f"{where}: Hebrew only in German {list((a - b).elements())}, only in English {list((b - a).elements())}")
    a, b = numbers(de), numbers(en, english=True)
    if a - b or b - a:
        warnings.append(f"{where}: numbers only in German {sorted((a - b).elements())}, only in English {sorted((b - a).elements())}")


def check_german(section: dict, rows: list[tuple[int, str]], errors: list, only: set[int] | None = None) -> None:
    joined: dict[int, str] = {}
    for para, text in rows:
        joined[para] = joined.get(para, "") + text
    order = [p for p, _ in rows]
    if order != sorted(order):
        errors.append("paragraphs out of order")
    for n, b in enumerate(section["main"], 1):
        if only is not None and n not in only:
            continue
        if squeeze(joined.get(n, "")) != squeeze(b["text"]):
            errors.append(f"para {n}: the joined German is not the extracted German")
    if set(joined) - set(range(1, len(section["main"]) + 1)):
        errors.append("a paragraph number that the source does not have")


def check_chapter(slug: str) -> tuple[list, list, int]:
    errors, warnings = [], []
    de, en = (json.loads((X.ENTRIES_DIR / slug / f).read_text(encoding="utf-8")) for f in ("de.json", "en.json"))
    section = S.corpus_section(de["meta"]["section"])
    if section["meta"]["title"] != de["meta"]["title"]:
        errors.append("the section title is not the one of the source")
    for grp in ("main", "notes"):
        if len(de[grp]) != len(en[grp]):
            errors.append(f"{grp}: {len(de[grp])} German blocks, {len(en[grp])} English")
        for i, (a, b) in enumerate(zip(de[grp], en[grp]), 1):
            where = f"{grp} {i} (para {a.get('para')}, p. {a['page']})"
            for k in ("type", "page", "para", "marker"):
                if a.get(k) != b.get(k):
                    errors.append(f"{where}: {k} differs")
            check_pair(where, a["text"], b["text"], errors, warnings)
    check_german(section, [(b["para"], b["text"]) for b in de["main"]], errors)
    if [squeeze(n["text"]) for n in de["notes"]] != [squeeze(n["text"]) for n in section["notes"]]:
        errors.append("the German notes are not the extracted notes")
    calls = set(re.findall(r"\{((?:tn|warn):\w+)\}", " ".join(b["text"] for b in en["main"] + en["notes"])))
    have = {f"tn:{t['id']}" for t in en.get("trans_notes", [])} | {f"warn:{w['id']}" for w in en.get("warnings", [])}
    if calls != have:
        errors.append(f"translator's notes without a call or a text: {sorted(calls ^ have)}")
    return errors, warnings, len(de["main"])


def check_piece(path: str, num: int) -> tuple[list, list, int]:
    errors, warnings = [], []
    rows = json.loads(open(path, encoding="utf-8").read())
    section = S.corpus_section(num)
    main = [r for r in rows if "para" in r]
    check_german(section, [(r["para"], r["de"]) for r in main], errors, {r["para"] for r in main})
    for i, r in enumerate(rows, 1):
        if "note" in r and squeeze(r["de"]) != squeeze(section["notes"][r["note"] - 1]["text"]):
            errors.append(f"note {r['note']}: not the extracted German")
        check_pair(f"row {i} ({'para %d' % r['para'] if 'para' in r else 'note %d' % r['note']})", r["de"], r["en"], errors, warnings)
    return errors, warnings, len(main)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--piece", nargs=2, metavar=("FILE", "SECTION"))
    ap.add_argument("--quiet", action="store_true", help="do not list the warnings")
    a = ap.parse_args()
    if a.piece:
        jobs = [(a.piece[0], check_piece(a.piece[0], int(a.piece[1])))]
    else:
        slugs = a.slugs or sorted(p.parent.name for p in X.ENTRIES_DIR.glob("iv-*/en.json"))
        jobs = [(s, check_chapter(s)) for s in slugs]
    bad = 0
    for name, (errors, warnings, pairs) in jobs:
        for e in errors:
            print(f"ERROR   {name}: {e}")
        if not a.quiet:
            for w in warnings:
                print(f"warning {name}: {w}")
        print(f"{name}: {pairs} pairs, {len(errors)} errors, {len(warnings)} warnings")
        bad += len(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
