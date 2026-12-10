#!/usr/bin/env node
// 生成 docs/chapters/chXX.md 骨架 与 docs/toc.md 目录页
import { writeFileSync, mkdirSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const outDir = join(root, 'docs', 'chapters')

/** @type {{file:string,title:string,subtitle:string,standards:[string,string][]}[]} */
const chapters = [
  {
    file: 'ch04',
    title: '第4章 沥青密度',
    subtitle: '沥青密度与相对密度试验',
    standards: [['T 0603—2025', '沥青密度与相对密度试验']],
  },
  {
    file: 'ch05',
    title: '第5章 沥青三大基本指标',
    subtitle: '针入度 · 延度 · 软化点',
    standards: [
      ['T 0604—2011', '沥青针入度试验'],
      ['T 0605—2011', '沥青延度试验'],
      ['T 0606—2011', '沥青软化点试验'],
    ],
  },
  {
    file: 'ch07',
    title: '第7章 沥青加速老化',
    subtitle: '薄膜加热老化 · 旋转薄膜加热老化',
    standards: [
      ['T 0609—2011', '沥青薄膜加热老化试验 (TFOT法)'],
      ['T 0610—2011', '沥青旋转薄膜加热老化试验 (RTFOT法)'],
    ],
  },
  {
    file: 'ch08',
    title: '第8章 沥青黏度',
    subtitle: '真空毛细管法动力黏度',
    standards: [['T 0620—2025', '沥青动力黏度试验 (真空毛细管法)']],
  },
  {
    file: 'ch09',
    title: '第9章 沥青黏韧性、弹性恢复和黏聚性',
    subtitle: '沥青弹性恢复试验',
    standards: [['T 0662—2000', '沥青弹性恢复试验']],
  },
  {
    file: 'ch11',
    title: '第11章 沥青施工性能',
    subtitle: '闪点与燃点',
    standards: [['T 0611—2011', '沥青闪点与燃点试验']],
  },
  {
    file: 'ch12',
    title: '第12章 沥青与集料黏附性',
    subtitle: '沥青与粗集料的黏附性',
    standards: [['T 0616—2025', '沥青与粗集料的黏附性试验']],
  },
  {
    file: 'ch14',
    title: '第14章 稀释沥青',
    subtitle: '沥青标准黏度试验',
    standards: [['T 0621—2025', '沥青标准黏度试验 (沥青标准黏度计法)']],
  },
  {
    file: 'ch15',
    title: '第15章 乳化沥青',
    subtitle: '标准黏度 · 蒸发 · 储存稳定性等 7 项标准',
    standards: [
      ['T 0622—2025', '乳化沥青标准黏度试验 (恩格拉黏度计法)'],
      ['T 0651—2025', '乳化沥青高温蒸发试验'],
      ['T 0655—1993', '乳化沥青储存稳定性试验'],
      ['T 0652—2025', '乳化沥青筛上剩余量试验'],
      ['T 0653—2025', '乳化沥青微粒离子电荷试验'],
      ['T 0654—2025', '乳化沥青与粗集料的黏附性试验'],
      ['T 0658—2025', '乳化沥青破乳性能试验'],
    ],
  },
  {
    file: 'ch19',
    title: '第19章 沥青混合料成型试件',
    subtitle: '击实法 · 轮碾法',
    standards: [
      ['T 0702—2025', '沥青混合料试件制作方法 (击实法)'],
      ['T 0703—2025', '沥青混合料试件制作方法 (轮碾法)'],
    ],
  },
  {
    file: 'ch20',
    title: '第20章 沥青混合料密度与含水率',
    subtitle: '理论最大相对密度',
    standards: [['T 0711—2025', '沥青混合料理论最大相对密度试验 (真空法)']],
  },
  {
    file: 'ch21',
    title: '第21章 沥青混合料马歇尔',
    subtitle: '稳定度试验 · 路面芯样',
    standards: [
      ['T 0709—2025', '沥青混合料马歇尔稳定度试验'],
      ['T 0710—2011', '沥青路面芯样马歇尔稳定度试验'],
    ],
  },
  {
    file: 'ch24',
    title: '第24章 沥青混合料高温性能',
    subtitle: '车辙试验',
    standards: [['T 0719—2025', '沥青混合料车辙试验']],
  },
  {
    file: 'ch26',
    title: '第26章 沥青混合料水敏感性',
    subtitle: '渗水试验',
    standards: [['T 0730—2025', '沥青混合料渗水试验']],
  },
  {
    file: 'ch27',
    title: '第27章 沥青混合料成分',
    subtitle: '沥青含量与级配',
    standards: [
      ['T 0735—2011', '沥青含量和级配试验 (燃烧炉法)'],
      ['T 0722—2025', '沥青含量和级配试验 (抽提法)'],
    ],
  },
]

/** 目录页额外收录的前置章节（正文在 docs/4.md） */
const extraChapters = [
  { title: '第3章 沥青取样与试样准备', standards: 1 },
]

const TODO = '<!-- 待补：目的与适用范围 / 仪器设备 / 试验步骤 / 结果计算与判定 -->'

for (const ch of chapters) {
  const lines = []

  // 1) 章节封面
  lines.push('---', 'layout: section', 'class: text-center', '---', '', `# ${ch.title}`, '', ch.subtitle, '')

  // 2) 本章标准清单
  lines.push('---', 'layout: default', '---', '', '## 本章标准清单', '', '| 标准号 | 标准名称 |', '| --- | --- |')
  for (const [no, name] of ch.standards) lines.push(`| ${no} | ${name} |`)
  lines.push('')

  // 3) 各标准占位页
  for (const [no, name] of ch.standards) {
    lines.push('---', 'layout: default', '---', '', `## ${no} ${name}`, '', TODO, '')
  }

  const target = join(outDir, `${ch.file}.md`)
  mkdirSync(dirname(target), { recursive: true })
  writeFileSync(target, lines.join('\n'), 'utf8')
  console.log(`生成 ${ch.file}.md  (${ch.standards.length} 项标准)`)
}

/* ---------- 目录页 ---------- */

// 汇总所有目录条目
const tocEntries = [
  ...extraChapters.map(c => ({ no: c.title.split(' ')[0], title: c.title.split(' ').slice(1).join(' '), count: c.standards })),
  ...chapters.map(c => ({
    no: c.title.split(' ')[0],
    title: c.title.split(' ').slice(1).join(' '),
    count: c.standards.length,
  })),
]

// 列数按条目数自适应：每列最多 8 行，超出则加列
const PER_COL = 8
const cols = Math.max(2, Math.ceil(tocEntries.length / PER_COL))

const tocLines = []
tocLines.push('---', 'layout: default', '---', '', '# 目录', '', `<div class="toc-grid" style="--toc-cols: ${cols}">`, '')
for (const e of tocEntries) {
  tocLines.push(
    '<div class="toc-item">',
    `  <span class="toc-no">${e.no}</span>`,
    `  <span class="toc-title">${e.title}</span>`,
    `  <span class="toc-count">${e.count} 项</span>`,
    '</div>',
    '',
  )
}
tocLines.push('</div>', '')
tocLines.push(`<!-- 共 ${tocEntries.length} 章，${cols} 列排布 -->`, '')

const tocPath = join(root, 'docs', 'toc.md')
mkdirSync(dirname(tocPath), { recursive: true })
writeFileSync(tocPath, tocLines.join('\n'), 'utf8')
console.log(`生成 toc.md  (${tocEntries.length} 章，${cols} 列)`)
