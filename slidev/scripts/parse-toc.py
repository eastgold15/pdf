#!/usr/bin/env python3
"""
从 OCR 出来的目录文本中解析「标准号 → 起始印刷页码」映射。

输入：OCR 文本（每行形如 "T0603—2025 沥青密度与相对密度试验ssss 2"）
输出：{标准号: 印刷页码}

页码在行尾，被 OCR 的点线引导符（s/~/…）污染，需要用正则剥离。
"""
import re
import sys
import json

# 标准号：T 0603 或 T0603。
# OCR 破折号误读多样：- _ — － 甚至中文「一」(U+4E00)
STD_RE = re.compile(r"[TＴ]\s*0?(\d{4})\s*[-–—_－一]?\s*(\d{2,4})")
# 行尾页码：前面可能有任意噪声字符（引导点线被识别成 s/n/e 等）
PAGE_RE = re.compile(r"(\d{1,3})\s*$")


def extract_page(tail):
    """从标准号之后的文本里提取页码。

    OCR 常把点线引导符读成 s/n/e/o 等字母，页码可能：
      - 紧跟行尾（'...ss 2'）
      - 与噪声粘连（'...se85'）—— 这时难以区分，跳过
    """
    t = tail.rstrip()
    # 只取尾部「空白 + 数字」的形式，避免把标题里的数字当页码
    pm = re.search(r"(?:^|\s)(\d{1,3})\s*$", t)
    if pm:
        return int(pm.group(1))
    return None


def parse(text):
    mapping = {}
    for line in text.splitlines():
        m = STD_RE.search(line)
        if not m:
            continue
        std = f"T {m.group(1)}"
        tail = line[m.end():]
        page = extract_page(tail)
        if page is None:
            continue
        if page <= 0 or page > 700:
            continue
        # 同号取最小页码（目录中可能出现重复引用）
        if std not in mapping or page < mapping[std]:
            mapping[std] = page
    return mapping


def main():
    if len(sys.argv) < 2:
        print("用法: parse-toc.py <ocr.txt> [--json out.json]", file=sys.stderr)
        sys.exit(1)
    text = open(sys.argv[1], encoding="utf-8").read()
    mapping = parse(text)
    for std in sorted(mapping):
        print(f"{std}\t{mapping[std]}")
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(mapping, f, ensure_ascii=False, indent=2)
        print(f"\n-> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
