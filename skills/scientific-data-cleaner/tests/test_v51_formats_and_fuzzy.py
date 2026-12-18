"""v5.1.0 tests for scientific-data-cleaner: stdlib .xlsx & read-only SQLite ingestion, Excel serial dates, and advisory fuzzy near-duplicate detection."""

from __future__ import annotations

import csv
import json
import pathlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
ENGINE = SKILL_DIR / "scripts" / "clean_engine.py"


def _make_minimal_xlsx(path: pathlib.Path) -> None:
    """Create a valid minimal OOXML .xlsx file with shared strings, long ID, Excel serial date, and measurement."""
    wb = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Assay" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    ss = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="7" uniqueCount="7">'
        '<si><t>sample_id</t></si>'
        '<si><t>obs_date</t></si>'
        '<si><t>power_mw</t></si>'
        '<si><t>CATALYST_ALPHA</t></si>'
        '<si><t>CATALIST_ALPHA</t></si>'
        '<si><t>0 mW</t></si>'
        '<si><t>12.5 mW</t></si>'
        '</sst>'
    )
    sheet1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
        '<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2"><v>45292</v></c><c r="C2" t="s"><v>5</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3"><v>45293</v></c><c r="C3" t="s"><v>6</v></c></row>'
        '</sheetData></worksheet>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/sharedStrings.xml", ss)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)


class TestV51CleanerFormatsAndFuzzy(unittest.TestCase):
    def test_xlsx_sqlite_excel_serial_date_and_fuzzy_near_dup_advisory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            inp = root / "in"
            work = root / "work"
            out = root / "out"
            inp.mkdir()

            _make_minimal_xlsx(inp / "lab_assay.xlsx")
            con = sqlite3.connect(inp / "records.sqlite")
            con.execute("CREATE TABLE runs (run_id TEXT, yield_pct TEXT)")
            con.executemany("INSERT INTO runs VALUES (?, ?)", [("RUN-01", "85.2"), ("RUN-02", "-999")])
            con.commit()
            con.close()

            (inp / "case.json").write_text(
                json.dumps({"case_id": "V51-CLEAN-MULTI", "output_contract": {"required_files": ["result.json"]}}),
                encoding="utf-8",
            )
            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"),
                 "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)

            m_index = json.loads((work / "material-index.json").read_text(encoding="utf-8"))
            self.assertEqual(m_index["tables_count"], 2)
            self.assertEqual(m_index["unreadable_count"], 0)
            xlsx_tbl = next(t for t in m_index["tables"] if t["table_rel"] == "lab_assay.xlsx")
            self.assertEqual(xlsx_tbl["sheet_name"], "Assay")
            # Fuzzy near-duplicate CATALYST_ALPHA vs CATALIST_ALPHA surfaced as advisory
            self.assertTrue(len(xlsx_tbl["fuzzy_duplicate_candidates"]) >= 1)

            spec = {
                "case_id": "V51-CLEAN-MULTI",
                "status": "answered",
                "scope_boundary": "Local snapshot cleaning only.",
                "executive_summary": "Cleaned xlsx Assay sheet and SQLite runs table.",
                "table_rules": [
                    {
                        "table_rel": "lab_assay.xlsx",
                        "sheet_name": "Assay",
                        "output_name": "lab_assay_cleaned.csv",
                        "primary_key_columns": ["sample_id"],
                        "dedup_policy": {"enabled": False},
                        "column_rules": [
                            {"column": "sample_id", "role": "identifier_or_text", "rule_id": "ID-1"},
                            {"column": "obs_date", "role": "date", "rule_id": "DATE-1"},
                            {"column": "power_mw", "role": "numeric_metric", "preserve_true_zero": True, "target_unit": "W", "unit_conversions": {"mW": "0.001", "W": 1}, "rule_id": "MET-1"},
                        ],
                    },
                    {
                        "table_rel": "records.sqlite",
                        "table_name": "runs",
                        "output_name": "runs_cleaned.csv",
                        "primary_key_columns": ["run_id"],
                        "dedup_policy": {"enabled": False},
                        "column_rules": [
                            {"column": "run_id", "role": "identifier_or_text", "rule_id": "ID-2"},
                            {"column": "yield_pct", "role": "numeric_metric", "sentinel_values": ["-999"], "rule_id": "MET-2"},
                        ],
                    },
                ],
                "exceptions": [],
                "uncertainties": [],
                "contract_fields": {},
            }
            sp = work / "clean-spec.json"
            sp.write_text(json.dumps(spec, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp),
                 "--case", str(inp / "case.json"), "--input", str(inp),
                 "--index", str(work / "material-index.json"), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)

            # Verify Excel serial dates 45292 -> 2024-01-01, 45293 -> 2024-01-02 and true zero 0 mW preserved!
            with (out / "cleaned" / "lab_assay_cleaned.csv").open(encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual([r["obs_date"] for r in rows], ["2024-01-01", "2024-01-02"])
            self.assertEqual(rows[0]["power_mw"], "0")
            self.assertEqual(rows[1]["power_mw"], "0.0125")

            # Verify SQLite -999 tagged as invalid_sentinel and 85.2 preserved
            with (out / "cleaned" / "runs_cleaned.csv").open(encoding="utf-8") as fh:
                srows = list(csv.DictReader(fh))
            self.assertEqual(srows[0]["yield_pct"], "85.2")
            self.assertEqual(srows[1]["yield_pct"], "")
            self.assertEqual(srows[1]["yield_pct_status"], "invalid_sentinel")


if __name__ == "__main__":
    unittest.main()
