"""The static site and the map data builder."""
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))


class Site(unittest.TestCase):
    def test_page_loads_the_map_data(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="map-data.js"></script>', page)
        self.assertNotIn("__DATA__", page)
        self.assertIn("<title>Apartment Assist</title>", page)
        self.assertNotIn("fetch('data'", page, "the local server is not part of the static site")
        self.assertIn("fetch('api/data'", page)
        self.assertIn("fetch('api/parse'", page)
        self.assertIn("'Show original'", page)
        self.assertIn('<input type="password"', page)

    def test_destinations_have_their_own_icons(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function destination(", page)
        self.assertIn("destination([24.4672, 39.6111], GREEN_DOME,", page)
        self.assertNotIn("L.circleMarker([24.", page)

    def test_map_data_has_what_the_page_reads(self):
        text = (ROOT / "public" / "map-data.js").read_text(encoding="utf-8")
        data = json.loads(re.fullmatch(r"const DATA = (.*);\n", text, re.S).group(1))
        self.assertEqual(set(data), {"haram", "parks", "pts", "next", "nodes", "districts", "shapes"})
        self.assertGreater(len(data["districts"]), 100)

    def test_districts_known_by_another_name(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("task: 'district'", page, "the AI is not asked to guess a district")
        self.assertIn("function dropGuesses(", page)
        aliases = re.search(r"const ALIAS = \{(.*?)\};", page)
        self.assertIsNotNone(aliases)
        pairs = dict(re.findall(r"'([^']+)': '([^']+)'", aliases.group(1)))
        self.assertEqual(pairs["البدراني"], "وادي مذينب")
        text = (ROOT / "public" / "map-data.js").read_text(encoding="utf-8")
        listed = {d["ar"] for d in json.loads(text[len("const DATA = "):-2])["districts"]}
        self.assertLessEqual(set(pairs.values()), listed)

    def test_district_names_can_be_set_by_the_user(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("This name is part of...", page)
        self.assertIn("'Forget'", page)
        self.assertIn("ads: saved, names", page, "kept with the synced list")

    def test_a_list_item_jumps_to_its_place(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("map.setView(place", page)

    def test_a_listing_number_can_be_called_or_messaged(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function mobiles(", page)
        self.assertIn("'tel:+'", page)
        self.assertIn("'https://wa.me/'", page)

    def test_list_flats_are_in_the_district_hotspots(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function spotItems(", page)
        self.assertIn("spotItems(saved, flats)", page)

    def test_a_screened_card_shows_the_ad_in_english(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("adText(el(card, 'div'), key)", page)

    def test_monthly_needs_the_ad_to_say_so(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("const isMonthly = ", page)
        self.assertIn("'instalments are not monthly rent'", page)

    def test_a_short_rent_means_thousands(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("const thousands = ", page)
        self.assertIn("form.rent.onchange", page)

    def test_short_rents_already_saved_are_corrected(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("x.rent = thousands(x.rent)", page)

    def test_own_places_can_be_pinned(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("'Save this place'", page)
        self.assertIn("function drawPlaces(", page)
        self.assertNotIn("permanent: true", page, "a place name shows only when its marker is tapped")
        self.assertIn("ads: saved, names, places", page, "kept with the synced list")

    def test_my_location_can_be_shown_and_saved(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("'My location'", page)
        self.assertIn("L.control({ position: 'bottomright' })", page, "where map apps keep it")
        self.assertIn("CROSSHAIR", page)
        self.assertIn("navigator.geolocation.getCurrentPosition(", page)
        self.assertNotIn("watchPosition", page, "read only when asked, never tracked")
        self.assertIn("'OUTSIDE the boundary'", page)

    def test_route_can_be_cleared_and_the_panel_hidden(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function clearRoute()", page)
        self.assertIn("'Clear route'", page)
        self.assertIn("function setFull(", page)
        self.assertIn("body.map-only aside{display:none}", page)

    def test_a_listing_link_and_its_text_fill_the_flat(self):
        page = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function linkIn(", page)
        self.assertIn('name="link" type="text" inputmode="url"', page, "a share message is not a URL")
        self.assertIn(">Fill from text</button>", page)
        self.assertNotIn("fetch(form.link", page, "the listing site is never read")

    def test_geometry_helpers(self):
        import build_data
        square = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
        self.assertTrue(build_data.inside((0.5, 0.5), square))
        self.assertFalse(build_data.inside((1.5, 0.5), square))
        graph = {1: [(2, 5), (3, 1)], 3: [(2, 1)]}
        self.assertEqual(build_data.tree(graph, {1: 0}), ({1: 0, 2: 2, 3: 1}, {2: 3, 3: 1}))


if __name__ == "__main__":
    unittest.main()
