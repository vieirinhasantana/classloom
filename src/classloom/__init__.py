"""classloom-oss package."""

from classloom._version import __version__
from classloom.application.eval_runner import EvalRunner
from classloom.application.service import ClassloomService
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
from classloom.domain.ports import TargetAdapter
from classloom.infrastructure.adapters import (
    A2ATargetAdapter,
    CompositeTargetAdapter,
    MCPTargetAdapter,
)
from classloom.infrastructure.config.settings import ClassloomSettings
from classloom.infrastructure.persistence import (
    ClassloomStore,
    PostgresClassloomStore,
    create_classloom_store,
)
from classloom.infrastructure.serialization.yaml_suite_serializer import load_suite_yaml
from classloom.interfaces.app import create_app, create_app_from_env
from classloom.interfaces.container import build_container

__all__ = [
    "__version__",
    "A2ATargetAdapter",
    "CaseAttemptResult",
    "CaseSummary",
    "ClassloomService",
    "ClassloomSettings",
    "ClassloomStore",
    "CompositeTargetAdapter",
    "EvalCase",
    "EvalRunReport",
    "EvalRunner",
    "EvalSuite",
    "ExpectedBehavior",
    "IncidentConversionResult",
    "MCPTargetAdapter",
    "PostgresClassloomStore",
    "SkillPack",
    "TargetAdapter",
    "TargetTrace",
    "build_container",
    "create_app",
    "create_app_from_env",
    "create_classloom_store",
    "evaluate_trace",
    "load_suite_yaml",
]
