#!/usr/bin/env python3
"""
由 scan-chapter-pages.py 的结果挑出目录所需章节的页码区间。

输入：.work/chapter-pages.json  —— 全书所有章的首页
输出：.work/chapter-ranges.json —— 目录清单里那些章的 [start, end] 区间

章区间 = [本章首页, 下一章首页 - 1]
    目录里的一章可能只列了部分标准（如第 15 章乳化沥青列了 7 个标准），
    但这些标准在书中都连续排布在该章范围内，因此整章导出即可覆盖。

用法：
    python3 scripts/chapter-ranges.py --pages .work/chapter-pages.json \
        --json .work/chapter-ranges.json
"""
import argparse
import json
import os
import sys

# 目录清单（章节 → 标准号列表）
TOC = {
    4: ["T 0603"],
    5: ["T 0604", "T 0605", "T 0606"],
    7: ["T 0609", "T 0610"],
    8: ["T 0620"],
    9: ["T 0662"],
    11: ["T 0611"],
    12: ["T 0616"],
    14: ["T 0621"],
    15: ["T 0622", "T 0651", "T 0655", "T 0652", "T 0653", "T 0654", "T 0658"],
    19: ["T 0702", "T 0703"],
    20: ["T 0711"],
    21: ["T 0709", "T 0710"],
    24: ["T 0719"],
    26: ["T 0730"],
    27: ["T 0735", "T 0722"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True, help="scan-chapter-pages.py 的输出 JSON")
    ap.add_argument("--json", default=None)
    args = ap.parse_args()

    pages = json.load(open(args.pages, encoding="utf-8"))
    by_ch = {int(r["chapter"]): r for r in pages}

    result = {}
    problems = []
    for chap in sorted(TOC):
        if chap not in by_ch:
            problems.append(f"第{chap}章: 未定位到章首页")
            continue
        r = by_ch[chap]
        result[str(chap)] = {
            "chapter": chap,
            "start": r["start"],
            "end": r["end"],
            "count": r["count"],
            "standards": TOC[chap],
        }

    total = sum(r["count"] for r in result.values())
    for chap in sorted(result):
        r = result[chap]
        stdlist = ", ".join(r["standards"])
        print(f"第{chap:>2}章  p{r['start']}-p{r['end']} ({r['count']} 页)  [{stdlist}]")
    print(f"\n合计 {len(result)} 章 / {total} 页")

    # 手工验证过的锚点：扫描结果必须与之一致
    anchor_file = os.path.join(os.path.dirname(os.path.abspath(args.pages)), "known-anchors.json")
    if os.path.exists(anchor_file):
        anchors = json.load(open(anchor_file, encoding="utf-8"))
        print("\n=== 锚点校验 ===")
        for k, v in anchors.items():
            if k.startswith("_"):
                continue
            got = by_ch.get(int(k), {}).get("start")
            ok = "✔" if got == v else "✘"
            print(f"  {ok} 第{k}章: 期望 p{v}, 实得 {f'p{got}' if got else '未定位'}")

    if problems:
        print("\n=== 问题 ===", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        sys.exit(1)

    if args.json:
        json.dump(result, open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"-> {args.json}", file=sys.stderr)


if __name__ == "__main__":
    main()
