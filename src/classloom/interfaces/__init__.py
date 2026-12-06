"""Delivery interfaces for classloom-oss (MCP, A2A, HTTP REST, CLI, DI container)."""

from classloom.interfaces.app import create_app, create_app_from_env
from classloom.interfaces.cli import main
from classloom.interfaces.container import ClassloomContainer, build_container

__all__ = [
    "ClassloomContainer",
    "build_container",
    "create_app",
    "create_app_from_env",
    "main",
]
