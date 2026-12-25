// The course website. The Markdown in this repository is written for GitHub; this file maps
// it onto web pages, so the same files work in both places.
import fs from 'node:fs'
import path from 'node:path'
import { defineConfig, type DefaultTheme, type MarkdownRenderer } from 'vitepress'

const root = path.resolve(import.meta.dirname, '..')
const repo = 'https://github.com/haseebdoesdev/harper'

// Practice data the labs read, not pages to publish.
const srcExclude = [
  'CONTRIBUTING.md',
  '**/{corpus,help,runbooks,tasks}/**',
  '**/labs/*/{docs,adrs}/**',
  '**/{.venv,.pytest_cache}/**',
]
const excluded = (file: string) =>
  file === 'CONTRIBUTING.md' ||
  /(^|\/)(corpus|help|runbooks|tasks)\//.test(file) ||
  /\/labs\/[^/]+\/(docs|adrs)\//.test(file)

const read = (file: string) => fs.readFileSync(path.join(root, file), 'utf8')
const list = (dir: string) =>
  fs.existsSync(path.join(root, dir)) ? fs.readdirSync(path.join(root, dir)).sort() : []
const title = (file: string) => read(file).match(/^# (.+)$/m)![1].replace(/`/g, '')
/** A heading without its own numbering ("Lesson 04: ", "3. "), since the sidebar numbers items. */
const bare = (file: string) => {
  const text = title(file).replace(/^((lesson|lab|module|capstone)\s*\d+\s*[:.]|\d+\s*[:.])\s*/i, '')
  return text[0].toUpperCase() + text.slice(1)
}

function moduleItem(name: string): DefaultTheme.SidebarItem {
  const dir = `modules/${name}`
  const lessons = list(`${dir}/lessons`).map((file, i) => ({
    text: `${i + 1}. ${bare(`${dir}/lessons/${file}`)}`,
    link: `/${dir}/lessons/${file.replace(/\.md$/, '')}`,
  }))
  const labs = list(`${dir}/labs`)
    .filter((lab) => lab.startsWith('lab'))
    .map((lab, i) => ({
      text: `Lab ${i + 1}: ${bare(`${dir}/labs/${lab}/README.md`)}`,
      link: `/${dir}/labs/${lab}/`,
    }))
  return {
    text: `${name.slice(0, 2)} ${bare(`${dir}/README.md`)}`,
    link: `/${dir}/`,
    collapsed: true,
    items: [...lessons, ...labs, { text: 'Quiz', link: `/${dir}/quiz` }],
  }
}

const modules = list('modules').filter((name) => /^\d\d-/.test(name))
const capstones = list('capstones').filter((name) => /^\d\d-/.test(name))
const part = (text: string, from: number, to: number) => ({
  text,
  items: modules.slice(from, to + 1).map(moduleItem),
})

/** Match GitHub's heading anchors, which the links in the course are written for. */
const slugify = (text: string) =>
  text
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}_\- ]/gu, '')
    .replace(/ /g, '-')

function courseMarkdown(md: MarkdownRenderer) {
  // Show each lab's code under its brief.
  md.core.ruler.before('normalize', 'lab-code', (state) => {
    const dir = path.posix.dirname(state.env.relativePath ?? '')
    if (!/\/labs\/[^/]+$/.test(dir) || !state.env.relativePath.endsWith('index.md')) return
    const block = (file: string, note: string) =>
      `\n\n::: details ${file}: ${note}\n\`\`\`\`python\n${read(`${dir}/${file}`)}\n\`\`\`\`\n:::`
    state.src +=
      `\n\n## Code\n\n[Open this lab on GitHub](${repo}/tree/main/${dir})` +
      block('starter.py', 'start here') +
      block('test_lab.py', 'the tests') +
      block('solution.py', 'open after a real attempt')
  })

  // Point README links at index pages, and links to code at GitHub.
  md.core.ruler.push('course-links', (state) => {
    const here = path.posix.dirname(state.env.relativePath ?? '')
    for (const token of state.tokens.flatMap((t) => t.children ?? [])) {
      const href = token.type === 'link_open' && token.attrGet('href')
      if (!href || /^([a-z]+:|#|\/)/i.test(href)) continue
      const [target, anchor] = href.split('#')
      const file = path.posix.join(here, decodeURI(target)).replace(/\/$/, '')
      const hash = anchor ? `#${anchor}` : ''
      if (file === 'README.md') {
        token.attrSet('href', path.posix.relative(here, 'start.md') + hash)
      } else if (target.endsWith('.md') && !excluded(file)) {
        token.attrSet('href', target.replace(/README\.md$/, 'index.md') + hash)
      } else {
        const isDir = fs.statSync(path.join(root, file)).isDirectory()
        token.attrSet('href', `${repo}/${isDir ? 'tree' : 'blob'}/main/${file}${hash}`)
        token.attrSet('target', '_blank')
        token.attrSet('rel', 'noreferrer')
      }
    }
  })

  const fence = md.renderer.rules.fence!
  md.renderer.rules.fence = (tokens, i, ...rest) =>
    tokens[i].info.trim() === 'mermaid'
      ? `<Mermaid code="${encodeURIComponent(tokens[i].content)}" />`
      : fence(tokens, i, ...rest)
}

export default defineConfig({
  title: 'AI Engineering Prep',
  description:
    'A free, hands-on course in AI engineering: 86 lessons, 41 labs and 4 capstones, from your first model call to production multi-agent systems.',
  lang: 'en',
  cleanUrls: true,
  lastUpdated: false,
  srcExclude,
  rewrites: (id) =>
    id === 'README.md'
      ? 'start.md'
      : id === 'site/index.md'
        ? 'index.md'
        : id.replace(/README\.md$/, 'index.md'),
  head: [['link', { rel: 'icon', href: '/favicon.svg', type: 'image/svg+xml' }]],
  vite: { publicDir: path.join(root, 'site/public'), build: { chunkSizeWarningLimit: 4000 } },
  markdown: {
    math: true,
    anchor: { slugify },
    toc: { slugify },
    theme: { light: 'github-light-high-contrast', dark: 'github-dark' },
    config: courseMarkdown,
  },
  themeConfig: {
    logo: '/favicon.svg',
    outline: [2, 3],
    search: { provider: 'local' },
    socialLinks: [{ icon: 'github', link: repo }],
    nav: [
      { text: 'Start', link: '/start' },
      { text: 'Modules', link: '/modules/00-orientation/', activeMatch: '^/modules/' },
      { text: 'Capstones', link: '/capstones/', activeMatch: '^/capstones/' },
      { text: 'Interview prep', link: '/docs/INTERVIEW-PREP' },
      { text: 'Cheat sheet', link: '/docs/CHEATSHEET' },
    ],
    sidebar: [
      { text: 'Start here', link: '/start' },
      part('Foundations', 0, 2),
      part('Agents', 3, 6),
      part('Ecosystem', 7, 9),
      part('Production', 10, 12),
      part('Depth', 13, 14),
      {
        text: 'Capstones',
        items: [
          { text: 'Overview', link: '/capstones/' },
          ...capstones.map((name, i) => ({
            text: `${i + 1}. ${bare(`capstones/${name}/README.md`)}`,
            link: `/capstones/${name}/`,
          })),
        ],
      },
      {
        text: 'Reference',
        items: [
          { text: 'Interview prep', link: '/docs/INTERVIEW-PREP' },
          { text: 'Cheat sheet', link: '/docs/CHEATSHEET' },
          { text: 'Glossary', link: '/docs/GLOSSARY' },
          { text: 'Syllabus', link: '/docs/SYLLABUS' },
          { text: 'Sources', link: '/docs/SOURCES' },
        ],
      },
    ],
  },
})
