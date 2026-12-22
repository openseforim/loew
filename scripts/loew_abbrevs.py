"""Deterministic first-occurrence abbreviation expander for Löw, *Die Flora der Juden*.

Replaces model-side `[=...]` expansion for unambiguous, recurring scholarly abbreviations
(with an explicit blocklist for ambiguous tokens like `Rh.` in `Traj. ad Rh.` or surnames
that collide across different scholars such as `Kohut`, `Perles`, `Hildesheimer`).

Produces the exact HTML markup expected by `build_site.py`:
  `<abbr title="...">abbr</abbr><span class="exp"> [=...]</span>`
so the existing "Abbreviations inline" toggle works unchanged.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ABBREV_JSON = ROOT / "abbreviations.json"

# Explicit blocklist: never auto-expand these because they are ambiguous, collide with
# unrelated scholars/places, or match single letters/ordinary words.
AMBIGUOUS_BLOCKLIST = {
    "Rh.", "Rh", "Kohut", "Perles", "Hildesheimer", "Sprengel",
    "Brockelmann", "Steinschneider", "Post", "Eig", "BA", "L.", "F.", "T.",
    "p.", "n.", "j", "b", "m", "d.", "u.", "v.", "s.", "a.", "z.",
    "a. O.", "z. St.", "u. a.", "d. h.", "f.", "ff.", "nr.", "Nr.", "Ed.", "ed.",
    "Bd.", "S.", "Z.", "vgl.", "Vgl.", "bzw.", "etc.", "ca.", "Kap.", "Syn.", "TW.", "Targ.",
}

# Curated unambiguous core abbreviations (Eretz Yisrael rule applied).
SAFE_ABBREVS: dict[str, str] = {
    "bh.": "Biblical Hebrew",
    "mh.": "Mishnaic Hebrew",
    "ph.": "Eretz-Yisrael Hebrew (modern)",
    "Ph.": "Eretz-Yisrael Hebrew (modern)",
    "syr.": "Syriac",
    "arab.": "Arabic",
    "aram.": "Aramaic",
    "assyr.": "Assyrian",
    "akkad.": "Akkadian",
    "akk.": "Akkadian",
    "äthiop.": "Ethiopic (Geʿez)",
    "eg.": "Egyptian",
    "gr.": "Greek",
    "griech.": "Greek",
    "lat.": "Latin",
    "pers.": "Persian",
    "türk.": "Turkish",
    "ahd.": "Old High German",
    "nhd.": "New High German",
    "alban.": "Albanian",
    "slav.": "Slavic",
    "franz.": "French",
    "poln.": "Polish",
    "böhm.": "Bohemian (Czech)",
    "jüd.": "Jewish",
    "palmyr.": "Palmyrene",
    "bibl.": "biblical",
    "mišn.": "Mishnaic",
    "talm.": "Talmudic",
    "LA.": "variant reading (Lesart)",
    "sv.": "sub voce (under the entry)",
    "n. pr.": "nomen proprium (proper name)",
    "nom. unit.": "nomen unitatis (individual noun)",
    "Pf.": "Immanuel Löw, Aramäische Pflanzennamen (Leipzig 1881)",
    "ZDPV.": "Zeitschrift des Deutschen Palästina-Vereins",
    "ZDMG": "Zeitschrift der Deutschen Morgenländischen Gesellschaft",
    "OLZ": "Orientalistische Literaturzeitung",
    "MGWJ": "Monatsschrift für Geschichte und Wissenschaft des Judentums",
    "JAOS": "Journal of the American Oriental Society",
    "REJ": "Revue des études juives",
    "JQR": "Jewish Quarterly Review",
    "ZfS": "Zeitschrift für Semitistik und verwandte Gebiete",
    "ZfHB": "Zeitschrift für hebräische Bibliographie",
    "RSbG": "Religionsgeschichtliche Skizzen / Sitzungsberichte",
    "PSm": "R. Payne Smith, Thesaurus Syriacus",
    "BB.": "Bar Bahlūl, Lexicon syriacum",
    "B. r.": "Bereshit Rabbah",
    "V. r.": "Vayikra Rabbah",
    "Bem. r.": "Bamidbar Rabbah",
    "Pes. r.": "Pesikta Rabbati",
    "RMbN": "Naḥmanides (R. Moses ben Naḥman)",
    "RDK.": "R. David Kimḥi (Radak)",
    "Ffter": "Frankfurter",
}

HTML_ABBR_SPECIAL = {
    "G<sup>16</sup>": "Gesenius–Buhl, Hebräisches und aramäisches Handwörterbuch, 16th ed.",
}


def _load_safe_table() -> dict[str, str]:
    table = dict(SAFE_ABBREVS)
    if ABBREV_JSON.exists():
        data = json.loads(ABBREV_JSON.read_text(encoding="utf-8"))
        for k, v in data.get("items", {}).items():
            if k in AMBIGUOUS_BLOCKLIST or k in table:
                continue
            exp = (v.get("expansion") or "").strip()
            if not exp or v.get("basis") == "unknown":
                continue
            # Only auto-add dotted/multi-letter abbreviations from abbreviations.json
            if len(k) >= 3 and (k.endswith(".") or " " in k):
                if v.get("kind") == "general":
                    table[k] = exp.replace("Palestine", "Eretz Yisrael").replace("Palestinian", "Eretz-Yisrael")
    return table


_TABLE = _load_safe_table()
_KEYS_SORTED = sorted(_TABLE.keys(), key=len, reverse=True)
_ABBR_RE = re.compile(
    r"(?<![A-Za-zÀ-žĀ-ž])("
    + "|".join(re.escape(k) for k in _KEYS_SORTED)
    + r")(?![A-Za-zÀ-žĀ-ž])"
)
_EXISTING_ABBR_RE = re.compile(r"<abbr\b[^>]*>(.*?)</abbr>", re.DOTALL)
_SKIP_CHUNKS_RE = re.compile(
    r'(<abbr\b.*?</abbr>(?:<span class="exp">.*?</span>)?|<a\b.*?</a>|<span class="exp">.*?</span>|<span class="nl"[^>]*>.*?</span>)',
    re.DOTALL,
)


def _norm_key(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s).strip()


def expand_html(html_text: str, seen: set[str]) -> str:
    """Expand the first unexpanded occurrence of each unambiguous abbreviation in `html_text`.

    Updates `seen` in place across a document so each abbreviation is expanded only once.
    Pre-existing `<abbr>...</abbr>` tags are recorded in `seen` and never double-expanded.
    """
    # 1. Record already-expanded abbreviations so we never repeat them
    for m in _EXISTING_ABBR_RE.finditer(html_text):
        raw_inner = m.group(1)
        seen.add(raw_inner)
        nk = _norm_key(raw_inner)
        seen.add(nk)
        seen.add(nk.rstrip("."))

    # 2. Split out protected elements (existing <abbr>, <a>, .exp, .nl)
    chunks = _SKIP_CHUNKS_RE.split(html_text)
    out: list[str] = []
    for ch in chunks:
        if ch.startswith(("<abbr", "<a", '<span class="exp"', '<span class="nl"')):
            out.append(ch)
            continue

        # Handle special HTML-containing abbreviations first (e.g. G<sup>16</sup>)
        for sp_key, sp_exp in HTML_ABBR_SPECIAL.items():
            if sp_key in ch and sp_key not in seen and _norm_key(sp_key) not in seen:
                esc_exp = html.escape(sp_exp, quote=True)
                repl = f'<abbr title="{esc_exp}">{sp_key}</abbr><span class="exp"> [={sp_exp}]</span>'
                ch = ch.replace(sp_key, repl, 1)
                seen.add(sp_key)
                seen.add(_norm_key(sp_key))

        # Re-split so we don't touch inside newly inserted <abbr> or other HTML tags
        subparts = re.split(
            r'(<abbr\b.*?</abbr>(?:<span class="exp">.*?</span>)?|<[^>]+>)',
            ch,
            flags=re.DOTALL,
        )
        new_sub: list[str] = []
        for sp in subparts:
            if sp.startswith("<"):
                new_sub.append(sp)
                continue

            def _rep(m: re.Match) -> str:
                tok = m.group(1)
                if tok in seen or tok.rstrip(".") in seen or tok in AMBIGUOUS_BLOCKLIST:
                    return tok
                exp = _TABLE[tok]
                seen.add(tok)
                seen.add(tok.rstrip("."))
                esc_exp = html.escape(exp, quote=True)
                return f'<abbr title="{esc_exp}">{tok}</abbr><span class="exp"> [={html.escape(exp, quote=False)}]</span>'

            new_sub.append(_ABBR_RE.sub(_rep, sp))
        out.append("".join(new_sub))

    return "".join(out)
