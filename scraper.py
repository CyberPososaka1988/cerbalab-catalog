#!/usr/bin/env python3
"""Configurable, resumable scraper for paginated public catalogs.

Supported modes:
  api_page   - JSON API with a page number parameter
  api_offset - JSON API with offset/limit parameters
  api_next   - JSON API returning a URL for the next page
  html_page  - HTML pages with CSS selectors and a next-page link
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def get_path(value: Any, path: str | None, default: Any = None) -> Any:
    if not path:
        return value
    current = value
    for part in path.split("."):
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return default
        elif isinstance(current, dict):
            current = current.get(part, default)
        else:
            return default
        if current is default:
            return default
    return current


def set_dotted_params(params: dict[str, Any], key: str, value: Any) -> None:
    params[key] = value


def build_session(config: dict[str, Any]) -> requests.Session:
    session = requests.Session()
    retries = Retry(
        total=int(config.get("retries", 4)),
        connect=int(config.get("retries", 4)),
        read=int(config.get("retries", 4)),
        backoff_factor=float(config.get("backoff_factor", 1.0)),
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({"User-Agent": config.get(
        "user_agent", "UniversalCatalogScraper/1.0 (+respectful public-data collection)"
    )})
    session.headers.update(config.get("headers", {}))
    return session


def request(session: requests.Session, url: str, config: dict[str, Any],
            params: dict[str, Any] | None = None) -> requests.Response:
    response = session.get(
        url, params=params, timeout=float(config.get("timeout", 30))
    )
    response.raise_for_status()
    time.sleep(float(config.get("delay_seconds", 1.0)))
    return response


def extract_api_items(payload: Any, config: dict[str, Any]) -> list[Any]:
    items = get_path(payload, config.get("items_path"))
    if items is None:
        raise ValueError("Could not find the item list; check items_path in config")
    if not isinstance(items, list):
        raise ValueError("items_path must point to a JSON array")
    return items


def map_api_item(item: Any, fields: dict[str, str]) -> dict[str, Any]:
    return {name: get_path(item, path) for name, path in fields.items()}


def scrape_api(config: dict[str, Any], session: requests.Session,
               seen: set[str], append_record) -> int:
    mode = config["mode"]
    base_url = config["url"]
    params = dict(config.get("params", {}))
    fields = config.get("fields", {})
    page_cfg = config.get("pagination", {})
    page = int(page_cfg.get("start_page", 1))
    offset = int(page_cfg.get("start_offset", 0))
    limit = int(page_cfg.get("limit", 100))
    next_url = base_url
    count = 0

    for index in range(int(config.get("max_pages", 10000))):
        if mode == "api_page":
            current_params = {**params, page_cfg.get("page_param", "page"): page}
            response = request(session, base_url, config, current_params)
        elif mode == "api_offset":
            current_params = {
                **params,
                page_cfg.get("offset_param", "offset"): offset,
                page_cfg.get("limit_param", "limit"): limit,
            }
            response = request(session, base_url, config, current_params)
        else:  # api_next
            response = request(session, next_url, config, params if index == 0 else None)

        payload = response.json()
        items = extract_api_items(payload, config)
        if not items:
            break

        for item in items:
            record = map_api_item(item, fields) if fields else (
                item if isinstance(item, dict) else {"value": item}
            )
            key_field = config.get("unique_key")
            key = str(record.get(key_field)) if key_field else json.dumps(
                record, sort_keys=True, ensure_ascii=False
            )
            if key not in seen:
                seen.add(key)
                append_record(record)
                count += 1

        if mode == "api_page":
            page += 1
        elif mode == "api_offset":
            offset += len(items)
            if len(items) < limit:
                break
        else:
            next_url_value = get_path(payload, page_cfg.get("next_url_path"))
            if not next_url_value:
                break
            next_url = urljoin(response.url, str(next_url_value))

        logging.info("Page %s: %s items (%s new)", index + 1, len(items), count)
    return count


def scrape_html(config: dict[str, Any], session: requests.Session,
                seen: set[str], append_record) -> int:
    page_cfg = config.get("pagination", {})
    page = int(page_cfg.get("start_page", 1))
    template = config["url"]
    count = 0
    next_url: str | None = None
    fields: dict[str, str] = config.get("fields", {})

    for index in range(int(config.get("max_pages", 10000))):
        url = next_url or template.format(page=page)
        response = request(session, url, config)
        soup = BeautifulSoup(response.text, "html.parser")
        cards = soup.select(config["item_selector"])
        if not cards:
            break

        for card in cards:
            record = {}
            for name, selector in fields.items():
                node = card.select_one(selector)
                if node is None:
                    record[name] = None
                else:
                    attribute = config.get("field_attributes", {}).get(name)
                    record[name] = (
                        node.get(attribute) if attribute else node.get_text(" ", strip=True)
                    )
            key_field = config.get("unique_key")
            key = str(record.get(key_field)) if key_field else json.dumps(
                record, sort_keys=True, ensure_ascii=False
            )
            if key not in seen:
                seen.add(key)
                append_record(record)
                count += 1

        next_selector = page_cfg.get("next_selector")
        if next_selector:
            link = soup.select_one(next_selector)
            href = link.get(page_cfg.get("next_attribute", "href")) if link else None
            if not href:
                break
            next_url = urljoin(response.url, href)
        else:
            page += 1
            next_url = None
        logging.info("Page %s: %s cards (%s new)", index + 1, len(cards), count)
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="scraper.config.json")
    parser.add_argument("--output", help="Override output basename (without extension)")
    args = parser.parse_args()

    config_path = Path(args.config)
    if not config_path.exists():
        parser.error(f"Config file not found: {config_path}")
    config = json.loads(config_path.read_text(encoding="utf-8"))

    logging.basicConfig(
        level=getattr(logging, str(config.get("log_level", "INFO")).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    mode = config.get("mode")
    if mode not in {"api_page", "api_offset", "api_next", "html_page"}:
        parser.error("mode must be api_page, api_offset, api_next, or html_page")
    if not config.get("url"):
        parser.error("Config requires url")
    if mode == "html_page" and not config.get("item_selector"):
        parser.error("html_page mode requires item_selector")

    output_base = Path(args.output or config.get("output", "data/catalog"))
    output_base.parent.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_base.with_suffix(".jsonl")
    json_path = output_base.with_suffix(".json")
    csv_path = output_base.with_suffix(".csv")

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    if config.get("resume", True) and jsonl_path.exists():
        for line in jsonl_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                records.append(record)
                key_field = config.get("unique_key")
                seen.add(str(record.get(key_field)) if key_field else json.dumps(
                    record, sort_keys=True, ensure_ascii=False
                ))

    with jsonl_path.open("a", encoding="utf-8") as checkpoint:
        def append_record(record: dict[str, Any]) -> None:
            checkpoint.write(json.dumps(record, ensure_ascii=False) + "\n")
            checkpoint.flush()
            records.append(record)

        session = build_session(config)
        try:
            if mode == "html_page":
                added = scrape_html(config, session, seen, append_record)
            else:
                added = scrape_api(config, session, seen, append_record)
        except KeyboardInterrupt:
            logging.warning("Interrupted; collected records are saved in %s", jsonl_path)
            return 130
        finally:
            session.close()

    json_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if records:
        columns = list(dict.fromkeys(k for row in records for k in row.keys()))
        with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records)
    logging.info("Finished: %s new, %s total records", added, len(records))
    logging.info("Output: %s, %s, %s", jsonl_path, json_path, csv_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
