"""Regression checks use an isolated database and never contact a retailer."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine

from app import main
from app.monitor import baseline, compare
from app.sources import MODELS, extract


class FlowTests(TestCase):
    def test_partial_run_and_recovery(self):
        with TemporaryDirectory() as directory:
            engine = create_engine("sqlite:///" + Path(directory, "test.db").as_posix())
            with patch.object(main, "engine", engine), TestClient(main.app) as client:
                initial = client.get("/api/v1/reports/1").content
                offers = baseline()
                offers[7].update(price=None, stock="Unknown", error="Timeout")
                for sample in (offers, baseline()):
                    with patch.object(main, "collect", return_value=sample):
                        response = client.post("/api/v1/runs", headers={"X-Price-Monitor": "local"})
                        self.assertEqual(response.status_code, 202)
                partial = client.get("/api/v1/comparisons?run_id=2").json()
                self.assertEqual(partial["verified"], 14)
                row = partial["rows"][2]
                self.assertIsNone(row["best"])
                self.assertIsNone(row["gap"])
                self.assertEqual(row["offers"][1]["previous"]["price"], 249999)
                self.assertIsNone(row["offers"][1]["change"])
                book = load_workbook(BytesIO(client.get("/api/v1/reports/2").content))
                self.assertIsNone(book.worksheets[0]["G6"].value)
                self.assertEqual(book.worksheets[1].max_row, 18)
                recovered = client.get("/api/v1/comparisons?run_id=3").json()
                self.assertEqual(recovered["rows"][2]["gap"], 25001)
                self.assertEqual(client.get("/api/v1/reports/1").content, initial)

    def test_ties_and_mismatched_edition(self):
        offers = baseline()
        offers[5]["price"] = 179900
        result = compare(offers, {})
        self.assertEqual(result["rows"][0]["winners"], ["GenesisPC", "Meckeys"])
        self.assertEqual(result["rows"][4]["gap"], -25000)
        with self.assertRaises(ValueError):
            extract(0, MODELS[4], [{"id": MODELS[4][1], "title": "R1 Pro 3950 / Black"}])
