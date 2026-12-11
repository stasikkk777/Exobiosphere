import csv
import io
import json
import unittest
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
from unittest.mock import patch

from scheduler import Resources, Scenario
from web import MAX_LIMIT, create_server


class WebConfigTest(unittest.TestCase):
    def test_oversized_preset_has_a_startup_error(self):
        scenario = Scenario("Oversized", "demo", Resources(6, 60, MAX_LIMIT + 1, 120))
        with patch("web.load_inputs", return_value=({}, [scenario])):
            with self.assertRaisesRegex(ValueError, "Oversized.*duration_min"):
                with create_server(port=0):
                    pass


class WebTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(port=0)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def get(self, path):
        with urlopen(self.base + path, timeout=5) as response:
            return response.read().decode("utf-8")

    def test_frontend_and_all_saved_presets(self):
        self.assertIn("Orbital assay scheduler", self.get("/"))
        presets = json.loads(self.get("/api/scenarios"))["scenarios"]
        self.assertEqual([preset["name"] for preset in presets],
                         ["Demo", "Nominal", "Low energy", "Short window", "Low power"])
        with Path(__file__).with_name("results.csv").open(newline="") as file:
            saved = list(csv.DictReader(file))
        for preset in presets:
            with self.subTest(scenario=preset["name"]):
                query = urlencode({"scenario": preset["name"]})
                response = json.loads(self.get(f"/api/compare?{query}"))
                self.assertEqual(response["budget"], preset["budget"])
                expected = [row for row in saved if row["scenario"] == preset["name"]]
                for key, row in zip(("first_come", "exact"), expected):
                    self.assertEqual(response[key]["selected_ids"], row["selected_ids"].split())
                    self.assertEqual(response[key]["used"]["peak_w"], int(row["used_peak_w"]))
                export = self.get(f"/api/compare.csv?{query}")
                self.assertEqual(list(csv.DictReader(io.StringIO(export))), expected)

    def test_custom_limits_and_bad_requests(self):
        comparison = json.loads(self.get("/api/compare?scenario=Demo&mass_kg=0"))
        self.assertEqual(comparison["budget"]["mass_kg"], 0)
        self.assertEqual(comparison["first_come"]["selected_ids"], [])
        self.assertEqual(comparison["exact"]["selected_ids"], [])
        self.assertEqual(len(comparison["assays"]), 4)

        for query in ("scenario=Missing", "scenario=Demo&peak_w=-1",
                      "scenario=Demo&energy_wh=1.5", "scenario=Demo&mass_kg=1&mass_kg=2"):
            with self.subTest(query=query), self.assertRaises(HTTPError) as error:
                self.get(f"/api/compare?{query}")
            self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
