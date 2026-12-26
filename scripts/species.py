"""Species links and the page of plant names.

data/species.json: name as printed -> [full name, link]. The link is Wikispecies, or World Flora Online where Wikispecies has no page
for the name; it always goes to a page for Löw's own name (which leads to the name used today), never to a name guessed by a script.
link() works on a finished page: the first place of each name in its English gets an id and, where there is one, the link.
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_CELL = re.compile(r'<(p|div) class="en"[^>]*>.*?</\1>', re.S)
_NAME = re.compile(r"<i>((?:\d+\. ?)?([A-Z][a-zë]{2,}) ([A-Za-zë][a-zë-]{2,})\b[^<]*)</i>")


def load() -> dict:
    return json.loads((ROOT / "data" / "species.json").read_text(encoding="utf-8"))


def anchor(name: str) -> str:
    return "sp-" + re.sub(r"[^a-z]+", "-", name.lower().replace("ë", "e"))


def site(url: str) -> str:
    return "Wikispecies" if "wikimedia" in url else "World Flora Online"


def link(page: str, table: dict) -> tuple[str, list[str]]:
    """The page with its species links, and the full names found."""
    found: list[str] = []

    def one(m: re.Match) -> str:
        rec = table.get(f"{m.group(2)} {m.group(3).lower()}")  # Löw also writes Mespilus Azarolus
        if not rec or rec[0] in found:
            return m.group(0)
        before = m.string[:m.start()]
        if before.rfind("<a ") > before.rfind("</a>"):  # never a link inside a link
            return m.group(0)
        found.append(rec[0])
        text = m.group(1)
        if rec[1]:
            text = f'<a class="sp" href="{html.escape(rec[1], quote=True)}" title="{site(rec[1])}">{text}</a>'
        return f'<i id="{anchor(rec[0])}">{text}</i>'
    return _CELL.sub(lambda c: _NAME.sub(one, c.group(0)), page), found


def body(places: dict, table: dict) -> str:
    """places: full name -> [(slug, chapter title), ...]. The list by letter."""
    url = {full: u for full, u in table.values()}
    letters: dict[str, list[str]] = {}
    for n in sorted(places, key=str.casefold):
        letters.setdefault(n[0], []).append(n)
    out = ['<nav class="letters" aria-label="Letters">'
           + " ".join(f'<a href="#letter-{k}">{k}</a>' for k in letters) + "</nav>"]
    for k, names in letters.items():
        rows = []
        for n in names:
            name = f"<i>{html.escape(n)}</i>"
            if url.get(n):
                name = f'<a href="{html.escape(url[n], quote=True)}" title="{site(url[n])}">{name}</a>'
            ch = "; ".join(f'<a href="{s}.html#{anchor(n)}">{html.escape(t)}</a>' for s, t in places[n])
            rows.append(f"<tr><td>{name}</td><td>{ch}</td></tr>")
        out.append(f'<h2 id="letter-{k}">{k}</h2><div class="tablewrap"><table class="abbr plants"><thead><tr><th>Latin name</th>'
                   f'<th>Chapters</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    return "\n".join(out)
