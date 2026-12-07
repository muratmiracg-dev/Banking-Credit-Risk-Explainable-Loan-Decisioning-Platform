"""The committed governance PDF must disclose the committed calibration evidence.

The report is built by ``scripts/build_pdf_report.py`` and committed; CI does not rebuild it.
Before this test the report still described the PDs as calibrated and every monitoring month as
clean, although the OOT evidence shows under-prediction (actual-to-expected above 1 with RED
months) and the validation report records finding VAL-09.
"""

from __future__ import annotations

import csv
import json
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/pdf/credit_risk_model_governance_report.pdf"


@pytest.fixture(scope="module")
def executive() -> dict:
    return json.loads((ROOT / "artifacts/metrics/executive_summary.json").read_text())


@pytest.fixture(scope="module")
def pages() -> list[str]:
    return [re.sub(r"\s+", " ", page.extract_text()) for page in PdfReader(REPORT).pages]


def test_executive_summary_reports_pd_under_prediction(executive: dict, pages: list[str]) -> None:
    summary = pages[1]
    ae = executive["oot_actual_to_expected_defaults"]
    assert f"A/E {ae:.2f}" in summary
    assert f"observed {executive['oot_default_rate']:.1%}" in summary
    assert f"predicted {executive['oot_mean_predicted_pd']:.1%}" in summary
    counts = executive["monitoring_months_by_status"]
    assert f"{counts.get('RED', 0)} RED" in summary
    assert "calibrated PDs" not in summary


def test_monitoring_page_shows_calibration_status(executive: dict, pages: list[str]) -> None:
    monitoring = pages[11]
    counts = executive["monitoring_months_by_status"]
    assert f"{executive['oot_actual_to_expected_defaults']:.2f}" in monitoring
    assert f"{counts.get('RED', 0)} RED" in monitoring
    assert f"{counts.get('AMBER', 0)} AMBER" in monitoring
    assert f"{counts.get('GREEN', 0)} GREEN" in monitoring


def test_validation_table_lists_calibration_finding(executive: dict, pages: list[str]) -> None:
    validation = pages[14]
    assert "PD calibration (A/E)" in validation
    assert f"{executive['oot_actual_to_expected_defaults']:.2f}" in validation


SHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
WORKBOOK = ROOT / "reports/workbook/credit_risk_decision_workbench.xlsx"
DECK = ROOT / "reports/presentation/credit_risk_executive_deck.pptx"


def _sheet_cells(part: str) -> dict[str, str]:
    with zipfile.ZipFile(WORKBOOK) as archive:
        root = ElementTree.fromstring(archive.read(part))  # noqa: S314 - committed repo file
    cells = {}
    for cell in root.iter(f"{SHEET_NS}c"):
        value = cell.find(f"{SHEET_NS}v")
        if value is not None and value.text is not None:
            cells[cell.get("r")] = value.text
    return cells


def _sheet_part(name: str) -> str:
    with zipfile.ZipFile(WORKBOOK) as archive:
        book = archive.read("xl/workbook.xml").decode("utf-8")
        rels = archive.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    rel_id = re.search(rf'name="{re.escape(name)}"[^>]*r:id="([^"]+)"', book).group(1)
    target = re.search(rf'<Relationship[^>]*Target="([^"]+)"[^>]*Id="{rel_id}"', rels)
    if target is None:
        target = re.search(rf'<Relationship[^>]*Id="{rel_id}"[^>]*Target="([^"]+)"', rels)
    path = target.group(1)
    return path.lstrip("/") if path.startswith("/") else f"xl/{path}"


def test_workbook_monitoring_alerts_match_results() -> None:
    with (ROOT / "artifacts/monitoring/monthly_monitoring.csv").open(newline="") as stream:
        months = list(csv.DictReader(stream))
    cells = _sheet_cells(_sheet_part("Monthly Monitoring"))
    shown = [(cells[f"A{row}"], cells[f"I{row}"]) for row in range(5, 5 + len(months))]
    assert shown == [(m["monitoring_month"], m["alert_status"]) for m in months]


def test_workbook_summary_matches_results(executive: dict) -> None:
    cells = _sheet_cells(_sheet_part("Executive Summary"))
    assert f"A/E {executive['oot_actual_to_expected_defaults']:.2f}" in cells["B15"]
    dp = executive["fairness_max_demographic_parity_difference"]
    assert cells["B16"] == f"Maximum DP difference {dp:.1%}"


def test_deck_does_not_claim_calibrated_pds() -> None:
    with zipfile.ZipFile(DECK) as archive:
        text = archive.read("ppt/slides/slide2.xml").decode("utf-8")
    assert "calibrated PDs" not in text
