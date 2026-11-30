import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, type Plugin } from 'vite'

const api = 'http://localhost:8000'

/** On /s/ pages, modulepreload the lazy public-storefront chunks from the HTML instead of after the main bundle runs. */
function preloadPublicChunks(): Plugin {
  return {
    name: 'preload-public-chunks',
    apply: 'build',
    transformIndexHtml: {
      order: 'post',
      handler(html, ctx) {
        const chunks = Object.values(ctx.bundle ?? {}).filter((c) => c.type === 'chunk')
        const entry = chunks.find((c) => c.facadeModuleId?.endsWith('PublicApp.tsx'))
        if (!entry) return html
        const files = new Set<string>()
        const walk = (name: string) => {
          if (files.has(name)) return
          files.add(name)
          const c = chunks.find((x) => x.fileName === name)
          c?.imports.forEach(walk)
          c?.dynamicImports.filter((d) => /StorefrontView/.test(d)).forEach(walk)
        }
        walk(entry.fileName)
        const list = JSON.stringify([...files].map((f) => '/' + f))
        const js = `if(location.pathname.indexOf('/s/')===0)${list}.forEach(function(h){var l=document.createElement('link');l.rel='modulepreload';l.href=h;document.head.appendChild(l)})`
        return html.replace('</head>', `<script>${js}</script></head>`)
      },
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), preloadPublicChunks()],
  server: { proxy: { '/api': api, '/uploads': api } },
})
