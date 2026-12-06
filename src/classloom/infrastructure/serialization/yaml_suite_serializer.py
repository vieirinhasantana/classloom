"""YAML serialization adapter for EvalSuite and regression cases."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from classloom.domain.entities import EvalSuite


def load_suite_yaml(source: str | Path) -> EvalSuite:
    """Load and validate an EvalSuite from a YAML file path or YAML string."""
    if isinstance(source, Path):
        raw_text = source.read_text(encoding="utf-8")
    elif "\n" not in source and Path(source).is_file():
        raw_text = Path(source).read_text(encoding="utf-8")
    else:
        raw_text = source

    data = yaml.safe_load(raw_text)
    if not isinstance(data, dict):
        raise ValueError("suite.yaml must decode into a mapping")
    return EvalSuite.model_validate(data)


class YamlSuiteSerializer:
    """PyYAML implementation of SuiteSerializer."""

    def load_suite(self, source: str | Path) -> EvalSuite:
        return load_suite_yaml(source)

    def dump_suite(self, suite: EvalSuite) -> str:
        return yaml.safe_dump(suite.model_dump(mode="json"), sort_keys=False)

    def dump_case(self, case_dict: dict[str, Any]) -> str:
        return yaml.safe_dump(case_dict, sort_keys=False, allow_unicode=True)

    def append_case_to_suite_yaml(
        self, existing_yaml: str, case_dict: dict[str, Any]
    ) -> tuple[EvalSuite, str]:
        suite_data = yaml.safe_load(existing_yaml)
        suite_data.setdefault("cases", []).append(case_dict)
        updated_yaml = yaml.safe_dump(suite_data, sort_keys=False, allow_unicode=True)
        return load_suite_yaml(updated_yaml), updated_yaml
