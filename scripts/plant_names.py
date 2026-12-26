"""data/plant-names.json: the Hebrew, Aramaic, Syriac and Arabic names of a plant, for the list of Latin names (docs/plant-names.html).

    py -3.13 scripts/plant_names.py <flora-steckbriefe.json>

Source: the 399 plant profiles in Igor Mendel Itkin's transcription (CC BY 4.0). A name is kept only when it is in its own script and stands, letter for
letter (points aside), in our corrected German on the pages of the section on that plant: from the page of the profile to the page of the next one.
A profile goes to the species that its head names, or to the genus where that species is not in our list. Run it after changes of the German text.
"""
import glob
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGS = {"Hebräisch": "he", "Aramäisch": "arc", "Syrisch": "syc", "Arabisch": "ar"}
SCRIPT = {"he": "[א-ת]", "arc": "[א-ת]", "syc": "[ܐ-ܬ]", "ar": "[ء-ی]"}
POINTS = re.compile(r"[\u0591-\u05BD\u05BF-\u05C7\u064B-\u0652\u0670\u0730-\u074A\u0308\u0304\u0324\u0307]")


def words(t: str) -> str:
    t = unicodedata.normalize("NFC", POINTS.sub("", unicodedata.normalize("NFD", t)))
    return " " + re.sub(r"\W+", " ", t).strip() + " "


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    profiles = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["entries"]
    listed = set(re.findall(r"<tr><td>(?:<a [^>]*>)?<i>([^<]+)</i>", (ROOT / "docs" / "plant-names.html").read_text(encoding="utf-8")))
    pages: dict[tuple, str] = {}
    for f in glob.glob(str(ROOT / "data" / "entries" / "*" / "de.json")):
        slug = os.path.basename(os.path.dirname(f))
        m = re.match(r"(iii|ii|i|iv)-", slug)
        if not m or re.search("nachtr|bericht", slug) or not (ROOT / "docs" / f"{slug}.html").exists():
            continue
        j = json.loads(Path(f).read_text(encoding="utf-8"))
        for x in j["main"] + j["notes"]:
            if str(x.get("page")).isdigit():
                k = (m[1].upper(), int(x["page"]))
                pages[k] = pages.get(k, "") + " " + re.sub(r"<[^>]+>", "", x["text"])
    pages = {k: words(t) for k, t in pages.items()}
    heads = []
    for e in profiles:
        h = e["html"]
        m = re.search(r">(I{1,3}|IV), (\d+)</a>", h)
        heads.append((re.match(r'<div class="dl"><b>(.*?)</b>', h)[1], m[1], int(m[2]), h))
    starts = {v: sorted({p for _, w, p, _ in heads if w == v}) for v in ("I", "II", "III", "IV")}
    out: dict[str, dict] = {}
    st, lost = Counter(), []
    for lat, v, p, h in heads:
        after = [q for q in starts[v] if q > p]
        text = " ".join(pages.get((v, q), "") for q in range(p, (after[0] if after else p + 5) + 1))
        g = re.sub(r"[^A-Za-zë -]", " ", lat).split()
        full = " ".join([g[0], *(w.lower() for w in g[1:2])])
        name = full if full in listed else g[0] if g[0] in listed else ""
        got: dict[str, list] = {}
        for lab, body in re.findall(r"<i>(Hebräisch|Aramäisch|Syrisch|Arabisch):</i>(.*?)</div>", h):
            k = LANGS[lab]
            for w in re.findall(r"<span[^>]*>([^<]+)</span>", body):
                w = unicodedata.normalize("NFC", re.sub(r"\[\?\]|\*", "", w).replace("&#x27;", "’").strip())
                if not re.search(SCRIPT[k], w) or re.search("[A-Za-z׳]", w):
                    st["other script or shortened"] += 1
                elif words(w) not in text:
                    st["not in the section"] += 1
                elif words(w) not in map(words, got.get(k, [])):
                    got.setdefault(k, []).append(w)
        if not got:
            continue
        if not name:
            lost.append(lat)
            continue
        st["profiles"] += 1
        st["species" if " " in name else "genus"] += 1
        rec = out.setdefault(name, {})
        for k, ws in got.items():
            st[k] += len(ws)
            rec[k] = rec.get(k, []) + [w for w in ws if words(w) not in map(words, rec.get(k, []))]
    (ROOT / "data" / "plant-names.json").write_text(
        "{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(out[k], ensure_ascii=False)}" for k in sorted(out)) + "\n}\n", encoding="utf-8")
    print(len(out), "names in the list with names;", dict(st), "no place in the list:", lost)


if __name__ == "__main__":
    main()
