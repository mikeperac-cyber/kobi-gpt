# KOBİ-GPT redesign — Step 1: the shared look ("trade house")

Status: approved in conversation, 2026-12-09 (direction B, frame mockup "Looks right").
Mockups: `.superpowers/brainstorm/1924-1796775441/content/` (`visual-direction-v2.html` card B, `app-frame.html`).

## Why

The owner looked at the live app and found it generic and amateur: a bare sign-in box, white-on-grey cards, one red button, browser-default dropdowns, a row of 10 links that scrolls sideways on a phone, and long empty forms. Paying customers (owners of 5–50 person Turkish manufacturers, non-technical, often on a phone) must feel within seconds that this is a serious tool that will solve their export problems. The owner wants it to look **professional, modern, and like it actually solves problems**, and to feel like **less work to fill in**.

## The whole redesign (four steps, each shipped on its own)

1. **Shared look** (this document): colours, fonts, app frame (menu), and the shared UI parts, so every producer screen changes at once.
2. **"Tell us once" first setup**: one spoken or typed sentence, plus optional photo and website; the app drafts company, product and market; the producer checks a "Doğru anladık mı?" summary and taps to fix. Needs a backend AI step. Brainstormed separately.
3. **Public front page and a "what's next" home screen** (merges today's Command Center into Ana sayfa). Brainstormed separately.
4. **"The app drafts, you check" on the remaining forms** (products, quotes, leads, cash). Brainstormed separately.

The rule that runs through all four, decided by the owner: **the app drafts, you check.** Fewer empty boxes; ask only the essentials first.

## Goals of step 1

- Every producer-facing screen uses the trade-house look: deep teal, warm cream, serif headings, copper primary actions.
- The new app frame replaces today's top link row: grouped side menu on wide screens, bottom bar on phones.
- Shared UI parts (`frontend/src/components/ui/*`: Button, Card, Input, Select, Textarea, Field, Badge, Modal, Skeleton) are restyled so pages pick up the look without being rewritten.
- Raw colour classes in pages (`text-slate-600`, `text-brand`, `bg-slate-50` …) end up in the new look too, mostly through theme tokens rather than editing every page.
- Works well on a phone (about 375 px wide) and a laptop.

## Non-goals (step 1)

- No behaviour changes: no new fields, no removed fields, no new API calls, no copy rewrites (beyond the new menu group labels and new i18n keys the frame needs).
- **Buyer-facing storefronts (`/s/...`, `frontend/src/storefront/*`) and the storefront templates must not change.** They have their own look, which gets a separate pass later.
- No front page, no new home screen, no setup changes (steps 2–3).
- Command Center stays where it is but is not in the main menu (see Menu). It is reachable from Ana sayfa until step 3 merges it.

## Anti-goals (would be a failure even if it "works")

- A look that is pretty but harder to read: every text and control must keep WCAG AA contrast.
- Breaking the bilingual UI: every new label exists in Turkish (default) and English.
- Losing accessibility already in place: 44 px minimum touch targets (`min-h-11`), visible focus outlines, the skip link, `aria-label`s on navigation.
- Errors that stop looking like errors: error text stays clearly red, not copper.
- Fabricated numbers in the menu counters (principle 6: honest numbers).

## Decided look (the owner chose direction B, "trusted trade house")

| Role | Value | Notes |
|---|---|---|
| Menu / deep brand | `#0F3D3E` deep teal | side menu, top bar on phone, big numbers |
| Page background | `#FBF8F3` warm cream | |
| Surface | `#FFFFFF` | cards, inputs |
| Primary action | `#B45309` copper, hover `#92400E` | white text on it (about 5:1) |
| Text | `#1F2A2A` | |
| Muted text | `#55706F` | must stay ≥ 4.5:1 on cream and white |
| Lines | `#E6DFD3` (dividers) | input borders must reach 3:1 against white (WCAG 1.4.11), so they need a darker warm grey than the divider; builder picks the value |
| Error | a red such as `#B91C1C` | its own token, separate from copper |
| Success | a green such as `#0F7A4A` | |
| Logo accent | `İ` in a light copper (`#E8A25C`) on teal | as in the mockup |

Typography:

- Body: keep **Noto Sans** (already self-hosted through `@fontsource`, latin + latin-ext).
- Headings (page titles, card titles, big numbers' labels as in mockup): **Noto Serif**, weight 600, self-hosted through `@fontsource/noto-serif` with latin + latin-ext subsets so İ, ş, ğ, ç, ö, ü render correctly.
- **Never load fonts from Google's servers**: that sends each visitor's IP to Google, a KVKK problem.

Shape: rounded corners about 8–10 px on cards and inputs, soft teal-tinted shadow (`0 1px 3px rgba(15,61,62,.12)`) instead of grey borders on cards, styled select arrow instead of the browser default.

## App frame and menu (approved mockup `app-frame.html`)

Wide screens (≥ the `md` breakpoint): fixed left side menu, deep teal, about 220–240 px.

```
KOBİ-GPT
Ana sayfa                      (/)
HAZIRLIK
  Firmam                       (/company)
  Ürünler                      (/products)
  Uyum ve GTİP                 (/compliance)
SATIŞ
  Vitrin                       (/storefront)
  Alıcılar        [n]          (/leads)
  Onaylar         [n]          (/approvals)
  Satış süreci                 (/pipeline)
PARA
  Nakit planı                  (/cash)
───────────────
<company name> · Hesabım       (/account; admin links live here for admins)
TR | EN, Çıkış
```

Phones: a teal top bar (logo, ☰ menu) and a bottom tab bar within thumb reach: **Ana sayfa, Ürünler, Alıcılar, Onaylar, Daha**. "Daha" opens the full grouped menu as a sheet.

Rules:

- Group headings and item labels come from i18n (Turkish default, English).
- Counters `[n]` show only real counts from data the app already loads (for example pending approvals and new RFQs). If a count is not cheaply available from an existing endpoint, show no counter. Never a placeholder number.
- `/command-center` drops out of the menu; Ana sayfa links to it until step 3.
- Admin links (`/admin/*`) and `Hesabım` move to the account area at the bottom of the menu.
- The skip link, `<nav aria-label>`, active-page marking (`aria-current`), and 44 px targets stay.

## How it is applied (decided)

- Tailwind v4 `@theme` tokens in `frontend/src/index.css` carry the palette. New semantic tokens: `teal`/`ink`, `cream`, `accent` (copper), `danger`, `success`, `muted`, `line`. The existing `brand` token today means two things (primary button **and** error text): error uses move to `danger`, button uses to `accent`.
- **Storefronts must be insulated.** `index.css` is shared by the producer app and the buyer storefront (`main.tsx` loads it for both). Any remapping of existing colours (for example warming the `slate` scale so the many raw `text-slate-600` classes in pages turn warm) must be scoped to the producer app, for example by overriding the CSS variables under a class on the producer root, never globally.
- Shared UI parts get the new styles; pages are touched only where a raw class would look wrong in the new look (for example a hard-coded `bg-white` header, or `text-brand` used for errors).

## Constraints

- Stack stays: React 19, Vite, Tailwind v4, react-i18next, own `components/ui` (no new component library).
- Fonts only through `@fontsource` (self-hosted).
- All producer UI text TR + EN; Turkish default.
- Existing frontend tests keep passing; update any that assert old class names or the old nav markup.
- No backend change in step 1.

## Approaches considered (owner chose 1)

1. **In steps, look first (chosen).** Shared look → first setup → front page and home → remaining forms. Each step ships on its own; step 1 is the cheapest change with the biggest effect and every later step builds on it.
2. All at once: nothing visible until everything is done; one problem blocks all of it.
3. Customer-facing screens first: impressive for new visitors, but the app looks half-old one click later.

Within step 1, restyling through theme tokens and the shared UI parts (instead of rewriting every page, or adopting a component library) keeps the diff small and behaviour unchanged.

## Done when

- Every producer route (`/`, `/command-center`, `/cash`, `/company`, `/products`, `/storefront` editor, `/compliance`, `/leads`, `/approvals`, `/pipeline`, `/account`, `/onboarding`, `/login`, `/register`, `/privacy`, admin pages) shows the trade-house look on a 375 px phone and a laptop width, with no sideways scrolling menu and no browser-default selects.
- A buyer storefront page (`/s/<slug>`) looks exactly as before (compare screenshots).
- Error messages are red, primary buttons copper, headings serif, Turkish letters render in both fonts.
- Contrast of text, muted text, buttons and input borders checked against WCAG AA.
- Frontend type check, lint and tests pass.

## Calls made after the builder check (not discussed with the owner; correct if wrong)

1. **Old tokens stay.** `brand`, `navy` and the stock `slate` scale stay defined unchanged in `@theme`, because the storefront (`frontend/src/storefront/*`, `themes.ts`) uses them. The new tokens are added beside them, and producer-side uses of `brand`/`navy` move to the new tokens. The `body { bg-slate-50 text-navy }` rule moves under the producer root class, and storefront keeps its own body look.
2. **Producer scope class** goes on the producer root (`ProducerRoot`/`ProducerApp`), never on `body`/`html`. **Any storefront preview shown inside the producer app** (editor preview, publish success, QR presenter if it renders storefront markup) **keeps the buyer look**: it opts out of the warm overrides so it still matches what buyers see.
3. **Screens without the menu.** `/login`, `/register`, `/privacy` (logged out) and `/onboarding` get no side menu or bottom bar. They show the teal top bar (logo, TR | EN, and Çıkış when logged in) over the cream page, with content in a centred card. Step 3 adds the real front page.
4. **Links outside the menu.** `/demo` was never in the menu and stays reachable by its address. Admin links (`/admin/kb`, `/admin/stats`, `/admin/verifications`, `/admin/logistics-rates`) show for admins in the account area at the foot of the side menu (and in the "Daha" sheet on phones). `/privacy` stays a footer link. Ana sayfa gets a new small link to Command Center (new i18n key, TR + EN) until step 3.
5. **Counters** use only data the frame can already get cheaply. The "Alıcılar" counter may reuse the existing RFQ alert hook (`useRfqAlerts`). If pending approvals have no cheap existing source, "Onaylar" shows no counter in step 1. No new endpoint.
6. **Button variants:** primary = copper with white text; secondary = white with teal text and a teal-tinted border; ghost = teal text; a new **danger** variant (red) for destructive actions. Any current red `bg-brand` button that deletes or rejects moves to danger. One that is the main action moves to primary.
7. **Breakpoint:** `md` (768 px). Tablets in portrait get the side menu; phones get the bottom bar.
8. **Storefront "before" screenshots** use a seeded demo storefront from the in-memory dev database (`backend` launch config, `mongomock://`), captured before any change and compared after.

## Left to the builder

- Exact component markup, spacing scale, breakpoint for switching side menu and bottom bar, icons for the bottom bar (inline SVG or an already-installed set; no new icon dependency unless one is already present).
- Input-border and muted-text exact values within the contrast limits above.
- Which existing data feeds the two counters, or leaving them out if none is cheap.
- How the "Daha" sheet opens and closes (must be keyboard and screen-reader usable, closes on Escape).
