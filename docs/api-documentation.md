# API Documentation Reference

Full interactive OpenAPI/Swagger documentation is automatically served at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

Key endpoint groups:
- **Auth**: `/api/auth/login`, `/api/auth/refresh`, `/api/auth/logout`, `/api/auth/me`, `/api/auth/forgot-password`, `/api/auth/reset-password`
- **Cases & Field Tests**: `/api/cases`, `/api/tests`, `/api/tests/{id}/capture`, `/api/tests/{id}/calibrate`, `/api/tests/{id}/analyse`, `/api/tests/{id}/submit`, `/api/sync/upload`, `/api/fixtures/{scenario}`, `/api/images/{id}`
- **Evidence & Verification**: `/api/evidence/trusted-keys`, `/api/evidence/{id}`, `/api/evidence/{id}/manifest`, `/api/evidence/{id}/verify`, `/api/evidence/verify-package`, `/api/evidence/{id}/export`, `/api/evidence/{id}/report-pdf`
- **Reviews**: `/api/reviews`, `/api/reviews/{id}/comment`, `/api/reviews/{id}/decision`
- **Kits & Admin**: `/api/kits`, `/api/kits/{id}/profiles`, `/api/units`, `/api/admin/users`, `/api/admin/roles`, `/api/admin/units`, `/api/admin/kits`, `/api/admin/profiles`, `/api/admin/configs`, `/api/admin/keys`
- **Analytics, Notifications & Audit**: `/api/analytics/overview`, `/api/analytics/trends`, `/api/analytics/outcomes`, `/api/analytics/geo`, `/api/reports/export-csv`, `/api/reports/analytics-pdf`, `/api/notifications`, `/api/audit`, `/api/audit/verify`
