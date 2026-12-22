# Errata in Itkin's Digital Edition of Löw, *Die Flora der Juden* (v1.0.0)

Transcription errors found while checking Igor Mendel Itkin (ed.), *Immanuel Löw, Die Flora der Juden – digital edition*, v1.0.0 (2026, [DOI 10.5281/zenodo.24701838](https://doi.org/10.5281/zenodo.24701838), CC BY 4.0) against the Frankfurt UB Freimann IIIF scans. Ready to report upstream to [mitkin89/loew-flora-der-juden](https://github.com/mitkin89/loew-flora-der-juden/issues).

| Vol. | Page | Section | Itkin v1.0.0 reading | Print reading (Frankfurt scan) | Notes |
| --- | --- | --- | --- | --- | --- |
| IV | 34 | 118 (*Pflanzen der Bibel*) | `הציר[?]` | `חציר` | *he* misread for *ḥet* (cf. p. 30 `חציר`). |
| IV | 35 | 118 (*Pflanzen der Bibel*) | `hobṇīm[?]` | `hobnīm` | Spurious underdot on `n`. |
| IV | 37 | 118 (*Pflanzen der Bibel*) | `kĕṣ̌iʿa[?]` | `ḳĕṣīʿa` | Missing underdot on `ḳ`, spurious háček on `ṣ`, missing macron on `ī`. |
| IV | 575 | 156 (*Nachträge*, inserted in 118 p. 30) | `הגב[?]` | `חגב` | *he* misread for *ḥet* (Eccl. 12:5, *ḥāgāb*). |
| I | 205 | 7 (*Apocynaceae*) | `مسكروان [?]` | `مسحروان` (unpointed `ح`/`ج`) | Flat loop, no *kāf* diagonal stroke (see `{warn:1}` in `i-apocynaceae`). |
| I | 208 | 7 (*Apocynaceae*) | `ܚܪܘܡܠܐ[?]` | Syriac spelling of *kharzahra* ("donkey poison"), matching p. 212 | Same glyph as p. 212; Itkin misread the final *-lhgʾ / -hrʾ* as *-mlʾ* (flagged for specialist check). |
| I | 208 | 7 (*Apocynaceae*) | `ܛܪܦܐ[?] ܕܙܝܠܡܚܠܐ[?]` | `ܛܪܦܐ` ("leaf") + uncertain second word (`d-...`, corresponding to Arab. `ورق الدفلى`) | First word is clearly `ܛܪܦܐ`; second word is definitely not `ܕܙܝܠܡܚܠܐ` (flagged for specialist check). |
| I | 210 | 7 (*Apocynaceae*) | `ܒܪܒܬ[?] ܘܪܕܐ` | `ܥܪܒܬ ܘܪܕܐ` | Initial *ʿayin* (`ܥ`) misread as *bēth* (`ܒ`); *ʿarbat wardā* = "rose-willow" (Löw: *Rosenweide*). |

## Verified readings where Itkin flagged `[?]` (not errors in Itkin)

| Vol. | Page | Section | Itkin v1.0.0 | Verified print reading | Notes |
| --- | --- | --- | --- | --- | --- |
| IV | 7 | 116 (*Einleitung*) | `108^{*}[?]` | `108` + damaged raised mark (looks like broken `*` or `?`; no footnote on p. 7) | Kept `108^{?}`/note in English. |
| IV | 17 | 117 (*Natursinn*) | `אירום[?]` | `אירום` | Confirmed in print (square final *mem*); Löw's printer's typo for `אירוס` (*iris*). |
| IV | 23 | 117 (*Natursinn*) | `rīhānē[?]` | `rīhānē` | Confirmed in print (plain `h`, no underdot). |
| IV | 24 | 117 (*Natursinn*) | `w,ḏ[?]` | `w,ḏ` (lowered comma for Egyptian aleph, i.e. `wꜣḏ`) | Older Egyptological typography; clear on scan. |
| IV | 31 | 118 (*Pflanzen der Bibel*) | `סוף[?]` | `סוף` | Crisp and clear in print. |
| IV | 33 | 118 (*Pflanzen der Bibel*) | `שלג[?]` | `שלג` | Crisp and clear in print. |
| IV | 41 | 119 (*Mišnische Einteilung*) | `עסבא, גלא רגיא, עמירא. [?]` | `עסבא, גלא רגיא, עמירא.` | Exact match in logical RTL order. |
| I | 205 | 7 (*Apocynaceae*) | `charzale [?]` | `charzale [?]` | `[?]` is Löw's own printed query, not an Itkin OCR flag. |
| I | 208 | 7 (*Apocynaceae*) | `ܪܘܕܕܦܢܐ[?]`, `ܪܘܕܕܦܢܐ ܕܝܡܐ[?]` | `ܪܘܕܕܦܢܐ`, `ܪܘܕܕܦܢܐ ܕܝܡܐ` | Clear and legible in print. |
| I | 210 | 7 (*Apocynaceae*) | `ܪܘܕܕܦܢܐ[?]` (Sir. 24:16) | `ܪܘܕܕܦܢܐ` | Clear and legible in print. |

## Original print typos preserved in `de.json` (not Itkin errors)

- **IV, p. 17:** `אירום` for `אירוס` (*iris*).
- **IV, p. 575 (ad p. 31):** `CRAJES-Gedenkbuch` for *Chajes-Gedenkbuch*.
- **IV, p. 591 (ad p. 32 Z. 5 vu.):** `*שים` (likely printer's typo for `*שום`, garlic, Num. 11:5 — though noted as *ḥapax* / check context).
