# Database Schema: Trading Signal Extractor (SQLite)

## Overview

Three normalized tables cover all 5 NGPL notice types (Maintenance, Force Majeure, Capacity Constraint, Operational Alert, Operational Flow Order) without losing trader-relevant structure. A flat single-table design was rejected because it cannot represent multiple affected locations or multiple service-type restrictions per notice without collapsing them into unparseable text blobs.

---

## Table 1: `notices`

One row per notice. Core identity and classification fields.

```sql
CREATE TABLE notices (
    notice_id         INTEGER PRIMARY KEY,   -- EBB notice ID (e.g. 46839)
    tsp_name          TEXT NOT NULL,          -- "6931794-NATURAL GAS PIPELINE CO."
    pipeline_code     TEXT NOT NULL,          -- "NGPL", "GULFSO", etc.
    is_critical       BOOLEAN NOT NULL,       -- Y/N from EBB header
    notice_type       TEXT NOT NULL,          -- "FORCE MAJEURE", "MAINTENANCE",
                                              -- "CAPACITY CONSTRAINT",
                                              -- "OPERATIONAL ALERT",
                                              -- "OPERATIONAL FLOW ORDER"
    notice_subtype    TEXT,                   -- Type Desc (2): "OFO", "SEGMENTS",
                                              -- "HOURLY TAKES ADVISORY", etc.
    effective_datetime DATETIME NOT NULL,     -- UTC
    end_datetime      DATETIME,               -- NULL = "until further notice"
    post_datetime     DATETIME NOT NULL,      -- When posted to EBB
    response_required BOOLEAN,               -- Reqrd Rsp field
    response_due_date DATE,                  -- Rsp Date field
    status            TEXT NOT NULL,          -- "INITIATE", "SUPERSEDE", "TERMINATE"
    prior_notice_id   INTEGER REFERENCES notices(notice_id),  -- NULL if original
    subject           TEXT NOT NULL,
    body_text         TEXT NOT NULL,          -- Cleaned body (nav boilerplate stripped)
    outage_report_ref TEXT,                   -- e.g. "X25-1355218" (PDF reference)
    tariff_section    TEXT,                   -- e.g. "GT&C Section 23.6"
    is_signal         BOOLEAN,               -- Parser judgment: trading signal?
    confidence_score  REAL,                  -- 0.0–1.0
    validity_flags    TEXT,                  -- JSON array of fired validity conditions
    source_url        TEXT,                  -- Link back to EBB source page
    scraped_at        DATETIME NOT NULL,
    html_file         TEXT                   -- Local path to raw HTML
);

CREATE INDEX idx_notices_type      ON notices(notice_type);
CREATE INDEX idx_notices_effective ON notices(effective_datetime);
CREATE INDEX idx_notices_signal    ON notices(is_signal);
CREATE INDEX idx_notices_status    ON notices(status);
```

**Design rationale:**
- `prior_notice_id` enables supersede-chain traversal. A notice with `status = 'SUPERSEDE'` pointing to a prior notice suppresses duplicate signals (observed: 46815 supersedes 46806).
- `notice_type` / `notice_subtype` mirrors the two "Notice Type Desc" fields in the EBB header exactly — no mapping logic required.
- `end_datetime = NULL` explicitly encodes "until further notice," which is common in Force Majeure and OFO notices (e.g. 46864 issued open-ended on Apr 7, 2026).
- `validity_flags` stored as JSON allows the parser to attach any number of flags (e.g. `["thin_notice", "no_volume"]`) without schema changes.

---

## Table 2: `notice_locations`

One row per affected location per notice. Covers the wide variation in how each notice type references geography.

```sql
CREATE TABLE notice_locations (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id          INTEGER NOT NULL REFERENCES notices(notice_id),
    loc_code           TEXT,        -- e.g. "LOC 3592", "LOC 25085"
    loc_name           TEXT,        -- e.g. "SABPL HENRY HUB", "Louisiana Pool"
    segment            TEXT,        -- e.g. "23", "24"
    compressor_station TEXT,        -- e.g. "CS 342", "CS 167"
    zone               TEXT,        -- e.g. "Louisiana Zone", "Permian Zone",
                                    --      "Amarillo System", "Market Delivery Zone"
    impact_direction   TEXT,        -- "RECEIPT", "DELIVERY", "BOTH",
                                    -- "CONSTRAINT_POINT"
    is_unavailable     BOOLEAN      -- TRUE = fully shut in, FALSE = flow-restricted
);

CREATE INDEX idx_locs_notice   ON notice_locations(notice_id);
CREATE INDEX idx_locs_loc_code ON notice_locations(loc_code);
CREATE INDEX idx_locs_zone     ON notice_locations(zone);
```

**Design rationale:**
- All location fields are nullable because different notice types populate different subsets. Force Majeure 46839 gives explicit LOC codes (9 locations). Maintenance 46858 names compressor stations and segments. OFO/Operational Alert 46795/46527 operates on an entire zone ("Market Delivery Zone") with no individual LOC codes.
- `impact_direction` is the most trader-critical field: a receipt point going unavailable is a supply disruption (bullish); a delivery point going down is a demand signal (bearish). Conflating them loses directional signal.
- `is_unavailable` distinguishes fully shut-in (Force Majeure) from flow-restricted (Maintenance limiting to 46% MDQ) — these have different price impacts.

**Observed examples from real notices:**

| Notice | loc_code | loc_name | compressor_station | zone | impact_direction |
|---|---|---|---|---|---|
| 46839 FM | LOC 3107 | KMTEJAS/NGPL #2 JIM HOGG | — | South Texas | RECEIPT |
| 46858 MAINT | LOC 3592 | SABPL HENRY HUB | CS 342 | Louisiana Zone | RECEIPT |
| 46864 FM | LOC 25077 | Permian Zone Pooling Point | CS 167 | Permian Zone | CONSTRAINT_POINT |
| 46795 OFO | — | — | — | Market Delivery Zone | DELIVERY |

---

## Table 3: `notice_restrictions`

One row per service-type restriction per notice. Captures volume/capacity impact with enough granularity for downstream quant models.

```sql
CREATE TABLE notice_restrictions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    notice_id         INTEGER NOT NULL REFERENCES notices(notice_id),
    service_type      TEXT NOT NULL,  -- "PRIMARY_FIRM", "SECONDARY_INPATH_FIRM",
                                      -- "SECONDARY_OUTPATH_FIRM", "AOR_ITS",
                                      -- "INTERRUPTIBLE", "NO_NOTICE", "ALL"
    restriction_type  TEXT NOT NULL,  -- "SCHEDULED_TO_PCT_MDQ", "UNAVAILABLE",
                                      -- "HOURLY_LIMIT_PCT", "DAILY_LIMIT_PCT"
    restriction_value REAL,           -- e.g. 46.0, 130.0, 94.0 (NULL if UNAVAILABLE)
    restriction_unit  TEXT,           -- "PCT_MDQ", "PCT_HOURLY", "MMBTU", "DTH"
    flow_direction    TEXT,           -- "NORTHBOUND", "EASTBOUND", "ALL"
    start_datetime    DATETIME,       -- Can differ from notice effective_datetime
    end_datetime      DATETIME,       -- NULL = until further notice
    nomination_cycle  TEXT            -- "TIMELY", "EVENING", "INTRADAY1",
                                      -- "INTRADAY2", "INTRADAY3", "ALL"
);

CREATE INDEX idx_restr_notice ON notice_restrictions(notice_id);
```

**Design rationale:**
- The current parser collapses this into a single `curtailment_info` text field, which loses all structure. PRIMARY_FIRM curtailment to 46% MDQ is a hard supply reduction; AOR_ITS going unavailable is softer — a downstream model needs to treat them differently.
- `restriction_value` is NULL when `restriction_type = 'UNAVAILABLE'` (fully shut in). A numeric value only appears for partial restrictions.
- `nomination_cycle` is required for OFO and Operational Alert notices: the same OFO sets 6.25%/hour in Timely but 10%/hour in Intraday 2. Flattening these loses intraday signal granularity.
- `start_datetime` can differ from the parent notice's `effective_datetime` — OFO 46795 changed from 130% → 110% on Jan 27, then back to 130% on Feb 5, all under one notice.

**Observed examples from real notices:**

| Notice | service_type | restriction_type | restriction_value | restriction_unit | flow_direction |
|---|---|---|---|---|---|
| 46858 MAINT | PRIMARY_FIRM | SCHEDULED_TO_PCT_MDQ | 46.0 | PCT_MDQ | EASTBOUND |
| 46858 MAINT | AOR_ITS | UNAVAILABLE | NULL | — | EASTBOUND |
| 46864 FM | PRIMARY_FIRM | SCHEDULED_TO_PCT_MDQ | 94.0 | PCT_MDQ | NORTHBOUND |
| 46795 OFO | PRIMARY_FIRM | HOURLY_LIMIT_PCT | 130.0 | PCT_HOURLY | ALL |
| 46795 OFO | INTERRUPTIBLE | HOURLY_LIMIT_PCT | 105.0 | PCT_HOURLY | ALL |
| 46528 ALERT | PRIMARY_FIRM | HOURLY_LIMIT_PCT | 6.25 | PCT_HOURLY | ALL |

---

## Entity Relationship

```
notices (1) ──< notice_locations (many)
notices (1) ──< notice_restrictions (many)
notices.prior_notice_id ──> notices.notice_id  (self-referential supersede chain)
```

---

## Key Queries for Traders

```sql
-- All active signals not superseded, ordered by effective date
SELECT n.notice_id, n.notice_type, n.subject, n.effective_datetime,
       n.confidence_score, n.validity_flags
FROM notices n
WHERE n.is_signal = TRUE
  AND n.status != 'SUPERSEDE'
  AND (n.end_datetime IS NULL OR n.end_datetime > datetime('now'))
ORDER BY n.effective_datetime DESC;

-- Henry Hub adjacent supply disruptions (receipt points unavailable)
SELECT n.notice_id, n.notice_type, n.effective_datetime,
       l.loc_name, l.compressor_station, l.zone
FROM notices n
JOIN notice_locations l ON n.notice_id = l.notice_id
WHERE l.loc_name LIKE '%HENRY HUB%'
   OR l.zone = 'Louisiana Zone'
   AND l.impact_direction IN ('RECEIPT', 'BOTH')
   AND l.is_unavailable = TRUE;

-- PRIMARY_FIRM curtailments below 80% MDQ (material flow reduction)
SELECT n.notice_id, n.notice_type, n.subject,
       r.restriction_value, r.flow_direction, r.start_datetime
FROM notices n
JOIN notice_restrictions r ON n.notice_id = r.notice_id
WHERE r.service_type = 'PRIMARY_FIRM'
  AND r.restriction_type = 'SCHEDULED_TO_PCT_MDQ'
  AND r.restriction_value < 80.0
ORDER BY r.restriction_value ASC;

-- Full supersede chain for a given notice
WITH RECURSIVE chain AS (
    SELECT notice_id, subject, status, prior_notice_id, 1 AS depth
    FROM notices WHERE notice_id = 46815
    UNION ALL
    SELECT n.notice_id, n.subject, n.status, n.prior_notice_id, c.depth + 1
    FROM notices n JOIN chain c ON n.notice_id = c.prior_notice_id
)
SELECT * FROM chain ORDER BY depth DESC;
```
