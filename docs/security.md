# Security & Privacy Controls

## Implemented Controls
- **Authentication**: Argon2id password hashing, JWT access tokens, opaque refresh tokens with rotation and **replay-reuse family revocation**.
- **Account Protection**: Lockout after repeated failed attempts (`ACCOUNT_LOCKOUT_ATTEMPTS`), sliding-window rate limiting middleware, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- **RBAC**: Server-side role & ownership checks on every endpoint and image serving route (`/api/images/{id}`).
- **Upload Security**: MIME allowlist, file size caps, OpenCV image decoding validation.
- **Privacy**: Unauthenticated public verification redacts officer identity, exact GPS coordinates, and case references. Aggregate analytics exports exclude personal case details.
- **Auditability**: Append-only hash-chained audit logs for logins, cases, captures, calibration, analysis, signing, reviews, exports, and admin actions.

## Production Hardening Requirements (Government / NCB Deployment)
1. Store Ed25519 private keys in a FIPS 140-3 HSM / NIC KMS with dual-control rotation.
2. Enforce TLS 1.3 everywhere and encrypted-at-rest PostgreSQL volumes / object storage (WORM / S3 Object Lock for original evidence).
3. Replace in-memory rate limiting with Redis-backed shared rate limiting behind WAF/reverse proxy.
4. Add RFC 3161 trusted time-stamping authority (TSA) countersignatures for independent capture-time attestation.
5. Conduct independent VAPT & STQC certification and integrate formally validated CFSL reference colour profiles.
