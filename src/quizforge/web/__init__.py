"""Decoupled FastAPI web layer for QuizForge."""

from .app import app, create_app

__all__ = ["app", "create_app"]
