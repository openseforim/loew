"""Download (on demand) and process Frankfurt UB page scans for Open Seforim.

Processing steps per page:
  1. Convert to grayscale (L).
  2. Trim off the bottom UB Frankfurt / DFG grey footer banner (~4.2%).
  3. Erase outer black scanner borders/frames via connected-component analysis
     (any dark component touching the outer edge, spanning >45% of height, or
     spanning >80% of width) without touching printed text or footnote rules.
  4. Deskew via horizontal projection-profile variance maximization.
  5. Crop tightly to the printed text block with comfortable reading padding
     and minimum width floor so short chapter-ending pages stay at consistent scale.
  6. Gentle linear contrast/background normalization (keeps thin diacritics crisp).
  7. Resize down to 900 px wide and save progressive optimized JPEG to docs/scans/.

Usage:
  py -3.13 scripts/make_scans.py --all-vol1
  py -3.13 scripts/make_scans.py --slug i-apocynaceae
  py -3.13 scripts/make_scans.py --vol I --pages 205-212
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import fetch  # noqa: E402

OUT_SCANS = ROOT / "docs" / "scans"
PREVIEW_SCANS = ROOT / "data" / "preview" / "scans"
RAW_SCANS = ROOT / "data" / "preview" / "raw_scans"

TARGET_WIDTH = 900
JPEG_QUALITY = 74
PAPER_BG = 252


def _parse_pages(spec: str) -> list[int]:
    pages: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return sorted(set(pages))


def _remove_scanner_frame(gray: np.ndarray) -> np.ndarray:
    """Erase dark scanner frame borders using connected components."""
    h, w = gray.shape
    cleaned = gray.copy()
    mask = cleaned < 185
    labeled, num = ndimage.label(mask)
    if num == 0:
        return cleaned

    edge_y = max(2, int(h * 0.035))
    edge_x = max(2, int(w * 0.035))
    slices = ndimage.find_objects(labeled)
    drop = np.zeros(num + 1, dtype=bool)
    for idx, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sy, sx = sl
        comp_h = sy.stop - sy.start
        comp_w = sx.stop - sx.start
        touches_edge = (
            sy.start < edge_y
            or sy.stop > h - edge_y
            or sx.start < edge_x
            or sx.stop > w - edge_x
        )
        tall_bar = comp_h > 0.45 * h
        wide_bar = comp_w > 0.80 * w
        if touches_edge or tall_bar or wide_bar:
            drop[idx] = True

    if drop.any():
        cleaned[drop[labeled]] = PAPER_BG
    return cleaned


def _estimate_skew(gray: np.ndarray) -> float:
    """Estimate skew angle (degrees) via horizontal projection variance."""
    h, w = gray.shape
    # Focus on the interior region to avoid any residual edge artifacts
    y0, y1 = int(h * 0.05), int(h * 0.95)
    x0, x1 = int(w * 0.05), int(w * 0.95)
    roi = gray[y0:y1, x0:x1]
    if roi.size == 0 or roi.shape[0] < 32 or roi.shape[1] < 32:
        return 0.0

    # Downsample ~3x for speed while keeping line alignment accurate
    step = max(1, round(w / 530))
    small = (roi[::step, ::step] < 185).astype(np.float32)
    if small.sum() < 40:
        return 0.0

    def score(angle: float) -> float:
        rot = ndimage.rotate(small, angle, reshape=False, order=1, mode="constant", cval=0.0)
        proj = rot.sum(axis=1)
        return float(np.dot(proj, proj))

    coarse = np.arange(-3.0, 3.01, 0.2)
    best_angle = float(max(coarse, key=score))
    fine = np.arange(best_angle - 0.25, best_angle + 0.251, 0.05)
    best_angle = float(max(fine, key=score))
    return best_angle


def _crop_to_text(gray: np.ndarray) -> np.ndarray:
    """Crop tightly around printed ink using row/column ink projections
    so stray foxing specks or dust marks cannot expand the crop box."""
    h, w = gray.shape
    mask = gray < 185
    # Ignore any residual sliver in the outer 2.5% border
    my, mx = max(1, int(h * 0.025)), max(1, int(w * 0.025))
    mask[:my, :] = False
    mask[h - my:, :] = False
    mask[:, :mx] = False
    mask[:, w - mx:] = False

    labeled, num = ndimage.label(mask)
    if num == 0:
        return gray

    # Filter out small dust/foxing specks (< 12 px at 1600px width)
    min_area = max(4, int(round(12 * (w / 1600.0) ** 2)))
    counts = np.bincount(labeled.ravel())
    keep = counts >= min_area
    keep[0] = False
    clean_mask = keep[labeled]

    # Use ink-density projections so isolated specks can't anchor the crop box.
    # A 3-digit page number has ~200+ ink px per row; a single period/dash is ignored.
    scale = w / 1600.0
    row_thresh = max(6, int(round(18 * scale)))
    col_thresh = max(6, int(round(18 * scale)))
    # Require a run of >=2 adjacent rows (or a wide single row) to avoid a solitary speck
    row_sum = clean_mask.sum(axis=1)
    col_sum = clean_mask.sum(axis=0)
    ys = np.where(row_sum >= row_thresh)[0]
    xs = np.where(col_sum >= col_thresh)[0]
    if len(ys) == 0 or len(xs) == 0:
        return gray

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    # Expand gently to include any thin ascenders/descenders/accents immediately adjacent
    # to the detected text bounds (up to 1.2% of image height/width)
    snap_y = max(4, int(round(18 * scale)))
    snap_x = max(4, int(round(18 * scale)))
    near_y = np.where(clean_mask[:, max(0, x0 - snap_x):min(w, x1 + snap_x)].sum(axis=1) > 0)[0]
    if len(near_y):
        lo_y = near_y[near_y >= max(0, y0 - snap_y)]
        hi_y = near_y[near_y <= min(h - 1, y1 + snap_y)]
        if len(lo_y):
            y0 = int(lo_y.min())
        if len(hi_y):
            y1 = int(hi_y.max()) + 1

    text_w = x1 - x0
    text_h = y1 - y0

    # Safety rail: if detected box looks suspiciously tiny, do a gentle trim instead
    if text_w < 0.15 * w or text_h < 0.08 * h:
        ty, tx = int(h * 0.04), int(w * 0.04)
        return gray[ty:h - ty, tx:w - tx]

    # Uniform comfortable reading padding
    pad_x = max(int(round(48 * scale)), int(round(0.05 * text_w)))
    pad_y = max(int(round(48 * scale)), int(round(0.045 * text_h)))
    y0 = max(0, y0 - pad_y)
    y1 = min(h, y1 + pad_y)
    x0 = max(0, x0 - pad_x)
    x1 = min(w, x1 + pad_x)
    return gray[y0:y1, x0:x1]


def _normalize_contrast(gray: np.ndarray) -> np.ndarray:
    """Gentle linear levels stretch so paper is bright and ink remains crisp."""
    lo, hi = np.percentile(gray, [1, 92])
    if hi - lo < 40:
        return gray
    # Avoid pulling up blank paper if the page is very sparse
    hi = max(hi, 210.0)
    lo = min(lo, 60.0)
    scaled = (gray.astype(np.float32) - lo) * (252.0 - 18.0) / (hi - lo) + 18.0
    return np.clip(scaled, 0, 255).astype(np.uint8)


def process_scan(img: Image.Image, target_width: int = TARGET_WIDTH) -> tuple[Image.Image, float]:
    """Process a raw Frankfurt UB scan into a clean, deskewed, cropped grayscale image.

    Returns (processed_image, skew_angle_degrees).
    """
    gray = np.array(img.convert("L"), dtype=np.uint8)
    h, _w = gray.shape

    # 1. Trim off bottom UB Frankfurt / DFG grey footer banner (~4.2%)
    #    (keeps everything above the banner; outer black frame line is removed next)
    gray = gray[: int(round(h * 0.958)), :]

    # 2. Remove outer black scanner borders/frames
    gray = _remove_scanner_frame(gray)

    # 3. Estimate and correct skew
    angle = _estimate_skew(gray)
    if 0.08 <= abs(angle) <= 3.5:
        gray = ndimage.rotate(
            gray, angle, reshape=False, order=3, mode="constant", cval=PAPER_BG
        )
        gray = np.clip(gray, 0, 255).astype(np.uint8)

    # 4. Crop tightly to printed text block with reading padding
    gray = _crop_to_text(gray)

    # 5. Gentle contrast/background normalization
    gray = _normalize_contrast(gray)

    # 6. Resize down to target_width (never upscale)
    out = Image.fromarray(gray, mode="L")
    if out.width > target_width:
        new_h = int(round(out.height * target_width / out.width))
        out = out.resize((target_width, new_h), Image.Resampling.LANCZOS)
    return out, angle


def _find_cached_raw(vol: str, page: int) -> Path | None:
    name = f"{vol}_p{page:03d}.jpg"
    direct = RAW_SCANS / name
    if direct.exists():
        return direct
    if PREVIEW_SCANS.exists():
        for match in sorted(PREVIEW_SCANS.glob(f"*/{name}")):
            return match
    return None


def _ensure_raw(vol: str, page: int, ids: dict[str, str]) -> Path:
    cached = _find_cached_raw(vol, page)
    if cached is not None:
        return cached
    key = str(page)
    if key not in ids:
        raise KeyError(f"Page {vol} p. {page} not found in IIIF manifest")
    img_id = ids[key]
    url = f"{fetch.BASE}/i3f/v20/{img_id}/full/1600,/0/default.jpg"
    dest = RAW_SCANS / f"{vol}_p{page:03d}.jpg"
    fetch.download(url, dest)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description="Process Frankfurt UB scans into docs/scans/")
    ap.add_argument("--slug", action="append", default=[], help="Entry slug from VOL1_DOCS/VOL4_DOCS (repeatable)")
    ap.add_argument("--all-vol1", action="store_true", help="Process all built Volume I plant family pages")
    ap.add_argument("--vol", help="Volume (I, II, III, IV) when using --pages")
    ap.add_argument("--pages", help="Page range list, e.g. 205-212,45-47")
    ap.add_argument("--force", action="store_true", help="Overwrite existing docs/scans/ files")
    args = ap.parse_args()

    import build_site

    targets: list[tuple[str, int]] = []
    by_slug = {d["slug"]: d for d in build_site.VOL1_DOCS + build_site.VOL4_DOCS + build_site.DOCS}

    if args.all_vol1:
        for d in build_site.VOL1_DOCS:
            if (build_site.DATA / "entries" / d["entry"] / "en.json").exists():
                for p in d["pages"]:
                    targets.append((d["vol"], int(p)))
    for s in args.slug:
        if s not in by_slug:
            ap.error(f"Unknown slug: {s}")
        d = by_slug[s]
        for p in d["pages"]:
            targets.append((d["vol"], int(p)))
    if args.vol or args.pages:
        if not (args.vol and args.pages):
            ap.error("--vol and --pages must be used together")
        for p in _parse_pages(args.pages):
            targets.append((args.vol, p))

    targets = sorted(set(targets))
    if not targets:
        ap.error("Specify --all-vol1, --slug <slug>, or --vol <V> --pages <list>")

    OUT_SCANS.mkdir(parents=True, exist_ok=True)
    ids_by_vol: dict[str, dict[str, str]] = {}

    for vol, page in targets:
        out_path = OUT_SCANS / f"{vol}_p{page:03d}.jpg"
        if out_path.exists() and not args.force:
            print(f"skip {out_path.name} (exists)")
            continue
        if vol not in ids_by_vol:
            ids_by_vol[vol] = build_site.scan_ids(vol)
        raw_path = _ensure_raw(vol, page, ids_by_vol[vol])
        with Image.open(raw_path) as im:
            processed, angle = process_scan(im)
        processed.save(out_path, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
        kb = out_path.stat().st_size / 1024.0
        print(
            f"wrote docs/scans/{out_path.name}: {processed.width}x{processed.height}, "
            f"deskew={angle:+.2f}°, {kb:.1f} KB"
        )


if __name__ == "__main__":
    main()
