


from flask import Flask, jsonify, request
from werkzeug.security import generate_password_hash
from models import db, Patient, Condition, Medication, Doctor

app = Flask(__name__)

# DATABASE CONFIGURATION
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///polyguard.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)


# HOME
@app.route("/")
def home():
    return jsonify({
        "message": "Welcome to PolyGuard API",
        "status": "running"
    })


# HEALTH CHECK
@app.route("/api/health")
def health():
    return jsonify({
        "status": "healthy",
        "project": "PolyGuard"
    })


# DATABASE STATUS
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


# REGISTER PATIENT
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


# GET ALL PATIENTS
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


# ADD CONDITION TO PATIENT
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


# GET PATIENT CONDITIONS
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


# ADD MEDICATION TO PATIENT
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


# GET PATIENT MEDICATIONS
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


# DELETE PATIENT MEDICATION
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

# START SERVER
if __name__ == "__main__":

    with app.app_context():
        db.create_all()

    app.run(debug=True, port=5001)



