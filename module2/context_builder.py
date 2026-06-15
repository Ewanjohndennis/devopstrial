"""
Context Builder: Fetches current metrics from Prometheus and
recent incident history from Module 4, then assembles a ContextPackage.
"""

import logging
from typing import Optional

import httpx

from schemas import ContextPackage, CurrentMetrics, HistoryEntry, SingleAlert

logger = logging.getLogger(__name__)

PROMETHEUS_URL = "http://localhost:9090"
MODULE4_HISTORY_URL = "http://localhost:8002/history"
HISTORY_LIMIT = 5


async def build_context(alert: Optional[SingleAlert]) -> ContextPackage:
    """Fetch live metrics and recent history, then package them for the AI brain."""
    metrics = await fetch_metrics_from_prometheus()
    history = await fetch_recent_history()

    return ContextPackage(
        trigger_type="alert" if alert else "proactive",
        alert_name=alert.labels.alertname if alert else None,
        alert_severity=alert.labels.severity if alert else None,
        metrics=metrics,
        recent_history=history,
    )


async def fetch_metrics_from_prometheus() -> CurrentMetrics:
    """Query Prometheus instant query API for the metrics we care about."""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            cpu = await _query_prometheus(client, "app_cpu_usage_percent")
            memory = await _query_prometheus(client, "app_memory_usage_bytes")
            request_rate = await _query_prometheus(
                client, 'rate(http_requests_total[1m])'
            )
            error_rate = await _query_prometheus(
                client, 'rate(http_requests_total{status="500"}[1m])'
            )
            replicas = await _query_prometheus(client, "app_active_replicas")
        except httpx.HTTPError as e:
            logger.warning(f"Prometheus unreachable, using fallback values: {e}")
            return _fallback_metrics()

    return CurrentMetrics(
        cpu_usage_percent=cpu,
        memory_usage_bytes=memory,
        request_rate_per_second=request_rate,
        error_rate_percent=error_rate * 100,
        active_replicas=int(replicas),
    )


async def _query_prometheus(client: httpx.AsyncClient, query: str) -> float:
    """Run a single PromQL instant query and return the scalar result."""
    response = await client.get(
        f"{PROMETHEUS_URL}/api/v1/query",
        params={"query": query},
    )
    response.raise_for_status()
    data = response.json()

    results = data.get("data", {}).get("result", [])
    if not results:
        return 0.0

    # Instant query returns [timestamp, value]
    return float(results[0]["value"][1])


async def fetch_recent_history() -> list[HistoryEntry]:
    """Fetch the last N incidents from Module 4's memory store."""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(
                MODULE4_HISTORY_URL,
                params={"limit": HISTORY_LIMIT},
            )
            response.raise_for_status()
            return [HistoryEntry(**entry) for entry in response.json()]
        except httpx.HTTPError as e:
            logger.warning(f"Could not fetch history from Module 4: {e}")
            return []


def _fallback_metrics() -> CurrentMetrics:
    """Return zero-value metrics when Prometheus is unreachable."""
    return CurrentMetrics(
        cpu_usage_percent=0.0,
        memory_usage_bytes=0.0,
        request_rate_per_second=0.0,
        error_rate_percent=0.0,
        active_replicas=1,
    )
