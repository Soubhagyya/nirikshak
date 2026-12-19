# Evidence Integrity & Cryptographic Design

## 1. Immutable Original Image Hashing
Immediately on capture/receipt, the backend computes `SHA-256` over the **exact original unmodified bytes** stored on disk — never from a resized thumbnail or preview.

## 2. Canonical Manifest & Ed25519 Digital Signature
Upon submission, the server builds a deterministic canonical JSON payload (`sort_keys=True, separators=(",", ":")`) containing:
- `evidence_id`, `case_id`, `sample_reference_id`
- `image_sha256`, `image_size_bytes`
- `operator_id`, `unit_code`
- `capture_timestamp`, `server_received_at`, `location_metadata`
- `kit_id`, `kit_batch_number`, `analysis_profile_id`, `analysis_profile_version`, `analysis_profile_validation_status`
- `analysis_result`, `classifier_mode`, `record_version`, `is_demo_record`

The canonical string is hashed with SHA-256 and signed server-side with **Ed25519**. Private keys are never returned by any API.

## 3. Append-Only Hash-Chained Audit Trail
Each audit event links to `previous_hash` (genesis: `0`×64). Reordering, deletion, or modifying any historical record causes `POST /api/audit/verify` and `POST /api/evidence/{id}/verify` to fail immediately with `AUDIT CHAIN BROKEN`.

## 4. Independent ZIP Verification
Exported packages include `original_image.*`, `calibrated_image.png`, `roi_crop.png`, `manifest.json`, `signature.json`, `analysis_report.json`, `audit_trail.json`, and `verification_snapshot.json`. `POST /api/evidence/verify-package` validates strictly against NIRIKSHAK's trusted public key registry — never trusting an embedded public key.

## Verification Limitation Notice
A valid signature proves integrity relative to the server signing key at signing time. It does not independently certify physical presence, accurate device clocks, or scientific substance confirmation.
