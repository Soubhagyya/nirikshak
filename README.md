# NIRIKSHAK — Digital Field Drug Testing & Forensic Evidence Management Platform

> **Ministry of Home Affairs, Government of India — Narcotics Control Bureau**  
> **Smart India Hackathon 2026 · Problem Statement ID: 26231**  
> **Title:** Digital Companion for Field Drug Testing | **Category:** Software | **Theme:** MedTech / BioTech / HealthTech

---

## Overview

**NIRIKSHAK** (`निरीक्षक`) is an offline-capable, mobile-first, cryptographically verifiable digital companion that works **alongside existing colorimetric field drug-testing kits** (requiring **zero new hardware**). It reduces subjective visual interpretation, guides standardized reference colour-card capture, runs real OpenCV CIELAB/CIEDE2000 (ΔE00) calibration and configurable analysis, preserves immutable original photographs with SHA-256 hashing and Ed25519 digital signatures, maintains an append-only hash-chained audit trail, and enables independent third-party evidence verification.

### Scientific & Legal Safeguards
- Does **not** replace existing chemical test kits or require new hardware.
- Does **not** claim independent substance identification.
- Displays **"Presumptive field-test result only. Laboratory confirmatory testing is required."** prominently across screens and PDF reports.
- Uses clearly labelled **synthetic demonstration profiles (`DEMO_SYNTHETIC`)** — never invents drug-specific chemical thresholds or claims unvalidated accuracy.
- Never silently converts `INCONCLUSIVE`, `INVALID IMAGE`, or `MANUAL REVIEW REQUIRED` into positive or negative.
- Preserves original machine-generated outcomes separately from officer annotations and forensic review decisions.

---

## Architecture Summary

- **Frontend (`/frontend`)**: React 18, TypeScript, Vite, Tailwind CSS, Lucide icons, TanStack Query, Zustand, Recharts, QRCode, native IndexedDB offline sync queue & Service Worker app shell.
- **Backend (`/backend`)**: FastAPI, Pydantic v2, SQLAlchemy 2.0 (29 normalized tables), Alembic migrations, Argon2 password hashing, JWT + refresh-token rotation, OpenCV (`opencv-python-headless`), NumPy, Pillow, `cryptography` (Ed25519), ReportLab PDF, `qrcode`.
- **Database**: PostgreSQL 16 (via Docker Compose / `DATABASE_URL`) with seamless SQLite support for zero-daemon local development & testing.

See detailed docs in [`docs/`](docs/):
- [`docs/architecture.md`](docs/architecture.md)
- [`docs/image-processing.md`](docs/image-processing.md)
- [`docs/evidence-integrity.md`](docs/evidence-integrity.md)
- [`docs/security.md`](docs/security.md)
- [`docs/api-documentation.md`](docs/api-documentation.md)
- [`docs/deployment.md`](docs/deployment.md)

---

## Local Quick Start (Development)

### 1. Backend
```bash
cd backend
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
.venv/Scripts/alembic.exe upgrade head
.venv/Scripts/python.exe -m app.seed
.venv/Scripts/uvicorn.exe app.main:app --reload --port 8000
```
API Swagger docs: `http://localhost:8000/docs`

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Web App: `http://localhost:5173`

### 3. Docker Compose (PostgreSQL + Backend + Nginx Frontend)
```bash
cp .env.example .env
docker compose -f infrastructure/docker-compose.yml up --build
```
Web App: `http://localhost:3000` | API: `http://localhost:8000/docs`

---

## Local Demo Credentials (`DEMO_MODE=true` ONLY)

Password for all demo accounts: **`Nirikshak@2026`**

| Role | Operator ID | Email | Unit |
|---|---|---|---|
| Field Officer | `NCB-OFF-101` | `arjun.mehta@ncb-demo.gov.in` | Delhi Zonal Unit |
| Field Officer | `NCB-OFF-102` | `priya.nair@ncb-demo.gov.in` | Mumbai Zonal Unit |
| Field Officer | `NCB-OFF-103` | `rohan.deshmukh@ncb-demo.gov.in` | Bengaluru Zonal Unit |
| Supervisor | `NCB-SUP-201` | `vikram.rao@ncb-demo.gov.in` | Delhi Zonal Unit |
| Forensic Reviewer | `NCB-REV-301` | `ananya.iyer@ncb-demo.gov.in` | NCB HQ Forensics |
| System Administrator | `NCB-ADM-001` | `admin@ncb-demo.gov.in` | NCB HQ Forensics |

> **Security warning:** These credentials and the generated `keys/ed25519_private.pem` are strictly for local hackathon demonstration. Rotate secrets and migrate signing keys to an HSM/KMS before any real deployment.

---

## Running Automated Tests

```bash
cd backend
.venv/Scripts/pytest.exe -v
```
```bash
cd frontend
npm run build
```

---

## Honest Prototype Limitations

1. **Synthetic Reference Profiles**: Included profiles use illustrative synthetic colour clusters to prove the OpenCV calibration and CIEDE2000 pipeline without inventing real chemical reaction thresholds.
2. **Client-Side Timestamps & GPS**: Browser clocks and GPS readings are client-supplied metadata and cannot independently prove physical presence or true capture time without hardware attestation / RFC 3161 trusted timestamping.
3. **Key Management**: Private Ed25519 keys are stored on the server filesystem for local demo; real government deployments must use FIPS-validated HSMs / KMS with dual-control rotation.
4. **Offline Mode**: Records captured offline are queued in IndexedDB and clearly labelled as **not yet server-signed** until synchronized.
