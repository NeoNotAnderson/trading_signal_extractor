"""
Validity / signal assessment agent — placeholder.

Receives the structured extraction output from llm_parser.py and decides
whether the notice constitutes a trading signal, assigns a confidence score,
and returns validity flags.

The interface is locked. When the real LLM-based validator is implemented,
only the body of validate_notice() changes — the caller (notice_parser.py)
requires no modification.
"""
from typing import List, Tuple


def validate_notice(
    notice_type: str,
    status: str,
    header: dict,
    body: str,
    locations: list,
    restrictions: list,
) -> Tuple[bool, float, List[str]]:
    """
    Placeholder implementation.

    Returns (is_signal, confidence_score, validity_flags).
    All notices return False / 0.0 until the real validator is wired in.
    """
    return False, 0.0, ["validator_placeholder"]
