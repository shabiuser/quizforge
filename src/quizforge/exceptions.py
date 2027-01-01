"""Custom exceptions for QuizForge."""

from __future__ import annotations


class QuizForgeError(Exception):
    """Base exception for all QuizForge errors."""


class UnsupportedFormatError(QuizForgeError):
    """Raised when the input file format cannot be processed."""


class CorruptedFileError(QuizForgeError):
    """Raised when a file's magic bytes or internal container is corrupted."""


class DecodingError(QuizForgeError):
    """Raised when raw bytes cannot be decoded with any supported encoding."""


class EmptyContentError(QuizForgeError):
    """Raised when extracted content is empty or contains no usable questions."""


class ExportError(QuizForgeError):
    """Raised when exporting a question bank to a target format fails."""
