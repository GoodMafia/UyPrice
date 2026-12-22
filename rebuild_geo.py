"""Rebuild the OLX geo subset from the bundled reference and optional refresh."""
import argparse
import json
from pathlib import Path

import pandas as pd

from geo import district
from study import PROFILE

DATA = Path(__file__).resolve().parent / "data"
KEY = ["id", *PROFILE]
PIN = ["lat", "lon"]
FIELDS = [*KEY, *PIN]
REFERENCE = "geo_reference.csv"
CITY_DEFAULT = (41.309, 69.257)


def read_csv(path):
    return pd.read_csv(path, encoding="utf-8-sig", dtype={"id": "string"})


def normalize(data):
    data = data.copy()
    for column in ("id", "district"):
        data[column] = data[column].astype("string").str.strip().replace("", pd.NA)
    for column in [*PROFILE[1:], *(column for column in PIN if column in data)]:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data["area"] = data["area"].round(2)
    if all(column in data for column in PIN):
        data[PIN] = data[PIN].round(3)
    return data


def with_pins(data):
    return data.loc[
        data.id.notna() & data.lat.between(-90, 90) & data.lon.between(-180, 180)
    ].copy()


def export_reference(model, sample, points, original, destination):
    verified = read_csv(model).merge(
        read_csv(sample), on="sample_id", validate="one_to_one"
    )
    sources = [
        (verified, "v7_sample"),
        (pd.read_json(points, lines=True, dtype={"id": "string"}), "v5_pages"),
        (read_csv(original), "initial_olx"),
    ]
    prepared = []
    for raw, name in sources:
        data = with_pins(normalize(raw[FIELDS]))
        data["evidence"] = name
        prepared.append(data.drop_duplicates())
    pd.concat(prepared, ignore_index=True).to_csv(
        destination, index=False, encoding="utf-8-sig"
    )


def rebuild(data_dir, output_dir):
    reference = read_csv(data_dir / "refresh" / REFERENCE)
    latest_path = data_dir / "refresh" / "olx.csv"
    latest = normalize(read_csv(latest_path)) if latest_path.exists() else None
    refresh = (
        with_pins(latest[FIELDS]).assign(evidence="refresh")
        if latest is not None and all(column in latest for column in PIN)
        else reference.iloc[0:0]
    )
    archive = with_pins(normalize(reference))
    pool = pd.concat([archive, refresh], ignore_index=True) if len(refresh) else archive
    observations = pool.drop_duplicates(FIELDS)

    # Pagination and snapshots can repeat the same listing. A rounded cell
    # shared by distinct listing IDs is rejected even if only one ID is modeled.
    pin_ids = observations[["id", *PIN]].drop_duplicates()
    repeated = pin_ids.loc[pin_ids.duplicated(PIN, keep=False), PIN].drop_duplicates()
    repeat_set = set(repeated.itertuples(index=False, name=None)) | {CITY_DEFAULT}
    search = observations.dropna(subset=KEY)
    model = normalize(read_csv(data_dir / "OLX.csv"))[["sample_id", *KEY]].dropna(subset=KEY)
    matched = search.merge(model, on=KEY, validate="many_to_one")
    allowed = [pin not in repeat_set for pin in matched[PIN].itertuples(index=False, name=None)]
    unique = matched.loc[allowed]
    bounds = json.loads((data_dir / "districts.json").read_text(encoding="utf-8"))
    in_district = [
        district(row.lat, row.lon, bounds) == row.district for row in unique.itertuples()
    ]
    located = unique.loc[in_district]
    unambiguous = located.loc[~located.duplicated(KEY, keep=False)]
    result = unambiguous.sort_values("sample_id").drop_duplicates(PROFILE)

    evidence_by_row = pool.merge(result[FIELDS], on=FIELDS, validate="many_to_one")
    previously_observed = evidence_by_row.loc[evidence_by_row.evidence.ne("refresh"), KEY]
    audit = {
        "reference_rows": len(reference),
        "refresh_rows_with_pins": len(refresh),
        "distinct_observations": len(observations),
        "repeated_or_default_cells": len(repeat_set),
        "matched": len(matched),
        "unique_pin": len(unique),
        "district_ok": len(located),
        "unambiguous": len(unambiguous),
        "final": len(result),
        "new_pins_from_refresh": len(result) - len(previously_observed.drop_duplicates()),
        "counts_by_district": {
            name: int(result.district.eq(name).sum()) for name in bounds
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    result[["sample_id", *PIN]].to_csv(
        output_dir / "geo_sample.csv", index=False, encoding="utf-8-sig", float_format="%.3f"
    )
    summary = json.dumps(audit, ensure_ascii=False, separators=(",", ":"))
    (output_dir / "geo_audit.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument(
        "--export-reference", nargs=4, type=Path,
        metavar=("V7_OLX", "V7_GEO_SAMPLE", "V5_PINS_JSONL", "INITIAL_OLX"),
        help="recreate the bundled reference from the archived inputs and exit",
    )
    args = parser.parse_args()
    if args.export_reference:
        path = args.data_dir / "refresh" / REFERENCE
        path.parent.mkdir(parents=True, exist_ok=True)
        export_reference(*args.export_reference, destination=path)
    else:
        rebuild(args.data_dir, args.output_dir or args.data_dir)


if __name__ == "__main__":
    main()
