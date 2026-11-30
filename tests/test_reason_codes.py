from __future__ import annotations

import unittest
from pathlib import Path

import pandas as pd

from credit_risk.data import CATEGORICAL_FEATURES, NUMERIC_FEATURES

ROOT = Path(__file__).resolve().parents[1]


class CommittedReasonCodeTests(unittest.TestCase):
    """The committed out-of-time reason codes describe each applicant's own data."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.reasons = pd.read_csv(ROOT / "artifacts/explanations/oot_local_reason_codes.csv.gz")
        cls.scored = pd.read_csv(ROOT / "artifacts/data/scored_loan_applications.csv.gz").set_index(
            "application_id"
        )

    def test_categorical_reasons_cite_the_applicants_value(self) -> None:
        categorical = self.reasons[self.reasons["feature"].str.contains(" = ", regex=False)]
        self.assertFalse(categorical.empty)
        parts = categorical["feature"].str.split(" = ", n=1, expand=True)
        self.assertTrue(parts[0].isin(CATEGORICAL_FEATURES).all())
        actual = [
            str(self.scored.at[application, field])
            for application, field in zip(categorical["application_id"], parts[0], strict=True)
        ]
        mismatched = categorical.loc[parts[1].to_numpy() != pd.Series(actual).to_numpy()]
        self.assertTrue(mismatched.empty, mismatched.head().to_string())

    def test_each_field_appears_once_per_application(self) -> None:
        fields = self.reasons["feature"].str.split(" = ", n=1).str[0]
        self.assertTrue(fields.isin(NUMERIC_FEATURES + CATEGORICAL_FEATURES).all())
        duplicated = self.reasons.assign(field=fields).duplicated(["application_id", "field"])
        self.assertFalse(duplicated.any())
        self.assertTrue(self.reasons.groupby("application_id").size().eq(4).all())


if __name__ == "__main__":
    unittest.main()
