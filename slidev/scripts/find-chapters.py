#!/usr/bin/env python3
"""
扫描 PDF，定位各章首页（章标题 + 标准号大标题）。

原理：每章首页版式固定 —— 页面上部是「N 章标题」，
        紧接着是「T 06xx—20xx 标准名称」。这两个标题字号明显大于正文，
        用「字号显著大于正文的行」来识别。

输出：每章 -> PDF 页码
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image

STD_RE = re.compile(r"[TＴ]\s*0?(\d{4})\s*[-–—_－一]?\s*(\d{2,4})")
# 章标题：数字 + 中文，空格分隔
CHAPTER_RE = re.compile(r"^\s*(\d{1,2})\s+([一-鿿][^\n]{2,20})\s*$")

# JTG 3410-2025 的章名（数字 OCR 常出错，用章名兜底）
KNOWN_CHAPTERS = [
    (1, "总则"),
    (2, "术语和符号"),
    (3, "沥青取样和试样准备"),
    (4, "沥青密度"),
    (5, "沥青三大基本指标"),
    (6, "沥青流变"),
    (7, "沥青加速老化"),
    (8, "沥青黏度"),
    (9, "沥青黏韧性弹性恢复和黏聚性"),
    (10, "沥青性能"),
    (11, "沥青施工性能"),
    (12, "沥青与集料黏附性"),
    (13, "沥青其他"),
    (14, "稀释沥青"),
    (15, "乳化沥青"),
    (16, "沥青混合料"),
    (17, "沥青混合料试验"),
    (18, "沥青混合料强度"),
    (19, "沥青混合料成型试件"),
    (20, "沥青混合料密度与含水率"),
    (21, "沥青混合料马歇尔"),
    (22, "沥青混合料高温性能"),
    (23, "沥青混合料低温性能"),
    (24, "沥青混合料高温性能"),
    (25, "沥青混合料疲劳性能"),
    (26, "沥青混合料水敏感性"),
    (27, "沥青混合料成分"),
]


def tess_env():
    env = dict(os.environ)
    user_td = os.path.expanduser("~/.local/share/tessdata")
    if os.path.isdir(user_td):
        env["TESSDATA_PREFIX"] = user_td
    return env


def render(pdf, page, dpi, outdir):
    prefix = os.path.join(outdir, "p")
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), pdf, prefix],
        capture_output=True,
    )
    for n in sorted(os.listdir(outdir)):
        if n.startswith("p") and n.endswith(".png"):
            return os.path.join(outdir, n)
    return None


def ocr_words(path):
    """OCR 返回 [(text, height, top, left)] —— height 用来判断字号"""
    r = subprocess.run(
        ["tesseract", path, "stdout", "-l", "chi_sim", "-c", "tessedit_create_tsv=1"],
        capture_output=True, env=tess_env(),
    )
    text = r.stdout.decode("utf-8", errors="replace")
    if not text.strip():
        return []
    lines = text.splitlines()
    header = lines[0].split("\t")
    idx = {n: i for i, n in enumerate(header)}
    out = []
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) < len(header):
            continue
        w = parts[idx["text"]].strip()
        if not w:
            continue
        out.append({
            "text": w,
            "h": int(parts[idx["height"]]),
            "top": int(parts[idx["top"]]),
            "left": int(parts[idx["left"]]),
        })
    return out


def analyze(path, min_h=28):
    """返回该页的 (章号, 章名, 标准号) 候选"""
    words = ocr_words(path)
    if not words:
        return None

    img = Image.open(path)
    header_limit = int(img.height * 0.09)   # 页眉区域，每页都印着章名，排除

    # 大字：绝对高度阈值（章标题 ~45px、标准号 ~37px，正文 ~20px @130dpi）
    big = [w for w in words if w["h"] >= min_h and w["top"] > header_limit]
    if not big:
        return None

    # 按 top 聚类成行（同一行 top 接近）
    big.sort(key=lambda w: w["top"])
    lines = []
    for w in big:
        if lines and abs(w["top"] - lines[-1][0]["top"]) <= max(8, w["h"] // 3):
            lines[-1].append(w)
        else:
            lines.append([w])

    chapter = None
    std = None
    for line in lines:
        line.sort(key=lambda w: w["left"])
        text = "".join(w["text"] for w in line)
        norm = text.replace(" ", "")
        if chapter is None:
            m = CHAPTER_RE.match(text)
            if m and int(m.group(1)) <= 40:
                chapter = (int(m.group(1)), m.group(2))
        if std is None:
            m = STD_RE.search(norm)
            if m:
                std = f"T {m.group(1)}"

    # 章号被 OCR 漏掉时：章名行左侧若有孤立数字词，即为章号
    if chapter is None:
        for line in lines:
            line.sort(key=lambda w: w["left"])
            name = "".join(w["text"] for w in line)
            if not re.match(r"^[一-鿿]", name):
                continue
            # 在同一行左侧 120px 内找孤立数字
            left_x = line[0]["left"]
            for w in line:
                if w["left"] >= left_x:
                    break
                if re.fullmatch(r"\d{1,2}", w["text"]):
                    chapter = (int(w["text"]), name)
                    break
            if chapter:
                break

    # 章号完全缺失时，用章名反查已知章节表（排除页眉）
    if chapter is None:
        full = " ".join(w["text"] for w in words if w["top"] > header_limit).replace(" ", "")
        for num, name in KNOWN_CHAPTERS:
            if name in full:
                chapter = (num, name)
                break

    return chapter, std


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--first", type=int, default=13)
    ap.add_argument("--last", type=int, required=True)
    ap.add_argument("--dpi", type=int, default=130)
    args = ap.parse_args()

    found = []
    with tempfile.TemporaryDirectory() as td:
        for page in range(args.first, args.last + 1):
            p = render(args.pdf, page, args.dpi, td)
            if not p:
                continue
            try:
                res = analyze(p)
            except Exception as e:
                res = None
            for f in os.listdir(td):
                os.remove(os.path.join(td, f))
            if res and res[0]:
                chap, std = res
                found.append((page, chap, std))
                print(f"p{page}: 第{chap[0]}章 {chap[1]}" + (f"  [{std}]" if std else ""), file=sys.stderr)

    print("\n=== 章首页 ===")
    for page, chap, std in found:
        print(f"第{chap[0]:>2}章  PDF p{page:<4} {chap[1]}   {std or ''}")


if __name__ == "__main__":
    main()
