"""Compare district and room coverage with and without the listing refresh."""
import pandas as pd

from study import SOURCES, prepare, write

ROOMS = range(1, 6)


def select_source(data, source):
    if source == "MIXED":
        return data.loc[data.in_mixed]
    return data.loc[data.source.eq(source)]


def counts(data, districts):
    grid = pd.MultiIndex.from_product([districts, ROOMS], names=["district", "rooms"])
    return (
        data.groupby(["district", "rooms"]).size()
        .reindex(grid, fill_value=0)
        .unstack("rooms")
    )


def build_coverage(before, after, districts):
    rows = []
    for source in SOURCES:
        earlier = counts(select_source(before, source), districts)
        current = counts(select_source(after, source), districts)
        for district in districts:
            baseline = earlier.loc[district]
            updated = current.loc[district]
            for rooms in (0, *ROOMS):
                previous_count = int(baseline[rooms] if rooms else baseline.sum())
                current_count = int(updated[rooms] if rooms else updated.sum())
                rows.append({
                    "source": source,
                    "district": district,
                    "rooms": rooms,
                    "before": previous_count,
                    "after": current_count,
                    "delta": current_count - previous_count,
                })
    return pd.DataFrame(rows)


def summary(data, column):
    counts = data.loc[data.rooms.ne(0), column]
    return (
        int(counts.sum()),
        int(counts.eq(0).sum()),
        int(counts.between(1, 9).sum()),
    )


def main():
    before, _ = prepare(include_refresh=False)
    after, stats = prepare()
    coverage = build_coverage(before, after, stats["districts"])
    write(coverage, "coverage.csv")
    print("Источник | Объявления | Пустые ячейки | Ячейки с 1–9 объявлениями")
    for source, data in coverage.groupby("source", sort=False):
        earlier = summary(data, "before")
        current = summary(data, "after")
        print(source, "|", " | ".join(f"{a} → {b}" for a, b in zip(earlier, current)))


if __name__ == "__main__":
    main()
