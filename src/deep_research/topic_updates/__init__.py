"""Research-topic tracking and update comparison."""

from .core import (
    compare_sources,
    create_topic,
    list_topics,
    load_topic,
    normalize_source_url,
    update_topic,
)

__all__ = [
    "compare_sources",
    "create_topic",
    "list_topics",
    "load_topic",
    "normalize_source_url",
    "update_topic",
]
