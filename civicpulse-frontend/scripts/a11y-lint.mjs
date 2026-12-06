// Accessibility lint (production phase P5): finds things screen-reader users cannot use.
//   npm run a11y
// Checks every .jsx file for:
//   - buttons and links with no text and no aria-label / title (icon-only controls with no name)
//   - <img> without alt (alt="" is fine for decorative images)
//   - <input>, <select>, <textarea> with no label (wrapping <label>, id + htmlFor, aria-label or aria-labelledby)
//   - onClick on a <div> or <span> (not reachable by keyboard)
// Exit code 1 when something is found, so CI can block it (phase P9).
import fs from 'node:fs'
import path from 'node:path'
import { parse } from '@babel/parser'

const ROOT = path.resolve('src')
const files = []
const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true }).forEach((d) => {
  const p = path.join(dir, d.name)
  if (d.isDirectory()) walk(p)
  else if (p.endsWith('.jsx')) files.push(p)
})
walk(ROOT)

const attr = (el, name) => el.openingElement.attributes.find((a) => a.type === 'JSXAttribute' && a.name.name === name)
const hasSpread = (el) => el.openingElement.attributes.some((a) => a.type === 'JSXSpreadAttribute')
const tag = (el) => (el.openingElement.name.type === 'JSXIdentifier' ? el.openingElement.name.name : '')

// Does this element contain anything a screen reader would read out?
function hasText(node) {
  if (!node) return false
  if (node.type === 'JSXText') return node.value.trim().length > 0
  if (node.type === 'JSXExpressionContainer') {
    const e = node.expression
    if (e.type === 'JSXEmptyExpression') return false
    if (e.type === 'JSXElement' || e.type === 'JSXFragment') return hasText(e)
    if (e.type === 'LogicalExpression') return hasText({ type: 'JSXExpressionContainer', expression: e.right })
    if (e.type === 'ConditionalExpression') {
      return hasText({ type: 'JSXExpressionContainer', expression: e.consequent }) || hasText({ type: 'JSXExpressionContainer', expression: e.alternate })
    }
    return true // a variable or call: assume it renders text
  }
  if (node.type === 'JSXElement') {
    const name = tag(node)
    if (/^[A-Z]/.test(name) && !['Badge', 'Trans'].includes(name)) return Boolean(attr(node, 'aria-label')) // icon components
    if (name === 'img') { const alt = attr(node, 'alt'); return Boolean(alt && !(alt.value?.type === 'StringLiteral' && alt.value.value === '')) }
    if (attr(node, 'aria-hidden')) return false
    if (name === 'span' && attr(node, 'className')?.value?.value?.includes('sr-only')) return true
    return node.children.some(hasText)
  }
  if (node.type === 'JSXFragment') return node.children.some(hasText)
  return false
}

const problems = []
for (const file of files) {
  const src = fs.readFileSync(file, 'utf8')
  let ast
  try { ast = parse(src, { sourceType: 'module', plugins: ['jsx'] }) } catch (err) { problems.push(`${file}: cannot parse (${err.message})`); continue }
  const labelled = new Set() // ids that a <label htmlFor> points at
  const visit = (node, parents, report) => {
    if (!node || typeof node.type !== 'string') return
    if (node.type === 'JSXElement' && !report) {
      if (tag(node) === 'label') { const f = attr(node, 'htmlFor')?.value?.value; if (f) labelled.add(f) }
    } else if (node.type === 'JSXElement') {
      const name = tag(node)
      const where = `${path.relative('.', file)}:${node.loc.start.line}`
      const named = attr(node, 'aria-label') || attr(node, 'aria-labelledby') || attr(node, 'title') || hasSpread(node)
      if ((name === 'button' || name === 'a' || name === 'Link' || name === 'NavLink') && !named && !node.children.some(hasText)) {
        problems.push(`${where}  <${name}> has no text or aria-label`)
      }
      if (name === 'img' && !attr(node, 'alt') && !hasSpread(node)) problems.push(`${where}  <img> has no alt`)
      if (['input', 'select', 'textarea'].includes(name)) {
        const type = attr(node, 'type')?.value?.value
        const inLabel = parents.some((p) => tag(p) === 'label' || tag(p) === 'Field') // Field (Users page) renders a <label>
        const id = attr(node, 'id')?.value?.value
        if (type !== 'hidden' && type !== 'file' && !named && !inLabel && !(id && labelled.has(id))) {
          problems.push(`${where}  <${name}> has no label`)
        }
      }
      if ((name === 'div' || name === 'span' || name === 'li') && attr(node, 'onClick') && !attr(node, 'role')) {
        const backdrop = attr(node, 'aria-hidden')
        if (!backdrop) problems.push(`${where}  <${name} onClick> is not keyboard reachable (use a <button>)`)
      }
    }
    const next = node.type === 'JSXElement' ? [...parents, node] : parents
    for (const key of Object.keys(node)) {
      if (key === 'loc' || key === 'start' || key === 'end') continue
      const v = node[key]
      if (Array.isArray(v)) v.forEach((c) => visit(c, next, report))
      else if (v && typeof v.type === 'string') visit(v, next, report)
    }
  }
  // first collect <label htmlFor> ids, then report (a label may come after its field)
  visit(ast.program, [], false)
  visit(ast.program, [], true)
}

const unique = [...new Set(problems)]
if (unique.length) {
  console.log(unique.join('\n'))
  console.log(`\n${unique.length} accessibility problem(s) found.`)
  process.exit(1)
}
console.log(`Accessibility lint: ${files.length} files checked, no problems found.`)
