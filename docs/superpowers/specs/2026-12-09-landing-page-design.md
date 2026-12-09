# Public Front Page (Landing) — Design

Date: 2026-12-09. Part of the UI redesign (step 3 "front page", pulled ahead of step 2). Builds on step 1's trade-house look (`docs/superpowers/specs/2026-12-09-ui-redesign-design.md`).

## Why

Today a signed-out visitor who opens the site is sent straight to the login screen. Nothing says what KOBİ-GPT is for. The owner wants a front page that shows, with strong design, what the tool does. The goal is that small Turkish producers who want to export **sign up**.

The page must make clear that KOBİ-GPT is for **many products and many markets**, not one product or one country. It must also show that more languages are coming.

## Who it is for

The visitor is the owner of a 5–50 person manufacturing business in Anatolia. They are not technical and read Turkish (English available). They are as likely to be on a phone as a laptop. They have never exported, or they export only through middlemen.

## Goals

- In the first screen, the visitor understands the promise and sees the sign-up button. The promise: describe your product in Turkish, and the app prepares your export storefront, customs code suggestion and buyer letters, and nothing goes out without your approval.
- The page answers the four questions producers already have. Each answer points to the part of the app that helps.
- The visitor sees that it works for many product types and many markets, and that more storefront languages are coming.
- The visitor trusts it: they approve everything, nothing is invented, and their data is protected.
- The sign-up button is reachable from the top bar at all times, and again at the end.

## Non-goals

- Prices or plans. Accounts are free today, and billing is not built.
- Customer stories, logos, usage numbers or ratings. There are no real ones yet.
- A live clickable demo.
- New storefront languages or new countries' paperwork rules. That is the separate "widen the product" project, planned after this one.
- Search-engine pre-rendering, analytics or tracking.

## Anti-goals (a failure even if it works)

- Any number, quote, customer or result that is invented.
- Any claim the app cannot back today. In particular:
  - No paperwork checklist "for any country". Checked rules exist only for Germany.
  - No storefront language other than English and German presented as available.
- The page reads as being about Germany, or about pistachios.
- Fonts, images or scripts loaded from outside our own server (KVKK).

## The page, top to bottom (approved order)

Most important first. All text is in Turkish (default) and English, under new `landing.*` i18n keys.

1. **Top bar** (teal):
   - Logo `KOBİ-GPT`.
   - `TR | EN`.
   - "Giriş yap" (→ `/login`).
   - Copper "Ücretsiz başlayın" (→ `/register`).
   - On phones: logo, TR | EN, and "Giriş yap" as a text link; the copper button stays.
2. **Promise (hero)** on teal:
   - **Headline:** "Ürününüzü dünyaya satın. Hazırlığı biz yapalım."
   - **Region chips:** Avrupa · Amerika · Orta Doğu · Asya · Afrika.
   - **One paragraph:** "Ürününüzü Türkçe anlatın. KOBİ-GPT İngilizce vitrininizi, gümrük kodu önerinizi ve alıcıya mektuplarınızı hazırlar. **Siz onaylamadan hiçbir şey gitmez.**"
   - **Buttons:** copper "Ücretsiz hesap açın" (→ `/register`) and a "Nasıl çalışır?" link (scrolls to the helpers).
   - **Small line:** "Kredi kartı gerekmez · Türkçe · Telefondan da çalışır".
   - **Sample storefront carousel** beside the text (below it on phones). Four sample storefront cards cycle:
     - Havlu → ABD
     - Zeytinyağı → Japonya
     - Bağlantı elemanı → Almanya
     - Mobilya → BAE
   - Each card is labelled "ÖRNEK EKRAN · VİTRİN · <ülke>". Under the carousel, a line lists all four pairs, and dots let the visitor pick a card.
3. **Every product** band (white):
   - "Her ürün için:" Gıda · Tekstil ve havlu · Otomotiv yan sanayi · Mobilya · Seramik · Makine parçaları · Kozmetik · ve daha fazlası.
4. **Your four questions.** A 2×2 grid; one column on phones. Each card links to the helper that answers it:
   - "Yabancı alıcı beni nasıl bulur?" → 1
   - "Gümrük kodum ne?" → 2
   - "Alıcıya ne yazarım, nasıl fiyat veririm?" → 3
   - "Devlet desteği var mı?" → 2
5. **The three main helpers** (large). Each has a numbered heading, two or three sentences, two bullets and a sample screen. Sides alternate on laptops; they stack on phones.
   1. **Dijital Vitrin.**
      - Text: describe once in Turkish; an English sales page for buyers everywhere is ready; buyers request quotes from it; your own photos; publish with one click.
      - Sample: olive oil storefront, Japan.
   2. **GTİP ve Destekler.**
      - Text: customs code suggestion with reasoning and confidence; Turkish state export support that fits you; every fact with its official source.
      - Must state: "GTİP bir öneridir — gümrük müşavirinizle teyit edin."
      - Sample: steel bolt, 7318.15.
   3. **Alıcı Ajanı.**
      - Text: letters and quote drafts in the buyer's language with a Turkish translation; nothing goes without "Onayla ve Gönder"; you set price and terms.
      - Sample: letter to a buyer in the UAE.
6. **Languages and markets** band (light cream):
   - **Heading:** "Dünyaya açılan diller ve pazarlar". **Sub-line:** "42 ülkeyi hedef pazar olarak seçebilirsiniz. Vitrin dilleri büyüyor."
   - **Storefront languages:**
     - English ✓ and Deutsch ✓, filled.
     - Français, Español, العربية, Русский, dashed and marked "yakında" (coming soon).
   - **Target markets** by region, three or four example countries each, taken from `EXPORT_COUNTRIES`.
7. **Supporting tools** (small, four tiles):
   - Teklif PDF'i
   - Satış süreci
   - Nakit planı (TCMB kuru)
   - Bildirimler
8. **An example week:** "Denizli'den bir havlu atölyesinin ilk haftası".
   - 1. gün: English storefront.
   - 2. gün: GTİP and support.
   - 5. gün: letters to three buyers in the US and Dubai, two approved.
   - 1. hafta: the first quote request.
   - Caption: "Örnek senaryo — gerçek bir firma değildir. Süreler tahminidir."
9. **Why you can trust it** (three tiles):
   - **Son söz sizde:** the AI drafts; you send, price and sign.
   - **Uydurma kural yok:** regulatory information only from checked sources, with dates.
   - **Verileriniz sizin:** "Verileriniz KVKK kapsamında korunur; taban fiyatınız alıcıya asla gösterilmez."
10. **Final call** on teal:
    - Heading: "İlk ihracatınıza bugün başlayın".
    - One line, then the copper "Ücretsiz hesap açın" button.
11. **Footer:** KOBİ-GPT · Aydınlatma Metni (→ `/privacy`) · Giriş yap.

The mockup the owner approved is in `.superpowers/brainstorm/1433-1796806014/content/landing-world-v3.html`. It is not committed. The text above is the source of truth.

## Approaches considered

1. **Sample screens built from the app's own UI parts (chosen).** The storefront, GTİP and approval pictures are built with the real Card, Button and token styles.
   - Pros: their text switches TR/EN with the page; they always match the app's look and load instantly on slow phones.
   - Honest because each one is labelled "ÖRNEK EKRAN" / "SAMPLE SCREEN".
2. **Real screenshots** in TR and EN.
   - Truly real, but heavy images. They go stale whenever a screen changes, and they are blurry on small phones.
3. **A live read-only demo** embedded in the page.
   - The most convincing, but much more work: a public demo account, slow on mobile, and a risk of showing other people's data.

The owner handed this choice to Claude ("whatever you decide, as long as you can convince me"). Approach 1 was picked because it is honest when labelled, fast, and stays correct as the app changes.

## Decided

- **Owner's decisions:**
  - Story order and hierarchy as above, combining "show the product", "your questions" and "one producer's story".
  - Keep "free" and "no credit card needed".
  - Soften the KVKK line.
  - Don't focus on Germany: many products and many markets.
  - Do not state today's limits on the page (option 2), and widen the product later (option 3).
  - Show more languages as coming.
- **Approach 1** (above).

## Claude's calls (owner can override)

- **Routing:**
  - `/` shows the front page to signed-out visitors and Ana sayfa (Dashboard) to signed-in users, chosen after the session check.
  - While the session check runs, `/` shows the page's loading state, not the front page, so a signed-in user never sees it flash.
  - `/login`, `/register` and `/privacy` are unchanged.
  - The front page is lazy-loaded.
- **Frame:**
  - The front page has its own top bar and footer and does not use the app frame (`Layout`).
  - It still sits inside the `.producer` scope, so it uses the trade-house tokens and serif headings.
- **"Yakında" languages:** Français, Español, Arabic and Russian were picked as large Turkish export markets.
  - They are shown as coming, never as available.
  - The owner asked for this, and the widening project is planned next.
  - If that project picks other languages, update the list to match.
- **Carousel behaviour:**
  - It auto-advances every 6 s.
  - It pauses on hover and on keyboard focus.
  - It does not auto-advance when `prefers-reduced-motion` is set.
  - Dots are buttons with labels.
  - Only the visible card is exposed to screen readers.
- **"42 ülke"** comes from `EXPORT_COUNTRIES.length` at build time, so the number stays true if the list changes.
- **Page metadata:** the page sets the document title ("KOBİ-GPT — Ürününüzü dünyaya satın" / English equivalent). No new meta tags are added to the shared `index.html`, because storefronts share it.
- **Icons and images:** inline SVG only. The coloured image blocks in sample cards are CSS gradients, not photos. No new dependency.
- **Scripts in the "yakında" chips:** "Русский" uses the Cyrillic subset of the already-installed Noto Sans package if it is there; "العربية" falls back to the system font (one word; not worth a new font package).
- **Scope class:** the front page renders inside the producer root, so it gets `.producer` (set in `ProducerApp.tsx`) like the rest of the app; a test confirms it.
- **Accessibility:**
  - One `h1`; sections use `h2`.
  - Skip link to main content.
  - All touch targets `min-h-11`.
  - Contrast follows the step 1 palette rules: `slate-300`/`slate-400` never for text.

## Constraints

- Every text exists in Turkish (default) and English.
- No invented facts or numbers. Sample screens and the example week are labelled as samples.
- Nothing on the page may claim more than the app does today, apart from languages clearly marked "yakında".
- Self-hosted fonts and assets only.
- Buyer storefronts (`/s/...`) and signed-in screens are unchanged.
- Works from 320 px wide up, with no sideways scroll, and is fast on a slow phone (no large images).

## Done when

- A signed-out visitor at `/` sees the front page, and both sign-up buttons lead to `/register`. A signed-in user at `/` sees Ana sayfa with no flash of the front page.
- TR | EN switches every text on the page.
- No sideways scroll at 375 px and 1280 px. The carousel works with mouse, keyboard and touch, and stays still under reduced motion.
- The page names no real customer, number or result. Every sample is labelled.
- Existing browser tests still pass. New tests cover the routing, the language switch, the carousel's reduced-motion behaviour and the phone layout.

## Left to the builder

Exact spacing and breakpoints within the trade-house look, the sample cards' inner layout, the English wording (natural, not literal), and how sections animate in, if at all (only with reduced motion respected).
