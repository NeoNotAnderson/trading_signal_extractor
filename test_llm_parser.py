"""
Test llm_extract_notice() on notice 46505 (CAPACITY CONSTRAINT).
Logs the full LLM input/output and saves the structured result locally.
"""
import json
import logging
import sys
from pathlib import Path

from bs4 import BeautifulSoup
from notice_parser import _extract_header, _extract_body, _parse_dt
from llm_parser import llm_extract_notice

# ── logging: show INFO from all modules so LLM input/output is visible ───────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stdout,
)

OUTPUT_DIR = Path("test_output")
OUTPUT_DIR.mkdir(exist_ok=True)

NOTICE = {
    "notice_id":   "46795",
    "notice_type": "OPERATIONAL FLOW ORDER",
    "html_file":   "notices/46795_OPERATIONAL FLOW ORDER.html",
}


def main():
    html_file = NOTICE["html_file"]
    notice_id = int(NOTICE["notice_id"])

    print(f"\n{'='*60}")
    print(f"Testing LLM parser on notice {notice_id} [{NOTICE['notice_type']}]")
    print(f"File: {html_file}")
    print("=" * 60)

    assert Path(html_file).exists(), f"HTML file not found: {html_file}"

    soup = BeautifulSoup(open(html_file, encoding="utf-8").read(), "html.parser")
    header = _extract_header(soup)
    body   = _extract_body(soup)

    effective_dt = _parse_dt(header.get("effective", ""))
    end_dt       = _parse_dt(header.get("end", ""))

    print(f"\n[HEADER extracted by _extract_header]")
    for k, v in header.items():
        print(f"  {k:15s}: {repr(v)}")

    print(f"\n[BODY extracted by _extract_body]  ({len(body.split())} words)")
    print("-" * 40)
    print(body[:2000])
    if len(body) > 2000:
        print(f"  ... [{len(body) - 2000} more chars]")

    print(f"\n{'='*60}")
    print("Calling LLM...")
    print("=" * 60)

    result = llm_extract_notice(header, body, notice_id, effective_dt, end_dt)

    print(f"\n{'='*60}")
    print("STRUCTURED OUTPUT")
    print("=" * 60)

    if result is None:
        print("LLM returned None — check logs above for reason.")
        return

    locations, restrictions = result

    print(f"\nLocations ({len(locations)}):")
    for i, loc in enumerate(locations, 1):
        print(f"  [{i}] {json.dumps({k: v for k, v in loc.items() if k != 'notice_id'})}")

    print(f"\nRestrictions ({len(restrictions)}):")
    for i, r in enumerate(restrictions, 1):
        print(f"  [{i}] {json.dumps({k: v for k, v in r.items() if k not in ('notice_id', 'start_datetime', 'end_datetime')})}")

    # Save full output
    out = {
        "notice_id":    notice_id,
        "notice_type":  NOTICE["notice_type"],
        "html_file":    html_file,
        "header":       header,
        "body":         body,
        "locations":    locations,
        "restrictions": restrictions,
    }
    out_path = OUTPUT_DIR / f"llm_parse_{notice_id}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nSaved → {out_path}")


if __name__ == "__main__":
    main()
