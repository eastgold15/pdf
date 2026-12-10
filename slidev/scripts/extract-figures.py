#!/usr/bin/env python3
"""
从 PDF 页面图像中裁出插图（含图题），输出到 slidev/public/。

设计思路：
    仪器插图在标准书里几乎总是「线框图 + 下方图题」的版式。
    与其用连通域去猜图块边界（线框图会碎成几十块），不如：
      1. OCR 全文，找出所有「图 T 0603-1」这类图题行及其像素位置
      2. 图题正上方、同一栏宽度内的非空区域，就是插图本体
      3. 图 + 图题合并为一个裁剪框

用法：
    # 从 PDF 渲染页面再裁
    python3 scripts/extract-figures.py --pdf book.pdf --out public/

    # 直接处理已有页面图片
    python3 scripts/extract-figures.py --images page1.png page2.png --out public/

    # 只列出检测到的图题，不裁图
    python3 scripts/extract-figures.py --pdf book.pdf --out public/ --list-only

依赖：poppler(pdftoppm) + tesseract(chi_sim) + Pillow + numpy
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

# 图题模式：图 T 0603-1 / 图T0603-1 / 图 4-1
CAPTION_RE = re.compile(r"图\s*[TＴ]?\s*0?(\d{4})\s*[-–—\-~]\s*(\d+)")


def tessdata_env():
    """指向用户目录的中文 tessdata（系统包缺 chi_sim）"""
    env = dict(os.environ)
    user_td = os.path.expanduser("~/.local/share/tessdata")
    if os.path.isdir(user_td):
        env["TESSDATA_PREFIX"] = user_td
    return env


def ocr_lines(img, lang="chi_sim"):
    """OCR 一张图，返回 [(文本, 上y, 下y, 左x, 右x)]"""
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "p.png")
        img.save(p)
        r = subprocess.run(
            ["tesseract", p, "stdout", "-l", lang, "-c", "tessedit_create_tsv=1"],
            capture_output=True, env=tessdata_env(),
        )
        text = r.stdout.decode("utf-8", errors="replace")
        if not text.strip():
            return []
        lines = text.splitlines()
        rows = []
        header = lines[0].split("\t")
        idx = {name: i for i, name in enumerate(header)}
        need = ["text", "left", "top", "width", "height", "line_num", "block_num", "par_num"]
        if not all(n in idx for n in need):
            return []
        # 按 (block, par, line) 聚合
        groups = {}
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) < len(header):
                continue
            word = parts[idx["text"]].strip()
            if not word:
                continue
            key = (parts[idx["block_num"]], parts[idx["par_num"]], parts[idx["line_num"]])
            left = int(parts[idx["left"]])
            top = int(parts[idx["top"]])
            w = int(parts[idx["width"]])
            h = int(parts[idx["height"]])
            g = groups.setdefault(key, {"words": [], "l": left, "t": top, "r": left + w, "b": top + h})
            g["words"].append({"text": word, "left": left, "right": left + w})
            g["l"] = min(g["l"], left)
            g["t"] = min(g["t"], top)
            g["r"] = max(g["r"], left + w)
            g["b"] = max(g["b"], top + h)
        for g in groups.values():
            rows.append({
                "text": " ".join(w["text"] for w in g["words"]),
                "words": g["words"],
                "top": g["t"], "bottom": g["b"], "left": g["l"], "right": g["r"],
            })
    return rows


def normalize(text):
    """修正 OCR 常见误读：!→1, l→1 等（图题编号尾位最易出错）"""
    t = text.replace("！", "!").replace("｜", "|")
    t = re.sub(r"(?<=\d)\s*[!lI|](?=\D|$)", "1", t)   # 数字后紧跟误读字符
    t = re.sub(r"(?<=\d-)\s*[!lI|]", "1", t)            # 破折号后紧跟误读字符
    return t


def _is_caption_line(text):
    """
    判断一行是否是图题行（图题在图下方，形如「图 T 0603-1 玻璃比重瓶」）。

    要点：
      - 必须以「图」开头（正文里引用「如图 T 0603-1 所示」不算）
      - 行要短 —— 图题通常 < 30 字，正文段落很长
      - 用 normalize 后的文本判断（OCR 会把 1 读成 !）
    """
    t = normalize(text).replace(" ", "")
    if not t.startswith("图"):
        return False
    if len(t) > 30:
        return False
    return bool(CAPTION_RE.search(t))


def _same_column(a, b, max_vgap=28, h_overlap_ratio=0.3):
    """判断两行是否属于同一栏且垂直相邻（可安全合并）"""
    v_gap = b["top"] - a["bottom"]
    if v_gap < -4 or v_gap > max_vgap:
        return False
    # 水平需有重叠
    overlap = min(a["right"], b["right"]) - max(a["left"], b["left"])
    if overlap <= 0:
        return False
    width = min(a["right"] - a["left"], b["right"] - b["left"])
    return width > 0 and overlap / width >= h_overlap_ratio


def caption_span(group, std, num):
    """
    在图题行内定位「图 ... 标准号-序号」这段文字的横向范围。

    OCR 常把页码（如「— 28 —」）并进同一行，需要排除。
    """
    pattern = re.compile(rf"0?{re.escape(std)}\s*[-–—_－一]\s*0?{num}")
    for row in group:
        # 该行内逐词扫描，找到匹配编号的词
        x1 = None
        for w in row["words"]:
            if pattern.search(normalize(w["text"]).replace(" ", "")):
                x1 = w["right"]
                break
        if x1 is not None:
            # 从行首到编号结束
            left = row["left"]
            # 排除尾部页码：只取到编号后第一个词的右边界
            return left, min(x1, row["right"])
    # 退化：取整行
    return min(g["left"] for g in group), max(g["right"] for g in group)


def find_captions(img):
    """
    返回 [{'no':'T 0603-1','text':'图T0603-1 玻璃比重瓶', ...}]

    OCR 常把「图」和「T0603-2」拆成两行，因此按「图」行与后续行合并匹配。
    合并要求两行同栏且垂直相邻，避免把不同图题串在一起。
    """
    rows = ocr_lines(img)
    out = []
    i = 0
    while i < len(rows):
        group = [rows[i]]
        # 尝试向下合并同栏相邻行（最多 2 行）
        while len(group) < 3 and i + len(group) < len(rows):
            nxt = rows[i + len(group)]
            if not _same_column(group[-1], nxt):
                break
            group.append(nxt)

        combined = " ".join(g["text"] for g in group)
        norm = normalize(combined).replace(" ", "")
        m = CAPTION_RE.search(norm)
        # 只认真正的图题行（以「图」开头的短行）
        if m and _is_caption_line(combined):
            std, num = m.group(1), m.group(2)
            # 图题坐标只取图题文字本身的范围，排除同行尾部的页码
            cap_left, cap_right = caption_span(group, std, num)
            out.append({
                "no": f"T {std}-{num}",
                "std": std,
                "num": num,
                "text": combined.strip(),
                "top": min(g["top"] for g in group),
                "bottom": max(g["bottom"] for g in group),
                "left": cap_left,
                "right": cap_right,
            })
            i += len(group)
        else:
            i += 1

    # 去重：同一 no 只保留第一个
    seen = set()
    unique = []
    for c in out:
        if c["no"] in seen:
            continue
        seen.add(c["no"])
        unique.append(c)
    return unique


def ink_profile(img, cap, step=4):
    """图题上方区域的着墨行分布，用来定位图块顶部"""
    gray = np.array(img.convert("L"))
    h, w = gray.shape
    ink = (gray < 200)
    # 只在图题所在栏宽范围内统计
    x0 = max(0, cap["left"] - 200)
    x1 = min(w, cap["right"] + 200)
    col_ink = ink[:, x0:x1].sum(axis=1)
    return col_ink


def ink_bands(img, x0, x1, dark=200, min_h=2):
    """
    在列范围 [x0,x1) 内逐行统计着墨量，返回连续着墨行段：
    [(y_start, y_end), ...]
    """
    gray = np.array(img.convert("L"))
    h, w = gray.shape
    x0 = max(0, x0); x1 = min(w, x1)
    if x1 <= x0:
        return []
    ink = (gray[:, x0:x1] < dark).sum(axis=1)
    bands = []
    start = None
    gap = 0
    for y in range(h):
        if ink[y] > 0:
            if start is None:
                start = y
            gap = 0
        else:
            if start is not None:
                gap += 1
                if gap >= 2:   # 允许 1 行内的细白
                    if y - gap - start >= min_h:
                        bands.append((start, y - gap))
                    start = None
                    gap = 0
    if start is not None and h - start >= min_h:
        bands.append((start, h))
    return bands


def find_figure_bounds(img, cap):
    """
    定位插图边界。

    插图在版面上是「上下左右都有大片空白」的一块。
    做法：
      1. 在图题栏范围内找出所有连续着墨行段（bands）
      2. 图题紧邻的那个 band 是插图主体（正文文字段是连续多行的段落）
      3. 插图段的左右边界 = 该段内着墨列的左右极值
    """
    gray = np.array(img.convert("L"))
    h, w = gray.shape

    # 栏范围（比图题宽，插图通常更宽）
    cap_w = max(1, cap["right"] - cap["left"])
    pad = int(max(cap_w * 1.2, 300))
    x0 = max(0, cap["left"] - pad)
    x1 = min(w, cap["right"] + pad)

    bands = ink_bands(img, x0, x1)
    if not bands:
        return cap["top"], cap["bottom"], cap["left"], cap["right"]

    # 找图题紧邻的上一个 band（插图主体）
    fig_band = None
    for (bs, be) in bands:
        if be <= cap["top"] + 2:
            if fig_band is None or be > fig_band[1]:
                fig_band = (bs, be)
    if fig_band is None:
        fig_band = bands[0]

    # 该 band 内的左右着墨边界
    ink = (gray < 200)
    region = ink[fig_band[0]:fig_band[1], :]
    cols = region.any(axis=0)
    nz = np.nonzero(cols)[0]
    if len(nz) == 0:
        lx, rx = cap["left"], cap["right"]
    else:
        lx, rx = int(nz[0]), int(nz[-1])

    # 图题自身也要包含进来（图题在插图下方）
    lx = min(lx, cap["left"])
    rx = max(rx, cap["right"])
    return fig_band[0], cap["bottom"], lx, rx


def find_figure_bounds(img, cap):
    """
    确定插图边界：
      - 顶部：从图题向上找连续着墨区
      - 左右：只在图题所在栏内找（栏宽 = 图题宽度 + 适度外扩），
              避免把邻近栏的插图一起框进来
    """
    gray = np.array(img.convert("L"))
    h, w = gray.shape
    ink = (gray < 200)
    fig_top = find_figure_top(img, cap)

    # 栏范围：以图题为中心向外扩，插图通常比图题宽
    cap_w = max(1, cap["right"] - cap["left"])
    pad = int(max(cap_w * 1.2, 260))
    x0 = max(0, cap["left"] - pad)
    x1 = min(w, cap["right"] + pad)

    region = ink[fig_top:cap["top"], x0:x1]
    if region.size == 0:
        return fig_top, cap["bottom"], cap["left"], cap["right"]

    col_has = region.any(axis=0)
    # 找最长的连续着墨列区间
    best = (0, 0, 0)
    start = None
    for x in range(x1 - x0):
        if col_has[x]:
            if start is None:
                start = x
        else:
            if start is not None:
                if x - start > best[0]:
                    best = (x - start, start, x)
                start = None
    if start is not None and (x1 - x0 - start) > best[0]:
        best = (x1 - x0 - start, start, x1 - x0)

    if best[0] > 0:
        lx, rx = x0 + best[1], x0 + best[2]
    else:
        lx, rx = cap["left"], cap["right"]
    # 并上：图题自身的左右边界
    lx = min(lx, cap["left"])
    rx = max(rx, cap["right"])
    return fig_top, cap["bottom"], lx, rx


def clean_image(path, fuzz=8, grayscale=False, contrast=True):
    """去白边 + 可选灰度/增强"""
    tmp = path + ".tmp.png"
    cmd = ["magick", path, "-fuzz", f"{fuzz}%", "-trim", "+repage"]
    if grayscale:
        cmd += ["-colorspace", "Gray", "-normalize"]
        if contrast:
            cmd += ["-level", "5%,95%"]
    cmd += [tmp]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode == 0 and os.path.exists(tmp):
        os.replace(tmp, path)
        return True
    if os.path.exists(tmp):
        os.remove(tmp)
    return False


def safe_name(cap):
    """
    生成安全文件名：图T0603-1.png

    只用编号，不用 OCR 出的标题 —— OCR 标题常带错字（如「玻殉」「!」），
    标题在 md 里手写更可靠。
    """
    return f"图T{cap['std']}-{cap['num']}"


def render_pdf(pdf_path, out_dir, dpi=200):
    prefix = os.path.join(out_dir, "_page")
    subprocess.run(["pdftoppm", "-png", "-r", str(dpi), pdf_path, prefix], check=True)
    pages = []
    for name in sorted(os.listdir(out_dir)):
        if name.startswith("_page") and name.endswith(".png"):
            num = int(re.sub(r"\D", "", name[len("_page"):]) or 0)
            pages.append((num, os.path.join(out_dir, name)))
    return sorted(pages)


def main():
    ap = argparse.ArgumentParser(description="从 PDF/页面图中裁出插图（含图题）")
    ap.add_argument("--pdf", help="PDF 路径")
    ap.add_argument("--images", nargs="*", default=[], help="已有页面图片")
    ap.add_argument("--out", default="public", help="输出目录")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--std", help="只处理该标准号前缀，如 0603")
    ap.add_argument("--list-only", action="store_true", help="只列出图题，不裁图")
    ap.add_argument("--no-enhance", action="store_true", help="不做灰度增强")
    ap.add_argument("--json", help="把检测结果写入该 JSON 文件")
    args = ap.parse_args()

    if not args.pdf and not args.images:
        ap.error("需要 --pdf 或 --images")

    os.makedirs(args.out, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="figextract_")
    try:
        if args.pdf:
            pages = render_pdf(args.pdf, tmpdir, args.dpi)
        else:
            pages = [(i + 1, os.path.abspath(p)) for i, p in enumerate(args.images)]

        all_results = []
        for num, path in pages:
            img = Image.open(path).convert("RGB")
            caps = find_captions(img)
            if not caps:
                continue
            print(f"\n=== 页 {num} ({os.path.basename(path)}) ===")
            for cap in caps:
                if args.std and cap["std"] != args.std:
                    continue
                t, b, l, r = find_figure_bounds(img, cap)
                name = safe_name(cap)
                print(f"  [{cap['no']}] {cap['text']}")
                print(f"      裁剪框: x={l} y={t} w={r-l} h={b-t}")
                if args.list_only:
                    continue
                out_path = os.path.join(args.out, name + ".png")
                sub = img.crop((max(0, l - 6), max(0, t - 6),
                                min(img.width, r + 6), min(img.height, b + 6)))
                sub.save(out_path)
                clean_image(out_path, grayscale=not args.no_enhance)
                size = Image.open(out_path).size
                print(f"      -> {out_path} {size[0]}x{size[1]}")
                all_results.append({
                    "page": num, "no": cap["no"], "text": cap["text"],
                    "file": os.path.basename(out_path), "size": list(size),
                })
        if args.json:
            with open(args.json, "w", encoding="utf-8") as f:
                json.dump(all_results, f, ensure_ascii=False, indent=2)
            print(f"\n检测结果已写入 {args.json}")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    main()
