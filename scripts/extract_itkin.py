"""Extract sections of Immanuel Löw, Die Flora der Juden from Igor Mendel Itkin's
digital edition (v1.0.0, DOI 10.5281/zenodo.24701838, CC BY 4.0) into low-flora's
data/entries/<slug>/de.json and de.md format.

Usage:
  py -3.13 scripts/extract_itkin.py 115:iv-vorwort 116:iv-01-einleitung ...
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
ITKIN_DIR = ROOT.parent / "corpora" / "loew-flora-itkin"
ENTRIES_DIR = ROOT / "data" / "entries"

ITKIN_META = {
    "source": "itkin",
    "itkin_editor": "Igor Mendel Itkin",
    "itkin_title": "Immanuel Löw, Die Flora der Juden – digital edition",
    "itkin_version": "1.0.0",
    "itkin_year": 2026,
    "itkin_doi": "10.5281/zenodo.24701838",
    "itkin_repo": "https://github.com/mitkin89/loew-flora-der-juden",
    "itkin_commit": "4a7f713",
    "itkin_licence": "CC BY 4.0",
}

PAGE_RE = re.compile(r"<small>\[(?:(I{1,3}|IV),\s*)?S\.\s*([^\]]+)\]</small>")
FN_OPEN_RE = re.compile(r'<sup class="footnote-marker">([^<]*)</sup><i class="footnote">')
ABBR_RE = re.compile(r'<abbr\b[^>]*\bdata-t="([^"]*)"[^>]*>(.*?)</abbr>', re.DOTALL)
AREF_RE = re.compile(r'<a\b[^>]*class="aref"[^>]*data-sref="([^"]*)"[^>]*>(.*?)</a>', re.DOTALL)
AREF_ANY_RE = re.compile(r'<a\b[^>]*class="aref"[^>]*>(.*?)</a>', re.DOTALL)
COL_AYIN_RE = re.compile(r"\dʿ(?=[\d₀-₉.\s,;\)\]]|$)")
SYR_RE = re.compile(r"[\u0700-\u074F]+")
ARA_RE = re.compile(r"[\u0600-\u06FF]+")
GRC_RE = re.compile(r"[\u0370-\u03FF\u1F00-\u1FFF]+")
SUP_RE = re.compile(r"<sup>(.*?)</sup>", re.DOTALL)
SUB_RE = re.compile(r"<sub>(.*?)</sub>", re.DOTALL)
EM_RE = re.compile(r"<(/?)em>")
WHOLE_BOLD_RE = re.compile(r"^\s*<b>(.*?)</b>\s*(?:\[p\.\s*[^\]]+\])?\s*$", re.DOTALL)


def corpus_path() -> Path:
    """The repository keeps the text in flora/; some local copies have it at the top level."""
    paths = [ITKIN_DIR / "flora" / "flora-der-juden.json", ITKIN_DIR / "flora-der-juden.json"]
    return next((p for p in paths if p.exists()), paths[0])


def _find_matching_close_i(s: str, start: int) -> int:
    """Given index `start` right after `<i class="footnote">`, return (inner_end, tag_end)
    for the matching closing `</i>`, handling nested `<i>...</i>` tags."""
    depth = 1
    pos = start
    tag_re = re.compile(r"<(/?)i(?:\s[^>]*)?>")
    while depth > 0:
        m = tag_re.search(s, pos)
        if not m:
            return len(s)
        if m.group(1) == "/":
            depth -= 1
            if depth == 0:
                return m.start()
        else:
            depth += 1
        pos = m.end()
    return len(s)


def _tokenize_pg_and_fn(raw_p: str):
    """Yield ('text', s), ('pg', pg_str), or ('fn', marker, body_html)."""
    pos = 0
    n = len(raw_p)
    while pos < n:
        pg_m = PAGE_RE.search(raw_p, pos)
        fn_m = FN_OPEN_RE.search(raw_p, pos)
        next_kind = None
        if pg_m and (not fn_m or pg_m.start() < fn_m.start()):
            next_kind = "pg"
            m = pg_m
        elif fn_m:
            next_kind = "fn"
            m = fn_m
        else:
            yield ("text", raw_p[pos:])
            break
        if m.start() > pos:
            yield ("text", raw_p[pos : m.start()])
        if next_kind == "pg":
            yield ("pg", m.group(2).strip())
            pos = m.end()
        else:
            body_end = _find_matching_close_i(raw_p, m.end())
            yield ("fn", m.group(1).strip(), raw_p[m.end() : body_end])
            pos = body_end + 4 if raw_p[body_end : body_end + 4] == "</i>" else body_end


def _strip_tags_for_key(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def _normalize_inline(s: str, abbrevs: dict[str, str], srefs: list[str] | None = None) -> str:
    """Convert Itkin HTML markup to low-flora's clean inline markup."""
    def _abbr(m: re.Match) -> str:
        exp = html.unescape(m.group(1)).strip()
        inner = m.group(2)
        key = _strip_tags_for_key(inner)
        if key and exp and key not in abbrevs:
            abbrevs[key] = exp
        return inner

    def _aref(m: re.Match) -> str:
        if srefs is not None:
            ref = html.unescape(m.group(1)).strip()
            if ref:
                srefs.append(ref)
        return m.group(2)

    s = ABBR_RE.sub(_abbr, s)
    s = AREF_RE.sub(_aref, s)
    s = AREF_ANY_RE.sub(r"\1", s)
    s = EM_RE.sub(r"<\1i>", s)
    s = SUP_RE.sub(r"^{\1}", s)
    s = SUB_RE.sub(r"_{\1}", s)
    s = re.sub(r"<br\s*/?>", "<br>", s)
    s = s.replace("&amp;", "\x00AMP\x00").replace("&lt;", "\x00LT\x00").replace("&gt;", "\x00GT\x00")
    s = html.unescape(s)
    s = s.replace("\x00AMP\x00", "&").replace("\x00LT\x00", "<").replace("\x00GT\x00", ">")
    s = re.sub(r"[ \t]+", " ", s).strip()
    return s


def _default_vol_for_section(sec_num: int, title: str, paragraphs: list[str]) -> str:
    joined = " ".join(paragraphs[:10])
    m = re.search(r"<small>\[(I{1,3}|IV),\s*S\.", joined)
    if m:
        return m.group(1)
    if sec_num >= 115 or title.startswith("Band IV"):
        return "IV"
    if sec_num >= 71:
        return "III"
    if sec_num >= 49:
        return "II"
    return "I"


def _page_start_for_section(sec_num: int, vol: str, paragraphs: list[str]) -> str | int:
    for p in paragraphs:
        m = PAGE_RE.search(p)
        if m:
            pg = m.group(2).strip()
            return int(pg) if pg.isdigit() else pg
    if sec_num == 115:
        return "V"
    return 1


def extract_section(sec: dict, default_page: str | int | None = None, split_br: bool = True) -> dict:
    sec_num = sec["section"]
    title = sec["title"]
    paragraphs = sec["paragraphs"]
    vol = _default_vol_for_section(sec_num, title, paragraphs)
    cur_page: str | int = default_page if default_page is not None else _page_start_for_section(sec_num, vol, paragraphs)

    abbrevs: dict[str, str] = {}
    srefs: list[str] = []
    main_blocks: list[dict] = []
    notes: list[dict] = []
    fn_counter_per_page: dict[str, int] = {}

    for idx, raw_p in enumerate(paragraphs):
        block_start_page = cur_page
        lead_m = re.match(r"^\s*" + PAGE_RE.pattern, raw_p)
        if lead_m:
            pg_str = lead_m.group(2).strip()
            block_start_page = int(pg_str) if pg_str.isdigit() else pg_str

        parts = []
        for tok in _tokenize_pg_and_fn(raw_p):
            if tok[0] == "text":
                parts.append(tok[1])
            elif tok[0] == "pg":
                pg_str = tok[1]
                cur_page = int(pg_str) if pg_str.isdigit() else pg_str
                parts.append(f"[p. {pg_str}]")
            else:
                raw_marker, raw_fn_body = tok[1], tok[2].strip()
                fn_body = _normalize_inline(raw_fn_body, abbrevs, srefs)
                pg_key = str(cur_page)
                if raw_marker in ("N", "B"):
                    fn_counter_per_page[pg_key] = fn_counter_per_page.get(pg_key, 0) + 1
                    n = fn_counter_per_page[pg_key]
                    marker = f"^{{{n}}})"
                    kind = "addendum" if raw_marker == "N" else "correction"
                elif raw_marker in ("*", "**", "***", "†", "††"):
                    marker = f"{raw_marker})"
                    kind = "footnote"
                else:
                    fn_counter_per_page[pg_key] = fn_counter_per_page.get(pg_key, 0) + 1
                    n = fn_counter_per_page[pg_key]
                    marker = f"^{{{n}}})"
                    kind = "footnote"
                existing_markers = {(str(x["page"]), x["marker"]) for x in notes}
                while (pg_key, marker) in existing_markers:
                    fn_counter_per_page[pg_key] = fn_counter_per_page.get(pg_key, 0) + 1
                    marker = f"^{{{fn_counter_per_page[pg_key]}}})"
                notes.append({
                    "type": "footnote",
                    "kind": kind,
                    "marker": marker,
                    "text": fn_body,
                    "page": cur_page,
                })
                parts.append(marker)
        cleaned = _normalize_inline("".join(parts), abbrevs, srefs)

        btype = "body"
        hm = WHOLE_BOLD_RE.match(cleaned)
        if idx == 0 or (hm and len(cleaned) < 140):
            btype = "heading"
            if hm:
                pg_tail = re.search(r"(\[p\.\s*[^\]]+\])\s*$", cleaned)
                inner = hm.group(1).strip()
                cleaned = f"{inner} {pg_tail.group(1)}" if pg_tail else inner

        if split_br and btype == "body" and "<br>" in cleaned:
            seg_page = block_start_page
            for seg in cleaned.split("<br>"):
                seg = seg.strip()
                if not seg:
                    continue
                # If this segment starts with [p. N], update its starting page
                pm_lead = re.match(r"^\[p\.\s*([^\]]+)\]", seg)
                if pm_lead:
                    pg_s = pm_lead.group(1).strip()
                    seg_page = int(pg_s) if pg_s.isdigit() else pg_s
                main_blocks.append({
                    "type": "body",
                    "marker": "",
                    "text": seg,
                    "page": seg_page,
                })
                # Track any page marks inside seg so the next segment starts on the right page
                for pm in re.findall(r"\[p\.\s*([^\]]+)\]", seg):
                    seg_page = int(pm.strip()) if pm.strip().isdigit() else pm.strip()
        else:
            main_blocks.append({
                "type": btype,
                "marker": "",
                "text": cleaned,
                "page": block_start_page,
            })

    pages: list[str | int] = []
    for b in main_blocks:
        p = b["page"]
        if p not in pages:
            pages.append(p)
        for pm in re.findall(r"\[p\.\s*([^\]]+)\]", b["text"]):
            pv: str | int = int(pm) if pm.isdigit() else pm
            if pv not in pages:
                pages.append(pv)

    return {
        "main": main_blocks,
        "notes": notes,
        "abbrevs": abbrevs,
        "meta": {
            **ITKIN_META,
            "vol": vol,
            "section": sec_num,
            "title": title,
            "pages": pages,
            "itkin_srefs_count": len(srefs),
            "scan_checked": False,
        },
    }


def audit_section(data: dict) -> dict:
    """Pre-flight scan-check audit: find [?], unflagged column-'c' ayin slips (\\dʿ),
    Syriac/Arabic/Greek counts, and exact printed pages requiring visual scan inspection."""
    q_hits: list[tuple[str, int, str, str]] = []
    ayin_hits: list[tuple[str, int, str, str]] = []
    flag_pages: set[str] = set()
    syr_n = ara_n = grc_n = 0

    for grp in ("main", "notes"):
        for idx, row in enumerate(data[grp]):
            txt = row["text"]
            cur_pg = str(row["page"])
            pg_spans = [(0, cur_pg)]
            for pm in re.finditer(r"\[p\.\s*([^\]]+)\]", txt):
                pg_spans.append((pm.start(), pm.group(1).strip()))

            def _pg_at(pos: int) -> str:
                p = pg_spans[0][1]
                for s_pos, s_pg in pg_spans:
                    if s_pos <= pos:
                        p = s_pg
                return p

            for m in re.finditer(r".{0,40}\[\?\].{0,40}", txt):
                pg = _pg_at(m.start())
                q_hits.append((grp, idx, pg, m.group(0).strip()))
                flag_pages.add(pg)
            for m in COL_AYIN_RE.finditer(txt):
                pg = _pg_at(m.start())
                lo, hi = max(0, m.start() - 25), min(len(txt), m.end() + 25)
                ayin_hits.append((grp, idx, pg, txt[lo:hi].strip()))
                flag_pages.add(pg)
            s_hits = SYR_RE.findall(txt)
            if s_hits:
                syr_n += len(s_hits)
                flag_pages.add(cur_pg)
            ara_n += len(ARA_RE.findall(txt))
            grc_n += len(GRC_RE.findall(txt))
            if grp == "notes":
                flag_pages.add(cur_pg)

    def _pg_sort_key(p: str):
        return (0, int(p)) if p.isdigit() else (1, p)

    return {
        "q_hits": q_hits,
        "ayin_hits": ayin_hits,
        "syr": syr_n,
        "ara": ara_n,
        "grc": grc_n,
        "flag_pages": sorted(flag_pages, key=_pg_sort_key),
    }


def fetch_flagged_scans(slug: str, vol: str, pages: list[str], width: int = 1600) -> list[Path]:
    """Download Frankfurt UB IIIF scans for flagged pages into git-ignored data/preview/scans/<slug>/."""
    sys.path.insert(0, str(ROOT))
    import build_site
    import fetch

    ids = build_site.scan_ids(vol)
    out_dir = ROOT / "data" / "preview" / "scans" / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    for pg in pages:
        img_id = ids.get(str(pg))
        if not img_id:
            print(f"  warn: no IIIF image_id for {vol} p. {pg}")
            continue
        dest = out_dir / f"{vol}_p{str(pg).zfill(3)}.jpg"
        url = f"{fetch.BASE}/i3f/v20/{img_id}/full/{width},/0/default.jpg"
        fetch.download(url, dest)
        saved.append(dest)
    return saved


def render_md(title: str, data: dict) -> str:
    lrm = "\u200e"
    out = [f"<!-- {title}, Itkin v{data['meta']['itkin_version']} (sec {data['meta']['section']}) -->"]
    for b in data["main"]:
        t = re.sub(r"\^\{(.+?)\}", r"<sup>\1</sup>", b["text"])
        t = re.sub(r"_\{(.+?)\}", r"<sub>\1</sub>", t)
        if b["type"] == "heading":
            out.append(f"### {lrm}{t}")
        else:
            out.append(lrm + t)
    if data["notes"]:
        out.append("---")
        for n in data["notes"]:
            t = re.sub(r"\^\{(.+?)\}", r"<sup>\1</sup>", n["text"])
            t = re.sub(r"_\{(.+?)\}", r"<sub>\1</sub>", t)
            out.append(f"{lrm}[p. {n['page']}] {n['marker']} {t}")
    return "\n\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("specs", nargs="+", help="section_num:slug (e.g. 116:iv-01-einleitung)")
    p.add_argument("--force", action="store_true", help="overwrite existing de.json")
    p.add_argument("--no-split-br", action="store_true", help="keep <br>-joined paragraphs merged inside one block")
    p.add_argument("--audit", action="store_true", help="print pre-flight audit ([?], col-c ayin slips, scripts, flagged pages) without writing")
    p.add_argument("--fetch-scans", action="store_true", help="download Frankfurt IIIF scans (1600px) for all flagged pages into data/preview/scans/<slug>/")
    a = p.parse_args()

    corpus = json.loads(corpus_path().read_text(encoding="utf-8"))
    by_sec = {s["section"]: s for s in corpus["sections"]}

    for spec in a.specs:
        sec_str, slug = spec.split(":", 1)
        sec_num = int(sec_str)
        out_dir = ENTRIES_DIR / slug
        de_path = out_dir / "de.json"
        if a.audit and de_path.exists():
            data = json.loads(de_path.read_text(encoding="utf-8"))
        else:
            data = extract_section(by_sec[sec_num], split_br=not a.no_split_br)
            if not a.audit:
                if de_path.exists() and not a.force:
                    print(f"skip {slug} (exists; use --force)")
                    data = json.loads(de_path.read_text(encoding="utf-8"))
                else:
                    out_dir.mkdir(parents=True, exist_ok=True)
                    de_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
                    (out_dir / "de.md").write_text(render_md(f"{slug}", data), encoding="utf-8")
                    print(f"extracted sec {sec_num} -> data/entries/{slug}/de.json "
                          f"({len(data['main'])} blocks, {len(data['notes'])} notes, {len(data['abbrevs'])} abbrevs)")
        aud = audit_section(data)
        print(f"  audit {slug} (Vol. {data['meta']['vol']}): [?]={len(aud['q_hits'])}, "
              f"col-c ayin={len(aud['ayin_hits'])}, syr={aud['syr']}, ara={aud['ara']}, grc={aud['grc']}, "
              f"flagged_pages={aud['flag_pages']}")
        if a.audit:
            for grp, idx, pg, ctx in aud["q_hits"]:
                print(f"    [?] {grp}[{idx}] p.{pg}: {ctx}")
            for grp, idx, pg, ctx in aud["ayin_hits"]:
                print(f"    [col-c ʿ] {grp}[{idx}] p.{pg}: {ctx}")
        if a.fetch_scans and aud["flag_pages"]:
            fetch_flagged_scans(slug, data["meta"]["vol"], aud["flag_pages"])


if __name__ == "__main__":
    main()
