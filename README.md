# Trading Signal Extractor

A tool to extract trading signals from gas pipeline notices published on Kinder Morgan's electronic bulletin board (EBB).

## Overview

Pipeline operators publish notices describing disruptions to gas flow, including:
- Planned maintenance outages
- Unplanned force majeure events
- Flow curtailments that limit gas transportation

These notices can significantly impact regional gas prices, making them important signals for traders.

## Architecture

The system consists of three main components:

### 1. Notice Scraper (`notice_scraper.py`)
- Uses Selenium to automate browser interactions
- Navigates the Kinder Morgan EBB website
- Extracts notice subjects from the critical notices table
- Downloads printable versions of each notice as HTML
- Maintains metadata about downloaded notices

**Key Classes:**
- `NoticeScraper`: Main scraper orchestrator
- `NoticeScraperConfig`: Configuration constants

### 2. Notice Parser (`notice_parser.py`)
- Parses downloaded HTML files using BeautifulSoup
- Extracts key information:
  - Notice subject and type
  - Effective dates
  - Affected areas/stations
  - Curtailment/volume impact details
- Identifies trading signals based on keywords
- Generates structured reports

**Key Classes:**
- `NoticeParser`: HTML parsing and signal extraction
- `NoticeProcessor`: Batch processing of downloaded notices

### 3. Main Pipeline (`main.py`)
- Command-line interface for the full workflow
- Supports independent or chained operations
- Generates trading signals report in JSON format

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Verify Chrome/Chromium is installed on your system (required for Selenium)

## Usage

### Fetch Notices
Download critical notices from the EBB:
```bash
python main.py fetch --output-dir notices --max-notices 10
```

### Parse Notices
Extract trading signals from previously downloaded notices:
```bash
python main.py parse --output-dir notices --signal-output trading_signals.json
```

### Full Pipeline
Fetch and parse in one command:
```bash
python main.py fetch-and-parse --max-notices 10
```

## Testing

Run the test suite:
```bash
# Test scraper (download 1 notice)
python test_scraper.py scraper 1

# Test parser (process downloaded notices)
python test_scraper.py parser

# Validate HTML file
python test_scraper.py validate path/to/notice.html

# Run all tests
python test_scraper.py all
```

## Output Structure

### Downloaded Notices
```
notices/
├── metadata.json
├── notice_0_20240514_120000_Subject_Line.html
├── notice_1_20240514_120015_Subject_Line.html
└── ...
```

### Metadata File
JSON file containing metadata for each downloaded notice:
```json
[
  {
    "index": 0,
    "subject": "Notice Subject",
    "html_file": "notices/notice_0_20240514_120000_Subject.html",
    "download_date": "2024-05-14T12:00:00",
    "source_url": "..."
  }
]
```

### Trading Signals Report
JSON report containing extracted trading signals from notices that match signal keywords:
```json
[
  {
    "subject": "Notice Subject",
    "download_date": "2024-05-14T12:00:00",
    "html_file": "...",
    "details": {
      "subject": "...",
      "effective_date": "...",
      "affected_areas": [...],
      "curtailment_info": "...",
      "notice_type": "Curtailment|Maintenance|Force Majeure|Other"
    },
    "trading_signals": {
      "is_trading_signal": true,
      "signal_type": "Curtailment",
      "affected_regions": [...],
      "volume_impact": "...",
      "effective_date": "..."
    }
  }
]
```

## Implementation Details

### Web Scraping Flow
1. Navigate to base URL (Notices page)
2. Click "Notices" menu → "Critical" submenu
3. Wait for notices table to load
4. Extract all subject links from table
5. For each notice:
   - Click subject link to open notice detail page
   - Click "Print/Download" button
   - Save HTML content
   - Store metadata

### Trading Signal Extraction
The parser identifies trading signals based on presence of keywords:
- `curtailment`, `reduction`, `capacity`, `constraint`
- `force majeure`, `outage`, `shutdown`, `interruption`
- `limitation`, `volume impact`

### Error Handling
- Automatic driver initialization/cleanup
- Timeout handling with configurable wait times
- Stale element reference recovery
- Graceful failure logging for individual notices
- Comprehensive logging throughout the pipeline

## Configuration

Edit `NoticeScraperConfig` in `notice_scraper.py` to customize:
- XPath selectors (if website structure changes)
- Timeouts (adjust for slow networks)
- Wait strategies

## Future Enhancements

- [ ] Support for other pipeline operators beyond Kinder Morgan
- [ ] Real-time notice monitoring with webhooks
- [ ] Enhanced NLP-based signal classification
- [ ] Integration with market data APIs
- [ ] Database storage for historical notices
- [ ] Email/Slack alerts for high-impact signals

## Troubleshooting

### "Element not found" errors
- Increase `WAIT_TIMEOUT` in `NoticeScraperConfig`
- Check if website structure has changed
- Verify network connectivity

### Stale element reference
- Automatically retried; if persistent, may indicate website changes
- Check if selectors still match current page structure

### Chrome driver issues
- Ensure Chrome/Chromium is installed
- Check webdriver-manager logs for driver download issues
- Try explicit Chrome path in selenium options if needed

## License

[Your License Here]
