"""Post-quantum ML-DSA-65 trust attestation badge verification use case."""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from core_auth import AuthVerificationError, PublicKeyInput, verify_attestation


class BadgeVerificationUseCase:
    """Verifies post-quantum ML-DSA-65 trust badges against configured keys and revocation list."""

    def __init__(
        self,
        *,
        trusted_public_keys: list[PublicKeyInput] | None = None,
        revoked_badge_ids: set[str] | None = None,
    ) -> None:
        self.trusted_public_keys: list[PublicKeyInput] = list(trusted_public_keys or [])
        self.revoked_badge_ids: set[str] = set(revoked_badge_ids or set())

    def verify_badge(
        self,
        token: str,
        *,
        public_key: PublicKeyInput | None = None,
        required_level: str | None = None,
        expected_agent_id: str | None = None,
        expected_card_hash: str | None = None,
        revoked_ids: Collection[str] | None = None,
    ) -> dict[str, Any]:
        keys: list[PublicKeyInput] = (
            [public_key] if public_key is not None else list(self.trusted_public_keys)
        )
        if not keys:
            return {"valid": False, "error": "No trusted public key configured"}

        merged_revoked = set(self.revoked_badge_ids)
        if revoked_ids is not None:
            merged_revoked.update(revoked_ids)

        last_error = "Verification failed"
        for key in keys:
            try:
                att = verify_attestation(
                    token,
                    key,
                    required_level=required_level,
                    expected_agent_id=expected_agent_id,
                    expected_card_hash=expected_card_hash,
                    revoked_ids=merged_revoked,
                )
                return {"valid": True, "attestation": att.model_dump(mode="json")}
            except AuthVerificationError as exc:
                last_error = str(exc)
        return {"valid": False, "error": last_error}
