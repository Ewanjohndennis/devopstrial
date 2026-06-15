"""
Module 4: Action Executor & Memory

Responsibilities:
- Execute validated Docker Compose scale/restart commands
- Log every incident, action, and AI reasoning to SQLite
- Expose /history endpoint so Module 2 can include past incidents in context
"""

import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import docker
from fastapi import FastAPI, HTTPException, Query

import sys
sys.path.append("../module2")
from schemas import ActionCommand, HistoryEntry

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_PATH = "sentinel_memory.db"
COMPOSE_PROJECT = "sentinelai"   # Must match the docker compose project name
TARGET_SERVICE = "dummy-app"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="SentinelAI - Module 4: Executor & Memory", lifespan=lifespan)


# --- Database setup ---

def init_db():
    """Create the incidents table if it doesn't exist."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT NOT NULL,
                incident    TEXT NOT NULL,
                action_taken TEXT NOT NULL,
                ai_reasoning TEXT NOT NULL
            )
        """)
    logger.info("Memory DB initialized.")


def log_incident(incident: str, action_taken: str, ai_reasoning: str):
    """Persist an incident record to SQLite."""
    timestamp = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO incidents (timestamp, incident, action_taken, ai_reasoning) VALUES (?,?,?,?)",
            (timestamp, incident, action_taken, ai_reasoning),
        )
    logger.info(f"Logged to memory: [{timestamp}] {incident} → {action_taken}")


# --- API endpoints ---

@app.post("/execute")
async def execute_action(command: ActionCommand):
    """
    Receive a validated command from Module 3 and execute it on Docker.
    Always logs the outcome regardless of success or failure.
    """
    logger.info(f"Executing action: {command.action}")

    try:
        if command.action == "scale_up":
            _scale_service(command.replicas or 2)
            outcome = f"Scaled {TARGET_SERVICE} to {command.replicas} replicas"

        elif command.action == "scale_down":
            _scale_service(command.replicas or 1)
            outcome = f"Scaled {TARGET_SERVICE} down to {command.replicas} replicas"

        elif command.action == "restart":
            _restart_service()
            outcome = f"Restarted {TARGET_SERVICE}"

        else:
            outcome = "No action taken (no_action)"

    except docker.errors.DockerException as e:
        outcome = f"Execution failed: {e}"
        logger.error(outcome)

    log_incident(
        incident=f"action={command.action}",
        action_taken=outcome,
        ai_reasoning=command.reasoning,
    )

    return {"status": "executed", "outcome": outcome}


@app.get("/history", response_model=list[HistoryEntry])
def get_history(limit: int = Query(default=5, le=50)):
    """Return the most recent N incident records for Module 2's context builder."""
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT timestamp, incident, action_taken, ai_reasoning FROM incidents ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()

    return [
        HistoryEntry(
            timestamp=row[0],
            incident=row[1],
            action_taken=row[2],
            ai_reasoning=row[3],
        )
        for row in rows
    ]


# --- Docker execution helpers ---

def _scale_service(replicas: int):
    """Scale a docker compose service to the given number of replicas."""
    client = docker.from_env()
    # docker compose scale works by updating each container
    # We use the low-level API to update the service replica count
    containers = client.containers.list(
        filters={"label": f"com.docker.compose.project={COMPOSE_PROJECT}"}
    )
    logger.info(f"Scaling {TARGET_SERVICE} to {replicas} replicas via Docker SDK")

    # For docker compose v2, scaling is done via CLI subprocess as SDK doesn't
    # expose compose-level scaling natively
    import subprocess
    result = subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, "up", "-d",
         "--scale", f"{TARGET_SERVICE}={replicas}", "--no-recreate"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise docker.errors.DockerException(result.stderr)
    logger.info(result.stdout)


def _restart_service():
    """Restart all containers of the target service."""
    import subprocess
    result = subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, "restart", TARGET_SERVICE],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise docker.errors.DockerException(result.stderr)
    logger.info(result.stdout)
