"""Abstract base class for all metric collectors."""

from abc import ABC, abstractmethod
from typing import Dict, Any


class Collector(ABC):
    """
    Base collector interface.

    All collectors must implement the collect() method and provide a name.
    The collect() method should return a dictionary with raw metric fields
    or raise an exception if collection fails.
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize collector with configuration from sources.yml.

        Args:
            config: Collector-specific configuration dictionary
        """
        self.config = config
        self.name = config.get('name', self.__class__.__name__.lower())
        self.enabled = config.get('enabled', True)
        self.timeout_ms = config.get('timeout_ms', 3000)
        self.thresholds = config.get('thresholds', {})

    @abstractmethod
    def collect(self) -> Dict[str, Any]:
        """
        Collect metrics and return raw data.

        Returns:
            Dictionary with metric fields, e.g.:
            {"percent": 45.2, "value": 1024, "unit": "MB"}

        Raises:
            Exception: If collection fails (will be caught and logged)
        """
        pass

    def get_metric_type(self) -> str:
        """
        Return the metric type identifier.

        Override this if the collector produces multiple metric types.
        """
        return self.name
