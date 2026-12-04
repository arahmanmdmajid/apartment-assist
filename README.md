# Apartment Assist

Screen rental listings on a map. A static page and a small Python API: no packages, no build step.

## Run

    python -m http.server -d public 8000

Open http://localhost:8000. Run this way, saved items stay in that browser.

## Deploy on Vercel

1. Import the repo with the framework preset "Other" and the default root directory.
2. Add an Upstash Redis store to the project (Storage tab). It sets the store's URL and token.
3. Add the environment variable `APP_PASSWORD` (12 characters or more).
4. To have an AI model read pasted ads, add `GROQ_API_KEY` (a free key from console.groq.com/keys).
5. Redeploy.

The saved list is then the same on every device that has the password.

When a listing uses a district name the map does not have, its card lets you choose the district it is
part of. The choice is saved with your list and used for later listings.

A mobile number in a listing gets "Call" and "WhatsApp" buttons. WhatsApp opens with a short message
about that listing, which you send yourself.

To keep a place of your own on the map, click the spot and choose "Save this place". It is saved with
your list. Tap its marker for its name, drive times or to remove it.

"My location" shows where you are and whether it is inside the boundary, so you can save a flat or a
place on the spot. Your location is read only when you press it.

The cross on the route box takes the route off the map. The full map button, top right, also hides the
panel; press it again to bring the panel back.

Under Add flat, the listing link field takes a link or a whole share message, and "Fill from text" reads
district, rent and rooms from the pasted ad text. The linked site is not opened or read.

## AI reading

Each pasted ad is sent to Groq with phone numbers removed, and comes back with an English translation
shown on the screened card and in the list, with the original one click away. Without a key, past the free limits, or on any
error, built-in rules read the ad instead and the card says so.

## Rebuild the map data

    python tools/download.py
    python tools/build_data.py

## Test

    python -m unittest discover -s tests

## Data

Roads, districts and parks (c) OpenStreetMap contributors, ODbL. The boundary is approximate and not official.
Drive times are estimates without live traffic. Map tiles: Esri.
