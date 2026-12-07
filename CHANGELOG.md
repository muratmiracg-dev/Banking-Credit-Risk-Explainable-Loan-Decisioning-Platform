# Changelog

## Unreleased

### Fixed

- The governance PDF, executive deck and workbook still described the PDs as calibrated after
  the A/E monitoring check (VAL-09) found OOT under-prediction (A/E 1.19; 4 RED, 6 AMBER,
  2 GREEN months): the workbook showed every month GREEN, and its executive summary quoted the
  maximum demographic parity difference as 0.4% instead of 36.7%. The PDF builder now reports
  A/E and the months by status on the executive summary, monitoring page and validation table;
  the deck (slides 2, 5, 9, 16 and 19) and workbook (monthly alerts, calibration and fairness
  findings) are corrected in place because their builders are not runnable in CI.
  `tests/test_governance_report.py` checks all three against `artifacts/`; every check fails
  on the previous files. `pypdf` is pinned in `requirements-dev.txt` for that test.
- Reason codes now describe the applicant's own data. Batch and API explanations ranked every
  one-hot column separately, so a column the applicant does not have (value 0 versus its
  development mean) could become a "risk-up" reason: 19,838 of 48,260 committed out-of-time
  reason codes (9,572 of 12,065 applications) cited a category the applicant did not hold, e.g.
  `income_verified = Verified` for an unverified applicant. Contributions are now summed per
  application field (still exact, additive Linear SHAP) and categorical reasons carry the
  applicant's value; `oot_local_reason_codes.csv.gz` is regenerated. PD, scores, bands and
  recommendations are unchanged.
- Monitoring had no calibration check, so every OOT month was GREEN although the model
  under-predicts defaults in 10 of 12 months (observed 18.8% vs predicted 15.9%,
  actual-to-expected 1.19; up to 1.39 in March 2025), understating expected loss. Monthly
  monitoring now reports expected and observed defaults, the A/E ratio and a binomial z-score,
  and escalates when `|A/E - 1|` reaches 0.10 (AMBER) or 0.20 (RED) with `|z| >= 1.96`. Result:
  4 RED, 6 AMBER, 2 GREEN months. The executive summary adds the OOT mean PD, A/E and the
  month counts by status; the validation report records finding VAL-09.
- A month without both outcomes reported an AUC drop of 0.0 (`max(0.0, nan)`) and a GREEN AUC
  status. The drop is now missing and does not count as "no drop".
- Pinned runtime and development dependencies exactly. The committed model is pickled with
  scikit-learn 1.8.0; unpinned installs (including the Docker image) pulled scikit-learn 1.9,
  which loads the pickle across versions and changes the challenger metrics.
- CI now compares the regenerated CSV/JSON evidence with the committed artifacts
  (`scripts/compare_artifacts.py`) instead of only checking that two reruns agree.

## 1.0.0 - 2026-07-29

### Added

- Deterministic 48,000-application synthetic lending portfolio
- Temporal champion/challenger model development
- Credit score, A-F risk bands and transparent recommendation policy
- Exact additive Linear SHAP explanations and reason codes
- Protected-group fairness and performance diagnostics
- Monthly model monitoring and alert triage
- Recommendation-only FastAPI service
- PostgreSQL, Power BI, Excel, PDF and presentation deliverables
- Docker, Kubernetes, Prometheus and Grafana references
- CI, CodeQL, dependency audit, Trivy and Dependabot
- Complete architecture, validation, governance and operational documentation
