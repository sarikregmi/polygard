# Clinical validation status

**Status: incomplete.** Automated tests validate software behavior only. They
do not establish clinical accuracy, safety, or readiness for patient care.

`clinical_validation_cases.json` is a versioned set of fictional scenarios for
independent pharmacist or physician review. Every expected finding is
intentionally unset. Do not treat pending labels as negative results or fill
them with model-generated answers. Reviewers should adjudicate every eligible
current-medication pair, record the review date and a non-identifying reviewer
code, and document disagreements and evidence sources.

After review, add `expert_review` metadata and complete
`expert_expected_interaction_pairs` and `system_reported_interaction_pairs`
for each case. Use unordered pairs of active-ingredient names. The evaluator
`python evaluation/clinical_validation.py` reports pair-level precision,
recall, false-negative rate, and confusion counts. Pending cases are excluded
from metrics; any pending cases keep the overall status incomplete. A scored
test set is not clinical certification.

For reproducibility, record the application revision, DDInter snapshot/version,
retrieval source and retrieval date, normalization results, and the exact
system output reviewed. The current local DDInter data is licensed
CC BY-NC-SA 4.0; review its terms before sharing evaluation data or derived
outputs.

## Known patient-context limitations

- Allergy matching is an exact normalized text comparison. It does not infer
  cross-reactivity or validate the reported reaction.
- Age, weight, kidney/liver values, conditions, pregnancy, and breastfeeding
  are surfaced as context only; the prototype has no validated rules for
  interpreting them or adjusting treatment.
- Dose and frequency details are checked for presence only. FDA label dosage
  sections are surfaced separately as reference material when retrieved, but
  are not compared with patient regimens. There are no medication-specific
  dose-range, maximum-dose, or frequency checks.
- Missing laboratory information does not mean a test is clinically required;
  relevance must be decided by a qualified professional.
- DDInter pair listings are dataset findings, not patient-specific diagnoses.
  An unlisted pair does not establish that no interaction exists.

## Demonstration integration status

The current `front_end/patient.js` uses fictional in-page demo records. It is
not wired to `back_end/app.py` or `ai_hop/app.py`; the clinical-analysis
workflow is exercised through Python application tests and the offline review
packet generator only. Do not enter real patient information in the static
demo. Connecting the UI requires an authenticated, privacy-reviewed API
integration; the existing demonstration page is not that integration.
