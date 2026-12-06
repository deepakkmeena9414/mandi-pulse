import { createHash } from 'node:crypto'
import type { Plugin } from 'vite'

export function contentSecurityPolicy(): Plugin {
  return {
    name: 'mandi-pulse-content-security-policy',
    apply: 'build',
    generateBundle: {
      order: 'post',
      handler(_options, bundle) {
        const html = bundle['index.html']
        if (html?.type !== 'asset' || typeof html.source !== 'string') {
          throw new Error('Expected a built index.html for the Content Security Policy')
        }
        const startup = /<script id="startup-preferences">([\s\S]*?)<\/script>/.exec(html.source)?.[1]
        if (!startup || !html.source.includes('<head>')) {
          throw new Error('Expected the inline preferences script and head in index.html')
        }
        // CSP hashes the parsed script text, whose line endings HTML normalizes to LF.
        const hash = createHash('sha256').update(startup.replace(/\r\n?/g, '\n')).digest('base64')
        const policy = [
          "default-src 'self'",
          `script-src 'self' 'sha256-${hash}'`,
          "style-src 'self' 'unsafe-inline'",
          "img-src 'self' data:",
          "font-src 'self'",
          "connect-src 'self'",
          "manifest-src 'self'",
          "worker-src 'self'",
          "object-src 'none'",
          "base-uri 'self'",
          "form-action 'none'",
        ].join('; ')
        html.source = html.source.replace('<head>', `<head>\n    <meta http-equiv="Content-Security-Policy" content="${policy}" />`)
      },
    },
  }
}
