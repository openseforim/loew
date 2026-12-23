"""Test every Sefaria link of the built Volume IV pages against Sefaria's public API.

  python build_site.py                                   # first: the pages in docs/
  python scripts/check_sefaria_links.py                  # every iv-*.html; or name the slugs
  python scripts/check_sefaria_links.py --report out.json iv-06-verba

For each <a class="ref"> it asks: does the place exist (the API gives a Hebrew text for it)? Then, where the sentence
quotes Hebrew-script words, does one of them stand in that text? The words are compared without vowels, the letters
ו and י and one prefix, so "not found" is a line to read, not a proof of a mistake: Löw's word may be from another
citation of the same sentence, from a manuscript, or from the Targum.
Prints the dead links and the links whose words were not found; exit code 1 if a link is dead.
The answers are kept in data/cache/sefaria/ (not in git).
"""

import argparse
import hashlib
import html
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

import requests

ROOT = Path(__file__).resolve().parents[1]
DOCS, CACHE = ROOT / "docs", ROOT / "data" / "cache" / "sefaria"
API = "https://www.sefaria.org/api/v3/texts/{ref}?version=hebrew"
TOKEN = re.compile(r'<span class="s" data-s="(\d+)">|</p>|</li>|<a class="ref" href="https://www\.sefaria\.org/([^"]+)">(.*?)</a>', re.S)
WORD = re.compile(r"[\u05d0-\u05ea]+")
FINALS = str.maketrans("ךםןףץ", "כמנפצ")


def bare(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[\u05be]", " ", s.translate(FINALS))


def key(w: str) -> str:
    return re.sub("[וי]", "", w)


def flat(x) -> str:
    if isinstance(x, list):
        return " ".join(map(flat, x))
    return re.sub(r"<[^>]+>", "", re.sub(r"<i [^>]*>.*?</i>", " ", x or ""))


def fetch(ref: str) -> tuple[str, str]:
    """(state, text): state "ok", "none" (Sefaria has no such place) or "untested" (no usable answer)."""
    path = CACHE / (hashlib.sha1(ref.encode()).hexdigest() + ".json")
    if path.exists():
        return tuple(json.loads(path.read_text(encoding="utf-8")))
    out = ("untested", "")
    for n in range(4):
        try:
            r = requests.get(API.format(ref=ref), timeout=60)
            d = r.json()
        except Exception as e:  # noqa: BLE001 (network: try again, then report)
            out = ("untested", str(e)[:200])
            time.sleep(2 * (n + 1))
            continue
        text = " ".join(flat(v.get("text")) for v in d.get("versions", []))
        if text.strip():
            out = ("ok", text)
        elif r.status_code in (200, 404) or "error" in d and r.status_code < 500 and r.status_code != 429:
            out = ("none", str(d.get("error") or d.get("warnings") or "no Hebrew text")[:300])
        else:
            time.sleep(2 * (n + 1))
            continue
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        break
    return out


def links(slug: str) -> list[dict]:
    """The links of a page, each with the sentence that it stands in (as built, so that nothing can shift)."""
    page = (DOCS / f"{slug}.html").read_text(encoding="utf-8")
    out, start, seg, open_rows = [], 0, None, []
    for m in TOKEN.finditer(page):
        if m.group(2):
            open_rows.append({"slug": slug, "pair": seg, "ref": html.unescape(m.group(2)), "label": re.sub("<[^>]+>", "", m.group(3))})
            continue
        text = html.unescape(re.sub(r"<[^>]+>", "", page[start:m.start()])).strip()
        out += [{**r, "segment": text} for r in open_rows]
        start, seg, open_rows = m.end(), int(m.group(1)) if m.group(1) else None, []
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--report", help="write every link with its result to this JSON file")
    a = ap.parse_args()
    rows = [r for s in (a.slugs or sorted(p.stem for p in DOCS.glob("iv-*.html"))) for r in links(s)]
    refs = sorted({r["ref"] for r in rows})
    with ThreadPoolExecutor(4) as ex:
        got = dict(zip(refs, ex.map(fetch, refs)))
    for r in rows:
        state, text = got[r["ref"]]
        r["state"] = state
        words = [w for w in WORD.findall(bare(r["segment"])) if len(key(w)) > 1]
        have = key(bare(text))
        r["words"] = words
        r["found"] = [w for w in words if key(w) in have or (len(key(w)) > 3 and key(w)[1:] in have)]
        r["result"] = state if state != "ok" else "no word to test" if not words else "word found" if r["found"] else "word not found"
        if r["result"] in ("none", "untested", "word not found"):
            print(f'{r["result"]}: {r["slug"]} sentence {r["pair"]} of its paragraph: {r["label"]} -> {unquote(r["ref"])} | '
                  + r["segment"][:160])
    kinds = ("word found", "word not found", "no word to test", "none", "untested")
    print(f"{len(rows)} links, {len(refs)} places: " + ", ".join(f"{k} {sum(r['result'] == k for r in rows)}" for k in kinds))
    if a.report:
        Path(a.report).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if any(r["state"] == "none" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
