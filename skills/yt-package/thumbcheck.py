#!/usr/bin/env python3
"""thumbcheck.py - lint a rendered YouTube thumbnail image for specs, contrast, and UI collisions.

    python3 skills/yt-package/thumbcheck.py thumb.png
    python3 skills/yt-package/thumbcheck.py thumb.jpg --preview /tmp/thumb_mobile.png
    python3 skills/yt-package/thumbcheck.py thumb.png --title "Why 90% of Home Backups Fail" --thumb "CHECK YOUR DRIVE"
    python3 skills/yt-package/thumbcheck.py thumb.png --format short --json

Checks image dimensions, aspect ratio (16:9 long-form or 9:16 Shorts), file size, mobile-feed
luminance contrast (at 168x94), and edge/detail activity inside YouTube's bottom-right timestamp
badge zone so text or focal subjects do not get covered at feed size.

Runs on pure Python 3 stdlib (parses PNG/JPEG headers and decodes/box-downscales 8-bit RGB/RGBA PNG
pixels natively; uses Pillow or macOS `sips` automatically when available to downscale JPEGs and
render mobile previews).
"""
import argparse, json, math, os, shutil, struct, subprocess, sys, tempfile, zlib

HERE = os.path.dirname(os.path.realpath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import title as title_linter  # noqa: E402

MOBILE_W, MOBILE_H = 168, 94
LEGACY_MAX_BYTES = 2 * 1024 * 1024
HARD_MAX_BYTES = 50 * 1024 * 1024


def read_image_meta(path):
    size_bytes = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.read(64)
        if head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
            w, h, bit_depth, color_type = struct.unpack(">IIBB", head[16:26])
            return {"format": "PNG", "width": w, "height": h, "bytes": size_bytes,
                    "bit_depth": bit_depth, "color_type": color_type}
        if head.startswith(b"\xff\xd8"):
            fh.seek(2)
            while True:
                b = fh.read(1)
                if not b:
                    break
                if b != b"\xff":
                    continue
                while b == b"\xff":
                    b = fh.read(1)
                if not b:
                    break
                marker = b[0]
                if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
                    continue
                len_bytes = fh.read(2)
                if len(len_bytes) < 2:
                    break
                seg_len = struct.unpack(">H", len_bytes)[0]
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    sof = fh.read(5)
                    if len(sof) == 5:
                        _, h, w = struct.unpack(">BHH", sof)
                        return {"format": "JPEG", "width": w, "height": h, "bytes": size_bytes}
                    break
                fh.seek(seg_len - 2, os.SEEK_CUR)
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            return {"format": "WEBP", "width": None, "height": None, "bytes": size_bytes}
    return {"format": "UNKNOWN", "width": None, "height": None, "bytes": size_bytes}


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_png_8bit(path):
    """Pure-stdlib 8-bit non-interlaced RGB/RGBA/Grayscale PNG decoder returning luminance & RGB grid."""
    with open(path, "rb") as fh:
        sig = fh.read(8)
        if sig != b"\x89PNG\r\n\x1a\n":
            return None
        w = h = bit_depth = color_type = interlace = None
        idat = bytearray()
        while True:
            hdr = fh.read(8)
            if len(hdr) < 8:
                break
            length, ctype = struct.unpack(">I4s", hdr)
            data = fh.read(length)
            fh.read(4)  # CRC
            if ctype == b"IHDR":
                w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", data)
            elif ctype == b"IDAT":
                idat.extend(data)
            elif ctype == b"IEND":
                break
    if bit_depth != 8 or interlace != 0 or color_type not in (0, 2, 4, 6):
        return None
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color_type]
    raw = zlib.decompress(bytes(idat))
    stride = w * bpp
    pos = 0
    prev = bytearray(stride)
    rgb_rows = []
    for _ in range(h):
        ftype = raw[pos]
        pos += 1
        cur = bytearray(raw[pos: pos + stride])
        pos += stride
        if ftype == 1:  # Sub
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif ftype == 2:  # Up
            for i in range(stride):
                cur[i] = (cur[i] + prev[i]) & 0xFF
        elif ftype == 3:  # Average
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:  # Paeth
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                up = prev[i]
                up_left = prev[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + _paeth(left, up, up_left)) & 0xFF
        prev = cur
        row = []
        if color_type == 2:
            for x in range(0, stride, 3):
                row.append((cur[x], cur[x + 1], cur[x + 2]))
        elif color_type == 6:
            for x in range(0, stride, 4):
                a = cur[x + 3] / 255.0
                row.append((int(cur[x] * a), int(cur[x + 1] * a), int(cur[x + 2] * a)))
        elif color_type in (0, 4):
            step = 1 if color_type == 0 else 2
            for x in range(0, stride, step):
                g = cur[x]
                row.append((g, g, g))
        rgb_rows.append(row)
    return w, h, rgb_rows


def encode_png_rgb(path, rgb_rows):
    h = len(rgb_rows)
    w = len(rgb_rows[0]) if h else 0
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)
        for r, g, b in row:
            raw.extend((r & 0xFF, g & 0xFF, b & 0xFF))

    def chunk(tag, payload):
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 6)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")
        fh.write(chunk(b"IHDR", ihdr))
        fh.write(chunk(b"IDAT", idat))
        fh.write(chunk(b"IEND", b""))


def downscale_box(rgb_rows, target_w, target_h):
    """Area-averaging box downscaler so thin text/strokes survive 168x94 mobile reduction."""
    src_h = len(rgb_rows)
    src_w = len(rgb_rows[0]) if src_h else 0
    if not src_h or not src_w:
        return []
    if src_w <= target_w and src_h <= target_h:
        out = []
        for y in range(target_h):
            sy = min(src_h - 1, int(y * src_h / target_h))
            src_row = rgb_rows[sy]
            out.append([src_row[min(src_w - 1, int(x * src_w / target_w))] for x in range(target_w)])
        return out

    x_spans = []
    for x in range(target_w):
        x0 = (x * src_w) // target_w
        x1 = max(x0 + 1, ((x + 1) * src_w) // target_w)
        step_x = max(1, (x1 - x0) // 8)
        xs = range(x0, min(src_w, x1), step_x)
        x_spans.append((xs, len(xs)))

    out = []
    for y in range(target_h):
        y0 = (y * src_h) // target_h
        y1 = max(y0 + 1, ((y + 1) * src_h) // target_h)
        step_y = max(1, (y1 - y0) // 8)
        ys = [rgb_rows[sy] for sy in range(y0, min(src_h, y1), step_y)]
        ny = len(ys)
        row = []
        for xs, nx in x_spans:
            denom = nx * ny
            r = g = b = 0
            for srow in ys:
                for sx in xs:
                    px = srow[sx]
                    r += px[0]
                    g += px[1]
                    b += px[2]
            row.append((r // denom, g // denom, b // denom))
        out.append(row)
    return out


# Backward-compatible alias
downscale_nearest = downscale_box


def load_mobile_grid(path, target_w=MOBILE_W, target_h=MOBILE_H, preview_out=None):
    # 1. Try Pillow if installed
    try:
        from PIL import Image  # type: ignore
        with Image.open(path) as im:
            orig_w, orig_h = im.size
            fmt = (im.format or "UNKNOWN").upper()
            resample = getattr(getattr(Image, "Resampling", Image), "BOX", Image.BICUBIC)
            rgb = im.convert("RGB").resize((target_w, target_h), resample=resample)
            if preview_out:
                os.makedirs(os.path.dirname(os.path.abspath(preview_out)), exist_ok=True)
                rgb.save(preview_out, format="PNG")
            pixels = list(rgb.getdata())
            grid = [pixels[r * target_w: (r + 1) * target_w] for r in range(target_h)]
            return {"width": orig_w, "height": orig_h, "format": fmt, "grid": grid}
    except ImportError:
        pass

    # 2. Try pure-stdlib PNG decoder + area-averaging box downscaler
    decoded = decode_png_8bit(path)
    if decoded is not None:
        w, h, rows = decoded
        grid = downscale_box(rows, target_w, target_h)
        if preview_out:
            encode_png_rgb(preview_out, grid)
        return {"width": w, "height": h, "format": "PNG", "grid": grid}

    # 3. On macOS, use built-in `sips` to convert JPEG/WEBP/16-bit PNG into a temporary 8-bit PNG
    sips = shutil.which("sips")
    if sips:
        meta = read_image_meta(path)
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_png = os.path.join(tmpdir, "preview.png")
            cmd = [sips, "-s", "format", "png", "-z", str(target_h), str(target_w), path, "--out", tmp_png]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode == 0 and os.path.exists(tmp_png):
                dec2 = decode_png_8bit(tmp_png)
                if dec2 is not None:
                    if preview_out:
                        os.makedirs(os.path.dirname(os.path.abspath(preview_out)), exist_ok=True)
                        shutil.copyfile(tmp_png, preview_out)
                    return {
                        "width": meta["width"] or dec2[0],
                        "height": meta["height"] or dec2[1],
                        "format": meta["format"],
                        "grid": dec2[2],
                    }
    return None


def analyze_pixels(grid, fmt="long"):
    h = len(grid)
    w = len(grid[0])
    lum = []
    flat_lums = []
    for row in grid:
        lrow = []
        for r, g, b in row:
            # Rec. 709 relative luminance (0..255 scale)
            y = 0.2126 * r + 0.7152 * g + 0.0722 * b
            lrow.append(y)
            flat_lums.append(y)
        lum.append(lrow)

    flat_sorted = sorted(flat_lums)
    n = len(flat_sorted)
    mean_lum = sum(flat_sorted) / n
    p10 = flat_sorted[int(n * 0.10)]
    p90 = flat_sorted[int(n * 0.90)]
    dynamic_spread = p90 - p10
    variance = sum((v - mean_lum) ** 2 for v in flat_sorted) / n
    std_lum = math.sqrt(variance)

    # Edge strength map (simple horizontal + vertical gradient)
    edges = [[0.0] * w for _ in range(h)]
    total_edge = 0.0
    edge_count = 0
    for y in range(h - 1):
        for x in range(w - 1):
            g = abs(lum[y][x + 1] - lum[y][x]) + abs(lum[y + 1][x] - lum[y][x])
            edges[y][x] = g
            total_edge += g
            edge_count += 1
    global_edge = (total_edge / edge_count) if edge_count else 0.0

    # Bottom-right timestamp badge region on 16:9 thumbnails (~right 20%, bottom 18%, excluding watch bar)
    badge_ratio = 0.0
    badge_edge = 0.0
    if fmt == "long":
        bx0, by0 = int(w * 0.80), int(h * 0.82)
        vals = [edges[y][x] for y in range(by0, h - 1) for x in range(bx0, w - 1)]
        badge_edge = (sum(vals) / len(vals)) if vals else 0.0
        badge_ratio = (badge_edge / global_edge) if global_edge > 1.0 else 0.0

    return {
        "mean_luminance": round(mean_lum, 1),
        "std_luminance": round(std_lum, 1),
        "p90_p10_spread": round(dynamic_spread, 1),
        "global_edge_density": round(global_edge, 2),
        "badge_zone_edge": round(badge_edge, 2),
        "badge_vs_global_ratio": round(badge_ratio, 2),
    }


def check_thumbnail(path, fmt="long", preview_out=None, title_text=None, thumb_text=None):
    meta = read_image_meta(path)
    target_w, target_h = (MOBILE_W, MOBILE_H) if fmt == "long" else (MOBILE_H, MOBILE_W)
    loaded = load_mobile_grid(path, target_w=target_w, target_h=target_h, preview_out=preview_out)
    if loaded:
        meta["width"] = meta["width"] or loaded["width"]
        meta["height"] = meta["height"] or loaded["height"]
        if meta["format"] == "UNKNOWN":
            meta["format"] = loaded["format"]

    issues, good = [], []
    if meta["format"] not in ("PNG", "JPEG"):
        issues.append(("format", f"{meta['format']} detected - YouTube expects JPG or PNG static thumbnails"))
    else:
        good.append(f"{meta['format']} format supported by YouTube Studio")

    mb = meta["bytes"] / (1024 * 1024)
    if meta["bytes"] > HARD_MAX_BYTES:
        issues.append(("file-size", f"{mb:.1f} MB exceeds YouTube's 50 MB desktop limit"))
    elif meta["bytes"] > LEGACY_MAX_BYTES:
        issues.append(("file-size", f"{mb:.1f} MB - passes modern desktop Studio (50 MB), but >2 MB can fail older API/mobile uploads"))
    else:
        good.append(f"{mb:.2f} MB file size (clean under 2 MB universal cap)")

    w, h = meta["width"], meta["height"]
    if w and h:
        expected_ratio = (16.0 / 9.0) if fmt == "long" else (9.0 / 16.0)
        actual_ratio = w / h
        if abs(actual_ratio - expected_ratio) > 0.04:
            label = "16:9" if fmt == "long" else "9:16"
            issues.append(("aspect-ratio", f"{w}x{h} ({actual_ratio:.2f}:1) deviates from {label} - causes letterboxing or cropping"))
        else:
            good.append(f"{w}x{h} matches {'16:9' if fmt == 'long' else '9:16'} aspect ratio")

        min_w, min_h = (1280, 720) if fmt == "long" else (720, 1280)
        floor_dim = 640
        if min(w, h) < floor_dim:
            issues.append(("resolution", f"{w}x{h} is below YouTube's {floor_dim}px minimum dimension"))
        elif w < min_w or h < min_h:
            issues.append(("resolution", f"{w}x{h} is below {min_w}x{min_h} HD (YouTube Test & Compare downscales low-res A/B tests)"))
        else:
            good.append(f"HD+ resolution ({w}x{h}) ready for Test & Compare A/B testing")

    px_stats = None
    if loaded and loaded.get("grid"):
        px_stats = analyze_pixels(loaded["grid"], fmt=fmt)
        if px_stats["p90_p10_spread"] < 55:
            issues.append(("contrast", f"low mobile luminance spread ({px_stats['p90_p10_spread']}) - reads flat or muddy at 168x94 feed size"))
        else:
            good.append(f"strong mobile luminance separation ({px_stats['p90_p10_spread']} P90-P10 spread)")

        if px_stats["mean_luminance"] < 32:
            issues.append(("exposure", f"very dark overall frame (mean luminance {px_stats['mean_luminance']}/255) - risk of blending into dark-mode feeds"))
        elif px_stats["mean_luminance"] > 228:
            issues.append(("exposure", f"very bright/washed frame (mean luminance {px_stats['mean_luminance']}/255) - risk of blending into light-mode feeds"))

        if px_stats["global_edge_density"] > 42.0:
            issues.append(("clutter", f"high mobile edge density ({px_stats['global_edge_density']}) - simplify background so one focal subject pops"))

        if fmt == "long" and px_stats["badge_zone_edge"] > 24.0 and px_stats["badge_vs_global_ratio"] > 1.25:
            issues.append(("badge-collision", "high detail/contrast in bottom-right corner - YouTube's duration timestamp overlay likely covers text or key detail"))
        elif fmt == "long":
            good.append("bottom-right timestamp badge zone looks clear of heavy text/detail")

    pairing = None
    if title_text:
        pairing = title_linter.check(title_text, thumb=thumb_text)
        for k, m in pairing["issues"]:
            issues.append((f"pairing:{k}", m))

    score = max(0, min(100, 100 - 14 * len(issues) + 3 * len(good)))
    return {
        "file": path,
        "format": meta["format"],
        "width": w,
        "height": h,
        "bytes": meta["bytes"],
        "preview": preview_out if (preview_out and os.path.exists(preview_out)) else None,
        "pixels": px_stats,
        "pairing": pairing,
        "score": score,
        "issues": issues,
        "good": good,
    }


def show(res):
    dims = f"{res['width']}x{res['height']}" if (res["width"] and res["height"]) else "unknown dims"
    mb = res["bytes"] / (1024 * 1024)
    print(f"\n  {res['file']}   ({res['format']}, {dims}, {mb:.2f} MB)   score {res['score']}/100")
    if res["preview"]:
        print(f"  mobile preview -> {res['preview']}")
    for k, m in res["issues"]:
        print(f"    x  {k:<16} {m}")
    for m in res["good"]:
        print(f"    ok                  {m}")
    print()


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("image", nargs="?")
    p.add_argument("--format", choices=["long", "short"], default="long")
    p.add_argument("--preview", help="Write 168x94 mobile-feed PNG preview to this path")
    p.add_argument("--title", help="Optional video title to run paired title.py checks simultaneously")
    p.add_argument("--thumb", help="Optional thumbnail copy string for paired title.py checks")
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("-h", "--help", action="store_true")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown or not args.image or not os.path.exists(args.image):
        print(__doc__)
        sys.exit(0 if args.help else 1)

    res = check_thumbnail(
        args.image,
        fmt=args.format,
        preview_out=args.preview,
        title_text=args.title,
        thumb_text=args.thumb,
    )
    if args.as_json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return
    show(res)


if __name__ == "__main__":
    main()