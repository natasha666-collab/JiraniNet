# JiraniNet

**Connecting communities. Understanding networks. Empowering people.**

JiraniNet is an AI-assisted, offline-first community network intelligence platform designed to help communities understand, monitor and report connectivity problems.

It combines simulated network telemetry, resident-submitted connectivity reports and intelligent analysis to provide a clearer picture of network performance and community connectivity experiences.

## The Problem

Network monitoring systems often show technical performance data without capturing the actual experiences of the people using the network. Meanwhile, residents may experience connectivity problems without having a reliable way to report them or understand whether the network is affected.

JiraniNet aims to bridge this gap by combining technical network monitoring with community feedback.

## Core Capabilities

The project is being developed around four main capabilities:

### 1. NetworkWatch
A network monitoring dashboard designed to display network node status, performance metrics, historical telemetry and anomaly alerts.

### 2. Resident Ground-Truth Correlation
A resident reporting system that compares reported connectivity problems with available network telemetry.

Reports are classified as:
- **Corroborated:** Available telemetry shows an anomaly consistent with the reported problem.
- **Unverified:** Relevant telemetry exists, but no matching anomaly was detected.
- **Blind Spot:** Available telemetry is insufficient to evaluate the report.

### 3. Jirani AI
An AI-assisted interface designed to explain network measurements, alerts and report-correlation evidence in accessible language.

### 4. OfflineConnect
An offline-first resident experience designed to allow residents to submit reports when connectivity is unavailable and synchronize them when a connection returns.

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Database | SQLite, SQLAlchemy |
| Data processing | NumPy, Pandas |
| Testing | Pytest, Hypothesis |
| AI architecture | Provider-independent AI interface, MockAIProvider |
| Frontend | Planned web interface |
| Offline functionality | Planned Progressive Web App (PWA), Service Worker, IndexedDB |

## Project Structure

```text
JiraniNet/
├── backend/
│   ├── auth/
│   ├── models/
│   ├── routers/
│   ├── seed/
│   ├── services/
│   │   └── providers/
│   ├── config.py
│   ├── database.py
│   └── main.py
├── tests/
│   ├── unit/
│   └── conftest.py
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

The project structure will expand as the monitoring, reporting, AI and offline capabilities are implemented.

## Getting Started

### Prerequisites

- Python 3.14 or a compatible Python version.
- Git.
- PowerShell or another terminal.

### 1. Clone the repository

```bash
git clone https://github.com/natasha666-collab/JiraniNet.git
cd JiraniNet
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
```

### 3. Install dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the required demo tokens and application settings.

**Important:** Never commit your `.env` file or expose authentication tokens and API keys publicly.

### 5. Start the application

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Once the application starts, visit:

- Health check: `http://127.0.0.1:8000/api/health`
- API documentation: `http://127.0.0.1:8000/api/docs`

## Running Tests

Run the complete test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Run only authentication tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_auth.py -v
```

## Development Status

JiraniNet is currently under active development.

The initial foundation includes:
- FastAPI application setup.
- SQLite database initialization.
- Environment-based configuration.
- Demo role-based authentication.
- Mock AI provider architecture.
- Database seed metadata and idempotency checks.
- Automated unit tests.

The four main capabilities are planned for implementation and integration as development progresses.

## Security and Limitations

JiraniNet currently uses simplified demo authentication with administrator and resident tokens. This is intended for hackathon demonstration purposes and is not suitable for production deployment.

The default AI implementation is a mock provider. It does not represent a fully integrated external AI service.

The platform is a prototype and should not be treated as a production network monitoring or security system.

## Project Vision

JiraniNet aims to make network intelligence more community-centred by connecting technical network information with the experiences of the people who depend on that network.

**Connecting communities. Understanding networks. Empowering people.**