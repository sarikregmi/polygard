
from flask import Flask, jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash

from models import (
    db,
    Patient,
    Condition,
    Medication,
    Doctor,
    DoctorVerification
)

app = Flask(__name__)

# DATABASE CONFIGURATION
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///polyguard.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)


# ==============================
# HOME
# ==============================

@app.route("/")
def home():
    return jsonify({
        "message": "Welcome to PolyGuard API",
        "status": "running"
    })


# ==============================
# HEALTH CHECK
# ==============================

@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "project": "PolyGuard"
    })


# ==============================
# DATABASE STATUS
# ==============================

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
        return jsonify({
            "database": "disconnected"
        }), 500


# ==============================
# REGISTER PATIENT
# ==============================

@app.route("/api/patients", methods=["POST"])
def register_patient():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "A valid JSON object is required"}), 400

    name = data.get("name")
    age = data.get("age")
    gender = data.get("gender")

    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Patient name is required"}), 400

    if isinstance(age, bool) or not isinstance(age, int):
        return jsonify({"error": "Age must be a whole number"}), 400

    if age < 0 or age > 120:
        return jsonify({"error": "Age must be between 0 and 120"}), 400

    patient = Patient(
        name=name.strip(),
        age=age,
        gender=gender
    )

    try:
        db.session.add(patient)
        db.session.commit()

        return jsonify({
            "message": "Patient registered successfully",
            "patient": {
                "id": patient.id,
                "name": patient.name,
                "age": patient.age,
                "gender": patient.gender
            }
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to register patient"}), 500


# ==============================
# GET ALL PATIENTS
# ==============================

@app.route("/api/patients", methods=["GET"])
def get_patients():

    patients = Patient.query.order_by(Patient.id.desc()).all()

    return jsonify({
        "total": len(patients),
        "patients": [
            {
                "id": p.id,
                "name": p.name,
                "age": p.age,
                "gender": p.gender
            }
            for p in patients
        ]
    })


# ==============================
# ADD CONDITION TO PATIENT
# ==============================

@app.route("/api/patients/<int:patient_id>/conditions", methods=["POST"])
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


# ==============================
# GET PATIENT CONDITIONS
# ==============================

@app.route("/api/patients/<int:patient_id>/conditions", methods=["GET"])
def get_conditions(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    return jsonify({
        "patient_id": patient.id,
        "patient_name": patient.name,
        "conditions": [
            {
                "id": c.id,
                "name": c.name
            }
            for c in patient.conditions
        ]
    })


# ==============================
# ADD MEDICATION TO PATIENT
# ==============================

@app.route("/api/patients/<int:patient_id>/medications", methods=["POST"])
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
        db.session.commit()

        return jsonify({
            "message": "Medication added successfully",
            "medication": {
                "id": medication.id,
                "name": medication.name,
                "dosage": medication.dosage,
                "frequency": medication.frequency,
                "patient_id": medication.patient_id
            }
        }), 201

    except Exception:
        db.session.rollback()
        return jsonify({"error": "Unable to add medication"}), 500


# ==============================
# GET PATIENT MEDICATIONS
# ==============================

@app.route("/api/patients/<int:patient_id>/medications", methods=["GET"])
def get_medications(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    return jsonify({
        "patient_id": patient.id,
        "patient_name": patient.name,
        "medications": [
            {
                "id": m.id,
                "name": m.name,
                "dosage": m.dosage,
                "frequency": m.frequency
            }
            for m in patient.medications
        ]
    })


# ==============================
# DELETE PATIENT MEDICATION
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/medications/<int:medication_id>",
    methods=["DELETE"]
)
def delete_medication(patient_id, medication_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    medication = db.session.get(Medication, medication_id)

    if not medication or medication.patient_id != patient_id:
        return jsonify({"error": "Medication not found"}), 404

    try:
        db.session.delete(medication)
        db.session.commit()

        return jsonify({
            "message": "Medication record deleted successfully"
        }), 200

    except Exception:
        db.session.rollback()
        return jsonify({
            "error": "Unable to delete medication"
        }), 500


# ==============================
# CREATE DEMO DOCTORS
# ==============================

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

        existing_doctor = Doctor.query.filter_by(
            registration_number=data["registration_number"]
        ).first()

        if existing_doctor:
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


# ==============================
# DOCTOR REGISTRATION
# ==============================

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
        return jsonify({
            "error": "Password must be at least 8 characters"
        }), 400

    if Doctor.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 409

    if Doctor.query.filter_by(
        registration_number=registration_number
    ).first():
        return jsonify({
            "error": "Registration number already registered"
        }), 409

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


# ==============================
# DOCTOR LOGIN
# LOGIN WITH DOCTOR ID OR EMAIL
# ==============================

@app.route("/api/doctors/login", methods=["POST"])
def doctor_login():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Valid JSON is required"}), 400

    login_id = data.get("login_id")
    password = data.get("password")

    if not isinstance(login_id, str) or not isinstance(password, str):
        return jsonify({
            "error": "Doctor ID/email and password are required"
        }), 400

    login_id = login_id.strip()

    if not login_id or not password:
        return jsonify({
            "error": "Doctor ID/email and password are required"
        }), 400

    # Search by registration number OR email
    doctor = Doctor.query.filter(
        (Doctor.registration_number == login_id) |
        (Doctor.email == login_id.lower())
    ).first()

    if not doctor or not doctor.password_hash:
        return jsonify({
            "error": "Invalid login credentials"
        }), 401

    # Check password
    if not check_password_hash(doctor.password_hash, password):
        return jsonify({
            "error": "Invalid login credentials"
        }), 401

    # Check verification status
    if doctor.verification_status == "pending":
        return jsonify({
            "error": "Your account is awaiting admin verification",
            "verification_status": "pending"
        }), 403

    if doctor.verification_status == "rejected":
        return jsonify({
            "error": "Your doctor verification was rejected",
            "verification_status": "rejected"
        }), 403

    if doctor.verification_status != "verified":
        return jsonify({
            "error": "Account verification status is invalid"
        }), 403

    return jsonify({
        "message": "Login successful",
        "doctor": {
            "id": doctor.id,
            "full_name": doctor.full_name,
            "email": doctor.email,
            "registration_number": doctor.registration_number,
            "verification_status": doctor.verification_status
        }
    }), 200


# ==============================
# START SERVER
# ==============================

if __name__ == "__main__":

    with app.app_context():
        db.create_all()
        create_demo_doctors()

    app.run(debug=True, port=5001)
