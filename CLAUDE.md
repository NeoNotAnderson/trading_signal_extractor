# Trading Signal Extractor - Project Documentation

## Project Goal
Extract trading signals from gas pipeline notices published by Kinder Morgan's electronic bulletin board (EBB) to identify events that could move regional gas prices.

## Architecture Overview

The project is structured in three main phases:

### Phase 1: Web Scraping (`notice_scraper.py`)
- **Tool**: Selenium for browser automation (handles dynamic JavaScript content)
- **Process**:
  1. Navigate to Kinder Morgan EBB URL
  2. Click Notices → Critical to load notice table
  3. Extract subject links for each notice
  4. For each notice: click subject → click Print/Download → save HTML
  5. Store metadata in JSON format

### Phase 2: Parsing (`notice_parser.py`)
- **Tool**: BeautifulSoup for HTML parsing
- **Extract**: Notice subject, effective date, affected areas, curtailment details
- **Identify**: Trading signals using keyword matching
- **Output**: Structured JSON report with signals

### Phase 3: Pipeline (`main.py`)
- Command-line interface for orchestrating scrape → parse workflow
- Supports independent operations or full pipeline execution

## Key Design Decisions

1. **Selenium over simple requests**: The website uses JavaScript to render dynamic table content, requiring actual browser automation.

2. **Separate scraper and parser**: Allows independent operation - can scrape once, parse multiple times without re-fetching.

3. **Keyword-based signal detection**: Simple regex-based approach for MVP; can be enhanced with NLP later.

4. **File-based storage**: HTML files stored locally; metadata in JSON for easy inspection and debugging.

5. **Robust error handling**: Individual notice failures don't stop the entire pipeline; comprehensive logging for debugging.

## Configuration & Customization

**XPath Selectors** (in `NoticeScraperConfig`):
```python
NOTICES_MENU_XPATH = "//a[contains(text(), 'Notices')]"
CRITICAL_SUBMENU_XPATH = "//a[contains(text(), 'Critical')]"
NOTICE_TABLE_XPATH = "//table[contains(@class, 'dgvnotices')]"
SUBJECT_LINK_XPATH = "//a[@class='dgvlink']"
PRINT_DOWNLOAD_BUTTON_XPATH = "//a[contains(@class, 'printdownloadbtn')] | ..."
```

If website structure changes, update these selectors. Test with:
```bash
python test_scraper.py validate path/to/notice.html
```

## Limitations & Future Work

### Current Limitations
- Only handles Kinder Morgan's NGPL notices (other operators use different layouts)
- Signal detection is keyword-based (not context-aware)
- No database persistence (files only)
- No real-time monitoring

### Enhancement Opportunities
1. **Multi-operator support**: Generalize to other pipeline EBBs
2. **NLP-based classification**: Use ML to identify more subtle trading signals
3. **Real-time monitoring**: Add scheduled/background scraping
4. **Database integration**: Store notices and signals in SQL for historical analysis
5. **Alert system**: Email/Slack notifications for high-impact signals
6. **Market correlation**: Link signals to actual price movements for validation

## Testing Strategy

**Unit/Integration Tests** (`test_scraper.py`):
- `test_scraper()`: Downloads sample notices from live website
- `test_parser()`: Parses previously downloaded notices
- `test_html_validation()`: Validates downloaded HTML structure
- `test all`: Full end-to-end flow

**Before Deployment**:
1. Run scraper test on 1-2 notices
2. Verify HTML files are valid and contain expected sections
3. Check that parser extracts data correctly
4. Review trading_signals.json output

## Debugging Tips

1. **Increased logging**: Check `logging.basicConfig(level=logging.DEBUG)` in main scripts
2. **Browser inspection**: Uncomment `options.add_argument("--headless=False")` to see browser activity
3. **XPath debugging**: Use browser dev tools to find correct selectors if site changes
4. **Network issues**: Increase `WAIT_TIMEOUT` if website is slow

## Code Structure
```
.
├── notice_scraper.py      # Selenium-based web scraper
├── notice_parser.py       # HTML parsing and signal extraction
├── main.py               # CLI orchestrator
├── test_scraper.py       # Integration tests
├── requirements.txt      # Python dependencies
└── README.md            # User documentation
```

## Dependencies & Versions
- **selenium** 4.15.2: Browser automation
- **webdriver-manager** 4.0.1: Automatic Chrome driver management
- **beautifulsoup4** 4.12.2: HTML parsing
- **requests** 2.31.0: HTTP library
- **python-dotenv** 1.0.0: Environment variable management

## Common Workflows

### Fetch Latest Notices
```bash
python main.py fetch --max-notices 5
```

### Parse & Generate Report
```bash
python main.py parse --signal-output latest_signals.json
```

### One-Time Full Run
```bash
python main.py fetch-and-parse --max-notices 10
```

### Manual Testing
```bash
python test_scraper.py scraper 1
python test_scraper.py parser
```

---

**Last Updated**: 2024-05-14
**Author**: Claude Code
**Status**: Initial implementation complete, ready for testing
