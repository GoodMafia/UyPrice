"""Reconcile refreshed district labels using coordinates and listing URL slugs."""

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urlsplit


DATA = Path(__file__).resolve().parent / "data"
SERGELI = "Сергелийский район"
YANGIHAET = "Янгихаётский район"
MIN_BORDER_M = 100
YANGI = r"(?:yangi-?(?:h|kh|x)(?:ae+|ayo|aio|ao|o)t|янги-?ха(?:е|ё|йо)т)"
DISTRICT_TERM = r"(?:r-n|rn|rayon(?:a|e)?|raion(?:a|e)?|tuman(?:i|ida|idagi)?|district|р-н|район(?:а|е)?|туман(?:и|ида)?)"
YANGI_DISTRICT = re.compile(
    rf"(?:^|-)(?:{YANGI}-{DISTRICT_TERM}|{DISTRICT_TERM}-{YANGI}|"
    rf"{YANGI}(?:skiy|skij|skii|ский))(?=-|$)"
)
YANGI_NAME = re.compile(rf"(?:^|-){YANGI}(?=-|$)")
SPUTNIK = re.compile(
    r"(?:^|-)(?:sputnik|спутник)(?:-massiv|-массив)?-?"
    r"(?:ts-?|ц-?)?(1[0-7]|[1-9])(?:[abаб])?(?=-|$)"
    r"(?!-(?:etaj|etazh|qavat|kavat|этаж|қават)\w*(?=-|$))"
)
DUSTLIK = re.compile(r"(?:^|-)(?:d(?:u|o['‘’]?)?stlik|д[уўо]стлик)-?2(?=-|$)")
METRO_OR_COMPLEX = re.compile(
    r"(?:^|-)(?:metro\w*|метро\w*|metropoliten\w*|bekat\w*|бекат\w*|"
    r"stants\w*|stanc\w*|станци\w*|station\w*|chin[oa]r|чин[оа]р|"
    r"qipchoq|kipchak|қипчоқ|кипчак|turon|турон|zhk\w*|жк\w*|"
    r"zhil(?:oy|oy-)?(?:kompleks|complex)|жилой-комплекс|residential-complex)(?=-|$)"
)
AUDIT_FIELDS = [
    "changed", "reason", "url", "source", "id", "rooms", "lat", "lon",
    "reported_district", "district", "border_m", "district_evidence",
]


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames or []
        missing = set(required) - set(fields)
        if missing:
            raise ValueError(f"{path}: missing columns {', '.join(sorted(missing))}")
        return fields, list(reader)


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def coordinates(row):
    try:
        lat, lon = float(row["lat"]), float(row["lon"])
    except (TypeError, ValueError):
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return round(lat, 3), round(lon, 3)
    return None


def point_ids(rows):
    ids = defaultdict(set)
    for row in rows:
        point = coordinates(row)
        if point is not None:
            ids[point].add((row["id"] or "").strip())
    return ids


def district_text(url, source, listing_id):
    try:
        path = urlsplit(url or "").path.rstrip("/")
    except ValueError:
        return ""
    slug = unquote(path.rsplit("/", 1)[-1]).casefold()
    if source == "OLX":
        slug = re.sub(r"-id[a-z0-9]+(?:\.html)?$", "", slug)
    elif listing_id.startswith("lst_"):
        slug = slug.removesuffix("-" + listing_id.removeprefix("lst_"))
    slug = re.sub(r"[^\w‘’']+|_+", "-", slug)
    if YANGI_DISTRICT.search(slug):
        return "url_yangihaet_district"
    sputnik = SPUTNIK.search(slug)
    if sputnik:
        return f"url_sputnik_{sputnik[1]}"
    if DUSTLIK.search(slug):
        return "url_dustlik_2"
    if YANGI_NAME.search(slug) and not METRO_OR_COMPLEX.search(slug):
        return "url_yangihaet_name"
    return ""


def project(lon, lat):
    return lon * 83_500, lat * 111_200


def boundaries(path):
    parts = json.loads(path.read_text(encoding="utf-8"))[YANGIHAET]["parts"]
    rings = [[project(lon, lat) for lon, lat in part] for part in parts]
    return [list(zip(ring, ring[1:] + ring[:1])) for ring in rings]


def geometry(point, rings):
    lat, lon = point
    x, y = project(lon, lat)
    inside = False
    border_m = math.inf
    for ring in rings:
        in_ring = False
        for (ax, ay), (bx, by) in ring:
            dx, dy = bx - ax, by - ay
            if (ay > y) != (by > y) and x < ax + dx * (y - ay) / dy:
                in_ring = not in_ring
            length_squared = dx * dx + dy * dy
            if length_squared:
                offset = ((x - ax) * dx + (y - ay) * dy) / length_squared
                offset = max(0, min(1, offset))
                border_m = min(border_m, math.hypot(x - ax - offset * dx, y - ay - offset * dy))
        inside = inside or in_ring
    return inside, border_m


def reconcile_rows(rows, source, rings, reference_ids):
    ids = point_ids(rows)
    audit = []
    for row in rows:
        row["reported_district"] = row["district"]
        row["district_evidence"] = ""
        listing_id = (row["id"] or "").strip()
        text = district_text(row["url"], source, listing_id)
        reported = (row["district"] or "").strip()
        if reported != SERGELI and not (source == "OLX" and reported != YANGIHAET and text):
            continue
        point = coordinates(row)
        border_m = ""
        reasons = []
        if not listing_id:
            reasons.append("missing_id")
        if point is None:
            reasons.append("missing_or_invalid_coordinates")
        else:
            if ids[point] - {listing_id}:
                reasons.append("shared_source_coordinates")
            if reference_ids.get(point, set()) - {listing_id}:
                reasons.append("shared_reference_coordinates")
            inside, distance = geometry(point, rings)
            border_m = f"{distance:.1f}"
            if not inside:
                reasons.append("outside_yangihaet")
            elif distance < MIN_BORDER_M:
                reasons.append("within_100m_of_boundary")
        if not text:
            reasons.append("insufficient_url_evidence")

        # A published district plus a separately verified mahalla identifies
        # the district even if the platform substituted an area-wide pin.
        # Such a pin is never accepted for the geographic regression.
        verified_address = (
            source == "OLX" and listing_id == "66963176"
            and "yangihayot-tumani-olchazor-mfyda-" in row["url"]
            and text == "url_yangihaet_district"
        )
        if verified_address:
            row["district"] = YANGIHAET
            row["district_evidence"] = "ad_address+city_directory_olchazor_p132"
        elif not reasons:
            row["district"] = YANGIHAET
            row["district_evidence"] = f"{text}+unique_pin_in_polygon_100m"
        elif source == "OLX" and (text == "url_yangihaet_district" or
                                     (reported != SERGELI and text)):
            row["district_evidence"] = "unresolved_district_conflict"
            reasons.insert(0, "exclude_from_model")
        audit.append({
            **{field: row[field] for field in ("url", "id", "rooms", "lat", "lon", "reported_district", "district")},
            "changed": "yes" if row["district"] != reported else "no",
            "reason": ("verified_mahalla_ignore_pin|" if verified_address else "") +
                      ("|".join(reasons) if reasons else "confirmed"),
            "source": source,
            "border_m": border_m,
            "district_evidence": row["district_evidence"] or text,
        })
    return audit


def reconcile(data_dir, output_dir):
    refresh = data_dir / "refresh"
    rings = boundaries(data_dir / "districts.json")
    _, reference = read_csv(refresh / "geo_reference.csv", ("id", "lat", "lon"))
    reference_ids = point_ids(reference)
    outputs = {}
    audit = []
    for source in ("OLX", "Uytoping"):
        name = source.lower()
        fields, rows = read_csv(
            refresh / f"{name}_raw.csv", ("id", "url", "rooms", "lat", "lon", "district")
        )
        audit.extend(reconcile_rows(rows, source, rings, reference_ids if source == "OLX" else {}))
        outputs[name] = (fields + ["reported_district", "district_evidence"], rows)

    output_dir.mkdir(parents=True, exist_ok=True)
    for name, (fields, rows) in outputs.items():
        write_csv(output_dir / f"{name}.csv", fields, rows)
    write_csv(output_dir / "district_audit.csv", AUDIT_FIELDS, audit)
    for source in ("OLX", "Uytoping"):
        checked = [row for row in audit if row["source"] == source]
        print(f"{source}: {sum(row['changed'] == 'yes' for row in checked)}/{len(checked)} corrected")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    parser.add_argument("--output-dir", type=Path, help="output folder (default: DATA_DIR/refresh)")
    args = parser.parse_args()
    reconcile(args.data_dir, args.output_dir or args.data_dir / "refresh")


if __name__ == "__main__":
    main()
