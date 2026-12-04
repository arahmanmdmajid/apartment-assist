# Apartment Assist

Screen rental listings on a map. A static page and a small Python API: no packages, no build step.

## Run

    python -m http.server -d public 8000

Open http://localhost:8000. Run this way, saved items stay in that browser.

## Deploy on Vercel

1. Import the repo with the framework preset "Other" and the default root directory.
2. Add an Upstash Redis store to the project (Storage tab). It sets the store's URL and token.
3. Add the environment variable `APP_PASSWORD` (12 characters or more).
4. Redeploy.

The saved list is then the same on every device that has the password.

## Rebuild the map data

    python tools/download.py
    python tools/build_data.py

## Test

    python -m unittest discover -s tests

## Data

Roads, districts and parks (c) OpenStreetMap contributors, ODbL. The boundary is approximate and not official.
Drive times are estimates without live traffic. Map tiles: Esri.
