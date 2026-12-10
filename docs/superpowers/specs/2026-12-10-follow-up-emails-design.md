# Follow-up emails — design

Date: 2026-12-10. First of five growth plans (follow-ups, "Today" home screen, premium storefront templates, phone alerts, "which country first" report). The owner asked Claude to choose; Claude chose follow-ups first because they need no outside accounts and act directly on what producers pay for: buyer replies.

## Intent

Today the app drafts one introduction email per buyer and then goes quiet. Most export replies come after a follow-up. Producers forget, or feel awkward writing a second email in German or English. The app should notice when a follow-up is due, say so plainly, and draft a short, polite one on request. The producer still approves every email ("Onayla ve Gönder").

## Goals

- A buyer is "due a follow-up" when the first email went out at least 4 days ago (follow-up 1), or follow-up 1 went out at least 6 days ago (follow-up 2, about day 10), and nothing has happened since.
- At most two follow-ups per buyer. Follow-up 2 is the last one, and its text says so.
- The producer sees "due" in three places: a badge in the buyer list, a card on the buyer page, and a line on the dashboard.
- One click drafts the follow-up in the buyer's language, with a Turkish translation, into the approval queue. Subject: `Re: <previous subject>`.
- The demo company has one buyer whose first email went out 5 days ago, so the feature shows in the live demo.

## Non-goals

- No automatic drafting and no automatic sending. Nothing happens until the producer clicks.
- No reading of the producer's inbox. The app only knows about replies the producer pastes into the reply assistant.
- No scheduler or cron job. "Due" is computed when a page loads.
- No custom follow-up timing per producer.

## Anti-goals (would make this a failure even if it works)

- A follow-up sent to a buyer who already answered. The card tells the producer to paste a direct reply first, and any recorded reply, quote or status change stops follow-ups.
- Pushy, fake-familiar or invented text ("as discussed", "special price this week", urgency). Same rules as the first email: no prices, no amounts, no invented facts, opt-out line always present.
- Spamming. Follow-ups count toward the existing 20-per-day limit on unsolicited emails.

## Decisions (Claude's calls)

- **Due rule:** the lead status is `sent`. No outbound draft is open. The last sent outbound email (kind `cold`, `rfq_answer` or `followup`) is at least 4 days old, or at least 6 days old when one follow-up has already gone out. No inbound message arrived after it. Fewer than 2 follow-ups have been sent. The age is measured from `approved_at`, or from `created_at` when `approved_at` is missing.
- **Credits:** drafting a follow-up is its own billable action, `followup_draft`, at 1 credit. It is charged only on success, like every AI step. The template fallback is free, as today.
- **Lead status:** unchanged. A follow-up never moves a lead's status.
- **Draft panel:** follow-up drafts are edit-only, like reply drafts. "Regenerate" would create a first email.
- **Naming:** Turkish "takip e-postası", English "follow-up email".

## Constraints

- AGENTS.md §3: human in the loop, no invented facts, honest numbers, Turkish first, every AI step has a progress state and a fallback.
- Reuse `outreach_service` rules: `enforce_outreach_rules`, `has_amount`, `contains_floor`, `translate`, `buyer_language`, `OPTOUT`, `agent_steps.run_ai_step`.
- The Turkish copy rules and style guards from the 2026-12-10 copy plan apply to every new Turkish string.

## Approaches considered

1. **Computed on read, drafted on click (chosen).** No scheduler, no surprise credit charges, and the producer stays in control. Cost: "due" shows only when someone opens the app. That's fine, because phone alerts are a later plan.
2. **Background job drafts follow-ups automatically.** More "magic", but it spends credits without a click, can draft for buyers who answered by email, and needs a scheduler the deployment doesn't have.
3. **Producer sets a reminder date manually.** Simple, but it adds work for the producer and loses the "the app noticed for me" value.
