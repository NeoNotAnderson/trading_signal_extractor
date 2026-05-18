"""
LLM-based extraction agent (Agent 1).

Given a pre-parsed header dict and cleaned body text, calls the Claude API
with a strict tool schema and returns (locations, restrictions) lists ready
for DB insert — or None if the call fails, triggering regex fallback.

Signal/validity assessment is NOT done here — that is Agent 2 (llm_validator.py).
"""
import json
import logging
import os
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_API_KEY  = os.getenv("ANTHROPIC_API_KEY", "")
_MODEL    = os.getenv("LLM_MODEL", "claude-sonnet-4-5")
_ENABLED  = os.getenv("LLM_ENABLED", "true").lower() not in ("false", "0", "no")

# ── Tool schema ──────────────────────────────────────────────────────────────

_TOOL = {
    "name": "extract_notice_data",
    "description": (
        "Extract all locations and capacity restrictions from a natural gas "
        "pipeline notice. Use only information explicitly stated in the text. "
        "Return null for any field not present."
    ),
    "input_schema": {
        "type": "object",
        "required": ["locations", "restrictions", "reasoning"],
        "properties": {
            "locations": {
                "type": "array",
                "description": (
                    "Impacted geographic locations. Only include locations that are directly affected. "
                    "loc_codes, segments, compressor_stations, and zones are independent lists — "
                    "do not mix unrelated entities into the same object. "
                    "Use one object per logical group (e.g. one for affected LOC codes, one for a constraint station)."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "loc_codes": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "List of numeric LOC identifiers (numbers only, no 'LOC' prefix) "
                                "that are directly impacted by this notice. "
                                "e.g. ['3592', '25085']. Empty list if no LOC codes are stated. "
                                "IMPORTANT: if a LOC code is explicitly stated as 'not impacted' or 'not affected', do NOT include it here."
                            )
                        },
                        "loc_names": {
                            "type": "array",
                            "items": {"type": ["string", "null"]},
                            "description": (
                                "List of human-readable location names, one-to-one with loc_codes. "
                                "Use null for a code whose name is not stated. "
                                "e.g. ['SABPL HENRY HUB', null]. Empty list if no LOC codes."
                            )
                        },
                        "segments": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "List of pipeline segment numbers e.g. ['23', '24']. "
                                "Empty list if no segments are mentioned."
                            )
                        },
                        "compressor_stations": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "List of compressor station identifiers e.g. ['803', '342']. "
                                "Numbers only, no 'CS' prefix. Empty list if none mentioned."
                            )
                        },
                        "zones": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "List of named pipeline zones or systems e.g. ['Louisiana Zone', 'Texok Zone']. "
                                "Empty list if none mentioned."
                            )
                        },
                    }
                }
            },
            "restrictions": {
                "type": "array",
                "description": "All capacity or flow restrictions in this notice.",
                "items": {
                    "type": "object",
                    "required": ["service_type", "restriction_type"],
                    "properties": {
                        "service_type": {
                            "type": ["string", "null"],
                            "description": (
                                "Which transportation service type is restricted. "
                                "Common values: PRIMARY_FIRM, SECONDARY_INPATH_FIRM, "
                                "SECONDARY_OUTPATH_FIRM, AOR_ITS, INTERRUPTIBLE, NO_NOTICE, ALL. "
                                "Use the exact wording from the notice if it doesn't fit these categories."
                            )
                        },
                        "restriction_type": {
                            "type": ["string", "null"],
                            "description": (
                                "The nature of the restriction. Common values: "
                                "SCHEDULED_TO_PCT_MDQ (scheduled to no less than X% of MDQ), "
                                "UNAVAILABLE (service completely unavailable), "
                                "HOURLY_LIMIT_PCT (hourly takes limited to X% of rights), "
                                "DAILY_LIMIT_PCT (daily takes limited to X%). "
                                "Use a descriptive string if none of these fit."
                            )
                        },
                        "restriction_value": {
                            "type": ["number", "null"],
                            "description": "Numeric value of the restriction e.g. 46.0 for 46% MDQ. Null if UNAVAILABLE."
                        },
                        "restriction_unit": {
                            "type": ["string", "null"],
                            "description": (
                                "Unit for restriction_value. Common values: "
                                "PCT_MDQ, PCT_HOURLY, MMBTU, DTH. Null if not applicable."
                            )
                        },
                        "flow_direction": {
                            "type": ["string", "null"],
                            "description": (
                                "The direction or side this restriction applies to. "
                                "Use a compass direction (NORTHBOUND, SOUTHBOUND, EASTBOUND, WESTBOUND) for pipeline flow restrictions. "
                                "Use RECEIPT, DELIVERY, or BOTH when the restriction applies to "
                                "Use ALL if it applies system-wide or direction is unspecified. "
                                "Use null if not mentioned in the notice."
                            )
                        },
                        "start_datetime": {
                            "type": ["string", "null"],
                            "description": (
                                "The date this restriction takes effect, extracted from the notice body. "
                                "Return as YYYY-MM-DD if the date is explicit. "
                                "Return null if no start date is stated."
                            )
                        },
                        "end_datetime": {
                            "type": ["string", "null"],
                            "description": (
                                "The date this restriction ends, extracted from the notice body. "
                                "Return as YYYY-MM-DD if an explicit end date is stated. "
                                "Return 'TBD' if the notice says 'until further notice' or equivalent. "
                                "Return null if no end date is mentioned at all."
                            )
                        }
                    }
                }
            },
            "reasoning": {
                "type": "string",
                "description": (
                    "One sentence explaining what this notice describes and "
                    "what the primary operational impact is."
                )
            }
        }
    }
}

_SYSTEM_PROMPT = """\
You are a structured data extractor for natural gas pipeline EBB (Electronic Bulletin Board) notices.

Your job is to extract locations and capacity restrictions from the notice body into a strict schema.

Before filling in the schema, reason carefully about the notice:
1. What is the ROOT CAUSE of the restriction (e.g. maintenance at CS 343)?
2. What is the CONSTRAINT POINT — the specific location where the capacity limit is enforced (e.g. "scheduling constraint will be at CS 302")?
3. Which shippers / service types are SUBJECT TO the restriction at that constraint point?

Only the constraint point and directly impacted locations belong in the locations list. Locations mentioned as the cause, context, or upstream/downstream reference (e.g. "maintenance at CS 343", "LOC 10560 is located west of the constraint") are NOT impacted locations and must NOT be included.

Rules:
- Extract only what is explicitly stated. Do not infer or hallucinate values.
- Use null for any field not present in the text.
- For locations: include ONLY the constraint point(s) where the scheduling restriction is enforced (e.g. "scheduling constraint will be at CS 302", "limited through CS 302"). Do not include locations that are the cause of the restriction (e.g. maintenance site), mentioned as positional context (e.g. "located west of the constraint"), or explicitly stated as unaffected.
- For restrictions: only include service types that are explicitly restricted or unavailable. Do not create rows for service types that are unaffected, scheduled normally, or not mentioned.
- For restrictions: include one row per (service_type, restriction_type) combination.\
"""


def _clean_body_for_llm(body: str) -> str:
    """
    Collapse newlines that split mid-sentence phrases.
    The EBB HTML renderer wraps lines inside sentences, breaking date strings
    like 'effective for gas day,\n  Wednesday, December 3, 2025' into fragments
    that the LLM struggles to parse as a single date.
    Strategy: replace a newline preceded by a comma or lowercase letter (i.e. not
    a paragraph boundary) with a space, preserving blank-line paragraph breaks.
    """
    import re as _re
    # Preserve paragraph breaks (blank lines) by protecting double newlines first
    body = _re.sub(r"\n{2,}", "\x00", body)
    # Collapse single newlines that follow a comma, or sit between word characters
    body = _re.sub(r"(?<=[,\w])\n[ \t]*(?=\w)", " ", body)
    # Restore paragraph breaks
    body = body.replace("\x00", "\n\n")
    return body.strip()


def _build_user_prompt(header: Dict, body: str) -> str:
    return (
        "## Notice Header (pre-parsed)\n"
        f"Notice ID: {header.get('notice_id', 'unknown')}\n"
        f"Notice Type: {header.get('type1', '')} / {header.get('type2', '')}\n"
        f"Status: {header.get('status', '')}\n"
        f"Critical: {header.get('critical', '')}\n"
        f"Effective: {header.get('notice_effective_date', '')}\n"
        f"End: {header.get('notice_end_date', '')}\n"
        f"Subject: {header.get('subject', '')}\n"
        f"Prior Notice: {header.get('prior_notice_id', '') or 'None'}\n"
        "\n"
        "## Notice Body\n"
        f"{_clean_body_for_llm(body)}"
    )


def _stamp_notice_id(rows: List[Dict], notice_id: int) -> List[Dict]:
    for r in rows:
        r["notice_id"] = notice_id
    return rows


def llm_extract_notice(
    header: Dict,
    body: str,
    notice_id: int,
    effective_dt: Optional[str],
    end_dt: Optional[str],
) -> Optional[Tuple[List[Dict], List[Dict]]]:
    """
    Call Claude to extract locations and restrictions.
    Returns (locations, restrictions) on success, None on failure/disabled.
    notice_id and datetime fields are injected into child rows before returning.
    """
    if not _ENABLED:
        logger.debug("LLM extraction disabled via LLM_ENABLED env var")
        return None

    if not _API_KEY or _API_KEY == "your-api-key-here":
        logger.warning("ANTHROPIC_API_KEY not set — falling back to regex parser")
        return None

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=_API_KEY)

        user_prompt = _build_user_prompt(header, body)

        logger.info(f"[LLM INPUT] Notice {notice_id} — model={_MODEL}")
        logger.info(f"[LLM INPUT] system prompt:\n{_SYSTEM_PROMPT}")
        logger.info(f"[LLM INPUT] user prompt:\n{user_prompt}")

        response = client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=_SYSTEM_PROMPT,
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "extract_notice_data"},
            messages=[
                {"role": "user", "content": user_prompt}
            ],
        )

        logger.info(
            f"[LLM OUTPUT] Notice {notice_id} — "
            f"stop_reason={response.stop_reason} "
            f"input_tokens={response.usage.input_tokens} "
            f"output_tokens={response.usage.output_tokens}"
        )

        # Extract tool result
        tool_use_block = next(
            (b for b in response.content if b.type == "tool_use"), None
        )
        if tool_use_block is None:
            logger.warning(f"[LLM OUTPUT] Notice {notice_id}: no tool call in response")
            return None

        data = tool_use_block.input
        logger.info(f"[LLM OUTPUT] Notice {notice_id} raw tool output:\n{json.dumps(data, indent=2)}")

        # Build location rows — fan out lists into one DB row per entity
        locations = []
        for loc in data.get("locations", []):
            loc_codes  = loc.get("loc_codes", []) or []
            loc_names  = loc.get("loc_names", []) or []
            segments   = loc.get("segments", []) or []
            cs_list    = loc.get("compressor_stations", []) or []
            zones      = loc.get("zones", []) or []

            # One row per LOC code (paired with its name)
            for i, code in enumerate(loc_codes):
                locations.append({
                    "notice_id":          notice_id,
                    "loc_code":           code,
                    "loc_name":           loc_names[i] if i < len(loc_names) else None,
                    "segment":            segments[0] if segments else None,
                    "compressor_station": cs_list[0] if cs_list else None,
                    "zone":               zones[0] if zones else None,
                })

            # If no LOC codes, emit one row per segment/CS/zone group
            if not loc_codes:
                for seg in segments or [None]:
                    for cs in cs_list or [None]:
                        for zone in zones or [None]:
                            if seg or cs or zone:
                                locations.append({
                                    "notice_id":          notice_id,
                                    "loc_code":           None,
                                    "loc_name":           None,
                                    "segment":            seg,
                                    "compressor_station": cs,
                                    "zone":               zone,
                                })

        # Build restriction rows — prefer LLM-extracted datetimes, fall back to header values
        restrictions = []
        for r in data.get("restrictions", []):
            restrictions.append({
                "notice_id":         notice_id,
                "service_type":      r.get("service_type"),
                "restriction_type":  r.get("restriction_type"),
                "restriction_value": r.get("restriction_value"),
                "restriction_unit":  r.get("restriction_unit"),
                "flow_direction":    r.get("flow_direction"),
                "start_datetime":    r.get("start_datetime") or effective_dt,
                "end_datetime":      r.get("end_datetime") or end_dt,
            })

        return locations, restrictions

    except Exception as e:
        logger.error(f"Notice {notice_id}: LLM extraction failed — {e}")
        return None
