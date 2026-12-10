#!/usr/bin/env python3
"""
定位 JTG 3410-2025 各章首页（PDF 物理页）。

原理（版式特征，实测自扫描版）：
    页面自上而下：
        y≈104   页眉（章名 或 规程名）—— 每页都有，奇偶页交替
        y≈240   「N 章名」大标题          —— 仅章首页有，且以数字开头
        y≈366   「T 06xx—20xx 标准名」    —— 章首页与各标准首页都有
        y≈441+  正文
    因此判据是：存在一行，位于 y∈[200,340] 区间，以阿拉伯数字开头且含中文。

    章区间 = [本章首页, 下一章首页 - 1]

只 OCR 每页顶部 400px，比整页 OCR 快数倍；完全本地 tesseract，不联网。

用法：
    python3 scripts/scan-chapter-pages.py --pdf book.pdf --json .work/chapter-pages.json
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image

# 章标题行的纵向位置范围（130dpi，实测 238~250）
TITLE_TOP_MIN = 200
TITLE_TOP_MAX = 300

# 章标题字高下限：章标题 ~24~44，正文小节标题（如「2 仪具与材料」）~20
MIN_TITLE_HEIGHT = 23

# 已知章名（数字 -> 章名）。用于：
#   1. OCR 把章名里的字认错时（如「稀释沥青」→「血释沥青」）仍能校正
#   2. 兜底校验，避免把正文小节标题误判成章首页
KNOWN_CHAPTERS = {
    1: "总则", 2: "术语和符号", 3: "沥青取样和试样准备", 4: "沥青密度",
    5: "沥青三大基本指标", 6: "沥青成分", 7: "沥青加速老化", 8: "沥青黏度",
    9: "沥青黏韧性弹性恢复和黏聚性", 10: "沥青性能", 11: "沥青施工性能",
    12: "沥青与集料黏附性", 13: "沥青其他", 14: "稀释沥青", 15: "乳化沥青",
    16: "泡沫沥青", 17: "沥青混合料取样和试样准备",
    18: "沥青混合料强度", 19: "沥青混合料成型试件",
    20: "沥青混合料密度与含水率", 21: "沥青混合料马歇尔",
    22: "沥青混合料高温性能", 23: "沥青混合料低温性能",
    24: "沥青混合料高温性能", 25: "沥青混合料疲劳性能",
    26: "沥青混合料水敏感性能", 27: "沥青混合料成分",
    28: "沥青混合料表面特性", 29: "沥青混合料施工性能",
    30: "沥青混合料析漏与飞散", 31: "浇注式沥青混合料",
}

# 「数字 + 中文」开头。
# 中间允许夹杂 OCR 噪声字符（引号 “ ” 、破折号、点等）：
#   实际 OCR 结果形如 '9”沥青黏万性.弹性恢复和秋聚性'
#   若不放宽，引号会把数字与中文隔断，导致漏检。
TITLE_RE = re.compile(
    r"^\s*([0-9]{1,2})\s*[^\s一-鿿]{0,3}?\s*([一-鿿][一-鿿\s、，\.]{2,25})\s*$"
)
# 只有中文的续行（OCR 把「6」与「沥青成分」拆成两行时的第二行）
NAME_ONLY_RE = re.compile(r"^\s*([一-鿿][一-鿿\s、，\.]{2,25})\s*$")


def tess_env():
    env = dict(os.environ)
    user_td = os.path.expanduser("~/.local/share/tessdata")
    if os.path.isdir(user_td):
        env["TESSDATA_PREFIX"] = user_td
    return env


def render(pdf, page, dpi, outdir):
    prefix = os.path.join(outdir, "p")
    for f in os.listdir(outdir):
        os.remove(os.path.join(outdir, f))
    subprocess.run(
        ["pdftoppm", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), pdf, prefix],
        capture_output=True,
    )
    for n in sorted(os.listdir(outdir)):
        if n.endswith(".png"):
            return os.path.join(outdir, n)
    return None


def ocr_top(path, height=400):
    img = Image.open(path)
    crop = img.crop((0, 0, img.width, min(height, img.height)))
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "t.png")
        crop.save(p)
        r = subprocess.run(
            ["tesseract", p, "stdout", "-l", "chi_sim", "--psm", "6",
             "-c", "tessedit_create_tsv=1"],
            capture_output=True, env=tess_env(),
        )
        return r.stdout.decode("utf-8", errors="replace")


def parse_lines(tsv_text):
    """按 tesseract 原生 line 编号聚类成行，返回 [(top, med_height, text)]

    注意：不能用 top//10 自行聚类——同一行的字 top 会有几像素抖动，
    会被拆散。tesseract 的 (block, par, line) 三元组才是可靠的行标识。
    """
    groups = {}
    for line in tsv_text.splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12:
            continue
        text = f[11].strip()
        if not text:
            continue
        try:
            left, top, height = int(f[6]), int(f[7]), int(f[9])
        except ValueError:
            continue
        key = (f[2], f[3], f[4])   # block, par, line
        groups.setdefault(key, []).append((text, top, height, left))

    out = []
    for ws in groups.values():
        ws.sort(key=lambda x: x[3])   # 按 left 排
        text = "".join(w[0] for w in ws)
        heights = sorted(w[2] for w in ws)
        med = heights[len(heights) // 2]
        out.append((min(w[1] for w in ws), med, text))
    out.sort(key=lambda x: x[0])
    return out


def levenshtein(a, b):
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def correct_chapter(num, name):
    """用已知章名校正 OCR 错字。

    「14 血释沥青」→ 已知第 14 章是「稀释沥青」，编辑距离 1 → 校正。
    注意：第 22、24 章章名相同，故仅在「章号与章名不一致」时才做校正，
          且校正结果必须与 OCR 读出的章号相差不超过 1，避免跨章误配。
    """
    known = KNOWN_CHAPTERS.get(num)
    if known is None:
        return num, name
    # 章号与章名本来就对得上 —— 直接采信
    if levenshtein(name, known) <= max(1, len(known) // 3):
        return num, known
    # 对不上：找编辑距离最小的候选章（限定在 num-1 / num / num+1）
    best = None
    for cand in (num - 1, num, num + 1):
        kname = KNOWN_CHAPTERS.get(cand)
        if kname is None:
            continue
        d = levenshtein(name, kname)
        if d <= max(1, len(kname) // 3):
            if best is None or d < best[0]:
                best = (d, cand, kname)
    if best:
        return best[1], best[2]
    return num, name


def find_chapter_title(text):
    """返回 (章号, 章名) 或 None

    两道过滤：
      1. 位置与字高 —— 章标题行在 y∈[200,300]、字高 ≥23
      2. 章名白名单 —— 章名必须能对上已知章名表（允许 OCR 错字）
         否则像正文里的「7 试验步骤」这种小节标题会被误判成章首页
    """
    for top, med, line in parse_lines(text):
        if not (TITLE_TOP_MIN <= top <= TITLE_TOP_MAX):
            continue
        if med < MIN_TITLE_HEIGHT:
            continue
        m = TITLE_RE.match(line)
        if not m:
            continue
        num = int(m.group(1))
        if not (1 <= num <= 40):
            continue
        name = re.sub(r"\s+", "", m.group(2))
        if len(name) < 2:
            continue

        # 白名单校验：章名必须与已知章名高度接近
        cnum, cname = correct_chapter(num, name)
        known = KNOWN_CHAPTERS.get(cnum)
        if known is None:
            continue
        if levenshtein(cname, known) > max(1, len(known) // 3):
            continue          # 不像任何已知章名 —— 判为正文小节标题
        return cnum, cname
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--first", type=int, default=13)
    ap.add_argument("--last", type=int, default=623)
    ap.add_argument("--dpi", type=int, default=130)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    found = {}   # 章号 -> 首页
    with tempfile.TemporaryDirectory() as td:
        for page in range(args.first, args.last + 1):
            p = render(args.pdf, page, args.dpi, td)
            if not p:
                continue
            hit = find_chapter_title(ocr_top(p))
            if hit:
                num, name = hit
                if num not in found:
                    found[num] = page
                    print(f"p{page}: 第{num}章 {name}", file=sys.stderr)
            if page % 50 == 0:
                print(f"  p{page}/{args.last} 已定位 {len(found)} 章", file=sys.stderr)

    ordered = sorted(found.items(), key=lambda kv: kv[1])
    result = []
    for i, (num, page) in enumerate(ordered):
        end = ordered[i + 1][1] - 1 if i + 1 < len(ordered) else args.last
        result.append({
            "chapter": num,
            "start": page,
            "end": end,
            "count": end - page + 1,
        })

    print(f"\n{'章':>4}  {'PDF 页区间':>16}  页数")
    for r in result:
        print(f"{r['chapter']:>4}  p{r['start']:>4} - p{r['end']:<4}  {r['count']:>4}")

    if args.json:
        json.dump(result, open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"\n-> {args.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
