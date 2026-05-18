"""
Test llm_extract_notice() on one notice of each type.
Prints structured output for each and saves to test_output/.
"""
import json
import logging
import sys
from pathlib import Path

from bs4 import BeautifulSoup
from notice_parser import _extract_header, _extract_body, _parse_dt
from llm_parser import llm_extract_notice

logging.basicConfig(
    level=logging.WARNING,  # suppress LLM input/output noise — show results only
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    stream=sys.stdout,
)

OUTPUT_DIR = Path("test_output")
OUTPUT_DIR.mkdir(exist_ok=True)

TEST_NOTICES = [
    {"notice_id": "46566", "notice_type": "CAPACITY CONSTRAINT",    "html_file": "notices/46566_CAPACITY CONSTRAINT.html"},
    {"notice_id": "46614", "notice_type": "MAINTENANCE",            "html_file": "notices/46614_MAINTENANCE.html"},
    {"notice_id": "46839", "notice_type": "FORCE MAJEURE",          "html_file": "notices/46839_FORCE MAJEURE.html"},
    {"notice_id": "46527", "notice_type": "OPERATIONAL ALERT",      "html_file": "notices/46527_OPERATIONAL ALERT.html"},
    {"notice_id": "46725", "notice_type": "OPERATIONAL FLOW ORDER", "html_file": "notices/46725_OPERATIONAL FLOW ORDER.html"},
]


def run_one(entry: dict):
    notice_id = int(entry["notice_id"])
    html_file = entry["html_file"]

    print(f"\n{'='*60}")
    print(f"Notice {notice_id}  [{entry['notice_type']}]")
    print("=" * 60)

    soup = BeautifulSoup(open(html_file, encoding="utf-8").read(), "html.parser")
    header = _extract_header(soup)
    body   = _extract_body(soup)

    effective_dt = _parse_dt(header.get("notice_effective_date", ""))
    end_dt       = _parse_dt(header.get("notice_end_date", ""))

    print(f"Subject : {header.get('subject', '')}")
    print(f"Effective: {effective_dt}  End: {end_dt}")
    print(f"Body ({len(body.split())} words)")

    result = llm_extract_notice(header, body, notice_id, effective_dt, end_dt)

    if result is None:
        print("  LLM returned None.")
        return

    locations, restrictions = result

    print(f"\nLocations ({len(locations)}):")
    for i, loc in enumerate(locations, 1):
        print(f"  [{i}] {json.dumps({k: v for k, v in loc.items() if k != 'notice_id'})}")

    print(f"\nRestrictions ({len(restrictions)}):")
    for i, r in enumerate(restrictions, 1):
        print(f"  [{i}] {json.dumps({k: v for k, v in r.items() if k not in ('notice_id',)})}")

    out = {
        "notice_id":    notice_id,
        "notice_type":  entry["notice_type"],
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


def main():
    for entry in TEST_NOTICES:
        try:
            run_one(entry)
        except Exception as e:
            print(f"\nERROR on {entry['notice_id']}: {e}")


if __name__ == "__main__":
    main()
