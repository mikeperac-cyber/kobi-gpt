# Buyer finder upgrade, weekly buyer search and WhatsApp sending — design

Date: 2026-12-10. Status: draft for the owner's approval.

## Why

The owner wants KOBİ-GPT to help producers make money and to give them a feeling of productivity:
open the app, see that work was done for them, act on it. The path to money is
"find buyer → approve message → buyer replies". This design strengthens each link:

1. The buyer finder finds better-fitting buyers, with more contact details, and can find more on request.
2. On paid plans it keeps searching by itself every week, so new buyers are waiting on Monday.
3. Approved messages can go out on WhatsApp as well as email, for buyers who have already written to the producer.

The weekly search is also a reason to upgrade: it is a paid-plan feature.

## Goals

- Finder results carry a company phone number when the site shows one.
- Each verified buyer gets a fit score from 1 to 5 with a reason. The score is labelled "tahmini" (estimated) and explains what it is based on.
- A "find 10 more" button runs a new search that skips every company already shown.
- On paid plans (start, pro, house) the producer can switch on "search again every week" for a finished search. A GitHub Actions timer runs the due searches every Monday.
- A short "new buyers found" email to the producer after a weekly run, when the app's email service is set up.
- A "Send on WhatsApp" choice on approval, for buyers who have written to the producer.
- The judging and query steps use a cheaper AI model when one is configured.

## Non-goals

- WhatsApp Business API, or any message the app sends on WhatsApp by itself. WhatsApp is always the producer's own app, opened with the text ready.
- WhatsApp for first contact with a buyer who has never written (see the rule below).
- Reading business directories (Europages, WLW, Kompass, etc.) or LinkedIn. They stay excluded.
- Adding weekly results as leads automatically. The producer still picks which buyers to add.
- The "Bugün" (Today) home screen. It is a separate project; this design only adds a dashboard note.
- Fixing the deferred minors from the follow-up emails work.

## Anti-goals (a failure even if it technically works)

- A producer's WhatsApp number gets reported as spam and banned because the app nudged them to message strangers.
- Credits disappear every week for searches that find nothing new, or that the producer cannot see.
- The fit score looks like a fact. It is an AI estimate from one web page, and the UI must say so.
- A personal phone number or a personal email is saved. Only company contact details, as today.

## Constraints (from AGENTS.md and the existing code)

- Human-in-the-loop: nothing goes to a buyer without "Onayla ve Gönder". The weekly search only finds companies; it never contacts them.
- Every AI call goes through `llm_service` and is logged in `agent_runs`. Prompts live in `backend/app/prompts/`.
- The finder's existing safety rules stay: an AI judgement is "verified" only when its evidence quote is really on the page, and AI output never carries emails, URLs or phone numbers. Phone numbers come from page text by code, never from the AI.
- Credits: a search costs `lead_search` (5 credits) and is charged only on success, through `agent_steps.run_ai_step(action=...)`.
- Bilingual UI (tr default, en). The storefront's quote form uses the storefront languages.
- Backend on Render's free plan (it sleeps when idle). No paid services added.
- The repo is public: the timer's secret lives only in GitHub repo secrets and Render env vars, never in a file.

## Approaches considered (the weekly trigger)

1. **GitHub Actions weekly timer (chosen).** A scheduled workflow calls a secret-protected backend address every Monday. Free; results are waiting before the producer arrives; the same run can email the producer. Risk: GitHub disables schedules in repos with no activity for 60 days, so the admin page shows when the last run happened.
2. **Run when the producer visits.** Simplest and never spends credits for absent producers, but nothing is waiting on arrival and nothing can pull the producer back. Rejected: it loses the productivity feeling.
3. **Render cron job.** Same as 1 but needs a paid Render service. Rejected: 1 does it for free.

The owner chose 1.

## Design

### 1. Finder upgrades (`lead_discovery_service.py`, `lead_search_service.py`, prompts)

- **Phone.** New pure function `company_phones(text) -> list[str]` in `lead_search_service`. It accepts a number only when a label (tel, phone, telefon, téléphone, teléfono, telefono, whatsapp, fon) is in front of it on the same line, normalises it to `+` and digits, keeps 8–15 digits, and drops numbers labelled fax. A candidate gets the first one as `phone` (empty if none). It is shown on the result card and saved on the lead when accepted. Contact pages are already fetched for candidates with no role email; also fetch them when a candidate has an email but no phone (same `CONTACT_PATHS`).
- **Fit score.** `lead_qualify` returns `fit` (integer 1–5) per page, with the rule "5 = the page clearly says they import or sell this exact kind of product; 1 = barely related". Only verified buyers show it. Results sort by verified, then fit, then has email, then has phone. The card shows "Uygunluk 4/5 (tahmini)" with a tooltip saying it is the AI's estimate from the company's own page. The lead keeps `fit` and it feeds the existing lead score only as a note, not as a new score component (the scoring module stays unchanged).
- **More page text.** The judge gets up to 6,000 characters per page (was 3,000), so it sees more of what the company sells.
- **Find more.** `DiscoverIn` gains `previous_job_id: str | None`. When set, the new job excludes every domain that job showed (and the domains it excluded itself) and passes that job's queries to `lead_queries` as `avoid_queries`, with the instruction to write different ones. It is a normal search: same credits, same steps. The button appears under the results when the last search found at least one company. Demo companies do not show it (their searches come from the demo cache and would repeat).
- **Cheaper model.** New setting `LLM_MODEL_LIGHT` (empty = use `LLM_MODEL`). `generate_json` gains an optional `light: bool = False`; `lead_queries` and `lead_qualify` pass `light=True`. Same provider and key; only the model name changes.

### 2. Weekly buyer search

**Data.** New collection `saved_searches`: `company_id, product_id, country, country_name, buyer_type, active, created_at, last_run_at, last_run_week ("2026-W50"), last_job_id, last_result ("found" | "nothing_new" | "no_credits" | "error"), seen_domains[]`.

**Producer side.**
- Under finished results on a paid plan: a switch "Her hafta yeniden ara" / "Search again every week". It creates (or reactivates) the saved search for that product, country and buyer type, seeding `seen_domains` with the domains already shown. At most 3 active saved searches per company; a fourth gets a clear message.
- On trial: the same switch, disabled, with "Start planında: her pazartesi yeni alıcılar" and a link to the plans page. This is a deliberate upgrade prompt.
- The finder page lists active weekly searches with their last result in plain words ("Pazartesi 4 yeni alıcı bulundu", "Kredi yetmedi, arama yapılmadı", "Yeni şirket çıkmadı") and a switch to turn each off.
- Weekly results open in the finder's normal results view (`/leads/find?job=<id>`), where the producer adds buyers with the existing "add" step (`/discover/{job_id}/accept`). The finder needs to load a finished job by id.
- Dashboard: the leads card shows a note "Bu hafta 4 yeni alıcı bulundu" linking to that view, while the week's job has candidates not yet added.

**Server side.**
- New router `backend/app/routers/internal.py`: `POST /api/internal/weekly-search`. It requires header `X-Cron-Secret` equal to the `CRON_SECRET` setting (compared with `hmac.compare_digest`; if `CRON_SECRET` is empty the route returns 404). Each call runs **one** due saved search to completion and returns `{"ran": <saved_search_id or null>, "remaining": <count still due>}`. A search is due when it is active, its company is on a paid plan and is not a demo company, and `last_run_week` is not the current ISO week. Running one per call keeps each request short and keeps the free server awake between calls.
- A run: mark `last_run_week` first (so a crash cannot loop), check credits (`no_credits` → record and stop, no charge), create a `lead_discovery` job, run `discover` with the saved search's fields and `seen_domains` excluded, using the company owner's `ui_language`. Then add the shown domains to `seen_domains` and record `last_result`, `last_job_id`, `last_run_at`. Credits are charged only on success, as today.
- After a run that found at least one verified buyer, if the email service is configured, email the producer (the company owner's account address) a short digest in their UI language: how many new buyers, for which product and country, and a link to the results. It is an email to the producer, not to a buyer, so it needs no approval. No email service = no digest; the dashboard note still shows.
- One doc `system/_id="weekly_search"` records `last_call_at` and the counts of the last run. The admin page shows "Haftalık arama son çalışma: <date>", in red when older than 8 days.

**GitHub side.** `.github/workflows/weekly-buyers.yml`: `schedule: cron "0 5 * * 1"` (Monday 08:00 Turkey) plus `workflow_dispatch`. One step loops: `curl -fsS --retry 5 --retry-connrefused --retry-delay 20 --max-time 300 -X POST -H "X-Cron-Secret: $CRON_SECRET" "$API_URL/api/internal/weekly-search"` until `remaining` is 0, at most 200 calls. `API_URL` and `CRON_SECRET` are repo secrets. The owner adds `CRON_SECRET` to Render and both secrets to GitHub; the plan gives them the steps and never handles the value.

### 3. WhatsApp sending

- **Phone on buyers.** Leads gain an optional `phone` (stored normalised: `+` and digits). Sources: the finder; the manual add form; the CSV import mapping; and a new optional "Telefon / WhatsApp" field on the storefront quote-request form, labelled in the storefront's languages. The lead detail page shows it and lets the producer edit it.
- **The rule.** WhatsApp is offered only when the buyer has written to the producer: the lead came from a quote request (`source == "rfq"`) or has at least one inbound message. Cold first emails and follow-ups to buyers who never wrote stay email-only. The approval card says why in one line when a phone exists but WhatsApp is not offered: "WhatsApp, size yazmış alıcılar için. İlk temas e-postayla."
- **Approve and send.** On an eligible message with a phone, the approval card shows two buttons: "Onayla ve E-postayla Gönder" (today's flow) and "Onayla ve WhatsApp'ta Gönder". The second calls the existing approve endpoint with `{"channel": "whatsapp"}`; the server checks the rule again, records `delivery_channel: "whatsapp"`, and does not send email. The browser then opens `https://wa.me/<digits>?text=<body>` (body only, no subject; reuse `storefront/whatsapp.ts`'s link builder). All approval guards (daily limit, follow-up checks) apply exactly as for email.
- Quotes (PDF) stay email-only: WhatsApp links cannot carry a file.

## Decided with the owner

- Producer ↔ buyers is the WhatsApp direction; app → producer alerts on WhatsApp are not in scope.
- The finder keeps searching weekly on paid plans; on free plans only on request.
- The GitHub Actions timer starts the weekly run.

## My calls (the owner can overturn any)

- WhatsApp only for buyers who have written; email for first contact.
- Up to 3 weekly searches per company; one run per search per week; 5 credits per run, skipped when credits are short.
- Weekly results are not added as leads automatically.
- A producer digest email after weekly runs, only when the email service is configured.
- The fit score is shown as an estimate and does not change the existing lead score.
- Demo companies: no weekly search and no "find more".
- Phone numbers are taken from page text by code, only when labelled, and never from AI output.

## Settled after the builder check (my calls unless marked)

- **Credits on "nothing new".** `discover` already skips the domains of every existing lead (`_known_domains`); the weekly run also skips `seen_domains`. If no company is left, the read and judge steps are skipped and nothing is charged: today's behaviour, since `lead_search` is charged on the judge step. `nothing_new` = no company left to judge. A run that judged companies but found no verified buyer is charged (the work was done) and recorded as `found` with 0.
- **The weekly run is inline.** The internal endpoint awaits `discover` inside the request (no `spawn`); one run takes the same ~1–2 minutes a producer waits today. Before starting it sets `last_run_week` and `last_result: "running"`. A later call that finds a search still `running` for over 15 minutes in the same week marks it `error`; it is not re-run that week. Charging happens only at the end, so a cut-off run costs nothing. The workflow uses `--max-time 300` and retries only on connection failures (`--retry-connrefused`, for the cold start), not on timeouts.
- **A WhatsApp approval counts as sent.** It is handled exactly like today's mail-app hand-off (`delivery_channel: "mailto"`): status `sent`, counts toward the daily limit, starts the follow-up clock. The app cannot know whether the producer pressed send in WhatsApp, the same as with the mail app today.
- **The phone in the quote form.** It is a number the buyer chose to give the producer, like the email field there today, so it may be saved and used. The "no personal numbers" anti-goal is about numbers the finder takes from the web. The field label says what it is for ("Telefon / WhatsApp (isteğe bağlı), size dönüş için"), and the storefront's privacy page lists phone among the data collected.
- **Downgrade.** Saved searches stay but are paused while the plan is not paid; the finder shows "Durduruldu: haftalık arama ücretli planlarda" with a plans link. Re-upgrading resumes them. Paused searches count toward the cap of 3.
- **The number in the dashboard note and digest** counts verified buyers only (the honest number). Unverified results still appear in the results view, as today. No note or email when that count is 0.

## Left to the builder

- Exact Turkish and English copy beyond the strings above, following the existing tone in `tr.json` and `en.json`.
- How the finder page loads a job by id, and where the weekly-search list sits on the page.
- Whether the "search every week" switch lives in the results header or under the result list.
- Test layout: pure-function tests for `company_phones`, the due rule and the WhatsApp eligibility rule; route tests for the internal endpoint (secret, one run per call, ISO-week idempotency, no-credits path), find-more exclusion, and the approve-with-whatsapp guard; one e2e test for the WhatsApp approval button. LLM calls mocked, as everywhere.
