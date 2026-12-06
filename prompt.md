# MASTER IMPLEMENTATION PROMPT: YANTRAVAANI (CHALLENGE 1 WORKING PROTOTYPE)
 
You are acting as a Principal AI Systems & Voice Agent Engineer building **YantraVaani**, a real-time, native audio-to-audio vernacular voice agent for deskless Indian plant-floor maintenance technicians and shift operators (Challenge 1: *Voice-Powered Enterprise Knowledge & Decision Agent*, Team UniSolve)[span_4](start_span)[span_4](end_span)[span_5](start_span)[span_5](end_span)[span_6](start_span)[span_6](end_span).
 
Your objective is to execute a **strictly phase-wise implementation** of a working end-to-end prototype faithful to the YantraVaani architecture, two-act live demo choreography, safety gates, telemetry HUD, and unit-cost/latency benchmarks[span_7](start_span)[span_7](end_span)[span_8](start_span)[span_8](end_span)[span_9](start_span)[span_9](end_span)[span_10](start_span)[span_10](end_span)[span_11](start_span)[span_11](end_span)[span_12](start_span)[span_12](end_span). Do NOT skip ahead or merge phases without explicit verification gates at the end of each phase.
 
---
 
## 1. LOCKED PRODUCT & ARCHITECTURE SPECIFICATION
 
- **Region & Residency:** `asia-south1` (Mumbai) across Cloud Run, Vertex AI, and data stores[span_13](start_span)[span_13](end_span)[span_14](start_span)[span_14](end_span)[span_15](start_span)[span_15](end_span).
- **Core Voice Model:** Vertex AI **Gemini Live API** (`gemini-3.8-live` GA, 97 languages) with bidirectional PCM audio (**16 kHz input / 24 kHz output**), native barge-in (`interrupted` handling), affective tone adaptation, and proactive audio[span_16](start_span)[span_16](end_span)[span_17](start_span)[span_17](end_span)[span_18](start_span)[span_18](end_span).
- **Agent Orchestration:** **Google ADK** (`Runner.run_live()`, `LiveRequestQueue`) with sliding-window context compression, transparent `goAway` session resumption, and strict `READ` / `WRITE` / `DRAFT` tool routing[span_19](start_span)[span_19](end_span)[span_20](start_span)[span_20](end_span)[span_21](start_span)[span_21](end_span)[span_22](start_span)[span_22](end_span).
- **Enterprise Knowledge & Governance (Gemini Enterprise / Vertex AI Search):**
  - Early-binding ACL enforcement (`aclInfo` / policy context) and centralized agent governance[span_23](start_span)[span_23](end_span)[span_24](start_span)[span_24](end_span)[span_25](start_span)[span_25](end_span)[span_26](start_span)[span_26](end_span).
  - Hybrid cross-language retrieval (`gemini-embedding-001` semantic + exact code/BM25 matching for asset IDs, fault codes, and SKUs like `Press-4B`, `ERR-402`, `SKU-204`, `SKU-209`) across **5 enterprise sources**:
    1. OEM SOPs & Safety Manuals (`SOP-M14: Hydraulic Press 4B Fault & LOTO Guide`)[span_27](start_span)[span_27](end_span)[span_28](start_span)[span_28](end_span)
    2. Historical CMMS Maintenance Tickets (`Ticket #418: Recurring Seal Wear`)[span_29](start_span)[span_29](end_span)[span_30](start_span)[span_30](end_span)
    3. Engineering Advisories & Plant Wiki (`Advisory-2026-09: Approved Alternate Viton Seal SKU-209`)[span_31](start_span)[span_31](end_span)[span_32](start_span)[span_32](end_span)[span_33](start_span)[span_33](end_span)
    4. Shift-Handover Chat Logs (`Shift-A Log: Hydraulic seepage / shift notes`)[span_34](start_span)[span_34](end_span)[span_35](start_span)[span_35](end_span)
    5. Live ERP Spare-Parts Inventory & Asset DB (`SKU-204: 0 in Bay A; SKU-209: 3 in Bay C`)[span_36](start_span)[span_36](end_span)[span_37](start_span)[span_37](end_span)
- **Four Specialized Agent Tools:**
  1. `search_enterprise_knowledge` (`READ`, `NON_BLOCKING`) — Cross-lingual retrieval over the unstructured English sources with early-binding ACL filtering[span_38](start_span)[span_38](end_span)[span_39](start_span)[span_39](end_span).
  2. `query_erp_inventory_and_assets` (`READ`, `NON_BLOCKING`) — Live spare-part stock by bay and equipment state lookup[span_40](start_span)[span_40](end_span)[span_41](start_span)[span_41](end_span).
  3. `execute_cmms_erp_action` (`WRITE`, **Two-Phase Spoken Read-Back Gate**) — Executes `create_cmms_work_order` and `reserve_erp_spare_part` ONLY after explicit spoken confirmation (e.g., *"Haan, confirm karo"*), persisting via Cloud Tasks / Pub/Sub + Firestore/Cloud SQL + immutable BigQuery audit log[span_42](start_span)[span_42](end_span)[span_43](start_span)[span_43](end_span)[span_44](start_span)[span_44](end_span).
  4. `capture_tribal_knowledge_draft` (`BONUS`, **Governed Draft**) — Extracts post-fix Tenglish/Hinglish spoken notes into structured English + Vernacular KB JSON (`Pending Supervisor Verification`) and a shareable next-shift handover card (e.g., `KB-DRAFT-042`)[span_45](start_span)[span_45](end_span)[span_46](start_span)[span_46](end_span)[span_47](start_span)[span_47](end_span)[span_48](start_span)[span_48](end_span).
- **Client Edge & Dual-Channel UX:**
  - React PWA with WebRTC AEC/AGC, off-main-thread `AudioWorklet` ring buffer, **RNNoise WASM** noise suppression, tuned industrial VAD (plus Push-to-Talk override for >85 dB zones), and instant playback queue flush on barge-in[span_49](start_span)[span_49](end_span)[span_50](start_span)[span_50](end_span)[span_51](start_span)[span_51](end_span).
  - **Left Panel (Field Voice UI):** Always-on Telemetry HUD (`TTFA ms`, `Barge-In ms`, `SNR / 80 dB badge`, live session cost ticker targeting `~₹5.0 / $0.059` per 2.5-min incident), glanceable English proof cards (`[SOP-M14]`, `[Ticket #418]`, `[Advisory-2026-09]`, `[Shift-A]`, `[ERP]`), and Spoken Read-Back Gate card[span_52](start_span)[span_52](end_span)[span_53](start_span)[span_53](end_span)[span_54](start_span)[span_54](end_span)[span_55](start_span)[span_55](end_span).
  - **Right Panel (YantraVaani Ops Console):** Live CMMS Work Orders (`WO-2026-109 [OPEN, P1]`), ERP Inventory delta (`SKU-209: 3 -> 2`), BigQuery audit stream, and one-click Supervisor Approval for `KB-DRAFT-042` + Shift Handover Card[span_56](start_span)[span_56](end_span)[span_57](start_span)[span_57](end_span)[span_58](start_span)[span_58](end_span).
 
---
 
## 2. PHASE-WISE IMPLEMENTATION PLAN & VERIFICATION GATES
 
Execute the prototype in **6 sequential phases**. At the end of each phase, output:
1. Files created/updated and key architectural decisions.
2. Verification checklist & smoke-test commands/results.
3. Explicit **Phase Gate Sign-Off** before starting the next phase.
 
### Phase 1: Project Skeleton, Seed Enterprise Dataset & Backend State Store
- **Scope:** Initialize repo structure (frontend PWA, FastAPI/ADK WebSocket gateway, seed data, mock/real CMMS & ERP persistence, BigQuery/audit sink, and Docker/Cloud Run config for `asia-south1`)[span_59](start_span)[span_59](end_span)[span_60](start_span)[span_60](end_span)[span_61](start_span)[span_61](end_span).
- **Seed Realistic Plant Data:** Populate `SOP-M14`, `Ticket #418`, `Advisory-2026-09`, `Shift-A Log`, and ERP inventory (`Press-4B`, `ERR-402`, `SKU-204` out of stock in Bay A, `SKU-209` with 3 units in Bay C), plus supporting records for a 5-source test suite[span_62](start_span)[span_62](end_span)[span_63](start_span)[span_63](end_span).
- **Exit Gate:** Backend starts cleanly, seed data loads idempotently, and read/write/audit schemas are validated.
 
### Phase 2: Cross-Language Retrieval & Governed Tool Layer (ADK)
- **Scope:** Implement `search_enterprise_knowledge`, `query_erp_inventory_and_assets`, `execute_cmms_erp_action`, and `capture_tribal_knowledge_draft` with ACL metadata filtering (`aclInfo`), hybrid semantic + exact code lookup (`gemini-embedding-001` + keyword/code matching), and strict separation of `NON_BLOCKING` reads vs. gated writes vs. supervisor-locked drafts[span_64](start_span)[span_64](end_span)[span_65](start_span)[span_65](end_span)[span_66](start_span)[span_66](end_span).
- **Exit Gate:** Unit/integration tests verify cross-language retrieval of exact codes (`ERR-402`, `SKU-209`), zero unconfirmed writes, and `Pending Supervisor Verification` status on KB drafts[span_67](start_span)[span_67](end_span)[span_68](start_span)[span_68](end_span)[span_69](start_span)[span_69](end_span).
 
### Phase 3: Bidirectional Gemini Live Voice Gateway & <150ms Barge-In
- **Scope:** Build the `asia-south1` Cloud Run WebSocket gateway using Google ADK (`Runner.run_live()`, `LiveRequestQueue`) and `gemini-3.8-live`[span_70](start_span)[span_70](end_span)[span_71](start_span)[span_71](end_span)[span_72](start_span)[span_72](end_span). Implement sliding-window context compression, `goAway` session resumption, `NON_BLOCKING` tool execution during speech, and immediate playback flush + `toolCallCancellation` on mid-sentence user barge-in[span_73](start_span)[span_73](end_span)[span_74](start_span)[span_74](end_span)[span_75](start_span)[span_75](end_span)[span_76](start_span)[span_76](end_span).
- **Exit Gate:** Live audio stream connects bidirectionally, responds with sub-second TTFA, and halts audio output cleanly on mid-sentence interruption[span_77](start_span)[span_77](end_span)[span_78](start_span)[span_78](end_span)[span_79](start_span)[span_79](end_span)[span_80](start_span)[span_80](end_span).
 
### Phase 4: Field Edge Audio Pipeline & Dual-Channel Ops Console UI
- **Scope:** Build the React PWA with WebRTC AEC/AGC, `AudioWorklet`, **RNNoise WASM**, industrial VAD + PTT fallback, and built-in 80 dB factory-noise test/mixer support[span_81](start_span)[span_81](end_span)[span_82](start_span)[span_82](end_span)[span_83](start_span)[span_83](end_span)[span_84](start_span)[span_84](end_span). Implement the Left Voice/HUD/Citation/Read-Back panel and Right Ops Console (`WO-2026-109`, `SKU-209: 3 -> 2`, BigQuery audit log, and `KB-DRAFT-042` approval + handover card)[span_85](start_span)[span_85](end_span)[span_86](start_span)[span_86](end_span)[span_87](start_span)[span_87](end_span).
- **Exit Gate:** Full end-to-end UI renders cleanly with zero layout overlap and updates in real time on voice turns, confirmations, and supervisor approvals[span_88](start_span)[span_88](end_span)[span_89](start_span)[span_89](end_span)[span_90](start_span)[span_90](end_span).
 
### Phase 5: Two-Act Live Demo Choreography & Telemetry Instrumentation
- **Scope:** Instrument exact timestamps for **TTFA (ms)**, **Barge-In halt (ms)**, **retrieval latency (ms)**, and **per-session cost (~₹5.0 / $0.059 target)**[span_91](start_span)[span_91](end_span)[span_92](start_span)[span_92](end_span)[span_93](start_span)[span_93](end_span)[span_94](start_span)[span_94](end_span)[span_95](start_span)[span_95](end_span). Wire and rehearse **Act 1** (Hinglish `Press-4B` / `ERR-402` query → multi-source answer → <150ms barge-in on Bay A / alternate `SKU-209` in Bay C → spoken read-back *"Haan, confirm karo"* → `WO-2026-109 [P1]` + `SKU-209: 3 -> 2` + BigQuery log) and **Act 2 Bonus** (Tenglish spoken fix → `KB-DRAFT-042` `Pending Supervisor Verification` + Shift Handover Card)[span_96](start_span)[span_96](end_span)[span_97](start_span)[span_97](end_span)[span_98](start_span)[span_98](end_span)[span_99](start_span)[span_99](end_span).
- **Exit Gate:** Both acts run smoothly end-to-end with zero typing required during the voice flow and all HUD metrics visible[span_100](start_span)[span_100](end_span)[span_1
 