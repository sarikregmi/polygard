import re
from types import SimpleNamespace

import pytest
from sqlalchemy import inspect
from werkzeug.security import generate_password_hash

from app import (
    app,
    assign_missing_medical_ids,
    db,
    generate_token,
    migrate_patient_contact_details,
    migrate_patient_medical_id,
)
from models import Condition, Doctor, Medication, Patient


@pytest.fixture
def doctor_client():
    app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret",
    )

    with app.app_context():
        db.create_all()
        doctor = Doctor(
            full_name="Test Doctor",
            email="doctor@example.test",
            registration_number="TEST-001",
            password_hash=generate_password_hash("test-password"),
            verification_status="verified",
        )
        patient = Patient(
            medical_id="NP-1234-5678-1",
            name="Test Patient",
            age=50,
            gender="female",
        )
        patient.conditions.append(Condition(name="Hypertension"))
        patient.medications.append(
            Medication(
                name="Example medicine",
                dosage="10 mg",
                frequency="once daily",
            )
        )
        db.session.add_all([doctor, patient])
        db.session.commit()
        token = generate_token(doctor.id, "doctor")

    yield app.test_client(), token

    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_patient_analysis_passes_saved_record_to_ai(doctor_client, monkeypatch):
    client, token = doctor_client
    captured = {}

    def analyze(patient_data):
        captured.update(patient_data)
        return {
            "status": "completed_with_limitations",
            "potential_risks": [],
        }

    monkeypatch.setattr("app.load_ai_analyzer", lambda: analyze)
    response = client.post(
        "/api/patients/1/analysis",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json["status"] == "completed_with_limitations"
    assert captured == {
        "age": 50,
        "sex": "female",
        "conditions": ["Hypertension"],
        "allergy_history_status": "unknown",
        "medications": [
            {
                "name": "Example medicine",
                "dosage": "10 mg",
                "frequency": "once daily",
                "status": "current",
            }
        ],
    }


def test_patient_analysis_requires_doctor_authentication(doctor_client):
    client, _ = doctor_client

    response = client.post("/api/patients/1/analysis")

    assert response.status_code == 401


def test_gemini_review_requires_consent_and_rejects_identifiers(
    doctor_client,
    monkeypatch,
):
    client, token = doctor_client
    reviewer_called = False

    def unexpected_review(_context):
        nonlocal reviewer_called
        reviewer_called = True

    monkeypatch.setattr(
        "app.load_gemini_medication_review",
        lambda: SimpleNamespace(review_medications=unexpected_review),
    )
    headers = {"Authorization": f"Bearer {token}"}

    unauthorized = client.post(
        "/api/patients/1/ai-review",
        json={"consent": True},
    )
    no_consent = client.post(
        "/api/patients/1/ai-review",
        headers=headers,
        json={"consent": False},
    )
    identifier_input = client.post(
        "/api/patients/1/ai-review",
        headers=headers,
        json={"consent": True, "patient_name": "Test Patient"},
    )
    invalid_weight = client.post(
        "/api/patients/1/ai-review",
        headers=headers,
        json={"consent": True, "weight_kg": 501},
    )

    assert unauthorized.status_code == 401
    assert no_consent.status_code == 400
    assert identifier_input.status_code == 400
    assert invalid_weight.status_code == 400
    assert not reviewer_called


def test_gemini_review_receives_only_clinical_fields(
    doctor_client,
    monkeypatch,
):
    client, token = doctor_client
    with app.app_context():
        patient = db.session.get(Patient, 1)
        patient.phone = "+1 555 010 1234"
        patient.email = "patient@example.test"
        db.session.commit()

    captured = {}

    class FakeReview:
        def model_dump(self, mode):
            assert mode == "json"
            return {
                "general_risks": {
                    "assessment": "General risk review.",
                    "concerns": [],
                },
                "condition_specific_risks": {
                    "assessment": "Condition risk review.",
                    "concerns": [],
                },
                "polypharmacy_assessment": {
                    "status": "no_specific_concern",
                    "assessment": "No specific duplication identified.",
                    "clinician_check": "Reconcile the current medicines.",
                },
            }

    def review(clinical_context):
        captured.update(clinical_context)
        return FakeReview()

    reviewer = SimpleNamespace(
        review_medications=review,
        selected_model=lambda: "gemini-3.5-flash",
    )
    monkeypatch.setattr(
        "app.load_gemini_medication_review",
        lambda: reviewer,
    )

    response = client.post(
        "/api/patients/1/ai-review",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent": True, "weight_kg": 62.5},
    )

    assert response.status_code == 200
    assert response.json["model"] == "gemini-3.5-flash"
    assert captured == {
        "age": 50,
        "sex": "female",
        "weight_kg": 62.5,
        "conditions": ["Hypertension"],
        "allergies": [],
        "allergy_history_status": "unknown",
        "gastrointestinal_bleeding_or_ulcer_status": "unknown",
        "pregnancy_status": "unknown",
        "breastfeeding_status": "unknown",
        "lab_results": {},
        "ingredient_mappings": [],
        "medications": [
            {
                "name": "Example medicine",
                "dosage": "10 mg",
                "frequency": "once daily",
                "route": None,
            }
        ],
    }
    assert not {
        "name",
        "medical_id",
        "phone",
        "email",
        "patient_id",
        "notes",
    }.intersection(captured)


def test_combined_review_runs_ddinter_and_passes_its_findings_to_gemini(
    doctor_client,
    monkeypatch,
):
    client, token = doctor_client
    captured = {}
    analysis_called = False

    def check_local(medications):
        nonlocal analysis_called
        analysis_called = True
        assert medications[0]["name"] == "Example medicine"
        return {
            "status": "completed_with_limitations",
            "interaction_check_status": "completed",
            "interaction_pair_count": 1,
            "interaction_findings_count": 1,
            "ddinter_medication_mappings": [
                {
                    "original_name": "Example medicine",
                    "active_ingredient": "Example medicine",
                    "status": "matched",
                    "ddinter_id": "DDInter1",
                    "ddinter_name": "Example compound",
                    "candidate_ids": ["DDInter1"],
                    "match_method": "exact_name",
                    "reason": None,
                },
                {
                    "original_name": "Other medicine",
                    "active_ingredient": "Other medicine",
                    "status": "unmatched",
                    "ddinter_id": None,
                    "ddinter_name": None,
                    "candidate_ids": [],
                    "match_method": None,
                    "reason": "no_exact_ddinter_name",
                },
            ],
            "potential_risks": [
                {
                    "risk_type": "ddinter_listed_pair",
                    "medications": ["Example medicine", "Other medicine"],
                    "ddinter_levels": ["Major"],
                },
                {
                    "risk_type": "drug_label_warning",
                    "medications": ["Example medicine"],
                    "ddinter_levels": [],
                },
            ],
        }

    class FakeReview:
        def model_dump(self, mode):
            assert mode == "json"
            return {
                "general_risks": {
                    "assessment": "General review.",
                    "concerns": [],
                },
                "condition_specific_risks": {
                    "assessment": "No condition-specific concern identified.",
                    "concerns": [],
                },
                "polypharmacy_assessment": {
                    "status": "potential_concern",
                    "assessment": "Review the listed pair.",
                    "clinician_check": "Reconcile with the clinician.",
                },
            }

    class FakeReviewer:
        class MedicationReviewNotConfigured(Exception):
            pass

        class MedicationReviewUnavailable(Exception):
            pass

        class InvalidMedicationReview(Exception):
            pass

        def review_medications(self, clinical_context):
            captured.update(clinical_context)
            return FakeReview()

        @staticmethod
        def selected_model():
            return "gemini-3.5-flash"

    monkeypatch.setattr("app.load_local_interaction_checker", lambda: check_local)
    monkeypatch.setattr("app.load_gemini_medication_review", lambda: FakeReviewer())
    headers = {"Authorization": f"Bearer {token}"}

    missing_consent = client.post(
        "/api/patients/1/review",
        headers=headers,
        json={"consent": False},
    )
    response = client.post(
        "/api/patients/1/review",
        headers=headers,
        json={"consent": True, "weight_kg": 62.5},
    )

    assert missing_consent.status_code == 400
    assert response.status_code == 200
    assert response.json["status"] == "completed"
    assert response.json["gemini_status"] == "completed"
    assert response.json["interaction_report"]["interaction_findings_count"] == 1
    assert analysis_called
    assert captured["ddinter_check_status"] == "completed"
    assert captured["ddinter_pair_count"] == 1
    assert captured["ddinter_findings"] == [
        {
            "medications": ["Example medicine", "Other medicine"],
            "levels": ["Major"],
        }
    ]
    assert captured["ingredient_mappings"] == [
        {
            "medication": "Example medicine",
            "compound": "Example compound",
            "status": "matched",
        },
        {
            "medication": "Other medicine",
            "compound": None,
            "status": "unmatched",
        },
    ]
    assert captured["weight_kg"] == 62.5
    assert not {
        "name",
        "medical_id",
        "phone",
        "email",
        "patient_id",
        "notes",
    }.intersection(captured)


def test_combined_review_keeps_ddinter_report_when_gemini_is_unavailable(
    doctor_client,
    monkeypatch,
):
    client, token = doctor_client
    interaction_report = {
        "status": "completed_with_limitations",
        "interaction_check_status": "completed",
        "interaction_pair_count": 1,
        "interaction_findings_count": 0,
        "potential_risks": [],
    }

    class FakeReviewer:
        class MedicationReviewNotConfigured(Exception):
            pass

        class MedicationReviewUnavailable(Exception):
            pass

        class InvalidMedicationReview(Exception):
            pass

        def review_medications(self, _clinical_context):
            raise self.MedicationReviewUnavailable

    monkeypatch.setattr(
        "app.load_local_interaction_checker",
        lambda: lambda _medications: interaction_report,
    )
    monkeypatch.setattr(
        "app.load_gemini_medication_review",
        lambda: FakeReviewer(),
    )

    response = client.post(
        "/api/patients/1/review",
        headers={"Authorization": f"Bearer {token}"},
        json={"consent": True},
    )

    assert response.status_code == 200
    assert response.json["status"] == "partial"
    assert response.json["gemini_status"] == "unavailable"
    assert response.json["interaction_report"] == interaction_report
    assert response.json["gemini_error"] == "Gemini review is unavailable"


def test_adding_medication_runs_local_ddinter_check(doctor_client, monkeypatch):
    client, token = doctor_client
    captured = {}
    report = {
        "status": "completed_with_limitations",
        "interaction_check_status": "completed",
        "interaction_pair_count": 1,
        "interaction_findings_count": 0,
        "potential_risks": [],
        "processing_warnings": [],
        "missing_information": [],
    }

    def check_local(medications):
        captured["medications"] = medications
        return report

    monkeypatch.setattr("app.load_local_interaction_checker", lambda: check_local)

    response = client.post(
        "/api/patients/1/medications",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Second medicine",
            "dosage": "5 mg",
            "frequency": "daily",
        },
    )

    assert response.status_code == 201
    assert response.json["interaction_report"] == report
    assert {medication["name"] for medication in captured["medications"]} == {
        "Example medicine",
        "Second medicine",
    }


def test_medication_name_assistance_uses_ai_normalizer(doctor_client, monkeypatch):
    client, token = doctor_client
    class NormalizedMedicationResult:
        def model_dump(self, mode):
            assert mode == "json"
            return {
                "original_name": "aspirin",
                "normalized_name": "aspirin 81 MG Oral Tablet",
                "normalization_status": "exact",
                "match_confidence": "high",
                "candidate_names": ["aspirin 81 MG Oral Tablet"],
            }

    captured = {}

    def normalize(medications):
        captured["medications"] = medications
        return [NormalizedMedicationResult()]

    monkeypatch.setattr(
        "app.load_ai_medication_normalizer",
        lambda: normalize,
    )
    unauthorized = client.post("/api/medications/normalize", json={"name": "aspirin"})
    response = client.post(
        "/api/medications/normalize",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": " aspirin "},
    )

    assert unauthorized.status_code == 401
    assert response.status_code == 200
    assert captured["medications"] == [{"name": "aspirin"}]
    assert response.json["normalized_name"] == "aspirin 81 MG Oral Tablet"
    assert response.json["normalization_status"] == "exact"


def test_registration_accepts_frontend_fields(doctor_client):
    client, _ = doctor_client

    response = client.post(
        "/api/doctors/register",
        json={
            "full_name": "New Doctor",
            "email": "new-doctor@example.test",
            "registration_number": "NEW-001",
            "password": "valid-password",
        },
    )

    assert response.status_code == 201
    assert response.json["doctor"]["registration_number"] == "NEW-001"
    assert response.json["doctor"]["verification_status"] == "pending"


def test_doctor_can_add_patient(doctor_client):
    client, token = doctor_client

    response = client.post(
        "/api/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "New Patient", "age": 34, "gender": "female"},
    )

    assert response.status_code == 201
    assert response.json["patient"]["name"] == "New Patient"
    assert response.json["patient"]["age"] == 34
    assert response.json["patient"]["medical_id"].startswith("NP-")

    activity_response = client.get(
        f"/api/patients/{response.json['patient']['id']}/activity",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert activity_response.status_code == 200
    assert activity_response.json["activity"][0]["action"] == "patient_created"
    assert activity_response.json["activity"][0]["doctor_name"] == "Test Doctor"


def test_patient_view_and_record_changes_are_logged(doctor_client):
    client, token = doctor_client
    headers = {"Authorization": f"Bearer {token}"}

    view_response = client.get(
        "/api/patients/medical-id/NP-1234-5678-1",
        headers=headers,
    )
    assert view_response.status_code == 200

    medication_response = client.post(
        "/api/patients/1/medications",
        headers=headers,
        json={"name": "New medicine", "dosage": "5 mg", "frequency": "daily"},
    )
    assert medication_response.status_code == 201

    activity_response = client.get(
        "/api/patients/1/activity",
        headers=headers,
    )

    assert activity_response.status_code == 200
    assert [
        item["action"] for item in activity_response.json["activity"]
    ] == ["medication_added", "patient_viewed"]
    assert all(
        item["doctor_name"] == "Test Doctor"
        for item in activity_response.json["activity"]
    )


def test_patient_activity_requires_authentication_and_valid_patient(
    doctor_client,
):
    client, token = doctor_client

    unauthorized = client.get("/api/patients/1/activity")
    missing_patient = client.get(
        "/api/patients/999/activity",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert unauthorized.status_code == 401
    assert missing_patient.status_code == 404


def test_doctor_can_save_and_list_clinical_notes(doctor_client):
    client, token = doctor_client
    headers = {"Authorization": f"Bearer {token}"}

    saved = client.post(
        "/api/patients/1/notes",
        headers=headers,
        json={"content": "  Follow-up in two weeks.\nMonitor symptoms.  "},
    )
    listed = client.get("/api/patients/1/notes", headers=headers)
    activity = client.get("/api/patients/1/activity", headers=headers)

    assert saved.status_code == 201
    assert saved.json["note"]["content"] == (
        "Follow-up in two weeks.\nMonitor symptoms."
    )
    assert saved.json["note"]["doctor_name"] == "Test Doctor"
    assert listed.status_code == 200
    assert listed.json["notes"][0]["content"] == saved.json["note"]["content"]
    assert listed.json["notes"][0]["doctor_name"] == "Test Doctor"
    assert activity.json["activity"][0]["action"] == "clinical_note_added"


def test_clinical_notes_require_authentication_and_valid_content(doctor_client):
    client, token = doctor_client
    headers = {"Authorization": f"Bearer {token}"}

    unauthorized = client.get("/api/patients/1/notes")
    unauthorized_post = client.post(
        "/api/patients/1/notes",
        json={"content": "Unauthorized note."},
    )
    empty_note = client.post(
        "/api/patients/1/notes",
        headers=headers,
        json={"content": "  "},
    )
    oversized_note = client.post(
        "/api/patients/1/notes",
        headers=headers,
        json={"content": "x" * 10001},
    )
    missing_patient = client.get(
        "/api/patients/999/notes",
        headers=headers,
    )

    assert unauthorized.status_code == 401
    assert unauthorized_post.status_code == 401
    assert empty_note.status_code == 400
    assert oversized_note.status_code == 400
    assert missing_patient.status_code == 404


def test_patient_portal_matches_medical_id_phone_and_email(doctor_client):
    client, token = doctor_client
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/patients",
        headers=headers,
        json={
            "name": "Portal Patient",
            "age": 32,
            "phone": "+977 981-234-5678",
            "email": "Patient.Example@gmail.com",
        },
    )
    patient = created.json["patient"]

    assert created.status_code == 201
    assert patient["phone"] == "+977 981-234-5678"
    assert patient["email"] == "patient.example@gmail.com"

    client.post(
        f"/api/patients/{patient['id']}/conditions",
        headers=headers,
        json={"name": "Asthma"},
    )
    client.post(
        f"/api/patients/{patient['id']}/medications",
        headers=headers,
        json={"name": "Example medicine", "dosage": "5 mg", "frequency": "daily"},
    )

    portal_response = client.post(
        "/api/patient-portal/access",
        json={
            "medical_id": patient["medical_id"].lower(),
            "phone": "+977 981 234 5678",
            "email": "PATIENT.EXAMPLE@gmail.com",
        },
    )
    wrong_contact = client.post(
        "/api/patient-portal/access",
        json={
            "medical_id": patient["medical_id"],
            "phone": "+977 980 000 0000",
            "email": "patient.example@gmail.com",
        },
    )

    assert portal_response.status_code == 200
    assert [
        item["name"] for item in portal_response.json["patient"]["conditions"]
    ] == ["Asthma"]
    assert portal_response.json["patient"]["medications"][0]["name"] == "Example medicine"
    assert "email" not in portal_response.json["patient"]
    assert "phone" not in portal_response.json["patient"]
    assert wrong_contact.status_code == 404


def test_ten_matching_and_ten_nonmatching_patient_access_sets(doctor_client):
    client, token = doctor_client
    created = client.post(
        "/api/patients",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Portal Matching Test",
            "age": 28,
            "phone": "+977 981 234 5678",
            "email": "portal@example.test",
        },
    )
    patient_id = created.json["patient"]["medical_id"]
    matching_phones = [
        "+977 981 234 5678",
        "+9779812345678",
        "+977-981-234-5678",
        "+977 (981) 234 5678",
        "9779812345678",
        "977 981 234 5678",
        "977-981-234-5678",
        "(977) 981-234-5678",
        "+977.981.234.5678",
        "+977 981 234 56 78",
    ]
    matching_emails = [
        "portal@example.test",
        "PORTAL@example.test",
        "portal@EXAMPLE.test",
        "PoRtAl@ExAmPlE.TeSt",
        "Portal@example.test",
        "portal@Example.Test",
        "PORTAL@EXAMPLE.TEST",
        "pOrTaL@eXaMpLe.tEsT",
        "Portal@EXAMPLE.test",
        "portal@EXAMPLE.TEST",
    ]

    for phone, email in zip(matching_phones, matching_emails):
        response = client.post(
            "/api/patient-portal/access",
            json={"medical_id": patient_id, "phone": phone, "email": email},
        )
        assert response.status_code == 200

    for index in range(10):
        response = client.post(
            "/api/patient-portal/access",
            json={
                "medical_id": patient_id,
                "phone": f"+977 981 234 56{index:02d}",
                "email": f"wrong-{index}@example.test",
            },
        )
        assert response.status_code == 404


def test_patient_portal_requires_all_contact_fields():
    response = app.test_client().post(
        "/api/patient-portal/access",
        json={"medical_id": "NP-1234-5678-1", "email": "patient@example.com"},
    )

    assert response.status_code == 400


def test_doctor_can_add_contact_details_to_existing_patient(doctor_client):
    client, token = doctor_client
    headers = {"Authorization": f"Bearer {token}"}

    update = client.put(
        "/api/patients/1/contact",
        headers=headers,
        json={"phone": "555-123-4567", "email": "existing@example.test"},
    )
    portal_response = client.post(
        "/api/patient-portal/access",
        json={
            "medical_id": "NP-1234-5678-1",
            "phone": "(555) 123-4567",
            "email": "EXISTING@example.test",
        },
    )
    activity_response = client.get(
        "/api/patients/1/activity",
        headers=headers,
    )

    assert update.status_code == 200
    assert update.json["patient"]["phone"] == "555-123-4567"
    assert update.json["patient"]["email"] == "existing@example.test"
    assert portal_response.status_code == 200
    assert portal_response.json["patient"]["name"] == "Test Patient"
    assert activity_response.json["activity"][0]["action"] == "patient_contact_updated"


def test_medical_id_migration_adds_and_assigns_existing_ids(doctor_client):
    _, _ = doctor_client

    with app.app_context():
        db.drop_all()
        db.session.execute(db.text(
            "CREATE TABLE patient ("
            "id INTEGER PRIMARY KEY, "
            "name VARCHAR(100) NOT NULL, "
            "age INTEGER NOT NULL, "
            "gender VARCHAR(20), "
            "created_at DATETIME"
            ")"
        ))
        db.session.execute(db.text(
            "INSERT INTO patient (name, age) VALUES ('Existing Patient', 40)"
        ))
        db.session.commit()

        migrate_patient_medical_id()
        migrate_patient_medical_id()
        migrate_patient_contact_details()
        migrate_patient_contact_details()
        assign_missing_medical_ids()

        columns = {
            column["name"]
            for column in inspect(db.engine).get_columns("patient")
        }
        medical_id = db.session.execute(
            db.text("SELECT medical_id FROM patient")
        ).scalar_one()
        assert re.fullmatch(r"NP-\d{4}-\d{4}-\d", medical_id)
        assert {"phone", "email", "portal_access_code_hash"} <= columns


def test_ai_pipeline_can_be_loaded_by_backend():
    from app import load_ai_analyzer, load_ai_medication_normalizer

    report = load_ai_analyzer()({"medications": []})

    assert report["status"] == "completed_with_limitations"
    assert report["requires_doctor_review"] is True
    assert callable(load_ai_medication_normalizer())
