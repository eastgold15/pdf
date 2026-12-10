#!/usr/bin/env node
// 从页面截图中裁出"仪器插图 + 图题行"的上下文裁切工具（semantic context-crop 思路）。
//
// 为什么不能只抽内嵌图：图题（如"图 T 0603-1 玻璃比重瓶"）是独立文本对象，
// 不属于插图图片本身。因此正确做法是——把整页截图按区域裁切，让图题行一并落入裁切框。
//
// 用法：
//   bun scripts/crop-figure.mjs <input> <out-name> <geometry> [options]
//   node scripts/crop-figure.mjs <input> <out-name> <geometry> [options]
//
//   geometry  ImageMagick 裁切几何：WxH+X+Y，例如 400x520+80+120
//             （框要同时罩住插图主体与下方图题行）
//
// 选项：
//   --pad N     裁切框四周外扩 N px（自动夹到图片边界内），防止切到图题/引线，默认 0
//   --trim      裁切后自动去除外围空白（-fuzz 5% -trim），得到紧凑成图
//   --fuzz P    配合 --trim 的容差百分比，默认 5
//   --border N  成图四周加 N px 白边（美观留白），默认 0
//   --out DIR   输出目录，默认 public/
//
// 辅助：
//   bun scripts/crop-figure.mjs --dims <input>     打印 "宽 高"，便于估算裁切框
//
// 命名规范（脚本强制去除文件名中所有空白）：
//   插图  图T0603-1_玻璃比重瓶.png
//   公式  式T0603-1_相对密度.png
// 例：
//   bun scripts/crop-figure.mjs page07.png 图T0604-1_针入度仪 420x560+70+90 --pad 6 --trim --border 8

import { execFileSync } from 'node:child_process'
import { mkdirSync, existsSync } from 'node:fs'
import { join, resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')

function fail(msg) {
  console.error(`[crop-figure] ${msg}`)
  process.exit(1)
}

function run(args) {
  return execFileSync('magick', args, { encoding: 'utf8' })
}

function parseArgs(argv) {
  const opt = { pad: 0, trim: false, fuzz: 5, border: 0, out: join(ROOT, 'public') }
  const pos = []
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a === '--pad') opt.pad = Number(argv[++i])
    else if (a === '--trim') opt.trim = true
    else if (a === '--fuzz') opt.fuzz = Number(argv[++i])
    else if (a === '--border') opt.border = Number(argv[++i])
    else if (a === '--out') opt.out = resolve(argv[++i])
    else if (a === '--dims') opt.dims = true
    else pos.push(a)
  }
  return { opt, pos }
}

const { opt, pos } = parseArgs(process.argv.slice(2))

// --dims 模式：仅打印尺寸
if (opt.dims) {
  const input = pos[0]
  if (!input || !existsSync(input)) fail(`找不到输入图片：${input}`)
  process.stdout.write(run(['identify', '-format', '%w %h', input]).trim() + '\n')
  process.exit(0)
}

const [input, rawName, geometry] = pos
if (!input || !rawName || !geometry) {
  fail('用法：crop-figure.mjs <input> <out-name> <geometry> [--pad N] [--trim] [--fuzz P] [--border N] [--out DIR]')
}
if (!existsSync(input)) fail(`找不到输入图片：${input}`)

// 解析 WxH+X+Y
const m = /^(\d+)x(\d+)\+(\d+)\+(\d+)$/.exec(geometry)
if (!m) fail(`geometry 需为 WxH+X+Y 形式，收到：${geometry}`)
let [, w, h, x, y] = m.map(Number)

// 读取原图尺寸，用于 --pad 夹边
const [W, H] = run(['identify', '-format', '%w %h', input]).trim().split(/\s+/).map(Number)

// 外扩 pad 并夹到 [0,W]x[0,H]
if (opt.pad > 0) {
  x = Math.max(0, x - opt.pad)
  y = Math.max(0, y - opt.pad)
  w = Math.min(W - x, w + opt.pad * 2)
  h = Math.min(H - y, h + opt.pad * 2)
}
if (x + w > W || y + h > H) fail(`裁切框越界：${w}x${h}+${x}+${y}，原图 ${W}x${H}`)

// 输出名：去除所有空白，补 .png
const name = rawName.replace(/\s+/g, '') + (/\.(png|jpe?g|webp)$/i.test(rawName) ? '' : '.png')
mkdirSync(opt.out, { recursive: true })
const outPath = join(opt.out, name)

const args = [input, '-crop', `${w}x${h}+${x}+${y}`, '+repage']
if (opt.trim) args.push('-fuzz', `${opt.fuzz}%`, '-trim', '+repage')
if (opt.border > 0) args.push('-bordercolor', 'white', '-border', String(opt.border))
args.push(outPath)
run(args)

console.log(`[crop-figure] ${input} -> ${outPath}  (${w}x${h}+${x}+${y}${opt.trim ? ' trim' : ''})`)
