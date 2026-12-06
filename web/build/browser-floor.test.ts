import { readFileSync, readdirSync } from 'node:fs'
import { join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'
import { Linter } from 'eslint'
import ts from 'typescript'
import { expect, it } from 'vitest'

// Keep this list aligned with the browser floor in web/README.md.
const newerStatics = new Set([
  'Response.json', 'Object.groupBy', 'Map.groupBy', 'Promise.withResolvers',
  'AbortSignal.any', 'URL.canParse', 'URL.parse', 'Array.fromAsync',
  'Iterator.from', 'Iterator.concat', 'Iterator.zip', 'Iterator.zipKeyed',
])
const newerSetMethods = new Set([
  'union', 'intersection', 'difference', 'symmetricDifference',
  'isSubsetOf', 'isSupersetOf', 'isDisjointFrom',
])
const iteratorHelpers = new Set([
  'map', 'filter', 'take', 'drop', 'flatMap', 'reduce', 'toArray', 'forEach', 'some', 'every', 'find',
])

it('keeps runtime APIs and raw worker syntax within the browser floor', () => {
  const src = fileURLToPath(new URL('../src/', import.meta.url))
  const worker = join(src, 'service-worker.js')
  const files = readdirSync(src, { recursive: true, encoding: 'utf8' })
    .filter((path) => /\.[cm]?[jt]sx?$/.test(path) && !/\.(?:test|spec)\.|\.d\.ts$|^test-setup\.ts$/.test(path))
    .map((path) => join(src, path))
  const program = ts.createProgram(files, {
    allowJs: true, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX,
    module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
    // Resolve iterator helper chains even when the application cannot use those APIs.
    lib: ['lib.esnext.d.ts', 'lib.dom.d.ts', 'lib.dom.iterable.d.ts'],
  })
  const types = program.getTypeChecker()
  const issues: string[] = []
  const syntax = new Linter().verify(readFileSync(worker, 'utf8'), {
    languageOptions: { ecmaVersion: 2022, sourceType: 'script' },
  })
  for (const { line, message } of syntax) issues.push(`service-worker.js:${line} ${message}`)

  for (const file of files) {
    const source = program.getSourceFile(file)!
    const report = (node: ts.Node, feature: string) => {
      const { line } = source.getLineAndCharacterOfPosition(node.getStart(source))
      issues.push(`${relative(src, file)}:${line + 1} ${feature}`)
    }
    const visit = (node: ts.Node) => {
      if (ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node)) {
        const receiver = node.expression
        const member = ts.isPropertyAccessExpression(node) ? node.name.text
          : ts.isStringLiteralLike(node.argumentExpression) ? node.argumentExpression.text : ''
        const owner = receiver.getText(source).replace(/^(?:globalThis|self|window)\./, '')
        if (newerStatics.has(`${owner}.${member}`)) report(node, `${owner}.${member}`)
        if (newerSetMethods.has(member)) report(node, `Set#${member}`)
        if (iteratorHelpers.has(member) &&
          (owner === 'Iterator.prototype' || types.getTypeAtLocation(receiver).getProperty('next'))) {
          report(node, `Iterator#${member}`)
        }
      }
      if (ts.isNewExpression(node) && /^(?:(?:globalThis|self|window)\.)?Iterator$/.test(node.expression.getText(source))) {
        report(node, 'Iterator constructor')
      }
      if (file === worker && ts.isRegularExpressionLiteral(node) && /(?<!\\)\(\?<[=!]/.test(node.text)) {
        report(node, 'regular expression lookbehind requires Safari 16.4')
      }
      ts.forEachChild(node, visit)
    }
    visit(source)
  }
  expect(issues).toEqual([])
})
