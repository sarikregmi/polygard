
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    conditions = db.relationship(
        "Condition", backref="patient", cascade="all, delete-orphan"
    )

    medications = db.relationship(
        "Medication", backref="patient", cascade="all, delete-orphan"
    )


class Condition(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False
    )


class Medication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(50))
    frequency = db.Column(db.String(100))
    patient_id = db.Column(
        db.Integer, db.ForeignKey("patient.id"), nullable=False
    )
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