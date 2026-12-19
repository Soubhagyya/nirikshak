"""Cryptographic Evidence Signing Service (SHA-256 + Ed25519 + Canonical JSON).

Production note:
  In this prototype, the server-side Ed25519 private key is persisted to the configured
  SIGNING_PRIVATE_KEY_PATH outside the web root and never returned by any API.
  For real government/NCB deployment, replace file-based key storage with an HSM,
  KMS (e.g. AWS CloudHSM / NIC HSM), or PKCS#11 token with dual-control key rotation.
"""

import base64
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import TrustedSigningKey


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonicalize_json(payload: Dict[str, Any]) -> str:
    """Deterministic RFC-8785-inspired canonical JSON serialization."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class KeyManager:
    def __init__(self) -> None:
        self._private_key: Ed25519PrivateKey | None = None
        self._public_key: Ed25519PublicKey | None = None
        self._public_pem: str = ""
        self._fingerprint: str = ""

    def _ensure_keys(self) -> Tuple[Ed25519PrivateKey, Ed25519PublicKey, str, str]:
        priv_path = Path(settings.SIGNING_PRIVATE_KEY_PATH)
        pub_path = Path(settings.SIGNING_PUBLIC_KEY_PATH)
        priv_path.parent.mkdir(parents=True, exist_ok=True)

        if self._private_key is None:
            if priv_path.exists() and pub_path.exists():
                self._private_key = serialization.load_pem_private_key(
                    priv_path.read_bytes(), password=None
                )
                self._public_key = serialization.load_pem_public_key(pub_path.read_bytes())
                self._public_pem = pub_path.read_text(encoding="utf-8")
            else:
                self._private_key = Ed25519PrivateKey.generate()
                self._public_key = self._private_key.public_key()
                priv_pem = self._private_key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
                pub_pem = self._public_key.public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo,
                )
                priv_path.write_bytes(priv_pem)
                pub_path.write_bytes(pub_pem)
                self._public_pem = pub_pem.decode("utf-8")

            der = self._public_key.public_bytes(
                encoding=serialization.Encoding.DER,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            self._fingerprint = sha256_bytes(der)

        return self._private_key, self._public_key, self._public_pem, self._fingerprint

    def get_key_id(self) -> str:
        return settings.SIGNING_KEY_ID

    def get_public_key_pem(self) -> str:
        _, _, pem, _ = self._ensure_keys()
        return pem

    def get_fingerprint(self) -> str:
        _, _, _, fp = self._ensure_keys()
        return fp

    def register_active_key(self, db: Session) -> TrustedSigningKey:
        key_id = self.get_key_id()
        _, _, pem, fp = self._ensure_keys()
        existing = db.query(TrustedSigningKey).filter(TrustedSigningKey.key_id == key_id).first()
        if existing:
            return existing
        rec = TrustedSigningKey(
            key_id=key_id,
            algorithm="Ed25519",
            public_key_pem=pem,
            fingerprint_sha256=fp,
            status="ACTIVE",
            is_demo_key=settings.DEMO_MODE,
            description=(
                "DEMONSTRATION server-side Ed25519 signing key. "
                "Replace with HSM/KMS-managed keys before operational government deployment."
            ),
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    def sign_canonical_payload(self, canonical_payload: str) -> tuple[str, str]:
        """Sign canonical UTF-8 payload using Ed25519. Returns (signature_b64, key_id)."""
        priv, _, _, _ = self._ensure_keys()
        sig_bytes = priv.sign(canonical_payload.encode("utf-8"))
        return base64.b64encode(sig_bytes).decode("ascii"), self.get_key_id()

    @staticmethod
    def verify_signature_with_pem(
        canonical_payload: str, signature_b64: str, public_key_pem: str
    ) -> bool:
        try:
            pub = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
            if not isinstance(pub, Ed25519PublicKey):
                return False
            sig_bytes = base64.b64decode(signature_b64.encode("ascii"))
            pub.verify(sig_bytes, canonical_payload.encode("utf-8"))
            return True
        except (InvalidSignature, ValueError, Exception):
            return False


key_manager = KeyManager()
