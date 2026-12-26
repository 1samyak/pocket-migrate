import copy
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from pocket_migrate import InputError, preview, canonical_csv, load_mapping

ROOT = Path(__file__).resolve().parents[1]
MAPPING = json.loads((ROOT/"examples/mapping.json").read_text())
SOURCE = (ROOT/"examples/statement.csv").read_text()


class MigrationTests(unittest.TestCase):
    def mapping(self, **kwargs):
        return {**copy.deepcopy(MAPPING), **kwargs}

    def test_example(self):
        result = preview(SOURCE, MAPPING)
        self.assertEqual((result["accepted_count"], result["replay_count"], result["net_minor"],
                          result["closing_minor"], result["status"]), (3, 1, -40000, 460000, "ok"))

    def test_roundtrip_csv(self):
        first = preview(SOURCE, MAPPING)
        mapping = self.mapping(date_format="%Y-%m-%d", columns={k:k for k in MAPPING["columns"]})
        second = preview(canonical_csv(first), mapping)
        self.assertEqual(second["net_minor"], first["net_minor"])
        self.assertEqual(second["namespace"], first["namespace"])
        self.assertEqual([tuple((r["id"],r["date"],r["description"],r["amount_minor"])) for r in first["transactions"]],
                         [tuple((r["id"],r["date"],r["description"],r["amount_minor"])) for r in second["transactions"]])

    def test_conflict_blocks(self):
        result = preview(SOURCE.replace("T1,01/01/2026,Fictional shop,-250.00\nT1,01/01/2026,Fictional shop,-250.00",
                                        "T1,01/01/2026,Fictional shop,-250.00\nT1,01/01/2026,Fictional shop,-249.00"), MAPPING)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["accepted_count"], 3)
        with self.assertRaises(InputError):
            canonical_csv(result, allow_review=True)

    def test_no_ids_keep_candidates(self):
        source = SOURCE.replace("T1,", ",").replace("T2,", ",")
        result = preview(source, self.mapping(expected_closing="4350.00"))
        self.assertEqual(result["accepted_count"], 4)
        self.assertEqual(result["status"], "review")
        self.assertEqual(sum(i["code"] == "possible_duplicate" for i in result["issues"]), 2)
        with self.assertRaises(InputError):
            canonical_csv(result)
        self.assertEqual(len(list(csv.reader(io.StringIO(canonical_csv(result, allow_review=True))))), 5)

    def test_unmapped(self):
        source = SOURCE.replace("Signed INR\n","Signed INR,Other\n")
        source = "\n".join([source.splitlines()[0]]+[x+",ignored" for x in source.splitlines()[1:]])
        self.assertEqual(preview(source, MAPPING)["unmapped_columns"], ["Other"])

    def test_malformed_header(self):
        for source in ("", "Reference,Reference,Booked,Narration,Signed INR\n", "Reference,Booked\n"):
            with self.subTest(source=source), self.assertRaises(InputError):
                preview(source, MAPPING)

    def test_width_error(self):
        result = preview(SOURCE+"wrong,shape\n", MAPPING)
        self.assertEqual(result["issues"][-1]["code"], "row_width")

    def test_decimal_strict(self):
        for val in ["1e2", "NaN", "1,200", "1.001", " 250", "0", "1_000"]:
            with self.subTest(value=val):
                result = preview(SOURCE.replace("-250.00",val), MAPPING)
                self.assertEqual(result["status"], "error")

    def test_decimal_trailing_zero(self):
        self.assertEqual(preview(SOURCE.replace("-250.00","-250.000"), MAPPING)["status"], "ok")

    def test_date_strict(self):
        for val in ["31/02/2026","1/1/2026","2026-01-01"]:
            self.assertEqual(preview(SOURCE.replace("01/01/2026",val), MAPPING)["status"], "error")

    def test_closing_mismatch(self):
        self.assertEqual(preview(SOURCE, self.mapping(expected_closing="0"))["status"], "error")

    def test_formula_guard(self):
        report = preview(SOURCE.replace("Fictional shop","=SUM(1)"), MAPPING)
        self.assertEqual(report["status"], "ok")
        with self.assertRaises(InputError):
            canonical_csv(report)

    def test_no_id_mapping(self):
        mapping = self.mapping(expected_closing="4350.00")
        mapping["columns"]["id"] = None
        report = preview(SOURCE, mapping)
        self.assertEqual((report["status"],report["accepted_count"]), ("review",4))

    def test_mapping_rejects_duplicate_json(self):
        with self.assertRaises(InputError):
            load_mapping('{"version":1,"version":1}')

    def test_mapping_exact_scale(self):
        for scale in (True, -1, 7, "2"):
            with self.assertRaises(InputError):
                preview(SOURCE, self.mapping(scale=scale))

    def test_csv_quote_failure(self):
        with self.assertRaises(InputError):
            preview(SOURCE + '"unfinished', MAPPING)

    def test_cli_preview(self):
        result = subprocess.run([sys.executable, "-m", "pocket_migrate", "preview",
                          "examples/statement.csv", "--mapping", "examples/mapping.json"],
                          cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)["closing_minor"],460000)

    def test_cli_export(self):
        result = subprocess.run([sys.executable, "-m", "pocket_migrate","export",
                             "examples/statement.csv","--mapping","examples/mapping.json"],
                             cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(result.returncode,0)
        self.assertEqual(json.loads(result.stdout)["reimport_mapping"]["date_format"],"%Y-%m-%d")

    def test_source_balance_limit(self):
        mapping = self.mapping(opening="10000000000000",expected_closing=None)
        result = preview("Reference,Booked,Narration,Signed INR\nA,01/01/2026,Test,1\n",mapping)
        self.assertEqual(result["status"],"error")

if __name__ == "__main__":
    unittest.main()
