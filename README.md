# Apartment Assist

Screen rental listings on a map. A static page: no packages, no build step.

## Run

    python -m http.server -d public 8000

Open http://localhost:8000. Saved items stay in that browser.

## Rebuild the map data

    python tools/download.py
    python tools/build_data.py

## Test

    python -m unittest discover -s tests

## Data

Roads, districts and parks (c) OpenStreetMap contributors, ODbL. The boundary is approximate and not official.
Drive times are estimates without live traffic. Map tiles: Esri.
