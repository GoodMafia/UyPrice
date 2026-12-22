# UyPrice

**Apartment price analysis and estimation for Tashkent, Uzbekistan.**

UyPrice is a Python-based data science project that explores apartment listings from local real-estate platforms and estimates asking prices based on property characteristics. It combines data collection, cleaning, model comparison, geographic analysis, and an interactive web interface.

## What it does

- **Price estimates:** explore estimated apartment asking prices and prediction intervals using selected property characteristics.
- **Comparable listings:** compare a property with similar listings, including nearby properties when geographic data is available.
- **Map view:** explore approximate apartment locations, district-level information, and nearby landmarks.
- **Model analysis:** inspect prediction errors, model comparisons, data coverage, and differences across listing sources.
- **Shareable reports:** generate a compact summary of the estimate and comparable listings.

## Data and methodology

The project uses archived apartment listings from **OLX, Uytoping, and Qayoda**. The combined `MIXED` dataset contains **6,087 records** after the project's cleaning and deduplication process. The repository includes data-processing scripts, saved model parameters, evaluation outputs, and documentation of geographic coverage and limitations.

The project compares multiple modeling approaches and includes a separate geographic experiment. Evaluation details and dataset limitations are documented in [`COVERAGE.md`](COVERAGE.md) and [`GEO_NOTES.md`](GEO_NOTES.md).

**Important:** Predictions describe observed *listing prices*, not verified transaction prices or formal property appraisals. Geographic coordinates are approximate, and archived listings may have changed or disappeared.

## Tech stack

Python, pandas/scikit-learn-based modeling workflows, HTML, CSS, JavaScript, CSV/JSON datasets, and geospatial processing utilities. See [`requirements.txt`](requirements.txt) for the exact Python dependencies.

## Run locally

Requires Python 3.12. From the project root, in PowerShell:

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py build.py
& $py verify.py
```

The build script generates the browser-ready outputs from the source files. See the original project documentation and scripts for the complete data-refresh and model-training workflow. The generated offline HTML build can be opened in a modern browser; the web build should be served through a local HTTP server.

## Repository structure

| Path | Purpose |
| --- | --- |
| `data/` | Archived listings, processed datasets, models, and evaluation outputs |
| `collectors/` | Source-specific data collection scripts |
| `study.py`, `details.py`, `geo.py` | Model experiments and geographic analysis |
| `build.py` | Builds the web and offline interfaces |
| `verify.py` | Checks generated artifacts and model-related outputs |
| `UyPrice_lab.ipynb` | Exploratory / educational notebook |
| `COVERAGE.md`, `GEO_NOTES.md` | Coverage, geographic methods, and limitations |

## Author and My Contribution

**Daniil Makagonov**  
Student interested in Data Science, Machine Learning, and Applied Statistics.

I started UyPrice to investigate whether machine learning could estimate apartment prices in Tashkent using real-world housing listings.

My contributions included:

- **Project concept:** Developed the original idea, defined the project's objectives, and decided which features the application should include.
- **Data collection and analysis:** Collected housing listings from multiple sources, examined the resulting datasets, and investigated inconsistencies in the available information.
- **Model comparison:** Compared different machine learning approaches, examined their predictions, and evaluated which methods produced more reliable results.
- **Testing and validation:** Tested the application, checked prediction outputs, identified unexpected behavior, and guided subsequent improvements.
- **AI-assisted implementation:** Used AI tools to accelerate parts of the implementation, including frontend development, debugging, and routine coding tasks. I remained responsible for the project's direction, data analysis, model comparisons, and evaluation of results.

One of the most important lessons I learned was that a model's predictions are only as useful as the data and evaluation methods behind them. Working with real housing listings made me pay closer attention to data quality, prediction errors, and the limitations of machine learning in practical applications.

## Project context

UyPrice was developed as a hands-on exploration of the full data science workflow: working with imperfect real-world data, evaluating predictive models, and turning the results into a usable interface. The project is intended for learning and exploration, not financial or real-estate decision-making.
