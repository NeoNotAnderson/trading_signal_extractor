"""
LLM-based extraction agent (Agent 1).

Given a pre-parsed header dict and cleaned body text, calls the Claude API
with a strict tool schema and returns (locations, restrictions) lists ready
for DB insert — or None if the call fails, triggering regex fallback.

Signal/validity assessment is NOT done here — that is Agent 2 (llm_validator.py).
"""
import logging
import os
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_API_KEY  = os.getenv("ANTHROPIC_API_KEY", "")
_MODEL    = os.getenv("LLM_MODEL", "claude-haiku-4-5-20251001")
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
                "description": "All geographic locations affected by this notice.",
                "items": {
                    "type": "object",
                    "required": ["is_unavailable"],
                    "properties": {
                        "loc_code": {
                            "type": ["string", "null"],
                            "description": "LOC identifier e.g. 'LOC 3592'. Null if not stated."
                        },
                        "loc_name": {
                            "type": ["string", "null"],
                            "description": "Human-readable location name e.g. 'SABPL HENRY HUB'."
                        },
                        "segment": {
                            "type": ["string", "null"],
                            "description": "Pipeline segment number(s) e.g. '23' or '23 and 24'."
                        },
                        "compressor_station": {
                            "type": ["string", "null"],
                            "description": "Compressor station identifier e.g. 'CS 342'."
                        },
                        "zone": {
                            "type": ["string", "null"],
                            "description": (
                                "Named pipeline zone or system e.g. 'Louisiana Zone', "
                                "'Market Delivery Zone', 'Amarillo System'."
                            )
                        },
                        "impact_direction": {
                            "type": ["string", "null"],
                            "enum": ["RECEIPT", "DELIVERY", "BOTH", "CONSTRAINT_POINT", None],
                            "description": (
                                "Whether this location is a receipt point, delivery point, "
                                "both, or a flow constraint point (e.g. a compressor station "
                                "limiting throughput)."
                            )
                        },
                        "is_unavailable": {
                            "type": "boolean",
                            "description": (
                                "True if this location is fully shut in / unavailable. "
                                "False if flow is restricted but not fully stopped."
                            )
                        }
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
                            "type": "string",
                            "enum": [
                                "PRIMARY_FIRM", "SECONDARY_INPATH_FIRM",
                                "SECONDARY_OUTPATH_FIRM", "AOR_ITS",
                                "INTERRUPTIBLE", "NO_NOTICE", "ALL"
                            ],
                            "description": "Which transportation service type is restricted."
                        },
                        "restriction_type": {
                            "type": "string",
                            "enum": [
                                "SCHEDULED_TO_PCT_MDQ", "UNAVAILABLE",
                                "HOURLY_LIMIT_PCT", "DAILY_LIMIT_PCT"
                            ],
                            "description": (
                                "SCHEDULED_TO_PCT_MDQ: scheduled to no less than X% of MDQ. "
                                "UNAVAILABLE: service completely unavailable. "
                                "HOURLY_LIMIT_PCT: hourly takes limited to X% of rights. "
                                "DAILY_LIMIT_PCT: daily takes limited to X%."
                            )
                        },
                        "restriction_value": {
                            "type": ["number", "null"],
                            "description": "Numeric value of the restriction e.g. 46.0 for 46% MDQ. Null if UNAVAILABLE."
                        },
                        "restriction_unit": {
                            "type": ["string", "null"],
                            "enum": ["PCT_MDQ", "PCT_HOURLY", "MMBTU", "DTH", None],
                            "description": "Unit for restriction_value."
                        },
                        "flow_direction": {
                            "type": "string",
                            "enum": ["NORTHBOUND", "SOUTHBOUND", "EASTBOUND", "WESTBOUND", "ALL"],
                            "description": "Directional flow this restriction applies to."
                        },
                        "nomination_cycle": {
                            "type": "string",
                            "enum": ["TIMELY", "EVENING", "INTRADAY1", "INTRADAY2", "INTRADAY3", "ALL"],
                            "description": "Nomination cycle this restriction applies to."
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

Rules:
- Extract only what is explicitly stated. Do not infer or hallucinate values.
- Use null for any field not present in the text.
- For locations: include every individual LOC code, compressor station, and named zone/system mentioned.
- For restrictions: include one row per (service_type, restriction_type, nomination_cycle) combination.
- impact_direction CONSTRAINT_POINT means a station or segment that limits throughput, not a receipt/delivery point.
- is_unavailable=true means fully shut in. is_unavailable=false means flow-restricted but operating.\
"""


def _build_user_prompt(header: Dict, body: str) -> str:
    return (
        "## Notice Header (pre-parsed)\n"
        f"Notice ID: {header.get('notice_id', 'unknown')}\n"
        f"Notice Type: {header.get('type1', '')} / {header.get('type2', '')}\n"
        f"Status: {header.get('status', '')}\n"
        f"Critical: {header.get('critical', '')}\n"
        f"Effective: {header.get('effective', '')}\n"
        f"End: {header.get('end', '')}\n"
        f"Subject: {header.get('subject', '')}\n"
        f"Prior Notice: {header.get('prior', '') or 'None'}\n"
        "\n"
        "## Notice Body\n"
        f"{body}"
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

        response = client.messages.create(
            model=_MODEL,
            max_tokens=2048,
            system=_SYSTEM_PROMPT,
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "extract_notice_data"},
            messages=[
                {"role": "user", "content": _build_user_prompt(header, body)}
            ],
        )

        # Extract tool result
        tool_use_block = next(
            (b for b in response.content if b.type == "tool_use"), None
        )
        if tool_use_block is None:
            logger.warning(f"Notice {notice_id}: LLM returned no tool call")
            return None

        data = tool_use_block.input
        logger.debug(f"Notice {notice_id} LLM reasoning: {data.get('reasoning', '')}")

        # Build location rows
        locations = []
        for loc in data.get("locations", []):
            locations.append({
                "notice_id":          notice_id,
                "loc_code":           loc.get("loc_code"),
                "loc_name":           loc.get("loc_name"),
                "segment":            loc.get("segment"),
                "compressor_station": loc.get("compressor_station"),
                "zone":               loc.get("zone"),
                "impact_direction":   loc.get("impact_direction"),
                "is_unavailable":     bool(loc.get("is_unavailable", False)),
            })

        # Build restriction rows
        restrictions = []
        for r in data.get("restrictions", []):
            restrictions.append({
                "notice_id":         notice_id,
                "service_type":      r.get("service_type", "ALL"),
                "restriction_type":  r.get("restriction_type", "UNAVAILABLE"),
                "restriction_value": r.get("restriction_value"),
                "restriction_unit":  r.get("restriction_unit"),
                "flow_direction":    r.get("flow_direction", "ALL"),
                "start_datetime":    effective_dt,
                "end_datetime":      end_dt,
                "nomination_cycle":  r.get("nomination_cycle", "ALL"),
            })

        return locations, restrictions

    except Exception as e:
        logger.error(f"Notice {notice_id}: LLM extraction failed — {e}")
        return None
