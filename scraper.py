#!/usr/bin/env python3
"""Export the public CERBALAB WooCommerce catalog without browser pagination."""
from __future__ import annotations
import argparse, csv, html, json, re, sys, time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
import requests

BASE = "https://cerbalab.ru"
API = f"{BASE}/wp-json/wc/store/v1/products"
USER_AGENT = "cerbalab-catalog-research/1.0 (public product catalog)"
PER_PAGE, TIMEOUT = 100, 30
GENE_RE = re.compile(r"\b(?:ADH1A|ADH1B|ADH1C|ALDH1A1|ALDH2|ANKK1|DRD2|PER3|ADA|BHLHE41|DEC2|COMT|SLC6A4|MAOA|CYP[A-Z0-9]+|ABCB1|APOE|HTR[0-9A-Z]+|BDNF|FKBP5|OXTR|ACTN3|MCM6|LCT|NAT[0-9]+|VKORC1|TP53|FTO|CLOCK|ARNTL|MTNR1B)\b", re.I)
RS_RE = re.compile(r"\brs\d{3,}\b", re.I)
KEYWORDS = {
 "alcohol_dependence_metabolism": ("алког", "alcohol", "adh1b", "aldh2", "зависим"),
 "sleep_circadian": ("сон", "недосып", "sleep", "circadian", "циркад", "устойчивость к недосып"),
 "neurotransmitters_behavior": ("медиатор", "нейромедиатор", "dopamine", "дофамин", "drd2", "ankk1", "comt", "зависим"),
 "pharmacogenetics": ("фармакоген", "антидепресс", "нейролептик", "метаболизм лекар", "cyp2"),
 "genealogy_ancestry": ("гаплогруп", "y-хромосом", "митохондриальн", "происхожд", "генеалог"),
 "custom_genotyping": ("полиморф", "индивидуальн", "локус", "snp", "rs"),
}
FIELDS = ["id","sku","name","price","currency","regular_price","sale_price","in_stock","categories","genes_detected","rsids_detected","topic_flags","short_description","description","product_url","catalog_source"]

class TextOnly(HTMLParser):
 def __init__(self): super().__init__(); self.parts=[]
 def handle_data(self, data):
  value=" ".join(data.split())
  if value: self.parts.append(value)

def plain_text(value):
 if not value: return ""
 parser=TextOnly()
 try: parser.feed(html.unescape(str(value))); return " ".join(parser.parts)
 except Exception: return re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",html.unescape(str(value)))).strip()

def price_fields(product):
 prices=product.get("prices") or {}; minor=int(prices.get("currency_minor_unit",0) or 0); divisor=10**minor
 def fmt(raw):
  if raw in (None,""): return ""
  try:
   number=int(raw)/divisor
   return f"{number:.{minor}f}" if minor else str(int(number))
  except (TypeError,ValueError): return str(raw)
 return fmt(prices.get("price")),str(prices.get("currency_code") or "RUB"),fmt(prices.get("regular_price"))

def classify(text):
 haystack=text.casefold()
 return [name for name,terms in KEYWORDS.items() if any(term.casefold() in haystack for term in terms)]

def normalize(product):
 price,currency,regular=price_fields(product)
 short=plain_text(product.get("short_description")); description=plain_text(product.get("description"))
 combined=" ".join((product.get("name",""),short,description))
 genes=sorted({x.upper() for x in GENE_RE.findall(combined)})
 rsids=sorted({x.lower() for x in RS_RE.findall(combined)})
 categories="; ".join(c.get("name","") for c in product.get("categories",[]) if c.get("name"))
 return {"id":product.get("id",""),"sku":product.get("sku",""),"name":product.get("name",""),"price":price,"currency":currency,"regular_price":regular,"sale_price":(product.get("prices") or {}).get("sale_price",""),"in_stock":product.get("is_in_stock",""),"categories":categories,"genes_detected":"; ".join(genes),"rsids_detected":"; ".join(rsids),"topic_flags":"; ".join(classify(combined+" "+categories)),"short_description":short,"description":description,"product_url":product.get("permalink",""),"catalog_source":"WooCommerce Store API"}

def fetch_catalog(session,delay=0.15,max_pages=None):
 rows=[]; seen=set(); page=1
 while True:
  response=session.get(API,params={"per_page":PER_PAGE,"page":page},timeout=TIMEOUT); response.raise_for_status()
  payload=response.json()
  if not isinstance(payload,list): raise RuntimeError(f"Unexpected API response on page {page}")
  if not payload: break
  for product in payload:
   pid=int(product.get("id") or 0)
   if pid and pid not in seen: seen.add(pid); rows.append(normalize(product))
  total_pages=response.headers.get("X-WP-TotalPages")
  if total_pages and page>=int(total_pages): break
  if len(payload)<PER_PAGE: break
  page+=1
  if max_pages and page>max_pages:
   print(f"Reached --max-pages={max_pages}; export is partial.",file=sys.stderr); break
  time.sleep(delay)
 return rows

def write_outputs(rows,out_dir):
 out_dir.mkdir(parents=True,exist_ok=True); retrieved=datetime.now(timezone.utc).isoformat()
 (out_dir/"catalog.json").write_text(json.dumps({"source":BASE,"retrieved_at":retrieved,"count":len(rows),"products":rows},ensure_ascii=False,indent=2),encoding="utf-8")
 with (out_dir/"catalog.csv").open("w",encoding="utf-8-sig",newline="") as f:
  writer=csv.DictWriter(f,fieldnames=FIELDS,extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
 relevant=[r for r in rows if r["topic_flags"] or r["genes_detected"] or r["rsids_detected"]]
 with (out_dir/"genetics_shortlist.csv").open("w",encoding="utf-8-sig",newline="") as f:
  writer=csv.DictWriter(f,fieldnames=FIELDS,extrasaction="ignore"); writer.writeheader(); writer.writerows(relevant)
 summary={"source":BASE,"retrieved_at":retrieved,"products_total":len(rows),"genetics_shortlist":len(relevant),"currency":"RUB","note":"Keyword extraction is a discovery aid, not scientific validation."}
 (out_dir/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")

def main():
 parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--out",default="data"); parser.add_argument("--delay",type=float,default=0.15); parser.add_argument("--max-pages",type=int,default=None); args=parser.parse_args()
 session=requests.Session(); session.headers.update({"User-Agent":USER_AGENT,"Accept":"application/json"})
 rows=fetch_catalog(session,max(0.0,args.delay),args.max_pages)
 if not rows: raise RuntimeError("Catalog endpoint returned no products; refusing to write an empty export.")
 write_outputs(rows,Path(args.out)); print(f"Exported {len(rows)} unique products to {args.out}/"); return 0

if __name__=="__main__": raise SystemExit(main())
