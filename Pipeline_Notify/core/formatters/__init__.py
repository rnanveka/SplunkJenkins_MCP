"""Formatter registry for mapping collector types to their formatters.

This module provides a centralized registry for all available formatters,
enabling dynamic formatter selection based on collector type without hardcoding.

Usage:
    from core.formatters import get_formatter
    
    formatter_func = get_formatter('jenkins_builds')
    markdown = formatter_func(collector_data)
"""

from typing import Dict, Any, Callable
from .jenkins import format_jenkins_metrics_block
from .splunk import format_splunk_metrics


# Registry mapping collector type names to their formatter functions
FORMATTERS: Dict[str, Callable[[Dict[str, Any]], str]] = {
    'jenkins_builds': format_jenkins_metrics_block,
    'splunk': format_splunk_metrics,
}


def get_formatter(collector_type: str) -> Callable[[Dict[str, Any]], str]:
    """
    Get the appropriate formatter function for a collector type.
    
    Args:
        collector_type: Name of the collector (e.g., 'jenkins_builds', 'splunk')
        
    Returns:
        Formatter function that takes collector data dict and returns markdown string
        
    Raises:
        KeyError: If no formatter registered for the given collector type
    """
    if collector_type not in FORMATTERS:
        raise KeyError(
            f"No formatter registered for collector type '{collector_type}'. "
            f"Available formatters: {list(FORMATTERS.keys())}"
        )
    return FORMATTERS[collector_type]


def register_formatter(collector_type: str, formatter_func: Callable[[Dict[str, Any]], str]) -> None:
    """
    Register a new formatter for a collector type (for plugin/extension support).
    
    Args:
        collector_type: Collector type identifier
        formatter_func: Function that formats collector data to markdown
    """
    FORMATTERS[collector_type] = formatter_func


__all__ = ['get_formatter', 'register_formatter', 'FORMATTERS']
