# PharmaLead AI — frontend-compatible backend

This backend retains the original normalized FastAPI/SQLAlchemy services and adds a compatibility adapter for the standalone TSX frontend. The other frontend bundled in the original ZIP is not used by this adapter.

## Frontend contract implemented

| Frontend call | Backend support |
|---|---|
| `GET /api/v1/leads` | Returns frontend camelCase lead objects |
| `POST /api/v1/leads` | Maps organization/contact/product fields into normalized lead records; returns the lead object |
| `PATCH /api/v1/leads/{id}` | Partial lead update using the frontend field names |
| `GET /api/v1/representatives` | Returns frontend representative shape |
| `POST /api/v1/assignments` | Creates an assignment using `lead_id`, `rep_id`, and `method` |
| `POST /api/v1/assignments/approvals/{id}` | Persists Approved/Rejected decision for an assignment |
| `POST /api/v1/ai/score/{id}` | Runs the existing explainable scoring service and returns frontend score fields |
| `POST /api/v1/ai/copilot/chat` | Runs the existing copilot service and includes the `reply` property expected by TSX |
| `POST /api/v1/auth/login`, `/register` | Accepts the frontend auth payload and returns bearer token + frontend user shape |

The original canonical endpoints and domain services remain in the project. The adapter is registered before the canonical routers so the TSX contract wins on overlapping paths.

## Local setup (Windows PowerShell)

1. Open PowerShell in this `backend` folder.
2. Create a virtual environment:

   ```powershell
   py -m venv .venv
   ```
3. Activate it:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
4. Install packages:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
5. Create `.env` from `.env.example`. Set `JWT_SECRET_KEY` to a long random value. Add `GEMINI_API_KEY` only if you want Gemini-powered copilot features.
6. Create the local SQLite tables:

   ```powershell
   python setup_db.py
   ```
7. Start the API:

   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
8. Open API docs at `http://127.0.0.1:8000/api/v1/docs`; health check at `http://127.0.0.1:8000/health`.
9. Set the frontend API base URL to `http://localhost:8000/api/v1`.
10. Register an account from the frontend, then sign in. The database starts empty; create representative records through the existing secured representative endpoint/admin workflow before testing assignment.

## Important notes

- SQLite is the out-of-box local-development database. PostgreSQL can be used by setting `DATABASE_URL` to a PostgreSQL SQLAlchemy URL and installing/configuring PostgreSQL.
- AI scoring uses the project's rule/ML scoring engine. If no trained model is available, its model component may fall back according to the existing engine implementation.
- Copilot requires a valid server-side `GEMINI_API_KEY`; without it the endpoint may return a service/configuration error. Do not put the key in frontend code.
- Approval IDs are persisted assignment IDs. The current TSX demo approval cards are in-memory and are not automatically loaded from an approvals-list endpoint; this adapter supports decisions once an assignment ID is supplied.
- Frontend display history is currently returned as an empty list by the adapter; audit events are still recorded in the backend audit repository. A dedicated lead-history API/UI mapping is a future enhancement.
- This is an integration adapter, not a claim of regulatory certification or production readiness. Review authentication roles, privacy controls, consent, deployment secrets, database migrations, and tests before real organizational use.
