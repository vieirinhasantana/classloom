"""Pure domain layer exports for classloom-oss."""

from classloom.domain.entities import (
    CaseAttemptResult,
    CaseSummary,
    EvalCase,
    EvalRunReport,
    EvalSuite,
    ExpectedBehavior,
    IncidentConversionResult,
    SkillPack,
    TargetTrace,
)
from classloom.domain.evaluator import evaluate_trace
from classloom.domain.incident_builder import build_regression_case_dict
from classloom.domain.ports import (
    ClassloomRepository,
    SkillPackCatalog,
    SuiteSerializer,
    TargetAdapter,
)

__all__ = [
    "CaseAttemptResult",
    "CaseSummary",
    "ClassloomRepository",
    "EvalCase",
    "EvalRunReport",
    "EvalSuite",
    "ExpectedBehavior",
    "IncidentConversionResult",
    "SkillPack",
    "SkillPackCatalog",
    "SuiteSerializer",
    "TargetAdapter",
    "TargetTrace",
    "build_regression_case_dict",
    "evaluate_trace",
]
