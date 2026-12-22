"""Collect active Tashkent apartment-sale listings from Uytoping's public search."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
import time
from urllib import error, parse, request

BASE = "https://uytoping.uz"
HERE = Path(__file__).resolve().parent
USER_AGENT = "UyPriceResearch/1.0"
RATE = Decimal("12103.8")  # Same fixed UZS/USD study convention as ../project/study.py.
ROW_FIELDS = (
    "source", "id", "page_id", "district", "rooms", "area", "floor",
    "total_floors", "price_usd", "url", "lat", "lon",
)
PAGE_FIELDS = (
    "source", "page_id", "scope", "fetched_at_utc", "status", "page",
    "page_count", "total", "cards", "new_ids", "note",
)


def open_url(url):
    return request.urlopen(
        request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=15
    )


def get_robots():
    with open_url(BASE + "/robots.txt") as response:
        return response.read().decode("utf-8")


def wildcard_rules(robots):
    applies = False
    rules = []
    for line in robots.splitlines():
        name, separator, value = line.split("#", 1)[0].partition(":")
        if not separator:
            continue
        name, value = name.strip().lower(), value.strip()
        if name == "user-agent":
            applies = value == "*"
        elif applies and name in {"allow", "disallow"} and value:
            regex = re.escape(value.rstrip("$")).replace(r"\*", ".*")
            if value.endswith("$"):
                regex += "$"
            rules.append((len(value.replace("*", "").rstrip("$")), name == "allow", regex))
    return rules


def allowed(rules, url):
    parts = parse.urlsplit(url)
    path = parts.path + ("?" + parts.query if parts.query else "")
    matched = [(length, permit) for length, permit, regex in rules if re.match(regex, path)]
    return parts.scheme == "https" and parts.netloc == "uytoping.uz" and max(matched, default=(0, True))[1]


def search_url(page, filters):
    params = {
        "cityId": "c_tashkent", "dealType": "sale", "propertyTypes": "apartment",
        "pageSize": 60, "withFacets": "false", "page": page, **filters,
    }
    return BASE + "/api/search?" + parse.urlencode(params)


def to_usd(price):
    currency = price.get("currency")
    if currency not in {"USD", "UZS"}:
        return ""
    try:
        value = Decimal(str(price.get("amount")))
        if not value.is_finite() or value <= 0:
            return ""
        # Public API stores USD in cents and UZS in whole som.
        value /= Decimal(100) if currency == "USD" else RATE
        return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, TypeError, ValueError):
        return ""


def to_row(card, page_url):
    if (
        card.get("status") != "active"
        or card.get("dealType") != "sale"
        or card.get("propertyType") != "apartment"
        or not card.get("id")
    ):
        return None
    geo = card.get("point") or {}
    slug = card.get("slug") or ""
    return {
        "source": "Uytoping",
        "id": card["id"],
        "page_id": page_url,
        "district": card.get("districtName", ""),
        "rooms": card.get("rooms", ""),
        "area": card.get("areaTotal", ""),
        "floor": card.get("floor", ""),
        "total_floors": card.get("totalFloors", ""),
        "price_usd": to_usd(card.get("price") or {}),
        "url": BASE + "/listing/" + parse.quote(slug, safe="") if slug else "",
        "lat": geo.get("lat", ""),
        "lon": geo.get("lng", ""),
    }


def collect(delay, output_dir=HERE):
    output_dir.mkdir(parents=True,exist_ok=True)
    rules = wildcard_rules(get_robots())
    if not rules:
        raise RuntimeError("Could not find wildcard rules in robots.txt")
    seen = set()
    conditions = (
        ("yangihayot", {"districtIds": "d_yangihayot"}),
        ("bektemir", {"districtIds": "d_bektemir"}),
        ("tashkent", {}),
    )
    with (
        (output_dir / "rows.csv").open("w", encoding="utf-8", newline="") as row_file,
        (output_dir / "pages.csv").open("w", encoding="utf-8", newline="") as page_file,
    ):
        rows = csv.DictWriter(row_file, fieldnames=ROW_FIELDS)
        pages = csv.DictWriter(page_file, fieldnames=PAGE_FIELDS)
        rows.writeheader()
        pages.writeheader()
        for scope, filters in conditions:
            page, page_count = 1, 1
            while page <= page_count:
                time.sleep(delay)
                url = search_url(page, filters)
                if not allowed(rules, url):
                    raise RuntimeError(f"robots.txt disallows {url}")
                log = {
                    "source": "Uytoping",
                    "page_id": url,
                    "scope": scope,
                    "page": page,
                    "fetched_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                try:
                    with open_url(url) as response:
                        reply = json.load(response)
                    if not reply.get("ok"):
                        raise ValueError("Search returned ok=false")
                    data = reply["data"]
                    if data["page"] != page or not isinstance(data["items"], list):
                        raise ValueError("Unrecognized search pagination")
                    page_count = data["pageCount"]
                    cards = data["items"] + data.get("promoted", [])
                    new_count = 0
                    for card in cards:
                        row = to_row(card, url)
                        if row and row["id"] not in seen:
                            rows.writerow(row)
                            seen.add(row["id"])
                            new_count += 1
                    log.update(status="ok", page_count=page_count, total=data["total"],
                               cards=len(cards), new_ids=new_count)
                except (OSError, ValueError, KeyError) as exc:
                    log.update(status="error", note=str(exc))
                    if isinstance(exc, error.HTTPError) and exc.code in {401, 403, 429}:
                        pages.writerow(log)
                        raise
                pages.writerow(log)
                row_file.flush()
                page_file.flush()
                print(scope, page, log.get("status"), log.get("new_ids"), len(seen), flush=True)
                page += 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between requests in seconds.")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args=parser.parse_args()
    if any((args.output_dir/name).exists() for name in ("rows.csv","pages.csv")):
        parser.error("Use a fresh output directory for Uytoping capture")
    collect(max(1.0,args.delay),args.output_dir)
