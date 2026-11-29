# PharmaLead AI — Enterprise Pharmaceutical Lead Intelligence Backend

Competition-grade FastAPI, PostgreSQL, Scikit-learn/XGBoost, and Google Gemini API backend built for the JNNCE PharmaLead AI problem statement.

## Architecture Overview

- **API Framework**: FastAPI + Pydantic v2 (`/api/v1/*`, interactive OpenAPI docs at `/api/v1/docs`)
- **Database**: Normalized 16-table PostgreSQL schema with SQLAlchemy 2.0 & Alembic migrations (`migrations/versions/001_initial_schema.py`)
- **Security & Compliance**: JWT HS256 authentication, bcrypt password hashing, 5-role RBAC (`admin`, `sales_manager`, `sales_rep`, `compliance_officer`, `analyst`), SlowAPI rate limiting, audit logging, patient PHI guard, promotional consent verification, and mandatory human approval before outreach
- **AI & ML Engines**:
  - **Module 1 (Capture & Enrichment)**: Multi-channel intake (manual, CSV batch, web form, event, distributor, business card / PDF document extraction) + deterministic NLP + Gemini structured JSON extraction (never fabricating missing organization data)
  - **Module 2 (3-Layer Qualification)**: Configurable Rule-Based Scoring Engine + Scikit-learn/XGBoost Conversion Predictor (activated only when trained on `>= 60` labeled records) + Explainable AI factor-level attributions
  - **Module 3 (Intelligent Assignment)**: Eligibility filter, territory matching, therapeutic/product expertise ranking, workload balancing, single-active-assignment lock, manager approval, and persistent notifications
  - **Module 4 (Gemini Sales Copilot)**: Official `google-genai` SDK with RBAC-scoped controlled function calling, structured JSON responses separating verified facts from recommendations and missing info, and token usage tracking
  - **Module 5 (Opportunity Intelligence)**: Stalled lead detection, conversion probability (`heuristic_estimate` vs `trained_ml_model`), risk classification, and weighted pipeline forecasting
  - **Module 6 (Management Analytics)**: Overview, conversion funnel, territory performance, rep workload, lead source effectiveness, and pipeline breakdowns with date/territory/rep filters

## Quickstart (Local / PostgreSQL)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with PostgreSQL DATABASE_URL, JWT_SECRET_KEY, and GEMINI_API_KEY

# Run database migrations
alembic -c migrations/alembic.ini upgrade head

# Generate synthetic dataset & train holdout-evaluated ML models
python datasets/generate_dataset.py
python -m app.ml.training.train_models --dataset datasets/synthetic_pharma_leads.csv

# Start FastAPI server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Running Tests

```bash
cd backend
pytest -v
```
