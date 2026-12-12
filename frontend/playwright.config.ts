import { defineConfig } from '@playwright/test'

// Local: backend venv; CI: the setup-python interpreter on PATH.
const py = process.env.PYTHON ?? (process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : 'python') // cmd.exe needs backslashes
// E2E_PORT: run the frontend on another port when 5173 is taken by something else
const port = process.env.E2E_PORT ?? '5173'

export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  workers: 1, // one in-memory backend; each test makes its own producer (helpers.freshProducer)
  retries: process.env.CI ? 1 : 0,
  // Windows dev boxes: the preinstalled Edge, so no browser download; CI installs Playwright's Chromium.
  use: { baseURL: process.env.E2E_BASE_URL ?? `http://localhost:${port}`, locale: 'tr-TR', trace: 'retain-on-failure', channel: process.platform === 'win32' ? 'msedge' : undefined },
  webServer: [
    {
      // mongomock + no LLM key: AI steps run on templates and fallbacks, no network needed
      command: `${py} -m uvicorn app.main:app --port 8000`,
      cwd: '../backend',
      env: { DATABASE_URL: 'mongomock://', SEED_PASSWORD: '', ANTHROPIC_API_KEY: '', OPENAI_API_KEY: '', GEMINI_API_KEY: '' },
      url: 'http://localhost:8000/api/health',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
    { command: `npm run dev -- --port ${port} --strictPort`, url: `http://localhost:${port}`, reuseExistingServer: !process.env.CI, timeout: 120_000 },
  ],
})
