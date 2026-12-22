#!/usr/bin/env python3
"""Collect public Qayoda apartment cards. Requires lxml.

Run python collect.py to use queue.txt, or pass public URLs on the command line.
The crawler respects the current robots.txt and persists each successful page.
"""
import argparse
import csv
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

from lxml import html

ROOT = Path(__file__).resolve().parent
SCRIPT_ROOT=ROOT
SITE = 'https://qayoda.uz'
CATALOG = '/ru/prodazha/kvartiry/toshkent'
AGENT = 'UyPriceResearch'
ROW_FIELDS = ('source', 'id', 'page_id', 'district', 'rooms', 'area', 'floor',
              'total_floors', 'price_usd', 'url', 'lat', 'lon')
PAGE_FIELDS = ('retrieved_utc', 'page_url', 'http_status', 'status',
               'cards_seen', 'cards_parsed', 'new_ids', 'coordinates_saved',
               'next_url')
DISTRICTS = {
    'olmazor': 'Алмазарский район', 'bektemir': 'Бектемирский район',
    'mirobod': 'Мирабадский район', 'mirzo-ulugbek': 'Мирзо-Улугбекский район',
    'sergeli': 'Сергелийский район', 'uchtepa': 'Учтепинский район',
    'chilonzor': 'Чиланзарский район', 'shayxontohur': 'Шайхантахурский район',
    'yunusobod': 'Юнусабадский район', 'yakkasaroy': 'Яккасарайский район',
    'yangihayot': 'Янгихаётский район', 'yashnobod': 'Яшнабадский район',
}
DISTRICT_PATTERN = re.compile('|'.join(map(re.escape, DISTRICTS.values())))
TITLE_ROOM = re.compile(r'(\d+)\s+комн\.')
TITLE_AREA = re.compile(r'(\d+(?:[,.]\d+)?)\s+м²')
TITLE_FLOOR = re.compile(r'(-?\d+)\s*/\s*(\d+)\s+эт\.')
USD = re.compile(r'([\d\s]+(?:[,.]\d+)?)\s*у\.е\.')
AD_PATH = re.compile(r'/ru/obyavlenie/[^/]+-(\d+)$')
CATALOG_PATH = re.compile(
    r'/ru/prodazha/kvartiry/toshkent(?:/(?P<district>[a-z-]+)'
    r'(?:/(?P<room_category>mnogokomnatnye))?)?/?$'
)


def site_url(path):
    url = urljoin(SITE, path)
    target = urlsplit(url)
    if (target.scheme, target.netloc) != ('https', 'qayoda.uz'):
        raise ValueError(f'URL outside Qayoda: {url}')
    if (not CATALOG_PATH.fullmatch(target.path)
            and not AD_PATH.fullmatch(target.path)
            and target.path != '/ru/karta'):
        raise ValueError(f'Unsupported public page: {url}')
    return url


def fetch(url):
    response = subprocess.run(
        ['curl', '--silent', '--show-error', '--compressed', '--max-time', '25',
         '--user-agent', AGENT, '--write-out', '\n%{http_code}', url],
        capture_output=True, check=False,
    )
    payload, _, raw_status = response.stdout.rpartition(b'\n')
    return raw_status.decode('ascii', 'replace'), payload, response.returncode


class CrawlRules:
    def __init__(self, payload):
        groups = []
        for line in payload.decode('utf-8').splitlines():
            directive, _, value = line.partition('#')[0].partition(':')
            directive, value = directive.strip().lower(), value.strip()
            if directive == 'user-agent':
                if not groups or groups[-1][1]:
                    groups.append(([], []))
                groups[-1][0].append(value.lower())
            elif groups and directive in {'allow', 'disallow', 'crawl-delay'}:
                groups[-1][1].append((directive, value))
        applicable = [
            (max(len(a) if a != '*' else 0 for a in agents
                 if a == '*' or a in AGENT.lower()), rules)
            for agents, rules in groups
            if any(a == '*' or a in AGENT.lower() for a in agents)
        ]
        if not applicable:
            raise ValueError('No applicable user-agent rules in robots.txt')
        priority = max(length for length, _ in applicable)
        self.rules = [
            rule for length, rules in applicable if length == priority for rule in rules
        ]
        self.delay = max([10.0] + [float(value) for op, value in self.rules
                                   if op == 'crawl-delay'])

    def allows(self, url):
        url = urlsplit(url)
        resource = url.path + ('?' + url.query if url.query else '')
        matches = []
        for op, value in self.rules:
            if op not in {'allow', 'disallow'} or not value:
                continue
            anchored = value.endswith('$')
            pattern = re.escape(value.removesuffix('$')).replace(r'\*', '.*')
            if re.match(pattern + ('$' if anchored else ''), resource):
                matches.append((len(value.replace('*', '').removesuffix('$')), op == 'allow'))
        return max(matches, default=(0, True))[1]


def read_csv(name):
    path = ROOT / name
    if not path.exists():
        return []
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def write_csv(name, fields, rows):
    destination = ROOT / name
    temporary = destination.with_suffix('.part')
    with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(destination)


def first_group(pattern, value):
    match = pattern.search(value)
    return match.group(1) if match else ''


def parse_card(card, page_url):
    links = card.xpath('.//h3/a[contains(@href, "/obyavlenie/")]')
    if len(links) != 1:
        return None
    link = links[0]
    url = site_url(link.get('href'))
    item_id = AD_PATH.fullmatch(urlsplit(url).path)
    if not item_id or card.get('data-impression') != item_id.group(1):
        return None
    location = card.xpath('.//p[starts-with(@class, "truncate ") and contains(@class, "cards-rows:row-start-5")]')
    district = DISTRICT_PATTERN.search(location[0].text_content()) if len(location) == 1 else None
    if district is None:
        return None
    title = link.text_content()
    prices = card.xpath('.//span[contains(concat(" ", @class, " "), " tracking-tight ")]')
    price = USD.fullmatch(prices[0].text_content().strip()) if len(prices) == 1 else None
    floor = TITLE_FLOOR.search(title)
    return dict(
        source='Qayoda', id=item_id.group(1), page_id=page_url, district=district.group(),
        rooms=first_group(TITLE_ROOM, title), area=first_group(TITLE_AREA, title).replace(',', '.'),
        floor=floor.group(1) if floor else '', total_floors=floor.group(2) if floor else '',
        price_usd=''.join(price.group(1).split()).replace(',', '.') if price else '',
        url=url, lat='', lon='',
    )


def parse_detail_geo(tree):
    for raw in tree.xpath('//script[@type="application/ld+json"]/text()'):
        schema = json.loads(raw)
        nodes = schema if isinstance(schema, list) else [schema]
        for node in nodes:
            if node.get('@type') != 'RealEstateListing':
                continue
            geo = (node.get('about') or {}).get('geo') or {}
            if geo.get('@type') != 'GeoCoordinates':
                continue
            latitude, longitude = geo.get('latitude'), geo.get('longitude')
            if (isinstance(latitude, (float, int)) and -90 <= latitude <= 90
                    and isinstance(longitude, (float, int)) and -180 <= longitude <= 180):
                return str(latitude), str(longitude)
    return None


def ingest(url, stamp, http_status, body, rows, pages):
    record = dict(retrieved_utc=stamp, page_url=url, http_status=http_status,
                  status='http_error', cards_seen=0, cards_parsed=0, new_ids=0,
                  coordinates_saved=0, next_url='')
    if http_status == '200' and body:
        tree = html.fromstring(body)
        path = urlsplit(url).path
        catalog_match = CATALOG_PATH.fullmatch(path)
        if catalog_match:
            cards = tree.xpath('//div[@data-results="true"]//article[@data-impression]')
            record['cards_seen'] = len(cards)
            expected_district = DISTRICTS.get(catalog_match['district'])
            room_filter = parse_qs(urlsplit(url).query).get('rooms', [])
            if catalog_match['room_category'] == 'mnogokomnatnye':
                room_filter = ['5']
            for card in cards:
                row = parse_card(card, url)
                if row is None or expected_district not in {None, row['district']}:
                    continue
                if room_filter:
                    room = int(row['rooms'] or 0)
                    if str(min(room, 5)) not in room_filter:
                        continue
                record['cards_parsed'] += 1
                if row['id'] not in rows:
                    rows[row['id']] = row
                    record['new_ids'] += 1
            next_links = tree.xpath('//a[@rel="next"]/@href')
            if next_links:
                record['next_url'] = site_url(next_links[0])
            record['status'] = 'ok' if cards else 'no_cards'
        elif path == '/ru/karta':
            record['status'] = 'map_page'
        else:
            coords = parse_detail_geo(tree)
            item_id = AD_PATH.fullmatch(path).group(1)
            if coords and item_id in rows:
                rows[item_id]['lat'], rows[item_id]['lon'] = coords
                record['coordinates_saved'] = 1
            record['status'] = 'detail_page'
    pages.append(record)
    write_csv('rows.csv', ROW_FIELDS, rows.values())
    write_csv('pages.csv', PAGE_FIELDS, pages)
    return record


def replay(rows, pages):
    """Import the initial sequential fetch log while it is being written."""
    seen = {page['page_url'] for page in pages}
    for line in (ROOT / 'requests.jsonl').read_text().splitlines():
        request = json.loads(line)
        if request['url'] in seen:
            continue
        saved = ROOT / 'cache' / f"{request['index']:02d}.html"
        body = saved.read_bytes() if saved.exists() else b''
        ingest(request['url'], request['time'], request['status'], body, rows, pages)


def main():
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('urls', nargs='*', help='Public catalog, ad, or map URLs')
    parser.add_argument('--limit', type=int, help='Maximum new pages to request')
    parser.add_argument('--replay', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--output-dir',type=Path,default=SCRIPT_ROOT)
    args = parser.parse_args()
    ROOT=args.output_dir.resolve();ROOT.mkdir(parents=True,exist_ok=True)
    rows = {item['id']: item for item in read_csv('rows.csv')}
    pages = read_csv('pages.csv')
    if args.replay:
        replay(rows, pages)
        return
    urls = args.urls or (SCRIPT_ROOT / 'queue.txt').read_text().splitlines()
    urls = list(dict.fromkeys(site_url(url) for url in urls if url.strip()))
    successful = {page['page_url'] for page in pages if page['http_status'] == '200'}
    urls = [url for url in urls if url not in successful]
    if args.limit is not None:
        urls = urls[:args.limit]
    if not urls:
        return
    status, payload, _ = fetch(SITE + '/robots.txt')
    if status != '200':
        raise SystemExit(f'Unable to verify robots.txt, response {status}')
    rules = CrawlRules(payload)
    for url in urls:
        if not rules.allows(url):
            raise SystemExit(f'Blocked by robots.txt: {url}')
        time.sleep(rules.delay)
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        status, payload, error = fetch(url)
        record = ingest(url, stamp, status, payload, rows, pages)
        print(status, record['new_ids'], url, flush=True)
        if status in {'401', '403', '429', '503'}:
            raise SystemExit(f'Server indicated a restriction, response {status}')
        if error:
            raise SystemExit(f'Network error from curl, code {error}')


if __name__ == '__main__':
    main()
