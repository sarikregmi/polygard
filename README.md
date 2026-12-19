# PolyGuard 🏥

### Smarter Healthcare Record Management and Medication Safety

PolyGuard is a healthcare management platform designed to make patient medical records easier to store, access and understand.

The project combines digital patient record management with AI-assisted medication analysis. Doctors can manage patient information, review medical history and use AI-powered tools to identify potential medication-related concerns.

Built as a collaborative student project.

---

## 📌 Table of Contents

- [Overview](#-overview)
- [Problem Statement](#-problem-statement)
- [Features](#-features)
- [Technology Stack](#-technology-stack)
- [System Architecture](#-system-architecture)
- [Project Structure](#-project-structure)
- [Database Structure](#-database-structure)
- [API Documentation](#-api-documentation)
- [Security](#-security)
- [Installation and Setup](#-installation-and-setup)
- [Environment Configuration](#-environment-configuration)
- [Limitations](#-limitations)
- [Future Improvements](#-future-improvements)
- [Team](#-team)

## 🎯 Overview

PolyGuard aims to improve how healthcare information is organized and accessed.

The platform provides a centralized system for patient records, including:

- Personal patient information
- Medical conditions
- Medication records
- Clinical notes
- Patient activity history

It also includes an AI component that assists with medication analysis, normalization and potential drug interaction checks.

## ❗ Problem Statement

Patient medical information can be difficult to organize and retrieve when records are maintained separately.

Managing multiple medications can also make it harder to identify potential interactions and other medication-related concerns.

PolyGuard explores how digital record management and AI-assisted analysis can help address these challenges.

## ✨ Features

### Patient Management
- Register new patients.
- Generate unique Medical IDs.
- Search patients using their Medical ID.
- Update patient contact information.
- View patient medical records.

### Medical Records
- Add and manage medical conditions.
- Record medications, dosages and frequencies.
- Add clinical notes.
- View patient activity history.

### Doctor Authentication
- Doctor registration and login.
- Login using Doctor ID or email.
- Password hashing.
- Verification-status checking.
- Token-based authentication.

### Patient Portal
- Access patient records using Medical ID, phone number and email.
- View relevant medical information without exposing contact details in the returned record.

### AI-Assisted Features
- Patient medication analysis.
- Medication name normalization.
- Local medication interaction checking using DDInter data.
- AI-assisted medication review using Google Gemini.
- Combined medication review workflow.

**Important:** AI-generated results are intended for demonstration and decision support. They are not medical diagnoses or prescriptions.

## 🛠️ Technology Stack

| Component | Technologies |

| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Database | SQLite |
| ORM | Flask-SQLAlchemy |
| Authentication | ItsDangerous |
| Password Security | Werkzeug Security |
| AI Integration | Python, Google Gemini, OpenAI-compatible client |
| Data Validation | Pydantic |
| HTTP Requests | Requests, HTTPX |
| Medication Interaction Data | DDInter |

## 🏗️ System Architecture

PolyGuard is divided into three main components.

```text
              USER
                |
                v
        FRONTEND INTERFACE
         HTML / CSS / JS
                |
                v
          FLASK BACKEND
                |
        +-------+-------+
        |               |
        v               v
     DATABASE        AI COMPONENT
      SQLite          Python
        |               |
        |          +----+------+
        |          |           |
        |          v           v
        |       DDInter     Gemini
        |          |           |
        +----------+-----------+
                   |
                   v
             JSON RESPONSE
                   |
                   v
                FRONTEND
```

### How it works

1. Users interact with the frontend.
2. The frontend sends requests to the Flask backend.
3. The backend validates requests and handles authentication.
4. Patient information is stored or retrieved from SQLite.
5. When requested, the backend communicates with the AI component.
6. The AI component processes relevant information and returns structured results.
7. The backend sends the response to the frontend.

## 📂 Project Structure

```text
polygard/
│
├── ai_hop/
│   ├── app.py
│   ├── ai/
│   ├── schemas/
│   └── requirements.txt
│
├── back_end/
│   ├── app.py
│   ├── models.py
│   ├── requirements.txt
│   └── instance/
│
├── front_end/
│   ├── HTML files
│   ├── CSS files
│   └── JavaScript files
│
├── .vscode/
├── .gitignore
└── start.sh
```

## 🗄️ Database Structure

PolyGuard uses SQLite with Flask-SQLAlchemy to manage its database.

The main database models include:

| Model | Purpose |
|---|---|
| Patient | Stores patient information |
| Condition | Stores patient medical conditions |
| Medication | Stores medication details |
| ClinicalNote | Stores doctors' clinical notes |
| Doctor | Stores doctor account information |
| DoctorVerification | Stores doctor verification records |
| Admin | Stores administrator account information |
| PatientActivity | Records activities related to patient records |

The database uses relationships between patients, their medical information and the doctors responsible for relevant activities.

## 🔌 API Documentation

The backend provides REST API endpoints that communicate using JSON.

### General Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | API welcome message |
| GET | `/api/health` | Check backend health |
| GET | `/api/database-status` | Check database connection |

### Patient Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/patients` | Register a patient |
| GET | `/api/patients` | Retrieve patient list |
| GET | `/api/patients/medical-id/<medical_id>` | Search patient |
| PUT | `/api/patients/<id>/contact` | Update contact details |
| POST | `/api/patient-portal/access` | Access patient portal |

### Medical Record Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/patients/<id>/conditions` | Add a condition |
| GET | `/api/patients/<id>/conditions` | Retrieve conditions |
| POST | `/api/patients/<id>/medications` | Add medication |
| GET | `/api/patients/<id>/medications` | Retrieve medications |
| DELETE | `/api/patients/<id>/medications/<medication_id>` | Delete medication |
| POST | `/api/patients/<id>/notes` | Add clinical note |
| GET | `/api/patients/<id>/notes` | Retrieve clinical notes |
| GET | `/api/patients/<id>/activity` | Retrieve patient activity |

### AI Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/patients/<id>/analysis` | Analyze patient information |
| POST | `/api/patients/<id>/ai-review` | Request AI medication review |
| POST | `/api/patients/<id>/review` | Request combined medication review |
| POST | `/api/medications/normalize` | Normalize medication names |

### Authentication Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/doctors/register` | Register a doctor |
| POST | `/api/doctors/login` | Doctor login |
| POST | `/api/admin/login` | Administrator login |

**Authentication note:** Doctor-protected endpoints require a valid Bearer token in the Authorization header.

```http
Authorization: Bearer YOUR_TOKEN
```

## 🔐 Security

PolyGuard implements several basic security measures:

- **Password Hashing:** Werkzeug Security hashes passwords before storing them in the database.
- **Password Verification:** Passwords are checked against their stored hashes during login.
- **Token Authentication:** ItsDangerous generates signed authentication tokens.
- **Token Expiration:** Doctor authentication tokens expire after one hour.
- **Role Checking:** Doctor-protected routes check the authenticated user's role.
- **Doctor Verification:** Doctors with pending or rejected verification status cannot access protected doctor routes.
- **Input Validation:** Backend requests are checked before processing.
- **Database Relationships:** SQLAlchemy manages database operations and relationships.

This is an educational prototype, not a production-ready healthcare security system.

## 🚀 Installation and Setup

### Requirements

- Python 3.10 or newer
- Git
- pip
- A web browser

### 1. Clone the Repository

```bash
git clone https://github.com/sarikregmi/polygard.git
```

```bash
cd polygard
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

### 3. Activate the Environment

**Windows:**

```powershell
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
source .venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r back_end/requirements.txt
```

This installs the backend and AI component dependencies.

### 5. Configure Environment Variables

Configure the required API credentials and a secure application secret before using external AI services.

See the Environment Configuration section below.

### 6. Start the Project

On Linux or macOS, run:

```bash
chmod +x start.sh
./start.sh
```

The startup script launches the backend and frontend servers.

For Windows, start the backend and frontend separately.

**Backend terminal:**

```powershell
cd back_end
python app.py
```

**Frontend terminal:**

```powershell
cd front_end
python -m http.server 8000
```

### 7. Open the Application

Frontend:

```text
http://localhost:8000
```

Backend:

```text
http://localhost:5001
```

Backend health check:

```text
http://localhost:5001/api/health
```

## ⚙️ Environment Configuration

The application supports environment-based configuration.

| Variable | Purpose |
|---|---|
| `POLYGUARD_SECRET_KEY` | Flask application secret |
| `POLYGUARD_DATABASE_URI` | Database connection URI |
| AI provider API keys | Required for configured external AI services |

Never commit real API keys, passwords or production secrets to GitHub.

Use a separate secure configuration for deployment.

## ⚠️ Limitations

- This is a student project and an educational prototype.
- AI-generated assessments may contain errors.
- Medication interaction datasets may be incomplete.
- AI results require review by qualified healthcare professionals.
- The application has not undergone the security and compliance testing required for real-world medical deployment.
- SQLite is intended for the current prototype and may need replacement for larger deployments.

## 🔮 Future Improvements

- Stronger authentication and access controls.
- Improved patient privacy and consent management.
- More comprehensive medication interaction information.
- Additional medical data sources.
- Improved testing and error handling.
- Production-grade database and deployment infrastructure.
- Further improvements to the user interface.

## 👥 Team

PolyGuard is a collaborative project developed by a student team.

| Team Member         | Contribution |

| [Maroof and riwaj ] | Frontend Development |
| [jatin and sarik]   | Backend Development |
| [sarik regmi]       | AI Integration |

Update this section with the actual team members and their contributions.

## 📸 Screenshots

Add screenshots of the working application here.

Suggested screenshots:

- Landing page
- Doctor login
- Patient dashboard
- Patient medical records
- AI medication analysis

## 📄 License

This project is developed for educational and demonstration purposes.

A formal open-source license has not yet been specified.

---

**PolyGuard | Better Organized Healthcare Information.**
