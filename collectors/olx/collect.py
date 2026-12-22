"""Fetch public OLX sale listing pages with a robots check and one request at a time."""
import argparse
from collections import Counter, deque
import csv
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parents[1] / 'data'
HOST = 'https://www.olx.uz'
BASE = HOST + '/nedvizhimost/kvartiry/prodazha/tashkent/'
USER_AGENT = 'Mozilla/5.0'
UZ_TIME = timezone(timedelta(hours=5))
LOCATION = {
    'yangihayot': r'янги[ -]?ха[её]т|янги[ -]?хайот|yangi[ -]?hayot|yangi[ -]?hayat',
    'china': r'чинар[а-я]*|chinor[\w]*|чинор[а-я]*',
    'dostlik': r'дустлик|достлик|do[‘’\x27]?stlik|dostlik',
    'sputnik': r'спутник|sputnik',
    'bektemir': r'бектемир|bektemir',
    'sergeli': r'сергели|sergeli',
    'yangidaryo': r'янги[ -]?дар[ьеё]+|yangi[ -]?daryo',
    'choshtepa': r'чош[ -]?тепа|chosh[ -]?tepa',
    'yoldosh': r'й[ууў]лдош|yo[‘’\x27]?ldosh|yuldosh',
}
# Text search is exposed as a public q- page linked from the city catalogue.
# These terms select result pages only. The site's structured district is preserved.
PRIORITY_SEARCHES = (
    'бектемирский-район', '5-комнатная-янгихаёт', '1-комнатная-бектемир',
    '5-комнатная-бектемир', '5-xonali-yangihayot', '5-xonali-bektemir',
    '1-xonali-bektemir', 'бектемир', 'bektemir', '5-комнатная', '5-xonali',
)
DISTRICT_SEARCHES = (
    '1-комнатные', 'яккасарайский-район', 'квартира-учтепа', 'мирабадский-район',
    'алмазарский-район', 'шайхантахурский-район', 'мирзо-улугбекский-район',
    'яшнабадский-район', 'квартиры-чиланзар', 'квартиру-на-юнусабаде',
)
LOCAL_SEARCHES = (
    '5-комнатная-спутник', '5-комнатная-йулдош', '5-комнатная-чинор',
    '5-комнатная-янги-дарё', '5-комнатная-чоштепа', '5-комнатная-дустлик',
    'янгихаёт', 'yangihayot', 'янгихаётский-район', 'янги-хаёт', 'янгихаeт',
    'янгихает', 'спутник', 'йулдош', 'чинор', 'янги-дарё', 'дустлик',
    '1-комнатная-учтепа', '1-комнатная-алмазар',
    '5-комнатная-учтепа', '5-комнатная-сергели', '5-комнатная-яшнабад',
    'квартиры-сергели', 'чоштепа',
)
BROAD_SEARCHES = (
    '1-xonali-uy-sotiladi', '2-комнатные-квартиры', '3-комнатные',
    'квартира-4-комнатная', '2-xonali',
)
LIMIT_STATUS = {'HTTP 401', 'HTTP 403', 'HTTP 407', 'HTTP 429', 'restricted_page'}
PAGE_FIELDS = ['page_url', 'collected_at', 'status', 'page_number_zero_based', 'rows',
               'new_ids', 'visible_elements', 'total_pages', 'final_url']
EVIDENCE_FIELDS = ['id', 'page_url', 'district_id', 'district', 'city', 'region', 'title_area_terms',
                   'lat', 'lon', 'radius', 'detail', 'map_district', 'previously_seen',
                   'explicit_yangihayot_district', 'metro_mentioned', 'yangihayot_metro', 'text_evidence']
YANGI = r'(?:янги\s*ха(?:[её]|й[оа])т|yangi\s*h(?:a[ey][ao]?|aya)t)'
DISTRICT_WORD = r'(?:район\w*|р\s*н|туман\w*|rayon\w*|raion\w*|r\s*n|tuman\w*)'
METRO = r'(?:метро\w*|станци[яию]\s+метро|metro\w*|bekat\w*|бекат\w*)'


def now():
    return datetime.now(UZ_TIME).isoformat(timespec='seconds')


def records(path):
    if path.exists():
        with path.open(encoding='utf-8-sig', newline='') as source:
            yield from csv.DictReader(source)


class Robots:
    def __init__(self, contents):
        self.rules = []
        names = []
        in_rules = False
        for raw in contents.splitlines():
            key, separator, value = raw.split('#', 1)[0].partition(':')
            if not separator:
                continue
            key, value = key.strip().lower(), value.strip()
            if key == 'user-agent':
                if in_rules:
                    names = []
                    in_rules = False
                names.append(value.lower())
            elif key in {'allow', 'disallow'}:
                in_rules = True
                if '*' in names and value:
                    source = re.escape(value.rstrip('$')).replace(r'\*', '.*')
                    self.rules.append((len(value), key == 'allow', re.compile('^' + source + ('$' if value.endswith('$') else ''))))

    def permits(self, url):
        parts = urlsplit(url)
        if parts.scheme != 'https' or parts.netloc != 'www.olx.uz':
            return False
        path = parts.path + ('?' + parts.query if parts.query else '')
        matches = [(length, allow) for length, allow, pattern in self.rules if pattern.search(path)]
        return max(matches, default=(0, True))[1]


class Redirects(HTTPRedirectHandler):
    def __init__(self, robots):
        self.robots = robots

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.robots.permits(newurl):
            raise HTTPError(req.full_url, code, 'robots-blocked redirect', headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.urls.extend(value for key, value in attrs if key == 'href' and value)


def qurl(term):
    return BASE + 'q-' + quote(term) + '/'


def canonical(url):
    parts = urlsplit(url)
    query = parse_qs(parts.query)
    if set(query) == {'page'} and query['page'] == ['1']:
        return urlunsplit(parts._replace(query='', fragment=''))
    return urlunsplit(parts._replace(fragment=''))


def locality_flags(value, source):
    if not value:
        return {}
    cleaned = re.sub(r"[^\w'’‘]+", ' ', unquote(value).casefold())
    district = re.search(rf'\b(?:{YANGI}(?:ск\w*|sk\w*)?\s+{DISTRICT_WORD}|{DISTRICT_WORD}\s+{YANGI})\b', cleaned)
    metro = re.search(rf'\b{METRO}\b', cleaned)
    metro_near = re.search(rf'\b(?:{YANGI}\s+(?:\d+\s+)?{METRO}|{METRO}\s+{YANGI})\b', cleaned)
    return dict(explicit_yangihayot_district=bool(district), metro_mentioned=bool(metro),
                yangihayot_metro=bool(metro_near), text_evidence=source)


def upgrade_evidence(path, listing_paths):
    if not path.exists():
        return
    with path.open(encoding='utf-8-sig', newline='') as source:
        if csv.DictReader(source).fieldnames == EVIDENCE_FIELDS:
            return
    urls = {row['id']: row['url'] for path in listing_paths for row in records(path) if row.get('url')}
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.DictWriter(target, fieldnames=EVIDENCE_FIELDS)
        writer.writeheader()
        for row in records(path):
            slug = urlsplit(urls.get(row['id'], '')).path.rsplit('/', 1)[-1]
            writer.writerow(row | locality_flags(slug, 'url_slug'))
    temp.replace(path)


def as_number(value):
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return None


def map_zone(lat, lon, bounds):
    if lat is None or lon is None:
        return ''
    matches = []
    for district, info in bounds.items():
        for ring in info['parts']:
            inside = False
            for (x, y), (next_x, next_y) in zip(ring, ring[1:] + ring[:1]):
                if (y > lat) != (next_y > lat) and lon < (next_x - x) * (lat - y) / (next_y - y) + x:
                    inside = not inside
            if inside:
                matches.append(district)
                break
    return ' | '.join(matches)


def extract(ads, url, timestamp, old_ids, bounds):
    for ad in ads:
        location = ad.get('location') or {}
        if (ad.get('category', {}).get('id') != 13 or not ad.get('isActive')
                or location.get('cityId') != 4 or not ad.get('id')):
            continue
        price_info = ad.get('price') or {}
        if any(price_info.get(key) for key in ('budget', 'free', 'exchange')):
            continue
        price = price_info.get('regularPrice') or {}
        params = {item['key']: item.get('value') for item in ad.get('params', [])}
        point = ad.get('map') or {}
        lat = as_number(point.get('lat'))
        lon = as_number(point.get('lon'))
        # Follow the existing project's precision for public OLX map markers.
        lat = round(lat, 3) if lat and 40 < lat < 43 else None
        lon = round(lon, 3) if lon and 67 < lon < 71 else None
        if lat is None or lon is None:
            lat = lon = None
        ad_id = str(ad['id'])
        row = dict(id=ad_id, url=ad['url'], page_url=url, collected_at=timestamp,
                   created_at=ad.get('createdTime'), refreshed_at=ad.get('lastRefreshTime'),
                   district=location.get('districtName'), rooms=params.get('number_of_rooms'),
                   area=params.get('total_area'), floor=params.get('floor'),
                   total_floors=params.get('total_floors'), market=params.get('type_of_market'),
                   house_type=params.get('house_type'), repairs=params.get('repairs'),
                   price_currency=price.get('currencyCode'), price_value=price.get('value'),
                   promoted=bool(ad.get('isPromoted')), lat=lat, lon=lon,
                   radius=point.get('radius'), detail=point.get('show_detailed'))
        # Keep only recognized locality indicators, not the free-text title or seller fields.
        title = ad.get('title') or ''
        terms = '|'.join(name for name, pattern in LOCATION.items() if re.search(pattern, title, re.I))
        extra = {key: row[key] for key in ('id', 'page_url', 'district', 'lat', 'lon', 'radius', 'detail')}
        extra.update(district_id=location.get('districtId'), city=location.get('cityName'),
                     region=location.get('regionName'), title_area_terms=terms,
                     map_district=map_zone(lat, lon, bounds), previously_seen=ad_id in old_ids)
        extra.update(locality_flags(title, 'title'))
        yield row, extra


def fetch(opener, url, timeout):
    stamp = now()
    try:
        request = Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'text/html'})
        with opener.open(request, timeout=timeout) as response:
            body = response.read(15_000_000).decode('utf-8', errors='replace')
            final_url = response.geturl()
        match = re.search(r'window\.__PRERENDERED_STATE__\s*=\s*', body)
        if not match:
            status = 'restricted_page' if re.search(r'captcha|access denied', body[:4000], re.I) else 'no_public_state'
            return stamp, status, final_url, {}, []
        state, _ = json.JSONDecoder().raw_decode(body[match.end():])
        if isinstance(state, str):
            state = json.loads(state)
        listing = state.get('listing', {}).get('listing', {})
        if not isinstance(listing.get('ads'), list):
            return stamp, 'no_public_listing', final_url, {}, []
        links = Links()
        links.feed(body)
        return stamp, 'ok', final_url, listing, links.urls
    except HTTPError as exc:
        return stamp, 'HTTP ' + str(exc.code), exc.geturl(), {}, []
    except (TimeoutError, URLError, ValueError) as exc:
        return stamp, type(exc).__name__, '', {}, []


def add_csv(path, fields):
    needs_header = not path.exists()
    target = path.open('a', encoding='utf-8-sig', newline='')
    writer = csv.DictWriter(target, fieldnames=fields)
    if needs_header:
        writer.writeheader()
    return target, writer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=540)
    parser.add_argument('--delay', type=float, default=1.25)
    parser.add_argument('--timeout', type=float, default=12)
    parser.add_argument('--reference-data', type=Path, default=DATA)
    parser.add_argument('--output-dir', type=Path, default=ROOT, help='Separate output directory per capture')
    parser.add_argument('--term', action='append', help='Limit the run to these public search terms')
    args = parser.parse_args()
    if args.delay < 1:
        parser.error('Use a delay of one second or longer')
    deadline = time.monotonic() + args.seconds
    data = args.reference_data
    raw = data / 'olx_new_raw.csv'
    with raw.open(encoding='utf-8-sig', newline='') as previous:
        fields = next(csv.reader(previous)) + ['lat', 'lon', 'radius', 'detail']
    old_ids = {row['id'] for path in (raw, data / 'olx_original.csv') for row in records(path)}
    bounds = json.loads((data / 'districts.json').read_text(encoding='utf-8'))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pages_path, rows_path, evidence_path = [args.output_dir / f'{name}.csv' for name in ('pages', 'rows', 'geo_evidence')]
    upgrade_evidence(evidence_path, (raw, rows_path))
    # A listing from an older archive can now be observed again; deduplicate only this batch.
    unique_ids = {row['id'] for row in records(rows_path)}
    evidence_ids = {row['id'] for row in records(evidence_path)}
    history = list(records(pages_path))
    pages_read = {canonical(row['page_url']) for row in history if row['status'] in {'ok', 'HTTP 404'}}
    robots_url = HOST + '/robots.txt'
    with build_opener().open(Request(robots_url, headers={'User-Agent': USER_AGENT}), timeout=args.timeout) as response:
        robots = Robots(response.read().decode('utf-8'))
    opener = build_opener(Redirects(robots))
    if args.term:
        queue = deque(map(qurl, args.term))
        target_pages = set(queue)
    else:
        terms = (*PRIORITY_SEARCHES, *DISTRICT_SEARCHES, *LOCAL_SEARCHES, *BROAD_SEARCHES)
        queue = deque([BASE, *map(qurl, terms)])
        target_pages = set(map(qurl, (*PRIORITY_SEARCHES, *LOCAL_SEARCHES)))
    enqueued = set(queue)
    discovered = []
    totals = Counter()
    pages_handle, pages_writer = add_csv(pages_path, PAGE_FIELDS)
    rows_handle, rows_writer = add_csv(rows_path, fields)
    evidence_handle, evidence_writer = add_csv(evidence_path, EVIDENCE_FIELDS)

    def enqueue(url, priority=False):
        url = canonical(url)
        if url not in enqueued and url not in pages_read and robots.permits(url):
            enqueued.add(url)
            if priority:
                queue.appendleft(url)
            else:
                queue.append(url)

    for item in history:
        if item['status'] != 'ok' or not item['final_url'] or not item['total_pages']:
            continue
        base_page = urlunsplit(urlsplit(item['final_url'])._replace(query='', fragment=''))
        if args.term and base_page not in target_pages:
            continue
        page, last = int(item['page_number_zero_based']), int(item['total_pages'])
        if page + 1 < last and (base_page in target_pages or int(item['new_ids']) >= 8):
            enqueue(f'{base_page}?page={page + 2}')

    with pages_handle, rows_handle, evidence_handle:
        time.sleep(args.delay)
        while queue and time.monotonic() < deadline:
            url = canonical(queue.popleft())
            if url in pages_read or not robots.permits(url):
                continue
            stamp, status, final_url, listing, links = fetch(opener, url, args.timeout)
            found = list(extract(listing.get('ads', []), url, stamp, old_ids, bounds))
            new_count = 0
            for row, extra in found:
                if row['id'] not in unique_ids:
                    rows_writer.writerow(row)
                    unique_ids.add(row['id'])
                    new_count += 1
                    totals[row['district'] or '(empty)'] += 1
                if row['id'] not in evidence_ids:
                    evidence_writer.writerow(extra)
                    evidence_ids.add(row['id'])
            page = listing.get('pageNumber')
            total_pages = listing.get('totalPages')
            visible = listing.get('visibleElements')
            pages_writer.writerow(dict(page_url=url, collected_at=stamp, status=status,
                                       page_number_zero_based=page, rows=len(found), new_ids=new_count,
                                       visible_elements=visible, total_pages=total_pages, final_url=final_url))
            for handle in (rows_handle, evidence_handle, pages_handle):
                handle.flush()
            rare = Counter((item['district'], item['title_area_terms'], item['map_district'])
                           for _, item in found if 'yangihayot' in item['title_area_terms']
                           or 'Янгиха' in item['map_district'] or item['district'] == 'Бектемирский район')
            print(status, 'new', new_count, 'visible', visible, 'total', sum(totals.values()),
                  unquote(url), dict(rare), flush=True)
            if status in LIMIT_STATUS:
                break
            if status == 'ok' and page is not None and total_pages:
                base_page = urlunsplit(urlsplit(final_url)._replace(query='', fragment=''))
                if page == 0 and base_page != BASE:
                    discovered.append((new_count, base_page, total_pages))
                targeted = base_page in target_pages
                if page + 1 < total_pages and (targeted or new_count >= 8):
                    enqueue(f'{base_page}?page={page + 2}', priority=targeted and new_count >= 8 and total_pages <= 4)
            if not args.term:
                for href in links:
                    link = urljoin(url, href)
                    if link.startswith(BASE + 'q-') and '?' not in link:
                        enqueue(link)
            if not queue:
                for _, base_page, total_pages in sorted(discovered, reverse=True):
                    for number in range(2, total_pages + 1):
                        enqueue(f'{base_page}?page={number}')
            time.sleep(args.delay)
    print('DISTRICTS', dict(totals), flush=True)


if __name__ == '__main__':
    main()
