from __future__ import annotations

import unittest
from pathlib import Path

import pandas as pd

from credit_risk.service import ScoringService

ROOT = Path(__file__).resolve().parents[1]


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.service = ScoringService.load(ROOT)
        sample = pd.read_csv(ROOT / "data/samples/loan_applications_sample.csv").iloc[0]
        cls.application = {
            feature: sample[feature] for feature in cls.service.model.feature_names_in_
        }

    def test_score_contract(self) -> None:
        output = self.service.score(self.application, "test-request")
        self.assertEqual(output["request_id"], "test-request")
        self.assertGreaterEqual(output["probability_of_default_12m"], 0)
        self.assertLessEqual(output["probability_of_default_12m"], 1)
        self.assertEqual(len(output["reason_codes"]), 4)
        self.assertIn("Decision support only", output["scope_notice"])

    def test_reason_codes_name_the_applicants_own_categories(self) -> None:
        # One-hot columns used to be ranked separately, so an unverified applicant could
        # be told "income_verified = Verified" raised their risk.
        sample = pd.read_csv(ROOT / "data/samples/loan_applications_sample.csv")
        categorical = ["channel", "region", "employment_type", "housing_status", "purpose"]
        for _, row in sample.head(40).iterrows():
            application = {f: row[f] for f in self.service.model.feature_names_in_}
            for flag in ("Verified", "Unverified"):
                application["income_verified"] = flag
                output = self.service.score(application)
                features = [reason["feature"] for reason in output["reason_codes"]]
                self.assertEqual(len(features), len(set(features)))
                for feature in features:
                    if " = " in feature:
                        name, value = feature.split(" = ", 1)
                        self.assertIn(name, [*categorical, "income_verified"])
                        self.assertEqual(value, str(application[name]), output["reason_codes"])

    def test_reason_contributions_stay_additive(self) -> None:
        output = self.service.score(self.application)
        frame = pd.DataFrame([self.application])
        transformed = self.service.model.named_steps["preprocess"].transform(frame)[0]
        coefficients = self.service.model.named_steps["classifier"].coef_[0]
        total = float(
            ((transformed - self.service.shap_state["background_mean"]) * coefficients).sum()
        )
        from credit_risk.explainability import group_by_input_feature

        _, grouped = group_by_input_feature(
            self.service.shap_state["feature_names"],
            (transformed - self.service.shap_state["background_mean"]) * coefficients,
        )
        self.assertAlmostEqual(float(grouped.sum()), total, places=10)
        self.assertEqual(grouped.shape[1], len(self.service.model.feature_names_in_))
        self.assertTrue(
            all(r["direction"] in {"RISK_UP", "RISK_DOWN"} for r in output["reason_codes"])
        )

    def test_protected_attributes_are_not_required(self) -> None:
        self.assertNotIn("gender", self.application)
        self.assertNotIn("age_band", self.application)


if __name__ == "__main__":
    unittest.main()
