# Running KOBİ-GPT locally (Windows, PowerShell)

Commands below were run on Windows 11 / PowerShell with Python 3.12 and Node 26. The only things not run on this machine are
the ones that need a real database or an LLM key (marked "not run here").

## 1. Prerequisites

- Python 3.11 or newer.
- Node.js LTS (includes npm).
- A database, one of:
  - a free Neon Postgres database (see "Free Neon Postgres database" in section 3), or
  - **in-memory dev mode** (no install): `DATABASE_URL=mongomock://`, see section 5. Data is lost on every restart.
- Optional: an LLM key (Anthropic, OpenAI or Gemini). Without one every AI step uses its built-in fallback and says so.

## 2. Backend setup

```powershell
cd C:\path\to\KOBI-GPT\backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If PowerShell blocks `.venv\Scripts\Activate.ps1`, skip activation and call `.venv\Scripts\python.exe` directly, as above.

## 3. Environment file

The backend reads `.env` from the **repository root** (not from `backend\`).

```powershell
cd C:\path\to\KOBI-GPT
Copy-Item .env.example .env
```

| Variable | Meaning |
|----------|---------|
| `DATABASE_URL` | Database connection string. `postgresql://` or `postgres://` = Postgres (Neon); tables are created automatically on first use. `mongomock://` (default) = in-memory dev DB (seeded on startup, lost on restart). With a non-localhost `FRONTEND_ORIGIN` the backend refuses to start while this is still `mongomock://`. |
| `TEST_DATABASE_URL` | Optional. When set, the tests run on this Postgres database. Its name must end in `_test`, because the tests wipe it. See section 7. |
| `JWT_SECRET` | Signs the login cookie. Empty = built-in dev default, accepted only when `FRONTEND_ORIGIN` is localhost / 127.0.0.1. For any other origin the app refuses to start unless it is 32+ random characters. Generate one: `[Convert]::ToBase64String((1..48 \| % {Get-Random -Max 256}))` |
| `LLM_PROVIDER` | `anthropic` (default), `openai` or `gemini`. Selects which key below is used. |
| `OPENAI_BASE_URL` | Optional. With `LLM_PROVIDER=openai`, the address of any OpenAI-compatible API (e.g. AMD Token Lab). Default `https://api.openai.com/v1`. |
| `LLM_MODEL` | Model name for that provider (default `claude-sonnet-5-5`). |
| `LLM_FALLBACK` | Optional. Backup models tried in order when the main one fails (refused or expired key, rate limit, outage, unknown model), comma-separated: a bare name uses the same provider and key, `provider:model` another one (e.g. `Gemma-4-31B-IT, gemini:gemini-2.5-flash`). Entries whose provider has no key are skipped. A timeout does not move on: the step's own fallback text takes over. All `openai` entries share `OPENAI_BASE_URL`. |
| `R2_ACCOUNT_ID` / `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY` / `R2_BUCKET` | Optional. Cloudflare R2 for uploaded photos and PDFs, so they survive redeploys (section "Uploads on Cloudflare R2"). All four empty = the local `uploads\` folder. |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` | Key for the chosen provider. Leave all empty to run on fallbacks and the demo cache only. Never commit it. |
| `LLM_TIMEOUT_SECONDS` | Timeout for a normal LLM call (default 45). |
| `DEMO_LLM_TIMEOUT_SECONDS` | Timeout for demo companies before the cached output is used (default 25). |
| `FRONTEND_ORIGIN` | The only origin allowed by CORS, also used in links inside drafts (default `http://localhost:5173`). |
| `EMAIL_PROVIDER` / `RESEND_API_KEY` / `EMAIL_FROM` | Optional. `resend` plus a key and a From address on a domain verified in Resend = approved messages are sent by the app (status `accepted`). Empty = "Onayla ve Gönder" opens the producer's mail app (status `handed_off`: the app cannot see whether they pressed send). |
| `RESEND_WEBHOOK_SECRET` | Optional. The `whsec_...` signing secret of a Resend webhook (section "Email delivery confirmations"). Set = Resend's delivery events move messages from `accepted` to `delivered`. Empty = the webhook route answers 404. |
| `SEED_PASSWORD` | Password for the seeded demo accounts. Leave empty in `.env.example`; with a real database you must set it before `python -m app.seed` (that value is the password). With `DATABASE_URL=mongomock://` and `SEED_PASSWORD` empty the password is `demo12345`; if you set it, your value applies. |
| `ADMIN_EMAIL` | Email of the seeded admin account (default `admin@kobi-gpt.local`). |

### Free Neon Postgres database

1. Sign up at https://neon.com and create a project. Choose the **Free** plan and the region nearest Türkiye, e.g. AWS Frankfurt (`eu-central-1`).
2. In the Neon dashboard click **Connect**, turn **Connection pooling** on, and copy the connection string.
3. In `.env` set `DATABASE_URL=<that string>` and a `SEED_PASSWORD`.
4. Seed it (section 4): `python -m app.seed`.
5. You do not create tables. They are created automatically on first use.

## 4. Seed the database (real database)

```powershell
cd C:\path\to\KOBI-GPT\backend
$env:SEED_PASSWORD="choose-a-demo-password"   # or put it in .env
.venv\Scripts\python.exe -m app.seed
```

It creates the admin, three demo producers, 6 products, 18 demo leads, 15 compliance rules, 9 incentives, 8 GTİP records and
the logistics rates. It is idempotent. Against an in-memory DB the command works but changes nothing you can keep.
Not run here against a real database; run here against `mongomock://` only.

## 5. Start the backend

```powershell
cd C:\path\to\KOBI-GPT\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In-memory dev mode (no database):

```powershell
cd C:\path\to\KOBI-GPT\backend
$env:DATABASE_URL="mongomock://"
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

`$env:DATABASE_URL` stays set for the whole PowerShell session (later runs stay in-memory until you `Remove-Item Env:DATABASE_URL`).

Check it: `curl.exe http://localhost:8000/api/health` (in PowerShell plain `curl` is an alias of `Invoke-WebRequest`; or use `Invoke-RestMethod http://localhost:8000/api/health`) returns `{"status":"ok","llm":{"provider":...,"key_set":...}}`.

**Behind a reverse proxy:** the rate limiter keys on the client IP. Start uvicorn with `--proxy-headers --forwarded-allow-ips="<proxy ip>"`,
otherwise every visitor shares the proxy's IP and limits trigger early. The in-memory limiter is per process, so use one worker.

## 6. Start the frontend

```powershell
cd C:\path\to\KOBI-GPT\frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api` and `/uploads` to port 8000.

Production build, served locally (also proxies `/api` to 8000):

```powershell
npm run build
npx vite preview --port 4173
```

`npm run build` type-checks (`tsc`) and writes `frontend\dist`. For a real deployment serve `dist` from any static host and route `/api` and `/uploads` to the backend.

## 7. Tests

```powershell
cd C:\path\to\KOBI-GPT\backend
.venv\Scripts\python.exe -m pytest -q
```

By default the tests use `mongomock-motor` and a fake LLM; they need no database, no key and no network.

To run the suite on Postgres, create an empty database whose name ends in `_test` (for example a separate Neon database or branch) and set `TEST_DATABASE_URL`. The tests wipe that database, so never point it at real data.

```powershell
cd C:\path\to\KOBI-GPT\backend
$env:TEST_DATABASE_URL="postgresql://user:password@host/kobigpt_test"
.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

There is no frontend unit-test suite; the frontend is checked by `npm run build`.

## 8. Demo logins

Password: real database = the `SEED_PASSWORD` you seeded with. `mongomock://` = `demo12345` if `SEED_PASSWORD` is empty, otherwise your `SEED_PASSWORD`.

| Role | Email | Company |
|------|-------|---------|
| Producer | `bozkurt@demo.local` | Bozkurt Antep Fıstığı (Gaziantep, food) |
| Producer | `pamukkale@demo.local` | Pamukkale Havlu Atölyesi (Denizli, textile) |
| Producer | `uludag@demo.local` | Uludağ Bağlantı Elemanları (Bursa, fasteners) |
| Admin | `admin@kobi-gpt.local` (or `ADMIN_EMAIL`) | none |

## 9. Resetting the demo

1. Log in as admin and open `/demo` (the page is hidden from producers).
2. Press Gaziantep, Denizli or Bursa. That company returns to the clean seed state (profile and product filled in, no storefront, no report, demo leads present). It takes well under a second here; the page also sends one LLM ping (silently skipped without a key).
3. Log out, log in as that producer, and run the script. After the first full run has filled `demo_cache`, a failed or slow live call (over `DEMO_LLM_TIMEOUT_SECONDS`) is served from the cache; the presenter sees a small dot in the demo guide.
4. `Ctrl+Shift+D` toggles the floating "Demo rehberi / Demo guide" panel with the next script step and a stopwatch.

## 10. Honest limits

- `mongomock://` data is lost on restart. Use a Neon database to keep your data.
- Neon Free plan limits: 100 CU-hours a month and 1 GB of storage per project.
- Neon compute sleeps after 5 minutes idle. The first request after that waits for the database to wake up: measured 2.5 s for the first login after 6.5 minutes idle (0.65 s warm), backend on a laptop, database in Frankfurt (2026-12-07).
- Verified on Neon (2026-12-07): seed, login, storefront generate + publish + public page, approve-and-send, and the data still there after a backend restart. The full test suite also passed against a Neon test database.
- Every database call is a network round trip to Frankfurt. "Reset demo" took 12 s on Neon from a laptop (under 3 s in memory, per the test budget), so reset before the jury arrives, not during the demo. A backend hosted near Frankfurt cuts this sharply.
- Over the monthly limit, Neon pauses the compute until next month. Your data is kept.
- No live LLM call has been verified (no key was available). All checks ran on the fallbacks and with a fake LLM in tests.
- Sending is a `mailto:` hand-off to the producer's own mail client; the app never sends mail itself.
- Uploaded files go to local `uploads\`, or to Cloudflare R2 when the four `R2_` settings are set (`storage_service`). The backend serves both at `/uploads/...`; quote, report and document PDFs only through their logged-in endpoints.
- PDFs were checked for text and fonts, not looked at visually; microphone dictation, a real phone and a screen reader were not tested.
- GTİP codes, compliance rules and incentives come only from the curated seed data and need expert confirmation (gümrük müşaviri, İhracatçı Birliği).

## 10. Before the jury

- Open the app about 1 minute before presenting, so the Neon database is awake.
- Do one full run with a live LLM key so `demo_cache` is filled (the cache only holds outputs from successful live calls).
- Web-check the firm names of the demo leads: they must not point at a real company that could be bothered.
- Tick a few checklist items live in the readiness report (the score starts at 0).
- On a 1280x720 screen, collapse the demo guide before presenting.

## 11. Deploying (Vercel frontend + container backend)

The backend cannot run as Vercel serverless functions: AI jobs keep running after the response (`agent_steps.spawn`) and uploads/PDFs are written to disk. Run it as a long-lived container instead; Vercel serves the frontend and forwards `/api` and `/uploads` to it, so the login cookie stays on one domain.

1. **Database:** create a Neon Postgres project (see section 3) and copy its pooled connection string.
2. **Backend:** deploy `backend/Dockerfile` (build context `backend/`) on Render, Railway, Fly.io or Cloud Run.
   - **Render (set up):** Dashboard → New → Blueprint → this repo. `render.yaml` creates `kobi-gpt-api` in Frankfurt (free plan: sleeps when idle, no disk so uploads vanish on redeploy; see the comment in `render.yaml` to upgrade. `JWT_SECRET` is generated) and asks for `DATABASE_URL`, `FRONTEND_ORIGIN` and `ANTHROPIC_API_KEY`. `frontend/vercel.json` already points at `https://kobi-gpt-api.onrender.com`; if Render gives the service another address, replace it there.
   - Set the four `R2_` settings (below), or photos and PDFs vanish on redeploy.
   - Env vars: `DATABASE_URL`, `JWT_SECRET` (long random; weak secrets are refused on https origins), `FRONTEND_ORIGIN=https://<app>.vercel.app`, `LLM_PROVIDER` + its API key (e.g. `ANTHROPIC_API_KEY`), `SEED_PASSWORD`, `ADMIN_EMAIL`, and `DEMO_WHATSAPP_PHONE` (your own phone: the storefront's WhatsApp button for demo companies dials it; empty = no button, because the seeded demo numbers are invented).
   - Seed once from the host's shell: `python -m app.seed`.
3. **Frontend:** in `frontend/vercel.json` replace both `YOUR-BACKEND-HOST` with the backend's host name, commit, then import the GitHub repo in Vercel with **Root Directory = `frontend`**. Build settings come from `vercel.json`.
4. **Check:** log in, generate a storefront, open `/s/<slug>`; `/uploads/quotes/...` must return 404.
5. **Link previews:** WhatsApp/LinkedIn/Telegram bots are routed to `/api/public/storefronts/<slug>/share` (rule at the top of `frontend/vercel.json`); test with `curl -A WhatsApp https://<app>/s/<slug>` — the HTML must contain `og:title`.

Free tiers that sleep when idle add ~30 s to the first request: warm the backend up before a live demo.

### Uploads on Cloudflare R2

Render's free plan has no disk: without R2 every deploy deletes uploaded photos and PDFs. R2's free tier (10 GB) is enough for a long time.

1. Cloudflare dashboard → R2 → Create bucket, e.g. `kobi-gpt-uploads`, location Europe. Leave public access off: the backend reads the files and serves them itself.
2. R2 → Manage API tokens → Create API token → permission "Object Read & Write", limited to that bucket. Copy the Access Key ID and Secret Access Key (shown once) and the Account ID. Never commit them or paste them into a chat.
3. Render → `kobi-gpt-api` → Environment → add `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` → Save and deploy.
4. Check: upload a product photo, redeploy, and the photo still shows.

Files uploaded before R2 was switched on are not moved; upload those photos again.

### Email delivery confirmations

An approved message or quote ends in one of these states:

- `handed_off`: the text went to the producer's mail app or WhatsApp. The app cannot see whether they sent it, so the lead does not move to "sent" (or "quoted") until the producer presses **Gönderdim** (I sent it) on the lead page.
- `accepted`: Resend took the email.
- `delivered`: Resend reported it reached the buyer's mail server.
- `failed`: the email service could not send it at all (for example a daily quota, or an unverified domain). The producer gets a dashboard notification.
- `bounced`: the buyer's mail server rejected it. A hard bounce flags the lead's address: the lead leaves the approval queue, and new emails or quotes to that address are refused until the address changes.

A spam complaint (`email.complained`) sets the lead to "do not contact". A delay (`email.delivery_delayed`) is noted on the message, and its status does not change. Messages and quotes approved before 12 December 2026 keep the old status `sent`. The pipeline and admin counts show them apart as an older, too-high number, because back then a mail-app hand-off also counted as sent.

1. In Resend open **Webhooks** and add the endpoint `https://<your backend>/api/webhooks/resend`. Tick `email.delivered`, `email.bounced`, `email.complained`, `email.delivery_delayed` and `email.failed`.
2. Copy the signing secret (`whsec_...`) and paste it into Render as `RESEND_WEBHOOK_SECRET`, then deploy.
3. Approve one message to your own address. Its status should turn from `accepted` to `delivered` within a minute.

The app tags every message and quote email with `kobi_ref` (for example `message-<id>`). Resend sends the tags back in webhooks as an object (`data.tags`), and the webhook finds the row by that tag.

- **Rejected (401):** requests without a valid signature, and requests signed more than 5 minutes ago. Nothing changes.
- **Every signed event is stored and answered 200.** Events are stored by their `svix-id` in the `webhook_events` collection, with the tag, the email id and the bounce or failure details. Recipient addresses are not stored.
- **Row not saved yet:** the event stays stored and unapplied, then it is applied right after the row's final write. The app never answers with an error: Resend retries errors, and repeated failures (8 attempts over about 28 hours) can disable the endpoint.
- **Repeats:** a repeated `svix-id` is skipped.
- **Watch list:** an email still `accepted` 24 hours after approval appears on the approval page under "No delivery report after 24 hours".

### Weekly buyer search (GitHub timer)

On paid plans the buyer finder searches again every Monday 08:00 Turkey time. GitHub Actions (`.github/workflows/weekly-buyers.yml`) wakes the backend and calls `POST /api/internal/weekly-search` until no search is left. It stays off until both sides share one secret:

1. Make a long random value yourself (for example with your password manager). Never commit it or paste it into a chat.
2. Render → `kobi-gpt-api` → Environment → add `CRON_SECRET` with that value → Save and deploy.
3. GitHub → the repo → Settings → Secrets and variables → Actions → New repository secret: `CRON_SECRET` (the same value) and `API_URL` (`https://kobi-gpt-api.onrender.com`, without a trailing slash).
4. Test: GitHub → Actions → Weekly buyer search → Run workflow. The log shows `{"ran": ..., "remaining": ...}` per call; the admin statistics page shows "Weekly search last ran".

GitHub pauses scheduled workflows in a repository with no activity for 60 days; the admin line turns red after 8 days without a run. The producer digest email goes out only when the app's email service (`EMAIL_PROVIDER=resend`) is set up.

### Demo network (judges scan the QR with their phones)

The QR encodes `FRONTEND_ORIGIN/s/<slug>`. A phone cannot open `localhost`, and the "QR'ı büyük göster" window warns when that is what it encodes.

- **Preferred:** the deployed URL (`FRONTEND_ORIGIN=https://<app>.vercel.app`).
- **Same-network fallback:** put the laptop and the phones on one network. A phone hotspot is safer than venue Wi-Fi, which often blocks devices from seeing each other.
  1. Find the laptop's address: `ipconfig` → "IPv4 Address", e.g. `192.168.1.23`.
  2. Start the frontend with `npm run dev -- --host` (in `frontend/`), allowing Node through Windows Firewall when asked.
  3. Set `FRONTEND_ORIGIN=http://192.168.1.23:5173` in `.env` and restart the backend.
  4. On the laptop, open `http://192.168.1.23:5173` too (not `localhost`), so the login cookie and QR match.
