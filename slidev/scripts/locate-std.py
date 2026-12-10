#!/usr/bin/env python3
"""
在 PDF 中定位各试验标准的起始页（封面页）。

原理：每个试验方法在规程里都以独立的一页开头，页首是
「T 06xx—20xx  标准名称」的大标题。用 OCR 逐页扫描，
匹配到标准号即该标准的起始页。

用法：
    python3 scripts/locate-std.py --pdf book.pdf --std 0603 0604
    python3 scripts/locate-std.py --pdf book.pdf --all --json map.json
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

STD_RE = re.compile(r"[TＴ]\s*0?(\d{4})\s*[-–—_－一]?\s*(\d{2,4})")


def render_range(pdf, first, last, dpi, outdir):
    """渲染指定页范围"""
    prefix = os.path.join(outdir, "p")
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-f", str(first), "-l", str(last), pdf, prefix],
        check=True, capture_output=True,
    )
    out = []
    for name in sorted(os.listdir(outdir)):
        if name.startswith("p") and name.endswith(".png"):
            num = int(re.sub(r"\D", "", name[1:]) or 0)
            out.append((num, os.path.join(outdir, name)))
    return sorted(out)


def tess_env():
    env = dict(os.environ)
    user_td = os.path.expanduser("~/.local/share/tessdata")
    if os.path.isdir(user_td):
        env["TESSDATA_PREFIX"] = user_td
    return env


def ocr_head(path, max_chars=400):
    """只 OCR 页面顶部区域（标题所在），快 5~10 倍"""
    from PIL import Image
    img = Image.open(path)
    # 顶部 22% 区域
    crop = img.crop((0, 0, img.width, int(img.height * 0.22)))
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "h.png")
        crop.save(p)
        r = subprocess.run(
            ["tesseract", p, "stdout", "-l", "chi_sim", "--psm", "6"],
            capture_output=True, env=tess_env(),
        )
        return r.stdout.decode("utf-8", errors="replace")[:max_chars]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--std", nargs="*", default=[], help="要定位的标准号，如 0603")
    ap.add_argument("--all", action="store_true", help="扫描全书")
    ap.add_argument("--first", type=int, default=13, help="起始 PDF 页")
    ap.add_argument("--last", type=int, default=None)
    ap.add_argument("--dpi", type=int, default=110)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    targets = {s.replace("T ", "").replace("T", "").strip() for s in args.std}
    results = {}

    with tempfile.TemporaryDirectory() as td:
        pages = render_range(args.pdf, args.first, args.last, args.dpi, td)
        print(f"扫描 {len(pages)} 页 (PDF {args.first}~{args.last})", file=sys.stderr)
        for i, (num, path) in enumerate(pages, 1):
            if not args.all and not targets:
                break
            head = ocr_head(path)
            norm = head.replace(" ", "")
            for m in STD_RE.finditer(norm):
                std = m.group(1)
                if args.all or std in targets:
                    key = f"T {std}"
                    # 同号取最小页
                    if key not in results or num < results[key][0]:
                        results[key] = (num, head.strip()[:60])
                    print(f"  PDF p{num}: {key} | {head.strip()[:50]}", file=sys.stderr)
            if i % 50 == 0:
                print(f"  ...{i}/{len(pages)}", file=sys.stderr)

    print("\n=== 结果 ===")
    for k in sorted(results):
        print(f"{k}\tPDF p{results[k][0]}\t{results[k][1]}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({k: v[0] for k, v in results.items()}, f, ensure_ascii=False, indent=2)
        print(f"\n-> {args.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
