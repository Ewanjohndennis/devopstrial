"""
Module 3: AI Brain & Safety Engine

Responsibilities:
- Format context into an LLM prompt
- Call Groq API and parse the JSON response
- Run the Safety Engine to validate the AI's proposed action
- Forward the approved command to Module 4
"""

import json
import logging
import os

import httpx
from fastapi import FastAPI, HTTPException

# Copy schemas.py from module2 into this module's directory (shared contract)
import sys
sys.path.append("../module2")
from schemas import ActionCommand, ContextPackage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

GROQ_API_KEY = os.environ["GROQ_API_KEY"]
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama3-70b-8192"

MODULE4_URL = "http://localhost:8002/execute"

app = FastAPI(title="SentinelAI - Module 3: AI Brain")


@app.post("/analyze")
async def analyze_context(context: ContextPackage):
    """Receive context from Module 2, get AI recommendation, validate, and execute."""
    logger.info(f"Analyzing context. Trigger: {context.trigger_type}")

    raw_command = await call_llm(context)
    validated_command = safety_engine(raw_command)

    if validated_command.action != "no_action":
        await forward_to_executor(validated_command)

    return {"status": "processed", "action": validated_command.action}


async def call_llm(context: ContextPackage) -> ActionCommand:
    """Build prompt, call Groq, and parse the structured JSON response."""
    prompt = build_prompt(context)

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    body = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.2,  # Low temperature for consistent, deterministic output
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(GROQ_API_URL, headers=headers, json=body)
        response.raise_for_status()

    raw_text = response.json()["choices"][0]["message"]["content"]
    return parse_llm_response(raw_text)


def build_prompt(context: ContextPackage) -> str:
    """Construct the LLM prompt from the context package."""
    history_text = "\n".join(
        f"- [{e.timestamp}] {e.incident} → {e.action_taken}"
        for e in context.recent_history
    ) or "No recent incidents."

    alert_section = (
        f"ALERT FIRED: {context.alert_name} (severity: {context.alert_severity})"
        if context.trigger_type == "alert"
        else "PROACTIVE HEALTH CHECK — no alert fired."
    )

    return f"""You are SentinelAI, an autonomous infrastructure monitoring assistant.

{alert_section}

CURRENT METRICS:
- CPU Usage: {context.metrics.cpu_usage_percent:.1f}%
- Memory Usage: {context.metrics.memory_usage_bytes / 1e6:.1f} MB
- Request Rate: {context.metrics.request_rate_per_second:.2f} req/s
- Error Rate: {context.metrics.error_rate_percent:.2f}%
- Active Replicas: {context.metrics.active_replicas}

RECENT INCIDENT HISTORY:
{history_text}

Based on the above, diagnose the situation and recommend exactly one action.
Respond ONLY with a valid JSON object matching this schema:
{{
  "action": "scale_up" | "scale_down" | "restart" | "no_action",
  "replicas": <integer, only if action is scale_up or scale_down>,
  "reasoning": "<one sentence explanation>",
  "confidence": "high" | "medium" | "low"
}}
Do not include any text outside the JSON object."""


def parse_llm_response(raw_text: str) -> ActionCommand:
    """Parse JSON from LLM response. Falls back to no_action on failure."""
    try:
        data = json.loads(raw_text.strip())
        return ActionCommand(**data)
    except (json.JSONDecodeError, ValueError) as e:
        logger.error(f"Failed to parse LLM response: {e}\nRaw: {raw_text}")
        return ActionCommand(
            action="no_action",
            reasoning="LLM returned unparseable response. Defaulting to safe no-op.",
            confidence="low",
        )


# Safety Engine constants
MAX_REPLICAS = 5
MIN_REPLICAS = 1


def safety_engine(command: ActionCommand) -> ActionCommand:
    """
    Validate the AI's proposed action against hardcoded safety limits.
    Modifies or rejects the command if it violates limits.
    """
    if command.action in ("scale_up", "scale_down"):
        requested = command.replicas or 1

        if requested > MAX_REPLICAS:
            logger.warning(
                f"Safety Engine: AI requested {requested} replicas, capping at {MAX_REPLICAS}"
            )
            command.replicas = MAX_REPLICAS
            command.reasoning += f" [Safety Engine: capped at {MAX_REPLICAS} replicas]"

        elif requested < MIN_REPLICAS:
            logger.warning(
                f"Safety Engine: AI requested {requested} replicas, flooring at {MIN_REPLICAS}"
            )
            command.replicas = MIN_REPLICAS
            command.reasoning += f" [Safety Engine: floored at {MIN_REPLICAS} replica]"

    logger.info(f"Safety Engine approved: {command.action} | {command.reasoning}")
    return command


async def forward_to_executor(command: ActionCommand):
    """Send the validated command to Module 4's action executor."""
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            response = await client.post(MODULE4_URL, json=command.model_dump())
            response.raise_for_status()
            logger.info(f"Module 4 acknowledged: {response.json()}")
        except httpx.HTTPError as e:
            logger.error(f"Failed to reach Module 4: {e}")
