
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


# ==============================
# PATIENT
# ==============================

class Patient(db.Model):
    
    id = db.Column(db.Integer, primary_key=True)
    medical_id = db.Column(db.String(30), unique=True, nullable=True)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(20))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(254))
    portal_access_code_hash = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    conditions = db.relationship(
        "Condition", backref="patient", cascade="all, delete-orphan"
    )

    medications = db.relationship(
        "Medication", backref="patient", cascade="all, delete-orphan"
    )
    clinical_notes = db.relationship(
        "ClinicalNote", backref="patient", cascade="all, delete-orphan"
    )


# ==============================
# CONDITION
# ==============================

class Condition(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False
    )


# ==============================
# MEDICATION
# ==============================

class Medication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(50))
    frequency = db.Column(db.String(100))
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False
    )


class PatientActivity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False, index=True
    )
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctor.id"), nullable=False
    )
    action = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    doctor = db.relationship("Doctor")


class ClinicalNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False, index=True
    )
    doctor_id = db.Column(
        db.Integer, db.ForeignKey("doctor.id"), nullable=False
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    doctor = db.relationship("Doctor")


# ==============================
# DOCTOR
# ==============================

class Doctor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

    registration_number = db.Column(
        db.String(50), unique=True, nullable=False
    )

    password_hash = db.Column(db.String(255), nullable=True)

    verification_status = db.Column(
        db.String(20), default="pending", nullable=False
    )

    is_demo = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ==============================
# ADMIN
# ==============================

class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)

    password_hash = db.Column(db.String(255), nullable=False)

    is_active = db.Column(db.Boolean, default=True, nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ==============================
# DOCTOR VERIFICATION RECORD
# ==============================

class DoctorVerification(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    doctor_id = db.Column(
        db.Integer,
        db.ForeignKey("doctor.id"),
        nullable=False
    )

    review_status = db.Column(
        db.String(20), default="pending", nullable=False
    )

    review_notes = db.Column(db.Text, nullable=True)

    reviewed_by = db.Column(
        db.Integer,
        db.ForeignKey("admin.id"),
        nullable=True
    )

    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    doctor = db.relationship(
        "Doctor", backref="verification_records"
    )

    admin = db.relationship(
        "Admin", backref="reviewed_verifications"
    )
