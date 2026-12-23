import { readdirSync, readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import type { HtmlTagDescriptor, Plugin } from 'vite'

/** The files the code editor always needs. It asks for them one after another, which is slow far away from the server. */
function editorFiles(): string[] {
  const folder = 'node_modules/monaco-editor/min/vs'
  const start = readFileSync(`${folder}/editor/editor.main.js`, 'utf8')
  const needed = [...start.slice(0, start.indexOf(']')).matchAll(/"\.\.\/([\w.-]+)"/g)].map((match) => `${match[1]}.js`)
  const later = readdirSync(folder).filter((name) => /^(toggleHighContrast|editorWorkerHost)-/.test(name))
  return ['loader.js', 'editor/editor.main.js', 'editor/editor.main.css', 'nls.messages-loader.js', 'basic-languages/monaco.contribution.js', ...needed, ...later]
}

/** Announces the editor's files in the page, so that the browser gets them at the same time as the app. */
function preloadEditor(path: string): Plugin {
  return {
    name: 'preload-editor',
    transformIndexHtml() {
      return editorFiles().map((name): HtmlTagDescriptor => ({
        tag: 'link',
        attrs: { rel: 'preload', as: name.endsWith('.css') ? 'style' : 'script', href: `${path}/${name}`, fetchpriority: 'low' },
        injectTo: 'head',
      }))
    },
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const editorPath = loadEnv(mode, '.').VITE_MONACO_PATH
  return { plugins: [react(), ...(editorPath ? [preloadEditor(editorPath)] : [])] }
})
