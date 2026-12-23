"""Verified Sefaria citation linker for Immanuel Löw's *Die Flora der Juden*.

Extends `oskit.cite` to link Löw's concise scholarly citation style (comma-separated
Bible/Mishnah references, `B. r.` / `V. r.` / `Bem. r.`, `j Ber. 9, 14<sup>a</sup>`,
`T Švi. 7`, Bavli `Ḥul. 139<sup>b</sup>`, etc.) while checking EVERY target against
the local Sefaria corpus (`corpora/sefaria/` via `oskit.paths.corpus()`).

Never modifies text inside existing `<a ...>...</a>`, `<abbr ...>...</abbr>`,
`<span class="exp">...</span>`, or HTML tags.

CLI summary across `data/entries/*/en.json`:
  py -3.13 scripts/loew_cite.py
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote

from oskit import cite as os_cite
from oskit import paths

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
_RAW_CORPUS = paths.corpus()
CORPUS = _RAW_CORPUS if (_RAW_CORPUS / "Tanakh").exists() else _RAW_CORPUS / "sefaria"
_TANAKH_CACHE: dict[str, list | None] = {}

SKIPPED: list[str] = []
LINKED_COUNT = 0

BIBLE_MAP = {
    "Gen.": "Genesis", "Gen": "Genesis",
    "Exod.": "Exodus", "Exod": "Exodus", "Ex.": "Exodus",
    "Lev.": "Leviticus", "Lev": "Leviticus",
    "Num.": "Numbers", "Num": "Numbers",
    "Deut.": "Deuteronomy", "Deut": "Deuteronomy",
    "Josh.": "Joshua", "Josh": "Joshua",
    "Judg.": "Judges", "Judg": "Judges",
    "Ruth": "Ruth",
    "1 Sam.": "I Samuel", "1 Sam": "I Samuel",
    "2 Sam.": "II Samuel", "2 Sam": "II Samuel",
    "1 Kgs.": "I Kings", "1 Kgs": "I Kings", "1 K.": "I Kings",
    "2 Kgs.": "II Kings", "2 Kgs": "II Kings", "2 K.": "II Kings",
    "Isa.": "Isaiah", "Isa": "Isaiah",
    "Jer.": "Jeremiah", "Jer": "Jeremiah",
    "Ezek.": "Ezekiel", "Ezek": "Ezekiel",
    "Hos.": "Hosea", "Hos": "Hosea",
    "Joel": "Joel", "Amos": "Amos",
    "Obad.": "Obadiah", "Obad": "Obadiah",
    "Jonah": "Jonah", "Mic.": "Micah", "Mic": "Micah",
    "Nah.": "Nahum", "Nah": "Nahum",
    "Hab.": "Habakkuk", "Hab": "Habakkuk",
    "Zeph.": "Zephaniah", "Zeph": "Zephaniah",
    "Hag.": "Haggai", "Hag": "Haggai",
    "Zech.": "Zechariah", "Zech": "Zechariah",
    "Mal.": "Malachi", "Mal": "Malachi",
    "Ps.": "Psalms", "Ps": "Psalms",
    "Prov.": "Proverbs", "Prov": "Proverbs",
    "Job": "Job",
    "Song": "Song of Songs", "Cant.": "Song of Songs",
    "Lam.": "Lamentations", "Lam": "Lamentations",
    "Eccl.": "Ecclesiastes", "Eccl": "Ecclesiastes", "Qoh.": "Ecclesiastes",
    "Esth.": "Esther", "Esth": "Esther",
    "Dan.": "Daniel", "Dan": "Daniel",
    "Ezra": "Ezra", "Neh.": "Nehemiah", "Neh": "Nehemiah",
    "1 Chr.": "I Chronicles", "1 Chr": "I Chronicles",
    "2 Chr.": "II Chronicles", "2 Chr": "II Chronicles",
}

RABBAH_MAP = {
    "B. r.": "Bereshit Rabbah",
    "Š. r.": "Shemot Rabbah",
    "V. r.": "Vayikra Rabbah",
    "Bem. r.": "Bamidbar Rabbah",
    "Deb. r.": "Devarim Rabbah",
    "Echa r.": "Eikhah Rabbah",
    "Koh. r.": "Kohelet Rabbah",
    "Šir r.": "Shir HaShirim Rabbah",
    "Ruth r.": "Ruth Rabbah",
    "Esth. r.": "Esther Rabbah",
}

# Löw's short tractate abbreviations -> Sefaria tractate name
TRACT_MAP = {
    "Ber": "Berakhot", "Pea": "Peah", "Dem": "Demai", "Kil": "Kilayim",
    "Švi": "Sheviit", "Shev": "Sheviit", "Ter": "Terumot", "Maas": "Maasrot",
    "Ms": "Maaser Sheni", "Ḥal": "Challah", "Ḥalla": "Challah", "Halla": "Challah",
    "Orla": "Orlah", "Bik": "Bikkurim", "Bikk": "Bikkurim",
    "Sabb": "Shabbat", "Shab": "Shabbat", "Er": "Eruvin", "Pes": "Pesachim",
    "Šek": "Shekalim", "Shek": "Shekalim", "Joma": "Yoma", "Yoma": "Yoma",
    "Suk": "Sukkah", "Sukk": "Sukkah", "Beza": "Beitzah", "Beẓa": "Beitzah",
    "Rh": "Rosh Hashanah", "Taan": "Taanit", "Meg": "Megillah",
    "Mk": "Moed Katan", "Ḥag": "Chagigah", "Hag": "Chagigah",
    "Jeb": "Yevamot", "Yev": "Yevamot", "Ket": "Ketubot", "Ned": "Nedarim",
    "Naz": "Nazir", "Sota": "Sotah", "Git": "Gittin", "Gitt": "Gittin",
    "Kid": "Kiddushin", "Kidd": "Kiddushin",
    "Bk": "Bava Kamma", "Bm": "Bava Metzia", "Bb": "Bava Batra",
    "Sanh": "Sanhedrin", "Mak": "Makkot", "Švu": "Shevuot", "Ed": "Eduyot",
    "Az": "Avodah Zarah", "Ab": "Pirkei Avot", "Abot": "Pirkei Avot", "Avot": "Pirkei Avot",
    "Hor": "Horayot", "Zeb": "Zevachim", "Men": "Menachot", "Ḥul": "Chullin",
    "Bek": "Bekhorot", "Ar": "Arakhin", "Tem": "Temurah", "Ker": "Keritot",
    "Meila": "Meilah", "Tam": "Tamid", "Mid": "Middot", "Kel": "Kelim",
    "Ohol": "Oholot", "Neg": "Negaim", "Para": "Parah", "Toh": "Tahorot",
    "Mikw": "Mikvaot", "Nid": "Niddah", "Machš": "Makhshirin",
    "Zab": "Zavim", "Ty": "Tevul Yom", "Jad": "Yadayim", "Ukz": "Oktzin",
}


def _alt(keys: list[str] | set[str]) -> str:
    return "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))


def _tanakh_text(book: str) -> list | None:
    if book not in _TANAKH_CACHE:
        f = CORPUS / "Tanakh" / f"{book}.json"
        _TANAKH_CACHE[book] = json.loads(f.read_text(encoding="utf-8"))["text"] if f.exists() else None
    return _TANAKH_CACHE[book]


def _ok_bible(book: str, ch: int, vs: int | None = None) -> bool:
    if not CORPUS.exists():
        return True
    tx = _tanakh_text(book)
    if not tx or not 1 <= ch <= len(tx) or not tx[ch - 1]:
        return False
    return vs is None or (1 <= vs <= len(tx[ch - 1]) and bool(tx[ch - 1][vs - 1]))


def _a(sefaria_ref: str, label: str) -> str:
    global LINKED_COUNT
    LINKED_COUNT += 1
    url = "https://www.sefaria.org/" + quote(sefaria_ref.replace(" ", "_"), safe="._-:")
    return f'<a class="ref" href="{html.escape(url, quote=True)}">{label}</a>'


def _skip(label: str, reason: str) -> str:
    SKIPPED.append(f"{label} ({reason})")
    return label


# Single combined regex matching Löw's concise scholarly forms;
# keeps <sup>a</sup>/<sup>b</sup> inside the match for Bavli/Yerushalmi folios.
PAT = re.compile(
    rf"(?<![A-Za-z0-9])(?:"
    rf"(?P<rab>{_alt(list(RABBAH_MAP))})\s+(?P<rc>\d+)(?:\s*[,:]\s*(?P<rp>\d+))?"
    rf"|(?P<jt>j)\s*(?P<jtr>{_alt(list(TRACT_MAP))})\.?\s+(?P<jc>\d+)(?=\s*[,.\s;\)\]]|$)"
    rf"|(?P<tos>T)\s+(?P<ttr>{_alt(list(TRACT_MAP))})\.?\s+(?P<tc>\d+)(?=\s*[,.\s;\)\]]|$)"
    rf"|(?P<book>{_alt(list(BIBLE_MAP))})\s+(?P<bc>\d+)\s*[,:]\s*(?P<bv>\d+)"
    rf"|(?P<btr>{_alt(list(TRACT_MAP))})\.?\s+(?P<bf>\d+)(?:<sup>(?P<bs1>[ab])</sup>|(?P<bs2>[ab]))(?![A-Za-z])"
    rf"|(?P<mtr>{_alt(list(TRACT_MAP))})\.?\s+(?P<mc>\d+)\s*,\s*(?P<mm>\d+)(?![A-Za-z\d])"
    rf")"
)

# Split out protected HTML elements so links are never nested inside links,
# abbreviation tooltips, or raw tags. Note: we leave bare <sup>[ab]</sup> inline
# so Bavli folio patterns match across it.
PROTECT_RE = re.compile(
    r'(<a\b.*?</a>|<abbr\b.*?</abbr>|<span class="exp">.*?</span>|<(?!/sup>|sup>[ab]</sup>)[^>]+>)',
    re.DOTALL,
)


def _sub(m: re.Match) -> str:
    g = m.group
    if g("rab"):
        title = RABBAH_MAP[g("rab")]
        loc = f"{g('rc')}:{g('rp')}" if g("rp") else g("rc")
        ref = os_cite.midrash_ref(title, loc)
        return _a(ref, m.group(0)) if ref else _skip(m.group(0), f"{title} {loc}")
    if g("jt"):
        t = TRACT_MAP[g("jtr")]
        ch = int(g("jc"))
        if os_cite.ok_chapter("Jerusalem Talmud ", t, ch):
            return _a(f"Jerusalem Talmud {t}.{ch}", m.group(0))
        return _skip(m.group(0), f"Jerusalem Talmud {t} {ch}")
    if g("tos"):
        t = TRACT_MAP[g("ttr")]
        ch = int(g("tc"))
        if os_cite.ok_chapter("Tosefta ", t, ch):
            return _a(f"Tosefta {t}.{ch}", m.group(0))
        return _skip(m.group(0), f"Tosefta {t} {ch}")
    if g("book"):
        book = BIBLE_MAP[g("book")]
        ch, vs = int(g("bc")), int(g("bv"))
        if _ok_bible(book, ch, vs):
            return _a(f"{book}.{ch}.{vs}", m.group(0))
        return _skip(m.group(0), f"{book} {ch}:{vs}")
    if g("btr"):
        t = TRACT_MAP[g("btr")]
        side = g("bs1") or g("bs2")
        bref = os_cite.bavli_ref(t, f"{g('bf')}{side}")
        return _a(f"{t}.{bref}", m.group(0)) if bref else _skip(m.group(0), f"{t} {g('bf')}{side}")
    t = TRACT_MAP[g("mtr")]
    ch, mm = int(g("mc")), int(g("mm"))
    pre = "" if t == "Pirkei Avot" else "Mishnah "
    work = "Mishnah "
    if os_cite.ok_chapter(work, t, ch, mm):
        return _a(f"{pre}{t}.{ch}.{mm}", m.group(0))
    return _skip(m.group(0), f"{pre}{t} {ch}:{mm}")


def link(html_text: str) -> str:
    """Wrap verified Löw-style and full-form citations in Sefaria `a.ref` links."""
    # First handle Löw's short forms on unprotected chunks (keeping <sup>[ab]</sup> intact)
    chunks = re.split(
        r'(<a\b.*?</a>|<abbr\b.*?</abbr>|<span class="exp">.*?</span>|<span class="nl"[^>]*>.*?</span>)',
        html_text,
        flags=re.DOTALL,
    )
    out = []
    for ch in chunks:
        if ch.startswith(("<a", "<abbr", '<span class="exp"', '<span class="nl"')):
            out.append(ch)
        else:
            # Also split on tags other than <sup> / </sup>
            subparts = re.split(r"(<(?!/sup>|sup>[ab]</sup>)[^>]+>)", ch)
            for sp in subparts:
                if sp.startswith("<") and not sp.startswith(("<sup>a</sup>", "<sup>b</sup>")):
                    out.append(sp)
                else:
                    out.append(PAT.sub(_sub, sp))
    res = "".join(out)
    # Second pass: oskit.cite for any full-name citations not yet linked
    res = os_cite.link(res)
    res = res.replace("/Tosefta_Oktzin.", "/Tosefta_Oktsin.")  # Sefaria's spelling (the Mishnah there is Oktzin)
    # "4 Ezra 9:21", "3 Ezra 6:30" are apocryphal books, not the biblical Ezra
    return re.sub(r'(?<![\d:.])([1-4]|I{1,3}|IV) <a class="ref" href="[^"]*/Ezra\.[^"]*">(.*?)</a>', r"\1 \2", res)


def main() -> None:
    global LINKED_COUNT
    base = ROOT / "data" / "entries"
    total_linked = 0
    for slug in sorted(p.name for p in base.iterdir() if p.is_dir() and (p / "en.json").exists()):
        LINKED_COUNT = 0
        before_skip = len(SKIPPED)
        d = json.loads((base / slug / "en.json").read_text(encoding="utf-8"))
        for grp in ("main", "notes"):
            for r in d.get(grp, []):
                t = re.sub(r"\^\{(.+?)\}", r"<sup>\1</sup>", r["text"])
                link(t)
        total_linked += LINKED_COUNT
        print(f"  {slug:30s}: {LINKED_COUNT:3d} linked, {len(SKIPPED) - before_skip:2d} skipped")
    print(f"Total verified Sefaria links: {total_linked}; skipped: {len(SKIPPED)}")
    for s in SKIPPED[:20]:
        print("  skip:", s)


if __name__ == "__main__":
    main()
