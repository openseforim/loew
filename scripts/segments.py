"""Cut an extracted chapter into sentence pairs, and put the translated pieces together again.

  python scripts/segments.py split 120:iv-05-teile-der-pflanzen [--cuts 60,115]   # extract -> data/pieces/<slug>.<n>.json
  python scripts/segments.py build 120:iv-05-teile-der-pflanzen                    # pieces -> data/entries/<slug>/de.json, en.json

A piece is a list of rows {"para": N, "type": ..., "de": segment, "en": ""} (footnotes: "note": N in place of
"para"). A translator fills "en" and may move a cut (join two rows, or split one), but never changes the German;
scripts/check_segments.py compares it with Itkin's text. `split` proposes the cuts: after " — " between catalogue
entries, and after a sentence. --cuts gives the last paragraph of each piece but the last.
"""

import argparse
import json
import re
from pathlib import Path

import extract_itkin as X

PIECES = X.ROOT / "data" / "pieces"
PAGE = re.compile(r"\[p\.\s*([^\]\s]+)\]")
# a full stop after one of these does not end a sentence
ABBR = set("""a b c d e f g h i j k l m n o p q r s t u v w x y z z.B bzw usw vgl Vgl sv resp ed hebr aram arab syr gr lat
pers ass akk targ Targ bibl mišn talm babyl jer nr Nr Bd pl sg vu Z S St Jh Jahrh Chr geb gest v.C n.C opp dgl sog
Dr Prof Bt Anm Einl Komm Koh Šir Bem Deb Ber Dem Kil Švi Ter Maas Mš Ḥal Orla Bik Sabb Sab Er Erub Pes Šek Suk Beza
Rh Taan Meg Mk Ḥag Jeb Kt Ket Ned Naz Sota Git Gitt Kid Kidd Bk Bm Bb Snh Sanh Mak Švu Az Ab Hor Zeb Men Ḥul Ḥull Bek
Ar Arach Tem Ker Kel Ohol Neg Para Toh Mikw Nid Machš Zab Teb Jad Ukz Mech Tanḥ Jalk Midr Gen Gn Ex Lev Num Dt Jos
Jud Sam Kön Jes Jer Ez Hos Mich Ps Prov Hiob Hl Koh Est Dan Neh Theod Romm Hild Ven Gaon Ohg Hg Arch BJ Abulw WB RDK
Onk Maim Rabb Ps ap cod Cod LA Jew Enc lies Hark Cassel Hoffm Anf vorl TBk Bornm Forsk Fft LAA Nr Boiss Vaj Nm Eškol Eškōl""".split())


def visible(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s)


def balanced(s: str) -> bool:
    return all(s.count(f"<{t}>") == s.count(f"</{t}>") for t in ("i", "b", "small", "sup", "sub", "span"))


def propose(text: str) -> list[str]:
    """Cut one paragraph into segments; a cut never falls inside a tag pair or a bracket."""
    cuts = []
    for m in re.finditer(r"(?<= —) | (?=— )|(?<=[.!?:“\])₀-₉0-9⁾}>]) ", text):
        left, right = text[: m.start()], text[m.end():]
        if text[m.start():m.end() + 2] == " — ":
            continue  # the dash stays at the end of its entry
        if not balanced(left):
            continue
        plain = visible(left)
        if plain.count("(") > plain.count(")") and "—" not in plain[-2:]:
            continue
        if plain.endswith(" —"):  # a new catalogue entry, not a dash inside a sentence
            if re.match(r"[„(\[*]?[א-תA-ZÄÖÜŠṢ0-9]", visible(right)) or right.startswith("<i>"):
                cuts.append(m.start())
            continue
        if plain.endswith("[?]"):
            continue
        if not re.search(r"[.!?][“”)\]*]*(?:\^\{\d+\}\))?$", plain):
            continue
        word = re.search(r"([^\s(\[„]+?)\.$", plain)
        if word and (word.group(1) in ABBR or re.fullmatch(r"[\d₀-₉ᵃᵇᶜᵈʿ]+|[IVXL]+|[A-ZÄÖÜ]", word.group(1))):
            continue
        if not re.match(r"[„(\[]?[A-ZÄÖÜŠṢ]", visible(right)):
            continue
        cuts.append(m.start())
    out, pos = [], 0
    for c in cuts + [len(text)]:
        seg = text[pos:c].strip()
        if seg:
            out.append(seg)
        pos = c
    return out


def rows_of(data: dict) -> list[dict]:
    rows = []
    for n, b in enumerate(data["main"], 1):
        kind = b["type"]
        if re.fullmatch(r"<b>.*?</b>(\s*\[p\. \d+\])?(\^\{\d+\}\))*", b["text"].strip()):
            kind = "heading"  # a heading with a note mark, which the extractor takes for a paragraph
        for seg in ([b["text"].strip()] if kind == "heading" else propose(b["text"])):
            rows.append({"para": n, "type": kind, "de": seg, "en": ""})
    return rows


def piece_files(slug: str) -> list[Path]:
    return sorted((p for p in PIECES.glob(f"{slug}.*.json") if p.name.split(".")[-2].isdigit()), key=lambda p: int(p.name.split(".")[-2]))


def dump(rows: list[dict], path: Path) -> None:
    path.write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n", encoding="utf-8")


CORRECTIONS = X.ROOT / "data" / "german-corrections.json"
# the first page of a section that begins in the middle of a page: Itkin's text has no page mark there (read on the scans)
START_PAGE = {1: "V", 4: 47, 14: 290, 15: 290, 16: 298, 20: 321, 25: 337, 26: 337, 63: 279, 65: 283, 70: 301}

# a section that is too long for one page of the site: number of the part -> (section, first paragraph, last paragraph).
# The part has its own number everywhere (corrections, de.json, SECTION_WORDS), and its paragraphs count from 1.
PARTS = {501: (5, 1, 180), 502: (5, 181, 370), 503: (5, 371, 491), 504: (5, 492, 648), 505: (5, 649, 1163),
         1101: (11, 1, 212), 1102: (11, 213, 390),
         2901: (29, 1, 336), 2902: (29, 337, 498), 2903: (29, 499, 749), 3301: (33, 1, 419), 3302: (33, 420, 601),
         4801: (48, 1, 283), 4802: (48, 284, 434), 4803: (48, 435, 572), 4804: (48, 573, 672), 4805: (48, 673, 781),
         4806: (48, 782, 965), 4807: (48, 966, 1055),
         5201: (52, 1, 199), 5202: (52, 200, 295),
         5401: (54, 1, 110), 5402: (54, 111, 212), 5403: (54, 213, 282), 5404: (54, 283, 523), 5405: (54, 524, 588), 5406: (54, 589, 704),
         7101: (71, 1, 108), 7102: (71, 109, 197), 7103: (71, 198, 322), 7104: (71, 323, 388),
         7301: (73, 1, 100), 7302: (73, 101, 169), 7303: (73, 170, 258), 7304: (73, 259, 356), 7305: (73, 357, 469), 7306: (73, 470, 608), 7307: (73, 609, 689), 7308: (73, 690, 778), 7309: (73, 779, 1076),
         8001: (80, 1, 107), 8002: (80, 108, 200), 8003: (80, 201, 259),
         8701: (87, 1, 104), 8702: (87, 105, 150), 8703: (87, 151, 254),
         9101: (91, 1, 105), 9102: (91, 106, 139), 9103: (91, 140, 203), 9104: (91, 204, 334),
         9105: (91, 335, 389), 9106: (91, 390, 511), 9107: (91, 512, 654), 9108: (91, 655, 733), 9109: (91, 734, 789), 9110: (91, 790, 888),
         9201: (92, 1, 42), 9202: (92, 43, 80), 9301: (93, 1, 74), 9302: (93, 75, 124), 9303: (93, 125, 179), 9304: (93, 180, 248),
         9801: (98, 1, 98), 9802: (98, 99, 180), 9803: (98, 181, 239),
         10501: (105, 1, 87), 10502: (105, 88, 173), 10503: (105, 174, 260), 10504: (105, 261, 429)}
MARK = re.compile(r"(?:\*{1,3}|†{1,2}|\^\{\d{1,2}\})\)")


# note marks of Itkin's text that are not in the print (seen on the scans): section -> (paragraph, text, right text).
# A star that belongs to a page number stays, with a word joiner behind it, so that it does not count as a mark.
FALSE_MARKS = {21: [(24, "wurde.†)", "wurde.")],  # a dagger at the foot of the page belongs to the note, not to the text
               22: [(2, "*)", "*\u2060)")],  # stars of the plants that grow in Palestine
               29: [(159, "(</i>ʿanbarīje*)", "(</i>ʿanbarīje)"), (604, "ist†)", "ist")],
               30: [(49, "berichtet:†)", "berichtet:")],
               33: [(415, "28*)", "28*\u2060)")],
               41: [(31, "anzuschließen.†)", "anzuschließen.")],
               62: [(67, "Wenn Myrte^{2})", "Wenn Myrte")],  # p. 270
               71: [(132, "d*)", "d*\u2060)")],  # d* is a place in the list of sources, p. 322
               73: [(256, "unten^{1)}", "unten^{2})"), (258, "mißlich^{2)}", "mißlich^{3})"), (261, "mehreren^{2})^{3})", "mehreren")],  # p. 419; 1) is the addendum
               # vol. III: a star that stands twice for one note is the number of that note; 73* is a page of Guigues
               85: [(6, "παρωνυχία**)", "παρωνυχία³)"), (6, "πέπλις**)", "πέπλις³)"), (6, "τηλέφιον**)", "τηλέφιον³)")],
               87: [(146, "<i>nār</i>**)", "<i>nār</i>¹⁴)")],
               88: [(102, "*)", "¹⁴)")],
               89: [(8, "73*)", "73*\u2060)")],
               105: [(150, "171).^{2})", "171).")]}  # p. 443
RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹"


def source_numbers(data: dict, num: int) -> dict:
    """Löw numbers the sources of a word (¹ ... — ² ...) and refers to them with raised numbers (שום ⁷·¹²). In some sections
    Itkin's text makes a footnote of each such reference, with the sources as its text. Here the numbers of the print come back
    and these footnotes go out (seen on p. 508)."""
    for para, wrong, right in FALSE_MARKS.get(num, []):
        b = data["main"][para - 1]
        if b["text"].count(wrong) != (7 if num == 22 else 1):
            raise SystemExit(f"section {num}, paragraph {para}: {wrong!r} stands there {b['text'].count(wrong)} times")
        b["text"] = b["text"].replace(wrong, right)
    count = sum(len(MARK.findall(b["text"])) for b in data["main"])
    if count != len(data["notes"]):
        raise SystemExit(f"section {num}: {count} note marks, but {len(data['notes'])} notes")
    notes, keep = iter(data["notes"]), []

    def one(m: re.Match) -> str:
        note = next(notes)
        plain = visible(note["text"])
        if not re.match(f"[{RAISED}]", plain):
            keep.append(note)
            return m.group(0)
        if not m.group(0).startswith("^"):
            raise SystemExit(f"section {num}: the note {plain[:40]!r} has the mark {m.group(0)}")
        return "·".join(re.findall(f"(?:^|— ?)([{RAISED}]+)", plain))

    for b in data["main"]:
        b["text"] = MARK.sub(one, b["text"])
    return {**data, "notes": keep}


def part_of(data: dict, num: int, lo: int, hi: int) -> dict:
    """The paragraphs lo to hi of a section, with the notes whose marks stand in them (the notes are in the order of their marks)."""
    counts = [len(MARK.findall(b["text"])) for b in data["main"]]
    if sum(counts) != len(data["notes"]):
        raise SystemExit(f"section {num // 100}: {sum(counts)} note marks, but {len(data['notes'])} notes")
    first = sum(counts[:lo - 1])
    opens = PAGE.search(data["main"][lo - 1]["text"]) if data["main"][lo - 1]["type"] == "heading" else None
    if opens:  # the heading opens on a new page: its mark stands behind it
        data["main"][lo - 1]["page"] = int(opens.group(1))
    return {**data, "main": data["main"][lo - 1:hi], "notes": data["notes"][first:first + sum(counts[lo - 1:hi])],
            "meta": {**data["meta"], "section": num}}


def plain_pe(text: str) -> str:
    """Itkin's text has a dot in some letters pe of words without vowels (\u05e6\u05dc\u05e3\u05bc); the print has none (seen on pp. 73, 158, 159, 341, 398)."""
    return re.sub(r"[\u05d0-\u05ea\u05bc]*[\u05e3\u05e4]\u05bc[\u05d0-\u05ea\u05bc]*(?![\u05b0-\u05c7])",
                  lambda m: m.group(0) if m.start() and "\u05b0" <= text[m.start() - 1] <= "\u05c7"
                  else re.sub("([\u05e3\u05e4])\u05bc", r"\1", m.group(0)), text)


def corpus_section(num: int, corrected: bool = True) -> dict:
    """One section of Itkin's text, with our letter corrections (data/german-corrections.json: section number ->
    [{"para" or "note", "from", "to", "why"}]; "from" must stand exactly once in the paragraph, or "all": true; {"drop_notes": [3, 4]} takes out
    footnotes that are none; {"drop_paras": [157]} takes out the last paragraphs, when they belong to the next part)."""
    corpus = json.loads(X.corpus_path().read_text(encoding="utf-8"))
    whole, *span = PARTS.get(num, (num,))
    data = X.extract_section(next(s for s in corpus["sections"] if s["section"] == whole), START_PAGE.get(whole))
    if 20 < whole < 115:
        data = source_numbers(data, whole)
    if span:
        data = part_of(data, num, *span)
    for b in data["main"] + data["notes"]:
        b["text"] = plain_pe(b["text"])
    if corrected and CORRECTIONS.exists():
        for c in json.loads(CORRECTIONS.read_text(encoding="utf-8")).get(str(num), []):
            if "drop_notes" in c:  # raised numbers of Löw that Itkin's text took for footnotes; always the last line
                data["notes"] = [x for i, x in enumerate(data["notes"], 1) if i not in c["drop_notes"]]
                continue
            if "drop_paras" in c:  # the heading of the next part of the book, at the end of a section
                data["main"] = [x for i, x in enumerate(data["main"], 1) if i not in c["drop_paras"]]
                continue
            block = data["main"][c["para"] - 1] if "para" in c else data["notes"][c["note"] - 1]
            if block["text"].count(c["from"]) != 1 and not (c.get("all") and c["from"] in block["text"]):
                raise SystemExit(f"german-corrections.json, section {num}: {c['from']!r} stands "
                                 f"{block['text'].count(c['from'])} times in {'para' if 'para' in c else 'note'} {c.get('para', c.get('note'))}")
            block["text"] = block["text"].replace(c["from"], c["to"])
    return data


def split(num: int, slug: str, cuts: list[int]) -> None:
    data = corpus_section(num)
    PIECES.mkdir(parents=True, exist_ok=True)
    rows = rows_of(data)
    bounds = [0, *cuts, len(data["main"])]
    for k, (lo, hi) in enumerate(zip(bounds, bounds[1:]), 1):
        part = [r for r in rows if lo < r["para"] <= hi]
        if k == len(bounds) - 1:
            part += [{"note": n, "de": x["text"], "en": ""} for n, x in enumerate(data["notes"], 1)]
        path = PIECES / f"{slug}.{k}.json"
        dump(part, path)
        print(path.relative_to(X.ROOT), len(part), "rows,", sum(len(r["de"]) for r in part), "characters")


def build(num: int, slug: str) -> None:
    data = corpus_section(num)
    rows = [r for f in piece_files(slug) for r in json.loads(f.read_text(encoding="utf-8"))]
    de_main, en_main = [], []
    for n, b in enumerate(data["main"], 1):
        page = b["page"]
        for r in (r for r in rows if r.get("para") == n):
            lead = re.match(r"\s*" + PAGE.pattern, r["de"])
            if lead:
                page = int(lead.group(1))
            head = {"type": r["type"], "marker": "", "page": page, "para": n}
            de_main.append({**head, "text": r["de"].strip()})
            en_main.append({**head, "text": r["en"].strip()})
            marks = PAGE.findall(r["de"])
            page = int(marks[-1]) if marks else page
    notes = {r["note"]: r["en"].strip() for r in rows if "note" in r}
    out = X.ENTRIES_DIR / slug
    out.mkdir(parents=True, exist_ok=True)
    extra_path = PIECES / f"{slug}.notes.json"  # translator's notes and warnings of the whole chapter
    old = json.loads((out / "en.json").read_text(encoding="utf-8")) if (out / "en.json").exists() else {}
    extra = json.loads(extra_path.read_text(encoding="utf-8")) if extra_path.exists() else old
    meta = {**data["meta"], "layout": "paragraphs = Löw's paragraphs (Itkin's paragraph and <br> breaks, not checked on the scans); "
                                      "segments = aligned sentence pairs"}
    de = {"main": de_main, "notes": data["notes"], "abbrevs": data["abbrevs"], "meta": meta}
    en = {"main": en_main, "notes": [{**x, "text": notes[i]} for i, x in enumerate(data["notes"], 1)],
          "warnings": extra.get("warnings", []), "trans_notes": extra.get("trans_notes", []),
          "meta": {**meta, "rules": "v7", "translator": "English translation by Claude (Anthropic); a second Claude instance compared each piece with the German"}}
    for name, d in (("de.json", de), ("en.json", en)):
        (out / name).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{slug}: {len(de_main)} pairs, {len(data['notes'])} notes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["split", "build"])
    ap.add_argument("spec", help="section:slug")
    ap.add_argument("--cuts", default="", help="last paragraph of each piece but the last, e.g. 60,115")
    a = ap.parse_args()
    sec, name = a.spec.split(":", 1)
    if a.command == "split":
        split(int(sec), name, [int(c) for c in a.cuts.split(",") if c])
    else:
        build(int(sec), name)
