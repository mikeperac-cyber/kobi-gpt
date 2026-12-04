# 🗺️ KOBİ-GPT Business Growth OS - Master Orchestration Plan

> **For agentic workers:** This is a high-level orchestration plan. Implement each phase as a separate detailed implementation plan. Each phase must be verified and gated before proceeding to the next.

**Goal:** Transform the export tool into a comprehensive Business Operating System (OS) that manages internal operations, implements high-fidelity digital identities, orchestrates growth (Ads/Leads), and generates strategic roadmaps for Turkish SMEs.

**Architecture:** A four-phase sequential evolution. The system moves from Internal Stability (Command Center) → External Presentation (Identity) → Client Acquisition (Growth Engine) → Long-term Scaling (Strategic Roadmap).

**Tech Stack:** React, Tailwind CSS, shadcn/ui, FastAPI, Postgres (Neon), LLM (via llm_service), Figma/Canva API integrations.

**Phase plans:**
- Phase 1: [2026-12-03-phase1-command-center.md](2026-12-03-phase1-command-center.md)
- Phase 2–4: not yet written (each is planned after the previous phase is verified)

## 🟦 Phase 1: The Command Center (The Foundation)

**Objective:** Establish the "Single Source of Truth" for the business.

- **Unified Business Profile (UBP):** Centralized storage for Brand Voice, Ideal Customer Profile (ICP), Value Propositions, and Competitive Advantages.
- **Internal Ledger:**
  - Transition products to a full internal catalog (Cost vs. Price).
  - Implement a CRM pipeline: Lead → Negotiating → Active → Loyal.
- **Health Monitor:** AI service to analyze CRM/Product data and generate weekly "Business Pulse" reports.
- **Deliverable:** An internal management dashboard.

## 🟩 Phase 2: Digital Identity (The Face)

**Objective:** High-conversion digital presence based on real design.

- **Design-to-Code Bridge:**
  - Ingest Figma/Canva brand assets (colors, fonts, logos).
  - Dynamic styling of shadcn/ui components based on the brand kit.
- **Targeted Landing Pages:** AI-generated pages tailored to specific ICPs (e.g., "German Industrial Importers").
- **AI Copywriter:** Professional marketing copy based on the Brand Voice defined in Phase 1.
- **Deliverable:** A "Publish" workflow that converts a brand kit/design into a live, multilingual website.

## 🟧 Phase 3: The Growth Engine (The Scale)

**Objective:** Data-driven client acquisition.

- **Ad Orchestrator:**
  - Sync Canva/Figma ad creatives with AI-suggested "Hooks" and "CTAs".
  - Campaign planning for Meta, Google, and LinkedIn Ads.
- **B2B Prospecting Agent:**
  - Autonomous identification of prospects matching the ICP.
  - Hyper-personalized outreach drafts.
- **Closing Loop:** Direct integration of ad/prospecting leads into the Phase 1 CRM.
- **Deliverable:** An Acquisition Dashboard tracking Spend → Leads → Pipeline.

## 🟪 Phase 4: The Strategic Roadmap (The Brain)

**Objective:** Scaling the business from Small → Medium → Large.

- **Growth Benchmarking:** Comparing internal metrics against industry "Gold Standards."
- **The Proven Path Generator:** Step-by-step roadmap to reach revenue milestones (e.g., Certification → Market Entry → Automation).
- **Pivot Intelligence:** Analysis of product profitability to suggest strategic shifts.
- **Deliverable:** A "Strategy Tab" providing a living roadmap for the company's future.

## 🛠️ Technical Constraints & Engineering Rules

1. **Human-in-the-Loop:** Non-negotiable. The AI drafts; the Producer approves ("Onayla ve Gönder").
2. **Schema Evolution:** documents live in JSONB tables; add fields freely, add a unique index in ensure_indexes when a field must be unique.
3. **Service-Oriented Architecture:**
   - `business_service.py` (Internal/CRM)
   - `identity_service.py` (Web/Design)
   - `growth_service.py` (Ads/Leads)
   - `strategy_service.py` (Roadmap)
4. **TDD:** Every service must have a pytest suite with mocked LLM calls.
5. **No Invented Facts:** Compliance and regulatory data must come from the curated knowledge base.

## Notes carried from AGENTS.md that later phases must respect

- AGENTS.md lists "Automatic web scraping of importer databases or LinkedIn" and "Fully autonomous emailing or negotiation" as out of scope. Phase 3's "autonomous identification of prospects" must stay within the existing lead finder's model (search API + producer picks candidates + every message approved). Ad campaign planning produces plans only; nothing is bought or published on an ad platform without the producer's action.
- Payments stay out of scope, so Phase 3 "Spend" is producer-entered, not pulled from ad accounts, unless a later decision changes that.
- Figma/Canva ingestion (Phase 2) needs the user's OAuth connection; plan it with a manual-upload fallback.
