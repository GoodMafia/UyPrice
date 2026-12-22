"""Normalize new listing extracts and account for rejected rows."""

from urllib.parse import urlsplit

import numpy as np
import pandas as pd


ORIGINS = {source: f'{source}_refresh' for source in ('OLX', 'Uytoping', 'Qayoda')}
# The archived sample spans 287.79–9000 USD/m². Leave room at both ends while
# screening for prices quoted per m², missing zeroes and currency errors.
MIN_PRICE_M2, MAX_PRICE_M2 = 250, 10_000


def olx_price_usd(rows, rate):
    value = pd.to_numeric(rows.price_value, errors='coerce')
    return np.where(
        rows.price_currency.eq('UZS'), value / rate,
        np.where(rows.price_currency.isin(['UYE', 'USD']), value, np.nan),
    )


def listing_url(value):
    if not isinstance(value, str):
        return ''
    try:
        url = urlsplit(value.strip())
    except ValueError:
        return ''
    key = url.netloc.lower().removeprefix('www.') + url.path.rstrip('/')
    return key + ('?' + url.query if url.query else '')


def load_refresh(data, columns, rate):
    frames = []
    for source, origin in ORIGINS.items():
        path = data / 'refresh' / (source.lower() + '.csv')
        if not path.exists():
            continue
        rows = pd.read_csv(path, encoding='utf-8-sig', dtype={'id': 'string'}, low_memory=False)
        rows = rows.assign(source=source, origin=origin)
        rows['district'] = rows.district.astype('string').str.strip()
        rows['id'] = rows.id.str.strip().fillna('')
        if source == 'OLX':
            rows['price_usd'] = olx_price_usd(rows, rate)
            rows['page_id'] = rows.page_url
            numeric_id = pd.to_numeric(rows.id, errors='coerce')
            integer_id = numeric_id.gt(0) & numeric_id.lt(2**63) & numeric_id.mod(1).eq(0)
            rows['id'] = numeric_id.where(integer_id).astype('Int64')
        urls = rows.url.fillna('').map(listing_url)
        rows['_listing_url'] = urls.where(urls.ne(rows.page_id.fillna('').map(listing_url)), '')
        frames.append(rows.reindex(columns=[*columns, '_listing_url','reported_district',
                                             'district_evidence'], fill_value=''))
    return frames


def audit_refresh(rows, status, mixed_index):
    summary = {}
    for source, origin in ORIGINS.items():
        selected = status.loc[rows.origin.eq(origin)]
        counts = selected.value_counts().to_dict()
        kept = counts.pop('kept', 0)
        summary[source] = {
            'raw': len(selected),
            'kept': kept,
            'kept_in_mixed': int(selected.index.isin(mixed_index).sum()),
            'rejected': len(selected) - kept,
            'rejected_by_reason': counts,
        }
    return summary
