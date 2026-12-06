"""Production incident-to-regression-case conversion use cases."""

from __future__ import annotations

import uuid
from typing import Any

from classloom.domain.entities import IncidentConversionResult
from classloom.domain.incident_builder import build_regression_case_dict
from classloom.domain.ports import ClassloomRepository, SuiteSerializer


class IncidentUseCases:
    """Converts anonymized failure traces into YAML regression cases."""

    def __init__(
        self,
        *,
        store: ClassloomRepository,
        serializer: SuiteSerializer,
        default_org_id: str = "local",
    ) -> None:
        self._store = store
        self._serializer = serializer
        self._default_org_id = default_org_id

    def submit_incident(
        self,
        *,
        agent_id: str,
        source_system: str,
        raw_trace: dict[str, Any],
        suite_id: str | None = None,
        org_id: str | None = None,
    ) -> IncidentConversionResult:
        incident_id = f"inc_{uuid.uuid4().hex[:12]}"
        case_id = f"reg-{incident_id[-6:]}"
        case_dict = build_regression_case_dict(case_id, raw_trace)
        case_yaml = self._serializer.dump_case(case_dict)

        self._store.save_incident(
            incident_id=incident_id,
            org_id=org_id or self._default_org_id,
            agent_id=agent_id,
            source_system=source_system,
            raw_trace=raw_trace,
            converted_case_yaml=case_yaml,
        )

        if suite_id is not None:
            existing_yaml = self._store.get_suite_yaml(suite_id)
            if existing_yaml is not None:
                updated_suite, updated_yaml = self._serializer.append_case_to_suite_yaml(
                    existing_yaml, case_dict
                )
                self._store.upsert_suite(updated_suite, updated_yaml)

        return IncidentConversionResult(
            incident_id=incident_id,
            suite_id=suite_id,
            case_id=case_id,
            case_yaml=case_yaml,
        )
