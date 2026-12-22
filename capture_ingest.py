"""Merge permitted collector output into an append-preserving listing archive.

A collection timestamp is evidence of a capture, never of a current sale offer.
Nothing here makes network requests or changes the input release.
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

# (archive rows, archive log, log timestamp, count, raw page key, log page key, extras)
SPECS = {
    "OLX": ("olx_raw.csv", "olx_pages.csv", "collected_at", "rows", "page_url", "page_url", "olx_evidence.csv"),
    "Qayoda": ("qayoda.csv", "qayoda_pages.csv", "retrieved_utc", "cards_parsed", "page_id", "page_url"),
    "Uytoping": ("uytoping_raw.csv", "uytoping_pages.csv", "fetched_at_utc", "cards", "page_id", "page_id"),
}


def records(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields):
            raise ValueError(f"{path.name}: duplicate column names")
        data = list(reader)
        if any(None in r or None in r.values() for r in data):
            raise ValueError(f"{path.name}: malformed CSV row")
        return fields, data


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def stamp(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timestamp requires UTC offset")
    return t.astimezone(timezone.utc)


def successes(log, time, count, key):
    result = {}
    for row in log:
        if row["status"] != "ok":
            continue
        try:
            n = int(row[count])
            if n < 0:
                raise ValueError("negative count")
            if n == 0:
                continue
            date = stamp(row[time])
            page = row[key].strip()
            if not page:
                raise ValueError("empty page")
            result[page] = max(date, result.get(page,date))
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"bad successful page record: {e}") from e
    return result


def checked_fields(previous, incoming):
    fields, old = records(previous)
    fresh_fields, fresh = records(incoming)
    if not set(fields) <= set(fresh_fields) or not fresh:
        raise ValueError(f"{incoming.name}: missing required columns or empty capture")
    return fields, old, fresh


def merge_unique(old, new, key):
    rows = {}
    for r in old + new:
        identity = key(r)
        if not identity or (isinstance(identity, tuple) and not all(identity)):
            raise ValueError("empty capture identity")
        rows[identity] = r
    return list(rows.values())


def collector_files(folder, source):
    """Collector outputs are rows.csv/pages.csv/(geo_evidence.csv)."""
    path = folder / source.lower()
    return [path/"rows.csv", path/"pages.csv"] + ([path/"geo_evidence.csv"] if source=="OLX" else [])


def merge_capture(archive, incoming, output, source, collector_layout=False):
    raw, log, time, count, row_page, log_page, *extras = SPECS[source]
    names = [raw, log, *extras]
    inputs = collector_files(incoming, source) if collector_layout else [incoming/name for name in names]
    rf, old_rows, new_rows = checked_fields(archive/raw, inputs[0])
    lf, old_log, new_log = checked_fields(archive/log, inputs[1])
    old_pages = successes(old_log, time, count, log_page)
    new_pages = successes(new_log, time, count, log_page)
    if not old_pages or not new_pages:
        raise ValueError(f"{source}: no successful nonempty page captures")
    old_stamp, new_stamp = max(old_pages.values()), max(new_pages.values())
    if not old_stamp < new_stamp <= datetime.now(timezone.utc):
        raise ValueError(f"{source}: capture must be newer than saved archive and not in future")
    if any(d > datetime.now(timezone.utc) for d in new_pages.values()):
        raise ValueError(f"{source}: future capture time")
    # Each input must correspond to a successful page from that batch or the
    # existing archive. New timestamps are only taken from actual page logs.
    merged_pages = dict(old_pages)
    for p, date in new_pages.items():
        merged_pages[p] = max(date, merged_pages.get(p,date))
    observed=[]
    if source == "OLX":
        valid_times={(r[log_page],stamp(r[time])) for r in old_log+new_log
                     if r["status"]=="ok" and int(r[count])>0}
        for row in new_rows:
            date=stamp(row[time])
            if (row[row_page],date) not in valid_times:
                raise ValueError("OLX rows must match successful page URL and collection timestamp")
            if date>old_stamp: observed.append(row)
    else:
        for row in new_rows:
            page=row[row_page]
            if row["source"]!=source or page not in merged_pages:
                raise ValueError(f"{source}: wrong source or missing successful page for row")
            if page in new_pages and new_pages[page]>old_stamp: observed.append(row)
    if not observed:
        # New page logs without matching listing rows cannot advance this dataset.
        raise ValueError(f"{source}: no listing rows linked to newly captured successful pages")
    # Cumulative input may include older entries. Never let an older OLX
    # observation supersede the newest known one.
    if source=="OLX":
        new_rows=sorted(new_rows,key=lambda r:stamp(r[time]))
        newest={r["id"]:stamp(r[time]) for r in old_rows}
        new_rows=[r for r in new_rows if r["id"] not in newest or stamp(r[time])>=newest[r["id"]]]
    else:
        # For sources that only carry page IDs, the best available timestamp
        # is the newest successful capture of the page in the relevant batch.
        newest={r["id"]:old_pages.get(r[row_page]) for r in old_rows}
        new_rows=[r for r in new_rows if r["id"] not in newest or newest[r["id"]] is None
                  or (r[row_page] in new_pages and new_pages[r[row_page]]>=newest[r["id"]])]
    merged=merge_unique(old_rows,new_rows,lambda r:r["id"].strip())
    logs=merge_unique(old_log,new_log,lambda r:(r[log_page],r[time]))
    logs=sorted(logs,key=lambda r:stamp(r[time]))
    write(output/raw,rf,merged)
    write(output/log,lf,logs)
    for extra, path in zip(extras,inputs[2:]):
        ef, old_e, new_e=checked_fields(archive/extra,path)
        # Evidence can refer to older listings absent from refresh rows.
        write(output/extra,ef,merge_unique(old_e,new_e,lambda r:r["id"].strip()))
    ids={r["id"] for r in old_rows}
    changes=sum(r!=next_row for r,next_row in zip(old_rows,merged[:len(old_rows)]))
    return {"source":source,"archive_before":len(old_rows),"incoming_rows":len(new_rows),
            "observed_newer_page":len(observed),"new_ids":sum(r["id"] not in ids for r in merged),
            "revised_existing_rows":changes,"archive_after":len(merged),
            "successful_capture_before":old_stamp.isoformat(),
            "successful_capture_after":new_stamp.isoformat()}
