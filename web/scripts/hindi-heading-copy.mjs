import { readdirSync, readFileSync } from 'node:fs'
import process from 'node:process'
import { fileURLToPath, URL } from 'node:url'
import ts from 'typescript'

const source = new URL('../src/', import.meta.url)

function parse(path) {
  return ts.createSourceFile(fileURLToPath(path), readFileSync(path, 'utf8'), ts.ScriptTarget.Latest, true)
}

function walk(node, visit) {
  visit(node)
  ts.forEachChild(node, (child) => walk(child, visit))
}

/** Follow the translated JSX heading, wordmark and sheet-title expressions used by the heading face. */
export function hindiHeadingCopy() {
  const keys = new Set()
  for (const file of readdirSync(source, { recursive: true })) {
    if (!file.endsWith('.tsx') || file.endsWith('.test.tsx')) continue
    const tree = parse(new URL(file, source))
    const values = new Map()
    walk(tree, (node) => {
      if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer) {
        values.set(node.name.text, node.initializer)
      }
    })
    function collect(expression) {
      if (!expression) return
      walk(expression, (node) => {
        if (ts.isPropertyAccessExpression(node) && node.expression.getText(tree) === 't') keys.add(node.name.text)
      })
    }
    walk(tree, (node) => {
      if (ts.isJsxElement(node)) {
        const tag = node.openingElement.tagName.getText(tree)
        if (tag !== 'h1' && !(tag === 'b' && file.endsWith('/Logo.tsx'))) return
        for (const child of node.children) {
          if (!ts.isJsxExpression(child)) continue
          const expression = child.expression
          collect(expression && ts.isIdentifier(expression) ? values.get(expression.text) : expression)
        }
      } else if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
        if (node.tagName.getText(tree) !== 'DetailSheet') return
        for (const attribute of node.attributes.properties) {
          if (ts.isJsxAttribute(attribute) && attribute.name.getText(tree) === 'title' &&
            attribute.initializer && ts.isJsxExpression(attribute.initializer)) collect(attribute.initializer.expression)
        }
      }
    })
  }
  const copy = new Map()
  for (const file of ['hi-comparison.ts', 'hi-screens.ts', 'hi-welcome.ts']) {
    const tree = parse(new URL(`i18n/${file}`, source))
    for (const statement of tree.statements) {
      if (!ts.isVariableStatement(statement)) continue
      for (const declaration of statement.declarationList.declarations) {
        if (!declaration.name.getText(tree).startsWith('hi')) continue
        walk(declaration, (node) => {
          if (ts.isPropertyAssignment(node) && ts.isIdentifier(node.name) && ts.isStringLiteral(node.initializer)) {
            copy.set(node.name.text, node.initializer.text)
          }
        })
      }
    }
  }
  return Object.fromEntries([...keys].sort().map((key) => {
    if (!copy.has(key)) throw new Error(`Missing Hindi heading translation: ${key}`)
    return [key, copy.get(key)]
  }))
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.stdout.write(JSON.stringify(hindiHeadingCopy()))
}
