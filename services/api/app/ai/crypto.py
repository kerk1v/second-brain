from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.errors import ProblemException

ENVELOPE_PREFIX = "v1"


class CredentialCipherError(ValueError):
    """Raised when credential encryption keys are invalid or decryption fails."""


def _decode_key(value: str) -> bytes:
    try:
        raw = base64.b64decode(value, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise CredentialCipherError("Encryption key is not valid base64") from exc
    if len(raw) != 32:
        raise CredentialCipherError("Encryption key must decode to 32 bytes")
    return raw


def credential_hint(secret: str) -> str:
    if len(secret) <= 8:
        return "••••"
    return f"{secret[:3]}…{secret[-4:]}"


@dataclass(frozen=True)
class CredentialCipher:
    """AES-256-GCM envelope: ``v1:<key_id>:<nonce_b64>:<ciphertext_b64>``."""

    keys: dict[str, bytes]
    primary_key_id: str

    def __post_init__(self) -> None:
        if not self.keys:
            raise CredentialCipherError("No credential encryption keys configured")
        normalized: dict[str, bytes] = {}
        for key_id, value in self.keys.items():
            if isinstance(value, str):
                normalized[key_id] = _decode_key(value)
            elif isinstance(value, (bytes, bytearray)) and len(value) == 32:
                normalized[key_id] = bytes(value)
            else:
                raise CredentialCipherError("Encryption key must be 32 bytes")
        object.__setattr__(self, "keys", normalized)
        if self.primary_key_id not in normalized:
            raise CredentialCipherError("Primary encryption key id is not in the key set")

    def encrypt(self, secret: str) -> bytes:
        nonce = os.urandom(12)
        key = self.keys[self.primary_key_id]
        ciphertext = AESGCM(key).encrypt(
            nonce, secret.encode("utf-8"), self.primary_key_id.encode("utf-8")
        )
        payload = ":".join(
            (
                ENVELOPE_PREFIX,
                self.primary_key_id,
                base64.b64encode(nonce).decode(),
                base64.b64encode(ciphertext).decode(),
            )
        )
        return payload.encode("utf-8")

    def decrypt(self, blob: bytes) -> str:
        try:
            payload = blob.decode("utf-8")
            prefix, key_id, nonce_b64, ciphertext_b64 = payload.split(":", 3)
            if prefix != ENVELOPE_PREFIX:
                raise CredentialCipherError("Unsupported credential envelope")
            key = self.keys.get(key_id)
            if key is None:
                raise CredentialCipherError("Unknown credential encryption key id")
            nonce = base64.b64decode(nonce_b64, validate=True)
            ciphertext = base64.b64decode(ciphertext_b64, validate=True)
            plaintext = AESGCM(key).decrypt(nonce, ciphertext, key_id.encode("utf-8"))
            return plaintext.decode("utf-8")
        except CredentialCipherError:
            raise
        except InvalidTag as exc:
            raise CredentialCipherError("Credential could not be decrypted") from exc
        except Exception as exc:  # noqa: BLE001
            raise CredentialCipherError("Credential envelope is invalid") from exc

    @classmethod
    def from_settings(cls, settings) -> CredentialCipher:  # noqa: ANN001
        raw_key = getattr(settings, "ai_credential_encryption_key", None)
        if not raw_key:
            raise ProblemException(
                503,
                "ai-credentials-unconfigured",
                "Credential encryption is not configured on this server",
            )
        primary = getattr(settings, "ai_credential_key_id", None) or "v1"
        keys: dict[str, bytes] = {}
        previous_raw = getattr(settings, "ai_credential_previous_keys", None)
        if previous_raw:
            try:
                previous = json.loads(previous_raw)
            except json.JSONDecodeError as exc:
                raise CredentialCipherError(
                    "AI_CREDENTIAL_PREVIOUS_KEYS must be a JSON object"
                ) from exc
            if not isinstance(previous, dict):
                raise CredentialCipherError("AI_CREDENTIAL_PREVIOUS_KEYS must be a JSON object")
            for key_id, value in previous.items():
                try:
                    keys[str(key_id)] = _decode_key(str(value))
                except CredentialCipherError as exc:
                    raise CredentialCipherError(
                        f"Invalid previous credential key {key_id}"
                    ) from exc
        try:
            keys[primary] = _decode_key(raw_key)
        except CredentialCipherError as exc:
            raise ProblemException(
                503,
                "ai-credentials-unconfigured",
                "Credential encryption key is invalid",
            ) from exc
        try:
            return cls(keys=keys, primary_key_id=primary)
        except CredentialCipherError as exc:
            raise ProblemException(
                503, "ai-credentials-unconfigured", str(exc)
            ) from exc
