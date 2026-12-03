"""Model package exports."""

from app.models.base import UnifiedFieldsMixin
from app.models.intel import IntelItem, IntelItemMatch, IntelItemTag, IntelTag

__all__ = [
    "IntelItem",
    "IntelItemMatch",
    "IntelItemTag",
    "IntelTag",
    "UnifiedFieldsMixin",
]
