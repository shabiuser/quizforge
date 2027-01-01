"""QuizForge: repair and convert messy teaching-platform question banks."""

from .exceptions import (
    CorruptedFileError,
    DecodingError,
    EmptyContentError,
    ExportError,
    QuizForgeError,
    UnsupportedFormatError,
)
from .models import Option, Question, QuestionBank, Section
from .pipeline import ConversionResult, convert_batch, convert_file, export_bank, parse_bytes, parse_file

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "ConversionResult",
    "CorruptedFileError",
    "DecodingError",
    "EmptyContentError",
    "ExportError",
    "Option",
    "Question",
    "QuestionBank",
    "QuizForgeError",
    "Section",
    "UnsupportedFormatError",
    "convert_batch",
    "convert_file",
    "export_bank",
    "parse_bytes",
    "parse_file",
]
