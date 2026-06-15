"""
Module 2: Core API, Intake & Context Builder

Responsibilities:
- Receive AlertManager webhooks
- Run a proactive cron health check every 15-30 minutes
- Build a context package (metrics + history) and forward to Module 3
"""

import httpx
import logging
from contextlib import asynccontextmanager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from context_builder import build_context
from schemas import AlertPayload, ContextPackage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MODULE3_URL = "http://localhost:8001/analyze"
HEALTH_CHECK_INTERVAL_MINUTES = 15


async def trigger_health_check():
    """Proactive cron job: fetch context and send to AI brain without an alert."""
    logger.info("Proactive health check triggered by scheduler")
    context = await build_context(alert=None)
    await forward_to_ai_brain(context)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        trigger_health_check,
        "interval",
        minutes=HEALTH_CHECK_INTERVAL_MINUTES,
        id="proactive_health_check",
    )
    scheduler.start()
    logger.info(f"Scheduler started. Health check every {HEALTH_CHECK_INTERVAL_MINUTES} mins.")
    yield
    scheduler.shutdown()


app = FastAPI(title="SentinelAI - Module 2: Intake API", lifespan=lifespan)


@app.post("/webhook")
async def receive_alert(payload: AlertPayload):
    """
    Receives AlertManager webhook. Builds context and forwards to Module 3.
    AlertManager sends a list of alerts; we process each one.
    """
    logger.info(f"Webhook received: {len(payload.alerts)} alert(s)")

    for alert in payload.alerts:
        if alert.status != "firing":
            logger.info(f"Skipping resolved alert: {alert.labels.get('alertname')}")
            continue

        context = await build_context(alert=alert)
        await forward_to_ai_brain(context)

    return {"status": "received"}


async def forward_to_ai_brain(context: ContextPackage):
    """Send the assembled context package to Module 3 for AI analysis."""
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.post(MODULE3_URL, json=context.model_dump())
            response.raise_for_status()
            logger.info(f"Module 3 response: {response.json()}")
        except httpx.HTTPError as e:
            logger.error(f"Failed to reach Module 3: {e}")
