"""Post-quantum ML-DSA-65 trust attestation badge issuance and verification use cases."""

from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from typing import Any

from core_auth import (
    AuthVerificationError,
    MLDSAKeyPair,
    PublicKeyInput,
    RevocationStore,
    TrustAttestationPayload,
    sign_attestation,
    verify_attestation,
)

from classloom.domain.entities import EvalRunReport


class BadgeVerificationUseCase:
    """Issues and verifies post-quantum ML-DSA-65 trust badges with revocation support."""

    def __init__(
        self,
        *,
        trusted_public_keys: list[PublicKeyInput] | None = None,
        revoked_badge_ids: set[str] | None = None,
        signing_key: MLDSAKeyPair | None = None,
        revocation_store: RevocationStore | None = None,
        issuer: str = "agent-suite-oss",
    ) -> None:
        self.trusted_public_keys: list[PublicKeyInput] = list(trusted_public_keys or [])
        self.signing_key = signing_key
        if signing_key is not None:
            self.trusted_public_keys.append(signing_key.public_pem())
        self.revoked_badge_ids: set[str] = set(revoked_badge_ids or set())
        self._revocation_store = revocation_store
        self._issuer = issuer

    def issue_badge(
        self,
        *,
        run_report: EvalRunReport,
        agent_id: str,
        agent_card_hash: str,
        level: str = "verified-v1",
        ttl_days: int = 30,
    ) -> dict[str, Any]:
        """Sign a verifiable ML-DSA-65 trust attestation for a passing evaluation run."""
        if self.signing_key is None:
            raise RuntimeError("Badge signing key is not configured")
        if not run_report.passed:
            raise PermissionError("Cannot issue badge for a failed evaluation run")

        now = datetime.now(UTC)
        expires_at = now + timedelta(days=max(1, ttl_days))
        attestation_id = f"att_{uuid.uuid4().hex[:12]}"
        payload = TrustAttestationPayload(
            attestation_id=attestation_id,
            agent_id=agent_id,
            agent_card_hash=agent_card_hash,
            suite_id=run_report.suite_id,
            level=level,
            score=run_report.overall_score,
            issuer=self._issuer,
            issued_at=now,
            expires_at=expires_at,
        )
        token = sign_attestation(payload, self.signing_key)
        return {
            "attestation_id": attestation_id,
            "token": token,
            "agent_id": agent_id,
            "suite_id": run_report.suite_id,
            "level": level,
            "score": run_report.overall_score,
            "expires_at": expires_at.isoformat(),
        }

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
        if self._revocation_store is not None:
            merged_revoked.update(self._revocation_store.list_revoked())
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
