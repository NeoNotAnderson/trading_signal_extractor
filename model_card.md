# Model Card — NGPL Trading Signal Extractor
**Version:** Phase 1 Outline (pre-calibration)  
**Phase 3 update:** Replace all `[TBD]` fields with measured numbers from the full evaluation set.

---

## What This System Does

Classifies Kinder Morgan NGPL Electronic Bulletin Board notices as trading signals or non-signals, and assigns a confidence score (0.0–1.0) to each signal. A trading signal is a notice describing a meaningful disruption to gas flow volumes or regional prices — force majeures, capacity constraints, OFOs, and maintenance outages with measurable shipper impact.

For each signal, the system extracts:
- **Where:** constraint point (LOC code, compressor station, segment, zone, or system)
- **Who:** affected service types (Primary Firm, Secondary Firm, AOR/ITS, Interruptible)
- **How much:** restriction type and value (% MDQ, UNAVAILABLE, hourly limit)
- **When:** effective and end datetimes
- **Why it scored as it did:** a human-readable audit trail of validity conditions fired

---

## What This System Does Not Do

- **Does not cover other pipeline operators.** Scoped exclusively to NGPL (Kinder Morgan). Transcontinental, Tennessee, Texas Eastern, and other EBBs use different HTML layouts and notice formats.
- **Does not predict price impact.** The system identifies that a signal exists and estimates operational severity; it does not estimate basis spread moves or NYMEX front-month impact in dollars or MMBtu.
- **Does not correlate signals with market outcomes.** No feedback loop exists between signal classification and observed price movements. Calibration is based on operational content, not price response.
- **Does not monitor in real time.** Notices are fetched in batch. Latency between EBB posting and signal generation depends on scraping frequency, which is not managed by this system.
- **Does not handle PDF notices.** Outage impact reports published as PDFs are skipped.
- **Does not resolve multi-operator interactions.** A curtailment on NGPL at an interconnect with Tennessee or Transco may have downstream effects on those systems that are not captured.

---

## System Architecture and Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│  Scraper (notice_scraper.py)                                    │
│  Input:  Kinder Morgan EBB URL, notice type filter              │
│  Output: HTML files + metadata.json (notice_id, type, URL)      │
│  Decision: which notices to download (type filter, max count)   │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTML files + metadata
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  HTML Parser (notice_parser.py — _extract_header, _extract_body)│
│  Input:  Raw HTML file                                          │
│  Output: header dict (notice_id, type1, type2, status,          │
│          prior_notice_id, effective/end dates, subject)         │
│          body string (plain text of notice body)                │
│  Decision: none — deterministic field extraction via regex      │
│            and BeautifulSoup label matching                     │
└────────────────────────────┬────────────────────────────────────┘
                             │ header + body
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  Agent 1 — LLM Extraction (llm_utils.llm_extract_notice)        │
│  Input:  header dict, body string, notice_id, effective/end dt  │
│  Output: locations list, restrictions list, information_only    │
│  Key decisions:                                                 │
│    · information_only: is this notice purely informational?     │
│    · change_indicator: which symbol marks changed rows?         │
│    · Which locations are constraint points (not causes)?        │
│    · Which service types are restricted at each location?       │
│    · What is the restriction type, value, unit, direction?      │
│  Fallback: regex parser if LLM call fails                       │
└────────────────────────────┬────────────────────────────────────┘
                             │ locations, restrictions, information_only
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  Agent 2 — Validator (notice_validator.validate_notice)         │
│  Input:  notice_type, status, header, body, locations,          │
│          restrictions, prior_notice_row, information_only       │
│  Output: is_signal (bool), confidence (0.0–1.0), flags (list)   │
│  Key decisions (in order):                                      │
│    · VC-1a: suppress if information_only=True                   │
│    · VC-1b: suppress SUPERSEDE if not materially different      │
│             (LLM call: llm_is_supersede_material)               │
│    · VC-1c: inherit prior signal for TERMINATE                  │
│    · VC-2:  hard exit for non-signal types;                     │
│             +0.30/+0.20/+0.10 boost by type tier               │
│    · VC-3:  score curtailment impact via LLM                    │
│             (llm_assess_curtailment_impact → large/medium/small)│
│    · VC-4:  score location granularity (breadth of impact)      │
│    · VC-5:  +0.20 if Louisiana/Gulf Coast/Henry Hub geography   │
│    · Final: is_signal = confidence >= 0.5                       │
└────────────────────────────┬────────────────────────────────────┘
                             │ notice_row, locations, restrictions
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  Database (database.py — SQLite)                                │
│  Input:  notice_row, locations list, restrictions list          │
│  Output: persisted rows in notices / notice_locations /         │
│          notice_restrictions tables                             │
│  Decision: upsert on notice_id (re-parsing is idempotent)       │
│  Role: provides prior_notice_row to Agent 2 for TERMINATE and   │
│        SUPERSEDE lookups in subsequent runs                     │
└─────────────────────────────────────────────────────────────────┘
```

### Data passed between sections

| Hand-off | What is passed | Why |
|---|---|---|
| Scraper → Parser | HTML file path + metadata dict | Decoupled so notices can be re-parsed without re-fetching |
| Parser → Agent 1 | header dict + body string | Structured header reduces LLM context; body carries the operational content |
| Agent 1 → Agent 2 | locations list, restrictions list, information_only bool | Agent 1 converts free text to a schema; Agent 2 scores the schema without re-reading the body (except for VC-3 LLM call) |
| DB → Agent 2 | prior_notice_row (notice_id, is_signal, confidence_score, body_text) | Required for TERMINATE inheritance and SUPERSEDE materiality diff |
| Agent 2 → DB | is_signal, confidence_score, validity_flags | Stored alongside extraction output so the full notice record is self-contained |

### Where LLM calls happen

| Call | Section | Trigger | Output |
|---|---|---|---|
| `llm_extract_notice` | Agent 1 | Every notice | locations, restrictions, information_only |
| `llm_assess_curtailment_impact` | Agent 2 VC-3 | Measurable restrictions present | large / medium / small |
| `llm_is_supersede_material` | Agent 2 VC-1b | SUPERSEDE + prior in DB | yes / no |

---

## Validity Range

The system is designed and evaluated for:

- **Pipeline:** NGPL (Natural Gas Pipeline Company of America)
- **Notice types in scope:** FORCE MAJEURE, CAPACITY CONSTRAINT, OPERATIONAL FLOW ORDER, OPERATIONAL ALERT, MAINTENANCE, STORAGE, OTHER
- **Notice types explicitly excluded:** PIPELINE CONDITIONS, REGULATORY, TARIFF, INFORMATIONAL
- **Geographies with highest confidence:** Louisiana Zone, Gulf Coast Zone/System/Mainline, Henry Hub-connected points (VC-5 boost applies)
- **Geographies with standard confidence:** Amarillo System, Permian Zone, Texok Zone, Midcontinent, Iowa-Illinois (no VC-5 boost, but signals are still classified)
- **Status types handled:** INITIATE, SUPERSEDE (with prior in DB), TERMINATE (with prior in DB)
- **Confidence threshold for signal classification:** ≥ 0.5

**Claimed precision (Phase 1 eval):** [TBD — target ≥ 0.90]  
**Claimed recall (Phase 1 eval):** [TBD — target ≥ 0.75]  
**Evaluation set size:** 14 notices (Phase 1); [TBD] notices (Phase 3)

---

## Failure Modes

Derived from the Cost entries in each validity condition. Ordered by severity.

### Known and Anticipated

**1. Silent suppression on Agent 1 misclassification (VC-1a).**  
If Agent 1 incorrectly sets `information_only=True` on an active restriction, the notice is suppressed before any scoring begins. This is the highest-severity failure mode because it is invisible — the audit trail says "VC-1: information-only" with no way to distinguish a correct suppression from an incorrect one without manually reviewing the notice body.  
*Symptom:* False negative with no downstream indicator. Requires periodic spot-checks of suppressed notices.

**2. Cascading false negatives via VC-1c inheritance.**  
VC-1c inherits signal status from the prior notice. If the prior was incorrectly classified as non-signal, the TERMINATE notice will also be classified as non-signal. An upstream extraction error propagates silently to all downstream notices in the same chain.  
*Symptom:* A lift notice for a genuine curtailment is missed. The validity flag correctly states the inheritance logic but cannot self-correct the upstream error.

**3. TERMINATE and SUPERSEDE without prior in DB (VC-1b, VC-1c).**  
Both conditions require the prior notice to be present in the database. VC-1b falls through to full scoring (biasing toward false positives on non-material updates). VC-1c falls through to VC-2–VC-5 rescoring, which will typically fail VC-3 due to absent restrictions (biasing toward false negatives on genuine lifts).  
*Symptom:* SUPERSEDE false positives or TERMINATE false negatives in batch runs where historical notices are absent. The validity flag explicitly states when the fallback occurs.

**4. Agent 1 extraction failure penalizing VC-3 and VC-4.**  
If Agent 1 fails to extract restrictions that are present in the notice body, VC-3 fires the no-curtailment penalty (−0.20). If Agent 1 fails to extract a location, VC-4 fires the no-location penalty (−0.10). Both conditions treat extraction failure as evidence of weak operational content, which is incorrect when the failure is Agent 1's.  
*Symptom:* False negative where the validity flags show VC-3 or VC-4 penalties on a notice that clearly has operational content. Diagnosable by inspecting the parse output alongside the notice body.

**5. VC-3 LLM fallback underestimates impact.**  
When the LLM is unavailable, VC-3 defaults to `small` (+0.10). A notice that would have scored `large` (+0.30) instead scores 0.20 lower, potentially dropping below the signal threshold. This failure mode is silent during API outages.  
*Symptom:* Elevated false negative rate during LLM API degradation. Monitorable via API response logs.

**6. VC-5 conservative geography coverage.**  
Zone names like "Market Delivery Zone" and "South Texas Zone" are excluded from the Henry Hub pattern even though they appear on NGPL. A notice genuinely adjacent to Henry Hub that uses an excluded zone name receives no VC-5 boost. Additionally, the pattern matches on the `system` field (e.g., "Gulf Coast System"), which is a pipeline-internal name that extends far beyond the Gulf Coast — this can produce a spurious +0.20 on geographically distant locations.  
*Symptom:* Conservative false negatives on HH-adjacent notices using unlisted zone names; occasional confidence inflation on Gulf Coast System notices far from Henry Hub.

**7. Unknown notice types receive no VC-2 boost.**  
Notice types not in either the signal-capable or non-signal set (e.g., `COMPUTER SYSTEM STATUS`) pass through with no type boost. If such a notice contains genuine operational content, it must reach the signal threshold entirely through VC-3–VC-5, which requires both measurable curtailment and known location.  
*Symptom:* Borderline false negative on unusual notice types with real operational content but modest curtailment or imprecise location.

### Anticipated But Not Yet Observed

- EBB HTML format changes breaking the BeautifulSoup header or body parser
- Notices covering multiple pipelines in a single body (NGPL interconnect with a third-party system)
- Force majeure declared and lifted within a single scraping cycle (TERMINATE reaches the parser before INITIATE is in DB)
- Change indicator symbols other than `è` (e.g., `*`) used in future notices

---

## What a Downstream User Needs to Know

**Confidence score meaning:**  
Confidence ≥ 0.5 is the signal threshold. Scores between 0.5 and 0.7 indicate the notice meets the signal criteria but has lower actionability — typically a single-point curtailment in a non-HH geography with moderate volume impact. Scores above 0.7 indicate high-confidence: measurable firm service curtailment, known constraint point, and price-relevant geography. A score of 0.0 means non-signal — confidence is not reported for non-signals because it carries no interpretive meaning.

**Audit trail:**  
Every output includes `validity_flags`, a list of human-readable strings explaining which conditions fired and what score each contributed. Review these flags before acting on borderline signals (confidence 0.5–0.6). The flags identify whether the signal was driven by curtailment volume, notice type, geography, or a combination.

**Prior notice dependency:**  
TERMINATE and SUPERSEDE classifications depend on the prior notice being in the database. If the prior is absent, the system falls back to scoring the current notice on its own merits. The validity flag explicitly states when this fallback occurs.

**Not a real-time system:**  
Signal generation latency equals scraping latency. The system does not push alerts — downstream consumers must poll the database or signal output file.

**Single operator coverage:**  
All signals relate to NGPL capacity. Confidence scores are not comparable to signals from other pipeline systems.

**Phase 3 updates to this card:**  
- Precision, recall, F1 on full evaluation set  
- Per-notice-type breakdown of false positive and false negative rates  
- Confidence score calibration curve (expected vs. observed signal rates by confidence bucket)  
- Updated failure mode frequencies with observed counts  
- Any validity conditions added, modified, or removed based on Phase 2 findings
