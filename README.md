# Universal Catalog Scraper

A reusable Python tool for collecting records from paginated public catalogs. It is not tied to CERBALAB or WordPress: configure the source and extraction rules in JSON.

## Install and run

Python 3.10+:

\`\`\`bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scraper.py --config scraper.config.example.json
\`\`\`

The example configuration is a template; replace its URL and response/selector paths before running. Output defaults to \`data/catalog.jsonl\`, \`data/catalog.json\`, and \`data/catalog.csv\`.

## Supported pagination modes

- \`api_page\`: JSON API with a page-number parameter.
- \`api_offset\`: JSON API with offset/limit parameters.
- \`api_next\`: JSON API returning a next-page URL (configure \`pagination.next_url_path\`).
- \`html_page\`: HTML cards selected by CSS selectors; supports either a \`{page}\` URL template or a next-page link selector.

### JSON API example

\`\`\`json
{
  "mode": "api_page",
  "url": "https://example.org/api/items",
  "params": {"per_page": 100},
  "pagination": {"page_param": "page", "start_page": 1},
  "items_path": "data.items",
  "fields": {"id": "id", "title": "name", "url": "url"},
  "unique_key": "id"
}
\`\`\`

For offset mode, set \`pagination.offset_param\`, \`limit_param\`, \`start_offset\`, and \`limit\`.

For next-URL mode, set \`pagination.next_url_path\` to a dot-separated JSON path such as \`links.next\`.

### HTML example

\`\`\`json
{
  "mode": "html_page",
  "url": "https://example.org/catalog?page={page}",
  "item_selector": ".product-card",
  "fields": {
    "name": ".product-card__title",
    "url": "a.product-card__link"
  },
  "field_attributes": {"url": "href"},
  "pagination": {"start_page": 1}
}
\`\`\`

For next-link pagination, add \`pagination.next_selector\` (for example \`a.next\`); optionally set \`next_attribute\` (defaults to \`href\`).

## Useful settings

- \`items_path\`: dot-separated path to the array in an API response; empty string means the response itself is an array.
- \`fields\`: output field to JSON path (API) or CSS selector (HTML).
- \`field_attributes\`: HTML attributes to extract, e.g. \`{"url":"href"}\`.
- \`unique_key\`: deduplication field; without it the full record is used.
- \`max_pages\`, \`delay_seconds\`, \`timeout\`, \`retries\`, \`headers\`, \`user_agent\`.
- \`resume\`: continue from the JSONL checkpoint (default true).
- \`output\`: output basename without extension.

## Reliability

Each new record is flushed to JSONL immediately. If interrupted, rerun with the same config to resume and deduplicate. At completion the tool writes JSON and CSV exports. Basic unit tests: \`python -m unittest discover -s tests\`.

## Responsible use

Use only public pages or APIs you are authorized to access. Respect the site's terms, robots policy, rate limits, and access controls. This tool does not bypass logins, CAPTCHAs, paywalls, or technical restrictions. Nonstandard APIs or authenticated sources may need a small site-specific adapter.

## Files

- \`scraper.py\` — reusable engine.
- \`scraper.config.example.json\` — starter config.
- \`requirements.txt\` — dependencies.
- \`tests/test_scraper.py\` — basic tests.
