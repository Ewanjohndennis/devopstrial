"""
Shared data schemas (the interface contracts).
All modules import from here to stay in sync.
"""

from typing import Any, Optional
from pydantic import BaseModel


# --- Module 1 → Module 2: AlertManager webhook payload ---

class AlertLabel(BaseModel):
    alertname: Optional[str] = None
    severity: Optional[str] = None
    instance: Optional[str] = None

    class Config:
        extra = "allow"  # AlertManager may send arbitrary labels


class SingleAlert(BaseModel):
    status: str  # "firing" or "resolved"
    labels: AlertLabel
    annotations: dict[str, str] = {}
    startsAt: str = ""
    endsAt: str = ""


class AlertPayload(BaseModel):
    """Shape of the POST body AlertManager sends to /webhook."""
    version: str
    groupKey: str
    status: str
    alerts: list[SingleAlert]


# --- Module 2 → Module 3: Context package ---

class CurrentMetrics(BaseModel):
    cpu_usage_percent: float
    memory_usage_bytes: float
    request_rate_per_second: float
    error_rate_percent: float
    active_replicas: int


class HistoryEntry(BaseModel):
    timestamp: str
    incident: str
    action_taken: str
    ai_reasoning: str


class ContextPackage(BaseModel):
    """Full context sent to the AI brain."""
    trigger_type: str  # "alert" or "proactive"
    alert_name: Optional[str] = None
    alert_severity: Optional[str] = None
    metrics: CurrentMetrics
    recent_history: list[HistoryEntry] = []


# --- Module 3 → Module 4: Action command ---

class ActionCommand(BaseModel):
    """Validated command the Safety Engine sends to Module 4."""
    action: str  # e.g. "scale_up", "restart", "no_action"
    replicas: Optional[int] = None
    reasoning: str
    confidence: str  # "high", "medium", "low"
