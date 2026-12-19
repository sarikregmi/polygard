from flask_cors import CORS
import os
from functools import wraps

from flask import Flask, jsonify, request
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from werkzeug.security import generate_password_hash, check_password_hash

from models import (
    db,
    Patient,
    Condition,
    Medication,
    Doctor,
    DoctorVerification,
    Admin
)

app = Flask(__name__)
CORS(app)

# ==============================
# DATABASE CONFIGURATION
# ==============================

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///polyguard.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get(
    "POLYGUARD_SECRET_KEY",
    "polyguard-local-development-secret"
)

db.init_app(app)


# ==============================
# TOKEN GENERATOR
# ==============================

def generate_token(user_id, role):
    serializer = URLSafeTimedSerializer(
        app.config["SECRET_KEY"],
        salt=f"polyguard-{role}-auth"
    )

    return serializer.dumps({
        "user_id": user_id,
        "role": role
    })


# ==============================
# DOCTOR AUTHENTICATION
# ==============================

def doctor_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):

        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return jsonify({
                "error": "Authentication token required"
            }), 401

        token = auth_header.split(" ", 1)[1].strip()

        if not token:
            return jsonify({
                "error": "Authentication token required"
            }), 401

        serializer = URLSafeTimedSerializer(
            app.config["SECRET_KEY"],
            salt="polyguard-doctor-auth"
        )

        try:
            payload = serializer.loads(token, max_age=3600)

        except SignatureExpired:
            return jsonify({
                "error": "Token expired. Please login again."
            }), 401

        except BadSignature:
            return jsonify({
                "error": "Invalid authentication token"
            }), 401

        if payload.get("role") != "doctor":
            return jsonify({
                "error": "Doctor access required"
            }), 403

        doctor = db.session.get(
            Doctor,
            payload.get("user_id")
        )

        if not doctor:
            return jsonify({
                "error": "Doctor account not found"
            }), 401

        if doctor.verification_status != "verified":
            return jsonify({
                "error": "Doctor account is not verified"
            }), 403

        return func(*args, **kwargs)

    return wrapper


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
@doctor_required
def register_patient():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required"
        }), 400

    name = data.get("name")
    age = data.get("age")
    gender = data.get("gender")

    if not isinstance(name, str) or not name.strip():
        return jsonify({
            "error": "Patient name is required"
        }), 400

    if isinstance(age, bool) or not isinstance(age, int):
        return jsonify({
            "error": "Age must be a whole number"
        }), 400

    if age < 0 or age > 120:
        return jsonify({
            "error": "Age must be between 0 and 120"
        }), 400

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
        return jsonify({
            "error": "Unable to register patient"
        }), 500


# ==============================
# GET ALL PATIENTS
# ==============================

@app.route("/api/patients", methods=["GET"])
@doctor_required
def get_patients():

    patients = Patient.query.order_by(
        Patient.id.desc()
    ).all()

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
# ADD CONDITION
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/conditions",
    methods=["POST"]
)
@doctor_required
def add_condition(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({
            "error": "Patient not found"
        }), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON is required"
        }), 400

    name = data.get("name")

    if not isinstance(name, str) or not name.strip():
        return jsonify({
            "error": "Condition name is required"
        }), 400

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
        return jsonify({
            "error": "Unable to add condition"
        }), 500


# ==============================
# GET PATIENT CONDITIONS
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/conditions",
    methods=["GET"]
)
@doctor_required
def get_conditions(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({
            "error": "Patient not found"
        }), 404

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
# ADD MEDICATION
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/medications",
    methods=["POST"]
)
@doctor_required
def add_medication(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({
            "error": "Patient not found"
        }), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON is required"
        }), 400

    name = data.get("name")
    dosage = data.get("dosage")
    frequency = data.get("frequency")

    if not isinstance(name, str) or not name.strip():
        return jsonify({
            "error": "Medication name is required"
        }), 400

    if dosage is not None and not isinstance(dosage, str):
        return jsonify({
            "error": "Dosage must be text"
        }), 400

    if frequency is not None and not isinstance(frequency, str):
        return jsonify({
            "error": "Frequency must be text"
        }), 400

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
        return jsonify({
            "error": "Unable to add medication"
        }), 500


# ==============================
# GET PATIENT MEDICATIONS
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/medications",
    methods=["GET"]
)
@doctor_required
def get_medications(patient_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({
            "error": "Patient not found"
        }), 404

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
# DELETE MEDICATION
# ==============================

@app.route(
    "/api/patients/<int:patient_id>/medications/<int:medication_id>",
    methods=["DELETE"]
)
@doctor_required
def delete_medication(patient_id, medication_id):

    patient = db.session.get(Patient, patient_id)

    if not patient:
        return jsonify({
            "error": "Patient not found"
        }), 404

    medication = db.session.get(
        Medication,
        medication_id
    )

    if not medication or medication.patient_id != patient_id:
        return jsonify({
            "error": "Medication not found"
        }), 404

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


# ==============================
# CREATE INITIAL ADMIN
# ==============================

def create_admin():

    email = "admin@polyguard.demo"

    existing = Admin.query.filter_by(
        email=email
    ).first()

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


# ==============================
# DOCTOR REGISTRATION
# ==============================

@app.route("/api/doctors/register", methods=["POST"])
def register_doctor():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "A valid JSON object is required"
        }), 400

    full_name = data.get("full_name")
    email = data.get("email")
    registration_number = data.get("registration_number")
    password = data.get("password")

    if not all(isinstance(value, str) for value in [
        full_name, email, registration_number, password
    ]):
        return jsonify({
            "error": "All fields are required"
        }), 400

    full_name = full_name.strip()
    email = email.strip().lower()
    registration_number = registration_number.strip()

    if not full_name or not email or not registration_number or not password:
        return jsonify({
            "error": "All fields are required"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must be at least 8 characters"
        }), 400

    if Doctor.query.filter_by(email=email).first():
        return jsonify({
            "error": "Email already registered"
        }), 409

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
        return jsonify({
            "error": "Registration failed"
        }), 500


# ==============================
# DOCTOR LOGIN
# ==============================

@app.route("/api/doctors/login", methods=["POST"])
def doctor_login():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON is required"
        }), 400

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

    doctor = Doctor.query.filter(
        (Doctor.registration_number == login_id) |
        (Doctor.email == login_id.lower())
    ).first()

    if not doctor or not doctor.password_hash:
        return jsonify({
            "error": "Invalid login credentials"
        }), 401

    if not check_password_hash(doctor.password_hash, password):
        return jsonify({
            "error": "Invalid login credentials"
        }), 401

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
        return jsonify({
            "error": "Account verification status is invalid"
        }), 403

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


# ==============================
# ADMIN LOGIN
# ==============================

@app.route("/api/admin/login", methods=["POST"])
def admin_login():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Valid JSON is required"
        }), 400

    email = data.get("email")
    password = data.get("password")

    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify({
            "error": "Email and password are required"
        }), 400

    email = email.strip().lower()

    if not email or not password:
        return jsonify({
            "error": "Email and password are required"
        }), 400

    admin = Admin.query.filter_by(email=email).first()

    if not admin or not check_password_hash(
        admin.password_hash,
        password
    ):
        return jsonify({
            "error": "Invalid email or password"
        }), 401

    if not admin.is_active:
        return jsonify({
            "error": "Admin account is inactive"
        }), 403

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


# ==============================
# START SERVER
# ==============================

if __name__ == "__main__":

    with app.app_context():
        db.create_all()
        create_demo_doctors()
        create_admin()

    app.run(debug=True, port=5001)
