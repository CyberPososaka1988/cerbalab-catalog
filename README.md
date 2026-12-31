# CERBALAB catalog research

Standalone scraper for the public [CERBALAB](https://cerbalab.ru/shop/) WooCommerce catalog. This repository is separate from application repositories.

## Discovery

The public WooCommerce Store API endpoint is:

`https://cerbalab.ru/wp-json/wc/store/v1/products`

The scraper fetches products in batches of 100 and follows API pagination. It does not open hundreds of browser pages, submit orders, authenticate, or access private data.

## Run locally

Python 3.10+:

```bash
python -m pip install -r requirements.txt
python scraper.py
```

Outputs:
- `data/catalog.csv` — all products, prices, descriptions and links.
- `data/catalog.json` — structured source snapshot.
- `data/genetics_shortlist.csv` — products with genetics-related keywords or detected gene/SNP identifiers.
- `data/summary.json` — counts and retrieval timestamp.

Diagnostic page cap:

```bash
python scraper.py --max-pages 2
```

## GitHub Actions

Run **Actions → CERBALAB catalog export → Run workflow**. A monthly refresh is scheduled. Download the catalog files from the workflow artifact.

## Interpretation limits

- Prices are copied from the public Store API and may change; each export records its retrieval time.
- Product descriptions are converted to plain text from the API's short/full description fields.
- Gene and rsID extraction uses regular expressions as a discovery aid. It can miss identifiers or find mentions that do not correspond to the assay actually performed.
- A catalog listing does not prove that the lab accepts custom SNP orders. Obtain written confirmation for those.
- Scientific validity must be evaluated separately from the laboratory's marketing text.
- The scraper uses the public endpoint, a short pause between pages, and no write actions against CERBALAB.

The endpoint was verified on 2026-12-31 and returned a JSON product collection. The site's sitemap also exposes a product sitemap. If the API changes, the script fails loudly rather than silently producing an empty export.
