"""Target invocation adapters for classloom-oss."""

from classloom.infrastructure.adapters.a2a_target_adapter import (
    A2ATargetAdapter,
    validate_target_url,
)
from classloom.infrastructure.adapters.mcp_target_adapter import (
    CompositeTargetAdapter,
    MCPTargetAdapter,
)

__all__ = [
    "A2ATargetAdapter",
    "CompositeTargetAdapter",
    "MCPTargetAdapter",
    "validate_target_url",
]
