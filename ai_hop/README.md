# Polypharmacy AI Prototype

This Python module validates patient information, optionally extracts it from
a transcript with an LLM, normalizes names through RxNorm, retrieves selected
drug-label sections from DailyMed and openFDA, applies conservative
deterministic checks, and produces a JSON-compatible decision-support report.

This prototype does not diagnose, prescribe, or advise a patient to stop
medication. A qualified healthcare professional must review every result.
It is not clinically validated. Do not use it to make patient-care decisions.

## Setup

The project has its own virtual environment at `ai_hop/.venv`. You do not need
to install Fedora system packages just to run its tests. The `dnf` command is
only relevant on Fedora if Python itself is missing.

From the repository root (`/home/kiras/polygard`), create or activate that
environment and install dependencies:

```bash
cd /home/kiras/polygard/ai_hop
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp -n .env.example .env
```

If the virtual environment already exists, skip `python3 -m venv .venv` and
activate it with `source /home/kiras/polygard/ai_hop/.venv/bin/activate`.
Always `cd` into `ai_hop` before using the shorter `.venv` and `app.py` paths.

Edit `.env` and configure one supported LLM provider:

```dotenv
GOOGLE_API_KEY=your_key
# or
OPENAI_API_KEY=your_key
```

Use fictional/de-identified transcripts only. Transcript extraction is limited
to 20,000 characters and returns an explicit status on missing credentials,
timeouts, malformed JSON, schema errors, or untraceable model output.

The module uses public RxNorm/RxNav, DailyMed, and openFDA endpoints for
terminology and label retrieval. DrugCentral is not currently queried: its
previous implementation only searched an arbitrary first page of structures,
which was not a defensible drug-name lookup. Confirm each source's terms and
usage limits before deployment or data redistribution.

## Test

```bash
cd /home/kiras/polygard/ai_hop
source .venv/bin/activate
python -m pytest -q
python -m compileall -q app.py config.py schemas ai tests
```

The included fictional demo can be run from the project directory:

```bash
cd /home/kiras/polygard/ai_hop
source .venv/bin/activate
python app.py
```

It prints a JSON report. Public medication-data services may be unavailable on
some networks; such failures are treated as unavailable evidence, not as a
negative interaction result.

## Python integration

```python
from app import analyze_patient

patient_data = {
    "transcript": "Fictional patient takes warfarin 5 mg every morning.",
    "age": 72,
    "allergies": ["penicillin"],
    "conditions": ["atrial fibrillation"],
    "medications": [],
    "lab_results": {"INR": "2.5"},
}

report = analyze_patient(patient_data)
```

The result is JSON-compatible and can be serialized with `json.dumps(report)`.
The report explicitly marks `interaction_check_status` as `unavailable`;
individual label text is not treated as proof of a drug-drug interaction.

## Input contract

The top-level dictionary may contain:

- `transcript`: optional free text.
- `medications`: optional structured medication entries.
- `age`: integer from 0 through 120.
- `sex`: optional text.
- `conditions`: list of medical conditions.
- `allergies`: list of recorded allergies.
- `allergy_history_status`: `unknown` by default, or explicitly `none_known`
  / `reported`. An empty allergy list does not assert that there are no allergies.
- `symptoms`: list of symptoms.
- `lab_results`: string-to-string laboratory values.

Unknown top-level fields are rejected. Medication entries may contain `name`,
`active_ingredient`, `dosage`, `frequency`, `route`, `status`, `start_date`, and
`stop_date`. Status values are `current`, `prescribed`, `previous`,
`recommended_change`, and `uncertain`.

`analyze_patient()` returns `status: "invalid_input"` with sanitized validation
errors for schema-invalid dictionaries. Passing a value that is not a
dictionary raises `TypeError`. The normal return value is JSON-compatible and
always sets `requires_doctor_review` to `true`.

## Normalization behavior

RxNorm normalization preserves the entered medicine name and patient-provided
ingredient, dose, frequency, route, and status. A single returned identifier is
kept with its RxNorm concept type when available. With multiple results, the
normalizer selects only a unique exact name match; otherwise it returns the
candidate names and identifiers with an `ambiguous` status for manual review.

The report includes `normalization_status`, `match_type`, and
`match_confidence` for each medication. These are terminology-match details,
not a clinical assertion that a medicine is appropriate for a patient.

## Report statuses and evidence

- `extraction_status`: `not_requested`, `completed`, `not_configured`, or `failed`.
- `normalization_status`: `not_requested`, `completed`,
  `completed_with_unmatched`, `partial`, or `unavailable`.
- `evidence_retrieval_status`: `not_requested`, `completed`, `partial`, or
  `unavailable`.
- `interaction_check_status`: always `unavailable` until a maintained,
  clinically appropriate structured interaction source is integrated.
- `risk_assessment_status`: `potential_risks_identified`,
  `insufficient_evidence`, or `not_assessed`. An empty risk list does not imply
  that the medication regimen is safe.

Evidence items include the source, source URL, label identifier, label section
type, subject medication, and retrieval timestamp. DailyMed's SPL XML sections
and openFDA label sections remain product-label evidence, not a pairwise DDI
result. openFDA warns that its reformatted label content is company-submitted
and should not be relied on for medical-care decisions.

RxNav's drug-drug interaction API was discontinued on January 2, 2024, so this
module does not call it. No alternate DDI database is currently configured.
DrugCentral is also not a current retrieval source in this prototype.
Accordingly, drug-drug interactions are **not checked**; the report must not be
interpreted as finding none.

The deterministic rules currently cover possible duplicate active ingredients,
exact medication/allergy text matches, medication-status uncertainty, and
review of retrieved single-product label sections. They do not provide
comprehensive drug-disease, dose, kidney/liver-function, or allergy
cross-reactivity analysis. Unimplemented checks are not assumed safe.

Transcript extraction requires a configured LLM key. Extracted facts must have
a verbatim source quote, speaker, and confidence; responses with missing or
non-matching quotes are rejected. API errors, empty responses, invalid JSON,
and schema failures are surfaced in report extraction status and warnings.
Transcripts are not logged by this module. Use fictional or properly
de-identified data during development.

## Safety behavior

- Missing LLM configuration does not invent extracted information.
- RxNorm/RxNav is used for medication terminology and identifiers only.
- Approximate name matches are candidates, not confirmed matches.
- No adverse-event-report database is queried or treated as proof of causation.
- API or evidence absence is represented as uncertainty or missing information.

## Backend contract

Import `analyze_patient` from `app` with the project directory on Python's
module path. Pass one dictionary matching the input contract; the function
returns a JSON-compatible dictionary. Invalid model data returns
`status: "invalid_input"` with sanitized field errors. A non-dictionary input
raises `TypeError`. Network and extraction problems are represented by explicit
status fields, missing-information entries, and processing warnings rather
than by claiming that a medication combination is safe.

## Source documentation

- [DailyMed REST API and services](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm)
- [DailyMed SPL by set ID](https://dailymed.nlm.nih.gov/dailymed/webservices-help/v2/spls_setid_api.cfm)
- [openFDA drug labeling API](https://open.fda.gov/apis/drug/label/)
- [RxNav API information and discontinued interaction API notice](https://lhncbc.nlm.nih.gov/RxNav/information/FAQs.html)
- [DrugCentral DRS API documentation](https://api.drugcentral.org/docs) (not integrated)
