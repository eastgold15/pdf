#!/usr/bin/env bash
# 从 PDF 导出指定页范围的页面图片到 .work/
#
# 用法:
#   ./scripts/export-pages.sh ch05 53 67        # 导出 PDF 第 53~67 页
#
# 命名规范: <章号>-<PDF页码3位>.png  (如 ch05-053.png)
#
# 注意: poppler 遇 JP2 错误会中断批量渲染，必须逐页渲染。
set -euo pipefail

PDF_DIR="$(cd "$(dirname "$0")/.." && pwd)/pdf"
WORK_DIR="$(cd "$(dirname "$0")/.." && pwd)/.work"
PDF="$(find "$PDF_DIR" -maxdepth 1 -name '*.pdf' | head -1)"

CH="${1:?用法: export-pages.sh <章号> <起始页> <结束页>}"
FIRST="${2:?起始页}"
LAST="${3:?结束页}"
DPI="${4:-200}"

mkdir -p "$WORK_DIR"

echo "PDF: $PDF"
echo "导出 ${CH} 第 ${FIRST}~${LAST} 页 @ ${DPI}dpi → $WORK_DIR"

for p in $(seq "$FIRST" "$LAST"); do
  out="$WORK_DIR/${CH}-$(printf '%03d' "$p").png"
  if [[ -f "$out" ]]; then
    echo "  跳过 p$p（已存在）"
    continue
  fi
  # 逐页渲染，避开 poppler 的 JP2 批量中断问题
  tmp_prefix="$WORK_DIR/.tmp_${CH}_${p}"
  pdftoppm -png -r "$DPI" -f "$p" -l "$p" "$PDF" "$tmp_prefix" 2>/dev/null || true
  produced=$(ls "$WORK_DIR"/.tmp_${CH}_${p}*.png 2>/dev/null | head -1 || true)
  if [[ -n "$produced" ]]; then
    mv "$produced" "$out"
    rm -f "$WORK_DIR"/.tmp_${CH}_${p}*.png
    echo "  p$p → $(basename "$out")"
  else
    echo "  p$p ✗ 渲染失败"
  fi
done

echo "完成：$(ls "$WORK_DIR" | rg -c "^${CH}-" || echo 0) 个文件"
