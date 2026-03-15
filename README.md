# Chat2Order — Order-to-Cash Ingestion Pipeline

Headless, multimodal pipeline that turns WhatsApp-style conversations and bank payment proofs into structured payloads for ERP (Oferta de Venta and Orden de Venta Update). Built for the reality of a sales rep who today manually checks inventory, generates quotes, and creates orders from chat and transfer screenshots.

---

## What This Repo Delivers

| Phase | Input | Output |
|-------|--------|--------|
| **Phase 1** | JSON conversation (customer + messages) | Structured **Oferta de Venta** (quote): `document_type`, `currency`, `line_items` (sku, qty, requires_human_verification) |
| **Phase 2** | PDF bank receipt + **model PDF** | **Orden de Venta Update**: `payment_verified`, `status`, `amount`, `date`, `tracking_key`, plus full extracted fields |

Both phases expose a **CLI**; Phase 1 also fits into a programmatic pipeline (catalog + conversation → `OrderResult`).

---

## Phase 1: Unstructured Request → Structured Quote (Detail)

Phase 1 turns a WhatsApp-style conversation into a structured **Oferta de Venta**: a list of line items with SKU, quantity, and a human-review flag. The pipeline is **hybrid**: a small local LLM does per-message extraction; a state machine and deterministic catalog matching do the rest. The LLM never sees or outputs SKUs.

---

### Pipeline steps (overview)

1. **Load** conversation JSON and catalog.
2. **Group messages** by direction (inbound / outbound). Outbound blocks update “last seller context”; each inbound message is processed in sequence.
3. **Extract** from each inbound message: the LLM receives the last seller message, the current cart state, and the buyer message, and returns a list of **mentions** (family, qty, unit, width, length, action).
4. **Verify** each mention (anti-hallucination): values must appear in the text or be resolved via catalog/aliases; otherwise the mention can be rejected or flagged.
5. **Apply** mentions to the conversation state: ADD creates a new line item (and sets focus); UPDATE alters the focused item or the item matching the mentioned family; CONFIRM/CANCEL act on the focused item.
6. **Match** each line item to the catalog by family + dimensions; disambiguate with description terms from the full buyer text if needed. Result: UNIQUE_MATCH, MULTIPLE_CANDIDATES, or NO_MATCH.
7. **Export** only items with a unique match; set `requires_human_verification` when the match was ambiguous or when learned/unverified fields were used.

---

### Input format

The conversation JSON must have at least:

- `conversation_id`, optional `customer_id`, `customer_name`
- `messages` or `conversation_history`: list of `{ "direction": "inbound"|"outbound", "timestamp": "...", "text": "..." }`

The catalog JSON has `products`: each with `sku`, `family`, `description`, `width_m`, `length_m`, `unity_of_measure`.

---

### How the LLM is used (and how it isn’t)

- **One call per inbound message.** The prompt includes: list of catalog families (and short descriptions), current cart (existing line items), last seller message, and the **single** buyer message to analyze.
- **Strict output schema:** the model returns only JSON of the form `{"mentions":[{"family", "qty", "unit", "width", "length", "action"}]}`. Actions are `add`, `update`, `confirm`, `cancel`, `other`. The instructions say “extract only what appears in the message” and “do not invent.”
- **Deterministic corrections:** (1) If the LLM returns a “family” that is actually a unit in the catalog (e.g. “micro” as unit), family is cleared. (2) If qty is missing for add/update, a regex looks for an integer in the message outside the dimension span (e.g. “3.20 x 100”) and uses it as qty. So the LLM is not relied on for every number.
- **No SKU in the prompt or response.** SKU resolution is done later by **CatalogMatcher** using only family and dimensions from the catalog.

---

### Anti-hallucination (verify_mention)

Before a mention is applied to the state, it is verified:

- **Family:** must be in the catalog’s family list, or resolved via a small alias system (validated + learned). If the text contains a term that “convolves” to a catalog family (e.g. “micro” → “microperforado”), that mapping can be learned and the mention is flagged with `learned_fields` so the line item gets `requires_human_verification`. If the family cannot be grounded and unverified mentions are disallowed, the mention is dropped.
- **Qty, unit, width, length:** when possible, the code checks that the value appears in the buyer text (span) or is domain-valid. Evidences (message_id, span, raw_value) are stored for traceability.

So the pipeline avoids inventing families or quantities that are not in the text or catalog.

---

### State machine: cart and focus

The state holds a list of **line items** and a **current focus index** (the “item being edited”).

- **ADD:** If the mention has a new family (or no family but qty/dims and no matching focus), a new line item is created and set as focus. If the mention’s family matches the focused item’s family, the focused item is updated instead (avoids duplicate items).
- **UPDATE:** The mention’s fields (family, qty, unit, width, length) are written to a target. The target is either the item whose family matches the mention, or the focused item. So when the seller asks “Cuantas piezas de microperforado?” and the buyer replies “5 rollos”, the LLM can return `action: update` with `qty: 5`, `unit: rollos`; the state applies that to the focused item (the microperforado line). Similarly, “De momento seria de 1.37x50” is an UPDATE that sets width/length on that same item.
- **CONFIRM / CANCEL:** Apply to the focused item only (confirm or cancel it).

This is how disjointed information (“microperforado” in one message, “5 rollos” in another, “1.37x50” in a third) is merged into a single line item before matching.

---

### Catalog matching (no LLM)

- **By family:** all catalog products with that family are candidates.
- **By dimensions:** among candidates, filter by `width_m` and `length_m` equal to the line item’s width/length. If a single product remains → **UNIQUE_MATCH**.
- **By description:** if there are still multiple candidates, the matcher uses the full buyer text and the product descriptions: it counts how many significant words from each description appear in the text and keeps the best. If exactly one remains → UNIQUE_MATCH; else **MULTIPLE_CANDIDATES**.
- Only line items with UNIQUE_MATCH and a chosen candidate are exported; the chosen product’s SKU goes into the output. MULTIPLE_CANDIDATES or NO_MATCH items are not exported (they would need manual resolution; the pipeline does not guess a SKU).

---

### Output and human-in-the-loop

The export is `document_type: "Oferta_de_Venta"`, `currency`, and `line_items`: each with `sku`, `qty`, `requires_human_verification`.

- **requires_human_verification** is set when: the match was not unique (e.g. MULTIPLE_CANDIDATES that was somehow resolved), or the item used learned/unverified fields (e.g. alias “micro” → “microperforado” never validated), or any internal “fields needing validation” flag. So the sales assistant can filter by this flag and review before sending to the ERP.

---

### Run Phase 1

**Extraction only (no matching, no export):**
```bash
PYTHONPATH=src python -m chat2order.main -c data/conversation/raw/conv_001.json --catalog data/catalog.json -o out.json
```

**Full pipeline (Oferta de Venta JSON):** use the programmatic API: load catalog, create `SignalExtractor(ollama_client, catalog)` and `CatalogMatcher(catalog)`, build `Conversation(path=..., extractor=extractor)`, match each `state.line_items` with `matcher.match(item, source_text=buyer_text)`, then `OrderResult.from_conversation(conversation).export()` or `export_to_path(...)`. The output format matches the brief: `document_type`, `currency`, `line_items` with `sku`, `qty`, `requires_human_verification`.

---

## Phase 2: Payment Proof → Sales Order Update

**Flow:** A **model PDF** (template receipt) defines the rule; the **candidate PDF** is validated and extracted against it. No separate “rule file” is stored—the model is always provided at runtime.

1. **Extract:** PyMuPDF extracts text spans with bounding boxes (one page).
2. **Graph:** Text blocks become nodes; edges are only horizontal (same row, left-to-right) and vertical (row below, overlapping in x). So the graph is **neighbor-based**, not a dense mesh.
3. **Table:** Rows are grouped by vertical proximity; within each row, the largest horizontal gap splits “key” vs “value”. A run of rows connected by vertical edges and aligned in two columns is taken as the receipt table (N×2).
4. **Validation:** The candidate must have the word **COMPROBANTE**, the same required keys as the model (at least Importe, Clave de rastreo, Fecha y Hora de Captura), and a table. Score combines: COMPROBANTE, table structure, keys found, key order, and **geometry**.
5. **Geometry (vs model):** We compare **number of cells** (count score) and **per-cell alignment** (left/center/right) between model and candidate. So “exactly like the template” scores higher; extra or missing rows, or different alignment, lower the score.
6. **Extraction:** All key–value pairs from the table are returned as a variable dict; the pipeline guarantees **amount**, **date**, and **tracking_key** when the receipt is valid. Output includes **score** in both valid and invalid cases.

**Run:**
```bash
# Validation (model + one or more candidates); results written to data/receipts/outputs/
PYTHONPATH=src python -m receipts.main --model data/receipts/mock.pdf data/receipts/valid_receipt_1.pdf

# Plot graph overlay (saves to data/receipts/outputs/<stem>_plot.png if no --plot-output)
PYTHONPATH=src python -m receipts.main --plot data/receipts/mock.pdf
```

Valid output shape: `payment_verified: true`, `score`, `amount`, `date`, `tracking_key`, plus any other fields from the table. Invalid: `payment_verified: false`, `score`, `reasons`, `internal_comments`.

---

## Architecture & Trade-offs

- **Phase 1 — LLM + state + deterministic match:** The LLM is used for short, per-message extraction (family, qty, dimensions, action) with a strict JSON schema and “do not invent” instructions. Regex and numeric parsing handle qty/dimensions when visible. The state machine (focus + ADD/UPDATE) keeps context across turns so that “5 rollos” and “1.37x50” attach to the same item. SKU resolution is 100% deterministic (catalog only); ambiguous matches are exposed via `requires_human_verification` instead of guessing.
- **Phase 2 — No LLM:** Receipts are layout-driven. The graph forces structure (neighbors only), so we don’t over-connect random text. Table detection and key/value extraction come from geometry and the table only, not regex over the full page. The **model PDF** defines both required keys and the geometry baseline (cell count and alignment), so the same code works for any template in that family without hardcoded coordinates.

**Limitations we accept:**

- Phase 1: Depends on a local Ollama instance; no retries or circuit breaker. Aliases are stored in a single JSON file (concurrency-unsafe). The state machine is “one focus”; complex references (“change the qty of the second item”) are not fully supported.
- Phase 2: Single-page PDFs with extractable text (no OCR). Validation is strict: missing COMPROBANTE or required keys implies invalid. Amount/date/tracking_key must be present for `payment_verified: true`.

---

## Confidence & Human-in-the-Loop

- **Phase 1:** Confidence is encoded in **match status** (unique vs multiple candidates) and **requires_human_verification** on each line item. Items that are not uniquely matched, or that use learned/ambiguous family names, are still exported but flagged so the pipeline never “invents” an SKU for the ERP; the sales assistant can resolve them.
- **Phase 2:** **score** (0–1) is always in the payload. A valid receipt must pass hard rules (COMPROBANTE, table, required keys, amount/date/tracking_key). Low score with valid=true still returns data but allows a downstream process or UI to route to review; invalid receipts return reasons (e.g. “COMPROBANTE not found”, “Missing required keys: …”) for clear triage.

---

## Scaling and Production: Beyond the Sample

Once the goal shifts from “make the sample work” to “run reliably at volume,” the problem becomes less about a single extraction and more about **classes of failure**, **traceability**, and **human validation as a learning loop**. The design choices in this repo were made with that shift in mind.

**Why scale changes the question.** At around 1,000 conversations or documents per day, the system is no longer data-poor. That volume is strategically important: it creates enough examples to move beyond a single general-purpose model and to treat the pipeline as the beginning of a **learning system**. Failures and corrections stop being one-off bugs and become signals that can improve aliases, confidence calibration, and eventually smaller task-specific models (e.g. action classification, ambiguity detection). So scaling is not only a matter of throughput; it is also about making the system **improve from use**.

**Traceability as a requirement.** In a commercial workflow, the pipeline should not behave like a black box that emits a confident JSON. Every extracted field should be tied back to evidence: message span, catalog match, and the reason a line was flagged for human review. That serves two purposes: the sales assistant can validate or correct quickly instead of starting from zero, and when extraction fails, we can see where the evidence chain broke and refine prompts, catalog, or alias layer. The current implementation keeps field evidences and match status for exactly that reason; a production version would persist them and expose them in a review UI.

**Human validation as a feedback engine.** Human review should not be framed only as an exception path to catch model errors. If designed correctly, it is the mechanism through which the system learns. Corrections (e.g. “this family should map to that SKU,” “this dimension belongs to the previous item”) are high-value supervision: they can enrich the alias layer, improve confidence thresholds, and supply labeled data for smaller downstream models. In B2B chat, language is repetitive but not perfectly standardized—an ideal setting for this kind of iterative improvement. So scaling to 1k/day is also about **routing uncertain cases to humans and feeding their decisions back into the pipeline**.

**Concrete steps toward 1,000 requests/day.**

- **Throughput and resilience:** ~1k/day is on the order of one request every 1–2 minutes on average. A single worker and one Ollama instance can handle it if LLM latency is acceptable (e.g. 2–5 s per message); the receipt pipeline is CPU-only and fast. Add an API or queue in front, retries and timeouts for Ollama, and idempotency (e.g. conversation_id + content hash) so duplicate submissions do not double-process or double-write aliases.
- **State and storage:** Move alias storage from a single JSON file to a DB or single-writer queue to avoid races when multiple workers run. Cache the catalog in memory; optionally add a retrieval layer (e.g. embeddings over product descriptions) so that with a large catalog the model compares against a shortlist rather than the full list, improving cost and precision.
- **Phase 2 (receipts):** Stateless; scale by adding workers. Model PDF can be loaded once per process or from a cache. Write results to object storage or a queue for downstream systems.
- **Observability:** Add structured logs (request_id, phase, latency, match_status, receipt score) and metrics (extractions_total, unique_match vs multiple vs no_match, payment_verified, human_corrections). Use them to tune confidence thresholds and to see which failure modes dominate, so the next iteration targets the right place (prompts, catalog, aliases, or specialized submodels).

**Technical changes: today vs. production.** The following table spells out concrete migrations from the current implementation to a production-ready setup.

| Component | Today | Production |
|-----------|--------|------------|
| **Aliases / learned mappings** | Single JSON file (e.g. `data/memory/aliases.json`) read and written on each run; no locking. | DB (e.g. PostgreSQL) or a single-writer queue; `record_convolution` and family resolution become upserts or append-only events; safe for multiple workers. |
| **Catalog** | Loaded from JSON from disk on every pipeline run. | Loaded once per process or from a shared cache (e.g. Redis); optional embedding index for retrieval so the LLM sees a shortlist instead of the full catalog. |
| **Ollama / LLM calls** | Single synchronous request per message; no retry, no timeout policy, no circuit breaker. | Retries with backoff, configurable timeout, and circuit breaker so a down Ollama does not stall the queue; optional fallback or degraded path. |
| **Conversation and order result** | Exported to JSON files (e.g. `data/conversation/output/*.json`); field evidences and match details live only in memory and in that payload. | Persisted in a DB (conversation, line_items, evidences, match_result); review UI can query by conversation_id and show span, source message, and reason for human review. |
| **Receipt outputs** | Written to local directory `data/receipts/outputs/` (one JSON per candidate PDF). | Written to object storage (e.g. S3) or pushed to a queue for the ERP or billing service; same payload shape, different sink. |
| **Idempotency** | None; re-running the same conversation can re-apply extractions and overwrite alias file. | Keyed by e.g. `(conversation_id, content_hash)`; skip or return cached result when key is seen; prevents double writes to aliases and duplicate orders. |
| **Config and secrets** | Env and config files (e.g. `CATALOG_PATH`, `ALIASES_PATH`, `OLLAMA_BASE_URL`). | Same env pattern but sourced from a secret manager or deployment config; no paths or URLs hardcoded in code. |

**Where to invest next.** If this were to move toward production, four directions would matter most: (1) a retrieval layer over products to narrow the candidate set before final matching; (2) explicit conversation-state management so that updates and cancellations attach to the right prior items as traffic grows; (3) dedicated submodels for narrow tasks (action detection, ambiguous-match detection) once enough labeled traffic exists; (4) a stronger validation and observability layer—evidence storage, confidence thresholds, error analytics—so the system remains traceable and debuggable at scale. The current codebase is built so that these extensions can be added without throwing away the hybrid design: the LLM remains a semantic compression layer, and deterministic validation and state tracking remain the place where safety and structure are enforced.

---

## Repo Layout (relevant parts)

```
src/
  chat2order/          # Phase 1
    main.py            # CLI: -c conversation, --catalog, -o output
    pipeline.py        # run(catalog_path, conversation_path) → OrderResult
    io/, models/, signal_extraction/, matching/, llm/
  receipts/            # Phase 2
    main.py            # CLI: --model, pdf_path(s); --plot
    pipeline.py        # run(model_pdf, candidate_pdf) → dict
    extract.py, graph.py, geometry.py, validation.py, fields.py, config.py, models.py
data/
  conversation/        # raw + output JSONs
  receipts/            # mock.pdf, valid_*, invalid_*, outputs/
  catalog.json         # dummy catalog (SKUs, family, dimensions, etc.)
```

**Dependencies:** See `requirements.txt` (e.g. ollama, python-dotenv for Phase 1; pymupdf, matplotlib for Phase 2). Phase 1 expects Ollama running locally with a model that can follow the extraction schema.

---

## Summary

- **Phase 1** turns colloquial WhatsApp conversation into a structured quote by combining a small LLM (per-message extraction), a state machine (context across messages), and deterministic catalog matching, with explicit flags for human review.
- **Phase 2** verifies and extracts bank receipts using a graph-based layout, a model PDF as template, and strict validation plus geometry scoring, always returning score and required fields in English (amount, date, tracking_key).

Together they automate the ingestion and structuring needed for Order-to-Cash, while keeping control over SKUs and payment verification and surfacing uncertainty for human-in-the-loop.
