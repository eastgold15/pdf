#!/usr/bin/env bash
# 按 chapter-ranges.json 批量导出各章页面图片到 .work/
#
# 用法:
#   ./scripts/export-chapters.sh                     # 导出全部章节
#   ./scripts/export-chapters.sh 4 5 7               # 只导出指定章节
#   ./scripts/export-chapters.sh --dpi 200
#
# 命名规范: ch<章号>-<PDF页码3位>.png  (如 ch05-053.png)
#
# 注意: poppler 遇 JP2 错误可能中断批量渲染，故逐页渲染。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PDF_DIR="$ROOT/pdf"
WORK_DIR="$ROOT/.work"
RANGES="$WORK_DIR/chapter-ranges.json"
PDF="$(find "$PDF_DIR" -maxdepth 1 -name '*.pdf' | head -1)"

DPI=200
CHAPTERS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dpi) DPI="$2"; shift 2 ;;
    *) CHAPTERS+=("$1"); shift ;;
  esac
done

[[ -f "$RANGES" ]] || { echo "缺少 $RANGES，先跑 chapter-ranges.py" >&2; exit 1; }
[[ -f "$PDF" ]] || { echo "缺少 PDF" >&2; exit 1; }
mkdir -p "$WORK_DIR"

# 用 python 读 json 展开成 "章 起 止" 行
# 注意：数组为空时不能传空字符串，否则 sel 会变成 {''} 把所有章节过滤掉
plan=$(python3 - "$RANGES" ${CHAPTERS[@]+"${CHAPTERS[@]}"} <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
sel = {a for a in sys.argv[2:] if a}
for ch in sorted(d, key=int):
    if sel and ch not in sel:
        continue
    r = d[ch]
    print(ch, r["start"], r["end"])
PY
)

[[ -n "$plan" ]] || { echo "没有需要导出的章节" >&2; exit 1; }

total=0; failed=0; skipped=0
while read -r ch first last; do
  [[ -n "$ch" ]] || continue
  echo "=== 第${ch}章  PDF p${first}~${last} @ ${DPI}dpi"
  for p in $(seq "$first" "$last"); do
    out="$WORK_DIR/ch$(printf '%02d' "$ch")-$(printf '%03d' "$p").png"
    if [[ -f "$out" ]]; then
      skipped=$((skipped+1))
      continue
    fi
    tmp_prefix="$WORK_DIR/.tmp_${ch}_${p}"
    rm -f "$WORK_DIR"/.tmp_${ch}_${p}*.png
    pdftoppm -png -r "$DPI" -f "$p" -l "$p" "$PDF" "$tmp_prefix" 2>/dev/null || true
    produced=$(ls "$WORK_DIR"/.tmp_${ch}_${p}*.png 2>/dev/null | head -1 || true)
    if [[ -n "$produced" ]]; then
      mv "$produced" "$out"
      rm -f "$WORK_DIR"/.tmp_${ch}_${p}*.png
      total=$((total+1))
    else
      echo "  p$p ✗ 渲染失败"
      failed=$((failed+1))
    fi
  done
done <<< "$plan"

echo
echo "完成：新导出 $total 页，已存在跳过 $skipped 页，失败 $failed 页"
echo "当前 .work/ 章节图共 $(ls "$WORK_DIR" | rg -c '^ch[0-9]{2}-[0-9]{3}\.png$' || echo 0) 张"
