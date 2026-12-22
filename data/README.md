# Карта данных

В версии 10 все таблицы и параметры модели v8 сохранены без переобучения. Не удаляй похожие названия только потому, что они похожи: они представляют разные этапы.

| Роль | Файлы |
|---|---|
| Исторические входы | olx_original.csv, olx_new_raw.csv, olx_collection.csv, additional.csv, sources.csv, exclusions.csv |
| Снимки нового сбора, доказательства и журналы страниц | refresh/olx_raw.csv, refresh/olx_evidence.csv, refresh/olx_pages.csv, refresh/qayoda.csv, refresh/qayoda_pages.csv, refresh/uytoping_raw.csv, refresh/uytoping_pages.csv |
| Независимые геовходы | districts.json, poi.csv, atlas.json.gz, refresh/geo_reference.csv |
| Замороженная модель (не переобучается) | refresh/uytoping_v7.json |
| Результат сверки районов | refresh/olx.csv, refresh/uytoping.csv, refresh/district_audit.csv |
| Чистые наборы и покрытие | OLX.csv, UYTOPING.csv, QAYODA.csv, MIXED.csv, coverage.csv, fold_counts.csv, listings.json |
| Обучение и оценка | models.json, report.json, metrics.csv, predictions.csv, details.json, details_OLX.csv, details_MIXED.csv |
| Геопривязка, обучение и аудит | geo_sample.csv, geo_predictions.csv, geo.json, geo_audit.json |

Схема обновления находится в README.md. Точные заголовки для обновления бери из соответствующих файлов refresh. CSV в этой папке являются снимками, а не доказательством активной публикации. Новые разрешённые записи для Uytoping используются только для поиска аналогов и оценки качества. Не удаляй исходные таблицы, пока необходима воспроизводимость.
