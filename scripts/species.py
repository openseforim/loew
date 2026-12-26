"""Species links and the page of plant names.

data/species.json: name as printed -> [full name, link]. The link is Wikispecies, or World Flora Online where Wikispecies has no page
for the name; it always goes to a page for Löw's own name (which leads to the name used today), never to a name guessed by a script.
data/short-names.json: chapter -> {"A. acaulis": "Alcea acaulis"}: the full name where Löw shortens the genus. Made by a script: Löw names the
genus in the same chapter, and the plant list of World Flora Online has the species in it; doubtful cases are left out.
data/genera.json: genus -> [genus, link], for a genus that stands alone (Alcea); only genera with a plant page in Wikispecies. Left out by hand:
words that are something else in Löw's text (Nardus is nard, Aulax a gall wasp). A capital species name ("— Murex L.", "var. Limon") gets no link.
data/english-names.json: Latin name -> English name, for the page of plant names only; our addition, not Löw's.
data/plant-names.json: the Hebrew, Aramaic, Syriac and Arabic names beside the Latin ones (scripts/plant_names.py).
link() works on a finished page: the first place of each name in its English gets an id and, where there is one, the link.
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_CELL = re.compile(r'<(p|div) class="en"[^>]*>.*?</\1>', re.S)
_NAME = re.compile(r"<i>((?:\d+\. ?)?([A-Z][a-zë]{2,}|[A-Z][a-z]{0,3}\.) ([A-Za-zë][a-zë-]{2,})\b[^<]*)</i>")

_GENUS = re.compile(r"<i>([A-Z][a-zë]{2,})</i>")
_PART = re.compile(r"(?:[—–] ?\*?|[A-Z][a-zë]+ \*|\bPrunus|\bvar\.|\bv\.|\bssp\.|\bsubsp\.|\b[a-eα-ε]\.?)\s*$")  # before a word that is only a part of a name


def load() -> dict:
    return {k: v for f in ("species", "genera") for k, v in json.loads((ROOT / "data" / f"{f}.json").read_text(encoding="utf-8")).items()}


def load_short() -> dict:
    return json.loads((ROOT / "data" / "short-names.json").read_text(encoding="utf-8"))


def anchor(name: str) -> str:
    return "sp-" + re.sub(r"[^a-z]+", "-", name.lower().replace("ë", "e"))


def site(url: str) -> str:
    return "Wikispecies" if "wikimedia" in url else "World Flora Online"


def link(page: str, table: dict, short: dict) -> tuple[str, list[str]]:
    """The page with its species links, and the full names found. short: the shortened names of this chapter."""
    found: list[str] = []

    def one(m: re.Match) -> str:
        name = f"{m.group(2)} {m.group(3).lower()}"  # Löw also writes Mespilus Azarolus
        cut = m.group(2).endswith(".")
        rec = table.get(short.get(name, "") if cut else name)
        if not rec or rec[0] in found:
            return m.group(0)
        before = m.string[:m.start()]
        if before.rfind("<a ") > before.rfind("</a>"):  # never a link inside a link
            return m.group(0)
        found.append(rec[0])
        text = m.group(1)
        if rec[1]:
            full = f"{rec[0]} · " if cut else ""
            text = f'<a class="sp" href="{html.escape(rec[1], quote=True)}" title="{full}{site(rec[1])}">{text}</a>'
        return f'<i id="{anchor(rec[0])}">{text}</i>'

    def genus(m: re.Match) -> str:
        rec, before = table.get(m.group(1)), m.string[:m.start()]
        if not rec or rec[0] in found or before.rfind("<a ") > before.rfind("</a>") or before.rfind('<span class="cit">') > before.rfind("</span>"):
            return m.group(0)
        if _PART.search(re.sub(r"<[^>]+>", "", before[-200:])):
            return m.group(0)
        found.append(rec[0])
        return (f'<i id="{anchor(rec[0])}"><a class="sp" href="{html.escape(rec[1], quote=True)}" title="Genus {rec[0]} · {site(rec[1])}">'
                f'{m.group(1)}</a></i>')
    return _CELL.sub(lambda c: _GENUS.sub(genus, _NAME.sub(one, c.group(0))), page), found


LANGS = (("he", "Hebrew", "heb"), ("arc", "Aramaic", "heb"), ("syc", "Syriac", "syc"), ("ar", "Arabic", "ara"))


def load_names() -> dict:
    return json.loads((ROOT / "data" / "plant-names.json").read_text(encoding="utf-8"))


def load_english() -> dict:
    return json.loads((ROOT / "data" / "english-names.json").read_text(encoding="utf-8"))


def names_note() -> str:
    names = load_names()
    n = sum(len(ws) for r in names.values() for ws in r.values())
    return (f"<p>{len(names)} of the plants have Hebrew, Aramaic, Syriac or Arabic names beside them, {n:,} in all. They come from the plant profiles of "
            "Igor Mendel Itkin's digital edition; only a name that stands in our text of Löw's section on the plant is shown. A name here is one that Löw "
            "discusses under the plant, not always one that he accepts for it: read the chapter.</p>\n")


def body(places: dict, table: dict) -> str:
    """places: full name -> [(slug, chapter title), ...]. The list by letter."""
    url = {full: u for full, u in table.values()}
    names_of = load_names()
    english = load_english()
    lost = [n for n in (*names_of, *english) if n not in places]
    if lost:
        raise SystemExit(f"data/plant-names.json or english-names.json: not in the list of Latin names (run scripts/plant_names.py): {lost}")
    letters: dict[str, list[str]] = {}
    for n in sorted(places, key=str.casefold):
        letters.setdefault(n[0], []).append(n)
    out = ['<nav class="letters" aria-label="Letters">'
           + " ".join(f'<a href="#letter-{k}">{k}</a>' for k in letters) + "</nav>"]
    no = 0
    for k, names in letters.items():
        rows = []
        for n in names:
            name = f"<i>{html.escape(n)}</i>"
            if url.get(n):
                name = f'<a href="{html.escape(url[n], quote=True)}" title="{site(url[n])}">{name}</a>'
            ch = "; ".join(f'<a href="{s}.html#{anchor(n)}">{html.escape(t)}</a>' for s, t in places[n])
            own = names_of.get(n, {})
            no += 1
            cls = " ".join(c for c, on in (("nm", own), ("z", len(rows) % 2)) if on)
            cells = "".join(f'<td data-l="{lab}"><span class="ws" dir="rtl">' + ", ".join(f'<bdi class="{c}" lang="{k}" dir="rtl">{html.escape(w)}</bdi>' for w in own[k]) + "</span></td>"
                            if own.get(k) else "<td></td>" for k, lab, c in LANGS)
            rows.append(f'<tr{f' class="{cls}"' if cls else ""}><td class="no">{no}</td><td>{name}</td><td>{html.escape(english.get(n, ""))}</td><td>{ch}</td>{cells}</tr>')
        out.append(f'<h2 id="letter-{k}">{k}</h2><div class="tablewrap"><table class="abbr plants"><thead><tr><th>No.</th><th>Latin name</th><th>English name</th><th>Chapters</th>'
                   + "".join(f"<th>{lab}</th>" for _, lab, _ in LANGS) + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    return "\n".join(out)
