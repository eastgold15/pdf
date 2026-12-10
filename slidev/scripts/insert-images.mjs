#!/usr/bin/env node
/**
 * 把 chXX.md 里的 <TODO-IMG:说明> 占位符替换为真实图片引用。
 *
 * 图片按编号命名（public/图T0603-1.png、public/公式T0603-1和T0603-2.png），
 * 与 extract-figures.py 的输出一致。
 *
 * 用法：
 *   node scripts/insert-images.mjs docs/chapters/ch04.md
 *   node scripts/insert-images.mjs docs/chapters/*.md --dry
 */
import { readFileSync, writeFileSync, existsSync, readdirSync } from 'node:fs'
import { join, dirname, basename } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const publicDir = join(root, 'public')

/** 从占位说明推断 public/ 下的文件名 */
function guessFilename(desc) {
  // 去掉「图」「公式」等前缀词，保留编号和名称
  const m = desc.match(/(图|公式)?\s*T?\s*0?(\d{4})\s*[-–—]\s*(\d+)\s*(.*)/)
  if (!m) return null
  const [, kind, std, num, rest] = m
  const prefix = kind === '公式' ? '公式' : '图'
  const title = rest.replace(/[（(].*$/, '').trim()
  const name = `${prefix}T${std}-${num}`
  return title ? `${name}${title}.png` : `${name}.png`
}

/** 在 public/ 里找一个编号匹配的文件（忽略标题差异） */
function findByNo(no) {
  if (!existsSync(publicDir) || !no) return null
  const files = readdirSync(publicDir).filter(f => f.endsWith('.png'))
  const exact = files.find(f => f === no + '.png')
  if (exact) return exact
  const loose = files.find(f => f.replace(/\s/g, '').startsWith(no.replace(/\s/g, '')))
  return loose || null
}

const dry = process.argv.includes('--dry')
const files = process.argv.slice(2).filter(a => !a.startsWith('--'))

for (const file of files) {
  const path = file.startsWith('/') ? file : join(root, file)
  if (!existsSync(path)) {
    console.log(`✗ ${file} 不存在`)
    continue
  }
  let content = readFileSync(path, 'utf8')
  let replaced = 0
  let missing = 0

  content = content.replace(
    /<TODO-IMG:([^>]+)>/g,
    (_all, desc) => {
      const guess = guessFilename(desc)
      const found = guess && existsSync(join(publicDir, guess))
        ? guess
        : findByNo((desc.match(/0?(\d{4})\s*[-–—]\s*(\d+)/) || []).slice(1).join('-'))
      if (!found) {
        missing++
        return `<TODO-IMG:${desc}>`
      }
      replaced++
      return `<img src="/${found}" class="h-48 object-contain" />`
    },
  )

  if (replaced || missing) {
    console.log(`${basename(file)}: 替换 ${replaced} 处，缺图 ${missing} 处`)
    if (!dry) writeFileSync(path, content, 'utf8')
  }
}
