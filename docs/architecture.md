# NIRIKSHAK System Architecture

## Three Integrated Interfaces (Shared Backend & Database)
1. **Field Officer Mobile-First Application**: Dashboard, 7-step guided field testing workflow, real rear-camera capture with framing guide, OpenCV calibration/ROI adjustment, IndexedDB offline queue, device health.
2. **Command & Evidence Management Dashboard**: Supervisor and Forensic Reviewer dashboards, filterable records table, 6-tab evidence detail viewer, review workflow queue, Recharts analytics, offline-safe India geo overview, CSV/PDF reporting, and System Administrator console.
3. **Independent Evidence Verification Portal (`/verify`)**: Public/authorised Evidence ID lookup, uploaded ZIP package verification against the trusted public key registry, non-destructive tamper simulation demo.

## Database Schema (29 Normalized Tables)
Managed with SQLAlchemy 2.0 and Alembic migrations:
- Identity & RBAC: `roles`, `permissions`, `role_permissions`, `users`, `user_sessions`, `password_reset_tokens`, `organisational_units`, `devices`
- Kit Configuration: `testing_kits`, `kit_profiles`, `kit_profile_versions`, `reference_colour_patches`
- Field Testing & CV: `cases`, `samples`, `test_records`, `captured_images`, `image_calibrations`, `reaction_regions`, `analysis_results`, `analysis_warnings`
- Tamper-Evident Evidence & Ops: `trusted_signing_keys`, `evidence_manifests`, `digital_signatures`, `audit_logs`, `review_records`, `notifications`, `sync_jobs`, `export_records`, `system_configs`
