
import os
import secrets
import sys
from functools import lru_cache, wraps
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.security import generate_password_hash, check_password_hash

from models import (
    db,
    Patient,
    Condition,
    Medication,
    ClinicalNote,
    Doctor,
    PatientActivity,
    DoctorVerification,
    Admin
)

app = Flask(__name__)
CORS(app)

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "POLYGUARD_DATABASE_URI",
    "sqlite:///polyguard.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get(
    "POLYGUARD_SECRET_KEY",
    "polyguard-local-development-secret"
)

db.init_app(app)

AI_HOP_PATH = Path(__file__).resolve().parents[1] / "ai_hop"


@lru_cache(maxsize=1)
def load_ai_pipeline():
    ai_path = str(AI_HOP_PATH)
    if ai_path not in sys.path:
        sys.path.insert(0, ai_path)

    spec = spec_from_file_location(
        "_polyguard_ai_pipeline",
        AI_HOP_PATH / "app.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load the PolyGuard AI pipeline")

    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_ai_analyzer():
    return load_ai_pipeline().analyze_patient


def load_local_interaction_checker():
    return load_ai_pipeline().check_local_interactions


def load_ai_medication_normalizer():
    return load_ai_pipeline().normalize_medications


@lru_cache(maxsize=1)
def load_gemini_medication_review():
    ai_path = str(AI_HOP_PATH)
    if ai_path not in sys.path:
        sys.path.insert(0, ai_path)

    import config  # noqa: F401 - loads the local .env file
    from ai import medication_review

    return medication_review


def build_patient_analysis_data(patient):
    return {
        "age": patient.age,
        "sex": patient.gender,
        "conditions": [condition.name for condition in patient.conditions],
        "allergy_history_status": "unknown",
        "medications": [
            {
                "name": medication.name,
                "dosage": medication.dosage,
                "frequency": medication.frequency,
                "status": "current"
            }
            for medication in patient.medications
        ]
    }


def build_patient_interaction_data(patient):
    return [
        {
            "name": medication.name,
            "dosage": medication.dosage,
            "frequency": medication.frequency,
        }
        for medication in patient.medications
    ]


def build_gemini_clinical_context(patient, weight_kg, interaction_report=None):
    context = {
        "age": patient.age,
        "sex": patient.gender,
        "weight_kg": weight_kg,
        "conditions": [condition.name for condition in patient.conditions],
        "allergies": [],
        "allergy_history_status": "unknown",
        "gastrointestinal_bleeding_or_ulcer_status": "unknown",
        "pregnancy_status": "unknown",
        "breastfeeding_status": "unknown",
        "lab_results": {},
        "medications": [
            {
                "name": medication.name,
                "dosage": medication.dosage,
                "frequency": medication.frequency,
                "route": None,
            }
            for medication in patient.medications
        ],
        "ingredient_mappings": [],
    }
    if interaction_report is not None:
        context.update({
            "ddinter_check_status": interaction_report.get(
                "interaction_check_status", "unavailable"
            ),
            "ddinter_pair_count": interaction_report.get(
                "interaction_pair_count", 0
            ),
            "ddinter_findings": [
                {
                    "medications": risk.get("medications", []),
                    "levels": risk.get("ddinter_levels", []),
                }
                for risk in interaction_report.get("potential_risks", [])
                if risk.get("risk_type") == "ddinter_listed_pair"
            ],
            "ingredient_mappings": [
                {
                    "medication": mapping["original_name"],
                    "compound": (
                        mapping.get("ddinter_name")
                        if mapping.get("status") == "matched"
                        else None
                    ),
                    "status": mapping["status"],
                }
                for mapping in interaction_report.get(
                    "ddinter_medication_mappings", []
                )
            ],
        })
    return context


def generate_token(user_id, role):
    serializer = URLSafeTimedSerializer(
        app.config["SECRET_KEY"],
        salt=f"polyguard-{role}-auth"
    )

    return serializer.dumps({
        "user_id": user_id,
        "role": role
    })


def doctor_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Authentication token required"}), 401

        token = auth_header.split(" ", 1)[1].strip()

        if not token:
            return jsonify({"error": "Authentication token required"}), 401

        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt="polyguard-doctor-auth"
        )

        try:
            payload = serializer.loads(token, max_age=3600)
        except SignatureExpired:
            return jsonify({"error": "Token expired. Please login again."}), 401
        except BadSignature:
            return jsonify({"error": "Invalid authentication token"}), 401

        if payload.get("role") != "doctor":
            return jsonify({"error": "Doctor access required"}), 403

        doctor = db.session.get(Doctor, payload.get("user_id"))

        if not doctor:
            return jsonify({"error": "Doctor account not found"}), 401

        if doctor.verification_status != "verified":
            return jsonify({"error": "Doctor account is not verified"}), 403

        g.current_doctor = doctor
        return func(*args, **kwargs)

    return wrapper


def record_patient_activity(patient_id, action):
    db.session.add(PatientActivity(
        patient_id=patient_id,
        doctor_id=g.current_doctor.id,
        action=action,
    ))


def generate_medical_id():
    while True:
        medical_id = (
            f"NP-{secrets.randbelow(9000) + 1000}-"
            f"{secrets.randbelow(9000) + 1000}-"
            f"{secrets.randbelow(9) + 1}"
        )

        existing = Patient.query.filter_by(
            medical_id=medical_id
        ).first()

        if not existing:
            return medical_id


def patient_to_dict(patient, include_contact=True):
    patient_data = {
        "id": patient.id,
        "medical_id": patient.medical_id,
        "name": patient.name,
        "age": patient.age,
        "gender": patient.gender,
        "conditions": [
            {
                "id": condition.id,
                "name": condition.name
            }
            for condition in patient.conditions
        ],
        "medications": [
            {
                "id": medication.id,
                "name": medication.name,
                "dosage": medication.dosage,
                "frequency": medication.frequency
            }
            for medication in patient.medications
        ]
    }
    if include_contact:
        patient_data.update({
            "phone": patient.phone,
            "email": patient.email,
        })
    return patient_data


def normalize_phone_number(phone):
    return "".join(character for character in phone if character.isdigit())


def validate_patient_contact(phone, email):
    if phone is not None and not isinstance(phone, str):
        raise ValueError("Phone number must be text")
    if email is not None and not isinstance(email, str):
        raise ValueError("Email must be text")

    phone = phone.strip() if phone else None
    email = email.strip().casefold() if email else None
    if phone and not 7 <= len(normalize_phone_number(phone)) <= 20:
        raise ValueError("Enter a valid phone number")
    if email and (
        len(email) > 254
        or any(character.isspace() for character in email)
        or email.count("@") != 1
        or not email.rsplit("@", 1)[0]
        or "." not in email.rsplit("@", 1)[1]
    ):
        raise ValueError("Enter a valid email address")

    return phone or None, email or None


@app.route("/")
def home():
    return jsonify({
        "message": "Welcome to PolyGuard API",
        "status": "running"
    })


@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "project": "PolyGuard"
    })


@app.route("/api/patient-portal/access", methods=["POST"])
def patient_portal_access():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    medical_id = data.get("medical_id")
    phone = data.get("phone")
    email = data.get("email")
    if not all(isinstance(value, str) and value.strip()
               for value in (medical_id, phone, email)):
        return jsonify({
            "error": "Medical ID, phone number, and email are required"
        }), 400

    medical_id = medical_id.strip().upper()
    try:
        phone, email = validate_patient_contact(phone, email)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    phone_digits = normalize_phone_number(phone)

    patient = Patient.query.filter_by(medical_id=medical_id).first()
    if (
        not patient
        or not patient.phone
        or not patient.email
        or normalize_phone_number(patient.phone) != phone_digits
        or patient.email.casefold() != email
    ):
        return jsonify({
            "error": (
                "Patient record could not be matched. Check your details "
                "or contact your doctor."
            )
        }), 404

    return jsonify({
        "patient": patient_to_dict(patient, include_contact=False)
    })


@app.route("/api/database-status")
def database_status():
    try:
        with db.engine.connect() as connection:
            connection.execute(db.text("SELECT 1"))

        return jsonify({
            "database": "connected",
            "status": "success"
        })

    except Exception:
        return jsonify({"database": "disconnected"}), 500


# Patient routes

@app.route("/api/patients", methods=["POST"])
@doctor_required
def register_patient():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    name = data.get("name")
    age = data.get("age")
    gender = data.get("gender")
    phone = data.get("phone")
    email = data.get("email")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Patient name is required"}), 400

    if isinstance(age, bool) or not isinstance(age, int):
        return jsonify({"error": "Age must be a whole number"}), 400

    if age < 0 or age > 120:
        return jsonify({"error": "Age must be between 0 and 120"}), 400

    if gender is not None and not isinstance(gender, str):
        return jsonify({"error": "Gender must be text"}), 400

    try:
        phone, email = validate_patient_contact(phone, email)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    patient = Patient(
        medical_id=generate_medical_id(),
        name=name.strip(),
        age=age,
        gender=gender.strip() if gender else None,
        phone=phone or None,
        email=email or None,
    )

    try:
        db.session.add(patient)
        db.session.flush()
        record_patient_activity(patient.id, "patient_created")
        db.session.commit()

        return jsonify({
            "message": "Patient registered successfully",
            "patient": patient_to_dict(patient)
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to register patient"}), 500


@app.route("/api/patients", methods=["GET"])
@doctor_required
def get_patients():
    patients = Patient.query.order_by(Patient.id.desc()).all()

    return jsonify({
        "total": len(patients),
        "patients": [
            {
                "id": patient.id,
                "medical_id": patient.medical_id,
                "name": patient.name,
                "age": patient.age,
                "gender": patient.gender
            }
            for patient in patients
        ]
    })


@app.route("/api/patients/medical-id/<string:medical_id>", methods=["GET"])
@doctor_required
def search_patient_by_medical_id(medical_id):
    medical_id = medical_id.strip().upper()

    patient = Patient.query.filter_by(
        medical_id=medical_id
    ).first()

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    try:
        record_patient_activity(patient.id, "patient_viewed")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to record patient record access")
        return jsonify({"error": "Unable to record patient record access"}), 500

    return jsonify({
        "message": "Patient found",
        "patient": patient_to_dict(patient)
    }), 200


@app.route("/api/patients/<int:patient_id>/contact", methods=["PUT"])
@doctor_required
def update_patient_contact(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    try:
        patient.phone, patient.email = validate_patient_contact(
            data.get("phone"),
            data.get("email"),
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    try:
        record_patient_activity(patient.id, "patient_contact_updated")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to update patient contact details")
        return jsonify({"error": "Unable to update patient contact details"}), 500

    return jsonify({
        "message": "Patient contact details updated",
        "patient": patient_to_dict(patient),
    })


@app.route("/api/patients/<int:patient_id>/conditions", methods=["POST"])
@doctor_required
def add_condition(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Valid JSON is required"}), 400

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Condition name is required"}), 400

    condition = Condition(
        name=name.strip(),
        patient_id=patient_id
    )

    try:
        db.session.add(condition)
        record_patient_activity(patient_id, "condition_added")
        db.session.commit()

        return jsonify({
            "message": "Condition added successfully",
            "condition": {
                "id": condition.id,
                "name": condition.name,
                "patient_id": condition.patient_id
            }
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to add condition"}), 500


@app.route("/api/patients/<int:patient_id>/conditions", methods=["GET"])
@doctor_required
def get_conditions(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    return jsonify({
        "patient_id": patient.id,
        "patient_name": patient.name,
        "conditions": [
            {
                "id": condition.id,
                "name": condition.name
            }
            for condition in patient.conditions
        ]
    })


@app.route("/api/patients/<int:patient_id>/notes", methods=["POST"])
@doctor_required
def add_clinical_note(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    content = data.get("content")
    if not isinstance(content, str) or not content.strip():
        return jsonify({"error": "Clinical note content is required"}), 400
    content = content.strip()
    if len(content) > 10000:
        return jsonify({"error": "Clinical notes cannot exceed 10,000 characters"}), 400

    note = ClinicalNote(
        content=content,
        patient_id=patient_id,
        doctor_id=g.current_doctor.id,
    )
    try:
        db.session.add(note)
        record_patient_activity(patient_id, "clinical_note_added")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to save clinical note")
        return jsonify({"error": "Unable to save clinical note"}), 500

    return jsonify({
        "message": "Clinical note saved",
        "note": {
            "id": note.id,
            "content": note.content,
            "doctor_name": note.doctor.full_name,
            "created_at": note.created_at.isoformat() + "Z",
        },
    }), 201


@app.route("/api/patients/<int:patient_id>/notes", methods=["GET"])
@doctor_required
def get_clinical_notes(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    notes = (
        ClinicalNote.query
        .filter_by(patient_id=patient_id)
        .order_by(ClinicalNote.created_at.desc(), ClinicalNote.id.desc())
        .all()
    )
    return jsonify({
        "patient_id": patient.id,
        "notes": [
            {
                "id": note.id,
                "content": note.content,
                "doctor_name": note.doctor.full_name,
                "created_at": note.created_at.isoformat() + "Z",
            }
            for note in notes
        ],
    })


@app.route("/api/patients/<int:patient_id>/medications", methods=["POST"])
@doctor_required
def add_medication(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Valid JSON is required"}), 400

    name = data.get("name")
    dosage = data.get("dosage")
    frequency = data.get("frequency")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Medication name is required"}), 400

    if dosage is not None and not isinstance(dosage, str):
        return jsonify({"error": "Dosage must be text"}), 400

    if frequency is not None and not isinstance(frequency, str):
        return jsonify({"error": "Frequency must be text"}), 400

    medication = Medication(
        name=name.strip(),
        dosage=dosage,
        frequency=frequency,
        patient_id=patient_id
    )

    try:
        db.session.add(medication)
        record_patient_activity(patient_id, "medication_added")
        db.session.commit()
    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to add medication"}), 500

    try:
        interaction_report = load_local_interaction_checker()(
            build_patient_interaction_data(patient)
        )
    except (ImportError, OSError):
        app.logger.exception(
            "Unable to load local DDInter check after medication was saved"
        )
        interaction_report = {
            "status": "completed_with_limitations",
            "interaction_check_status": "unavailable",
            "interaction_pair_count": 0,
            "interaction_findings_count": 0,
            "ddinter_medication_mappings": [],
            "potential_risks": [],
            "processing_warnings": ["Local DDInter check is unavailable."],
            "missing_information": [],
        }

    return jsonify({
        "message": "Medication added successfully",
        "medication": {
            "id": medication.id,
            "name": medication.name,
            "dosage": medication.dosage,
            "frequency": medication.frequency,
            "patient_id": medication.patient_id
        },
        "interaction_report": interaction_report,
    }), 201


@app.route("/api/patients/<int:patient_id>/medications", methods=["GET"])
@doctor_required
def get_medications(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    return jsonify({
        "patient_id": patient.id,
        "patient_name": patient.name,
        "medications": [
            {
                "id": medication.id,
                "name": medication.name,
                "dosage": medication.dosage,
                "frequency": medication.frequency
            }
            for medication in patient.medications
        ]
    })


@app.route("/api/patients/<int:patient_id>/activity", methods=["GET"])
@doctor_required
def get_patient_activity(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    activities = (
        PatientActivity.query
        .filter_by(patient_id=patient_id)
        .order_by(PatientActivity.created_at.desc(), PatientActivity.id.desc())
        .limit(25)
        .all()
    )
    return jsonify({
        "patient_id": patient.id,
        "activity": [
            {
                "action": activity.action,
                "doctor_name": activity.doctor.full_name,
                "occurred_at": activity.created_at.isoformat() + "Z",
            }
            for activity in activities
        ],
    })


@app.route("/api/patients/<int:patient_id>/analysis", methods=["POST"])
@doctor_required
def analyze_patient_record(patient_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    patient_data = build_patient_analysis_data(patient)

    try:
        record_patient_activity(patient.id, "analysis_requested")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to record patient assessment request")
        return jsonify({"error": "Unable to record assessment request"}), 500

    try:
        report = load_ai_analyzer()(patient_data)
    except (ImportError, OSError):
        app.logger.exception("Unable to load the PolyGuard AI pipeline")
        return jsonify({"error": "AI assessment is unavailable"}), 503

    if report.get("status") == "invalid_input":
        return jsonify(report), 422

    return jsonify(report)


@app.route("/api/patients/<int:patient_id>/ai-review", methods=["POST"])
@doctor_required
def review_patient_medications(patient_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400
    if set(data) - {"consent", "weight_kg"}:
        return jsonify({"error": "Unexpected review input"}), 400
    if data.get("consent") is not True:
        return jsonify({
            "error": "Consent is required before requesting Gemini review"
        }), 400

    weight_kg = data.get("weight_kg")
    if weight_kg is not None and (
        isinstance(weight_kg, bool)
        or not isinstance(weight_kg, (int, float))
        or not 1 <= weight_kg <= 500
    ):
        return jsonify({"error": "Weight must be between 1 and 500 kg"}), 400

    patient = db.session.get(Patient, patient_id)
    if not patient:
        return jsonify({"error": "Patient not found"}), 404
    if not patient.medications:
        return jsonify({"error": "Add a medication before requesting review"}), 400

    clinical_context = build_gemini_clinical_context(patient, weight_kg)

    try:
        record_patient_activity(patient.id, "gemini_review_requested")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to record Gemini review request")
        return jsonify({"error": "Unable to record review request"}), 500

    try:
        reviewer = load_gemini_medication_review()
    except (ImportError, OSError):
        app.logger.exception("Unable to load Gemini medication review")
        return jsonify({"error": "Gemini review is unavailable"}), 503

    try:
        review = reviewer.review_medications(clinical_context)
    except reviewer.MedicationReviewNotConfigured:
        return jsonify({"error": "Gemini API key is not configured"}), 503
    except reviewer.MedicationReviewUnavailable:
        app.logger.exception("Gemini medication review request failed")
        return jsonify({"error": "Gemini review is unavailable"}), 502
    except reviewer.InvalidMedicationReview:
        app.logger.exception("Gemini returned an invalid medication review")
        return jsonify({"error": "Gemini returned an invalid review"}), 502

    return jsonify({
        "model": reviewer.selected_model(),
        "review": review.model_dump(mode="json"),
        "notice": (
            "AI-generated demo output; not validated medical advice. "
            "A qualified clinician must review it."
        ),
    })


@app.route("/api/patients/<int:patient_id>/review", methods=["POST"])
@doctor_required
def review_patient_record(patient_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400
    if set(data) - {"consent", "weight_kg"}:
        return jsonify({"error": "Unexpected review input"}), 400
    if data.get("consent") is not True:
        return jsonify({
            "error": "Consent is required before requesting review"
        }), 400

    weight_kg = data.get("weight_kg")
    if weight_kg is not None and (
        isinstance(weight_kg, bool)
        or not isinstance(weight_kg, (int, float))
        or not 1 <= weight_kg <= 500
    ):
        return jsonify({"error": "Weight must be between 1 and 500 kg"}), 400

    patient = db.session.get(Patient, patient_id)
    if not patient:
        return jsonify({"error": "Patient not found"}), 404
    if not patient.medications:
        return jsonify({"error": "Add a medication before requesting review"}), 400

    try:
        record_patient_activity(patient.id, "analysis_requested")
        record_patient_activity(patient.id, "gemini_review_requested")
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Unable to record medication review request")
        return jsonify({"error": "Unable to record review request"}), 500

    try:
        interaction_checker = load_local_interaction_checker()
    except (ImportError, OSError):
        app.logger.exception("Unable to load local DDInter checker")
        return jsonify({"error": "Local DDInter check is unavailable"}), 503

    interaction_report = interaction_checker(
        build_patient_interaction_data(patient)
    )

    clinical_context = build_gemini_clinical_context(
        patient,
        weight_kg,
        interaction_report,
    )
    try:
        reviewer = load_gemini_medication_review()
    except (ImportError, OSError):
        app.logger.exception("Unable to load Gemini medication review")
        return jsonify({
            "status": "partial",
            "interaction_report": interaction_report,
            "gemini_status": "unavailable",
            "gemini_error": "Gemini review is unavailable",
        })

    try:
        review = reviewer.review_medications(clinical_context)
    except reviewer.MedicationReviewNotConfigured:
        return jsonify({
            "status": "partial",
            "interaction_report": interaction_report,
            "gemini_status": "unavailable",
            "gemini_error": "Gemini API key is not configured",
        })
    except reviewer.MedicationReviewUnavailable:
        app.logger.exception("Gemini medication review request failed")
        return jsonify({
            "status": "partial",
            "interaction_report": interaction_report,
            "gemini_status": "unavailable",
            "gemini_error": "Gemini review is unavailable",
        })
    except reviewer.InvalidMedicationReview:
        app.logger.exception("Gemini returned an invalid medication review")
        return jsonify({
            "status": "partial",
            "interaction_report": interaction_report,
            "gemini_status": "unavailable",
            "gemini_error": "Gemini returned an invalid review",
        })

    return jsonify({
        "status": "completed",
        "interaction_report": interaction_report,
        "gemini_status": "completed",
        "model": reviewer.selected_model(),
        "review": review.model_dump(mode="json"),
        "notice": (
            "Demo output only; not validated medical advice. "
            "A qualified clinician must review it."
        ),
    })


@app.route("/api/medications/normalize", methods=["POST"])
@doctor_required
def normalize_medication_name():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Medication name is required"}), 400

    try:
        normalized = load_ai_medication_normalizer()([{"name": name.strip()}])[0]
    except (ImportError, OSError):
        app.logger.exception("Unable to load the PolyGuard medication normalizer")
        return jsonify({"error": "Medication name assistance is unavailable"}), 503

    return jsonify(normalized.model_dump(mode="json"))


@app.route(
    "/api/patients/<int:patient_id>/medications/<int:medication_id>",
    methods=["DELETE"]
)
@doctor_required
def delete_medication(patient_id, medication_id):
    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    medication = db.session.get(Medication, medication_id)

    if not medication or medication.patient_id != patient_id:
        return jsonify({"error": "Medication not found"}), 404

    try:
        record_patient_activity(patient_id, "medication_removed")
        db.session.delete(medication)
        db.session.commit()

        return jsonify({
            "message": "Medication record deleted successfully"
        }), 200

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to delete medication"}), 500


# Doctor accounts

def create_demo_doctors():
    demo_doctors = [
        {
            "full_name": "Demo Doctor One",
            "email": "doc001@polyguard.demo",
            "registration_number": "DOC001",
            "password": "Demo@001",
            "status": "verified"
        },
        {
            "full_name": "Demo Doctor Two",
            "email": "doc002@polyguard.demo",
            "registration_number": "DOC002",
            "password": "Demo@002",
            "status": "pending"
        },
        {
            "full_name": "Demo Doctor Three",
            "email": "doc003@polyguard.demo",
            "registration_number": "DOC003",
            "password": "Demo@003",
            "status": "rejected"
        },
        {
            "full_name": "Demo Doctor Four",
            "email": "doc004@polyguard.demo",
            "registration_number": "DOC004",
            "password": "Demo@004",
            "status": "verified"
        }
    ]

    for data in demo_doctors:
        existing = Doctor.query.filter_by(
            registration_number=data["registration_number"]
        ).first()

        if existing:
            continue

        doctor = Doctor(
            full_name=data["full_name"],
            email=data["email"],
            registration_number=data["registration_number"],
            password_hash=generate_password_hash(data["password"]),
            verification_status=data["status"],
            is_demo=True
        )

        db.session.add(doctor)

    db.session.commit()


def create_admin():
    email = "admin@polyguard.demo"

    existing = Admin.query.filter_by(email=email).first()

    if existing:
        print("Admin account already exists.")
        return

    admin = Admin(
        full_name="PolyGuard Admin",
        email=email,
        password_hash=generate_password_hash("Admin@12345"),
        is_active=True
    )

    try:
        db.session.add(admin)
        db.session.commit()
        print("Initial admin account created.")

    except Exception:
        db.session.rollback()
        print("Unable to create admin account.")


@app.route("/api/doctors/register", methods=["POST"])
def register_doctor():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    full_name = data.get("full_name")
    email = data.get("email")
    registration_number = data.get("registration_number")
    password = data.get("password")

    if not all(isinstance(value, str) for value in [
        full_name, email, registration_number, password
    ]):
        return jsonify({"error": "All fields are required"}), 400

    full_name = full_name.strip()
    email = email.strip().lower()
    registration_number = registration_number.strip()

    if not full_name or not email or not registration_number or not password:
        return jsonify({"error": "All fields are required"}), 400

    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    if Doctor.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 409

    if Doctor.query.filter_by(
        registration_number=registration_number
    ).first():
        return jsonify({"error": "Registration number already registered"}), 409

    try:
        doctor = Doctor(
            full_name=full_name,
            email=email,
            registration_number=registration_number,
            password_hash=generate_password_hash(password),
            verification_status="pending",
            is_demo=False
        )

        db.session.add(doctor)
        db.session.commit()

        return jsonify({
            "message": "Registration successful. Your account is pending verification.",
            "doctor": {
                "id": doctor.id,
                "full_name": doctor.full_name,
                "email": doctor.email,
                "registration_number": doctor.registration_number,
                "verification_status": doctor.verification_status
            }
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Registration failed"}), 500


@app.route("/api/doctors/login", methods=["POST"])
def doctor_login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Valid JSON is required"}), 400

    login_id = data.get("login_id")
    password = data.get("password")

    if not isinstance(login_id, str) or not isinstance(password, str):
        return jsonify({"error": "Doctor ID/email and password are required"}), 400

    login_id = login_id.strip()

    if not login_id or not password:
        return jsonify({"error": "Doctor ID/email and password are required"}), 400

    doctor = Doctor.query.filter(
        (Doctor.registration_number == login_id) |
        (Doctor.email == login_id.lower())
    ).first()

    if not doctor or not doctor.password_hash:
        return jsonify({"error": "Invalid login credentials"}), 401

    if not check_password_hash(doctor.password_hash, password):
        return jsonify({"error": "Invalid login credentials"}), 401

    if doctor.verification_status == "pending":
        return jsonify({
            "error": "Your account is awaiting verification",
            "verification_status": "pending"
        }), 403

    if doctor.verification_status == "rejected":
        return jsonify({
            "error": "Your doctor verification was rejected",
            "verification_status": "rejected"
        }), 403

    if doctor.verification_status != "verified":
        return jsonify({"error": "Account verification status is invalid"}), 403

    token = generate_token(doctor.id, "doctor")

    return jsonify({
        "message": "Login successful",
        "token": token,
        "doctor": {
            "id": doctor.id,
            "full_name": doctor.full_name,
            "email": doctor.email,
            "registration_number": doctor.registration_number,
            "verification_status": doctor.verification_status,
            "role": "doctor"
        }
    }), 200


@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Valid JSON is required"}), 400

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({"error": "Email and password are required"}), 400

    email = email.strip().lower()

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    admin = Admin.query.filter_by(email=email).first()

    if not admin or not check_password_hash(admin.password_hash, password):
        return jsonify({"error": "Invalid email or password"}), 401

    if not admin.is_active:
        return jsonify({"error": "Admin account is inactive"}), 403

    token = generate_token(admin.id, "admin")

    return jsonify({
        "message": "Admin login successful",
        "token": token,
        "admin": {
            "id": admin.id,
            "full_name": admin.full_name,
            "email": admin.email,
            "role": "admin"
        }
    }), 200


def assign_missing_medical_ids():
    patients = Patient.query.filter(
        Patient.medical_id.is_(None)
    ).all()

    for patient in patients:
        patient.medical_id = generate_medical_id()

    if patients:
        db.session.commit()
        print(f"Assigned Medical IDs to {len(patients)} existing patients.")


def migrate_patient_medical_id():
    inspector = inspect(db.engine)
    if "patient" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("patient")}
    if "medical_id" not in columns:
        with db.engine.begin() as connection:
            connection.execute(
                db.text("ALTER TABLE patient ADD COLUMN medical_id VARCHAR(30)")
            )

    inspector = inspect(db.engine)
    unique_constraints = inspector.get_unique_constraints("patient")
    unique_indexes = inspector.get_indexes("patient")
    has_unique_medical_id = any(
        constraint.get("column_names") == ["medical_id"]
        for constraint in unique_constraints
    ) or any(
        index.get("unique")
        and index.get("column_names") == ["medical_id"]
        for index in unique_indexes
    )
    if not has_unique_medical_id:
        with db.engine.begin() as connection:
            connection.execute(db.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ux_patient_medical_id ON patient (medical_id)"
            ))


def migrate_patient_contact_details():
    inspector = inspect(db.engine)
    if "patient" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("patient")}
    missing_columns = {
        "phone": "VARCHAR(40)",
        "email": "VARCHAR(254)",
        "portal_access_code_hash": "VARCHAR(255)",
    }
    with db.engine.begin() as connection:
        for column, sql_type in missing_columns.items():
            if column not in columns:
                connection.execute(db.text(
                    f"ALTER TABLE patient ADD COLUMN {column} {sql_type}"
                ))


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        migrate_patient_medical_id()
        migrate_patient_contact_details()
        assign_missing_medical_ids()
        create_demo_doctors()
        create_admin()

    app.run(host="0.0.0.0", debug=False, port=5001)
