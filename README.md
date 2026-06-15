# SentinelAI - Setup Guide

## Ports
| Module | Service | Port |
|--------|---------|------|
| 1 | Prometheus | 9090 |
| 1 | AlertManager | 9093 |
| 1 | Grafana | 3000 |
| 1 | Dummy App | 8080 |
| 2 | Intake API | 8000 |
| 3 | AI Brain | 8001 |
| 4 | Executor & Memory | 8002 |

## Start Order

### Step 1 — Start infra (Module 1)
```bash
cd module1
docker compose up -d
```

### Step 2 — Start Module 4 first (Module 2 depends on it for history)
```bash
cd module4
pip install -r requirements.txt
uvicorn main:app --port 8002
```

### Step 3 — Start Module 3
```bash
cd module3
pip install -r requirements.txt
export GROQ_API_KEY=your_key_here
uvicorn main:app --port 8001
```

### Step 4 — Start Module 2 (the main entry point)
```bash
cd module2
pip install -r requirements.txt
uvicorn main:app --port 8000
```

## Testing Without Real Alerts
Manually fire a test webhook at Module 2:
```bash
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -d '{
    "version": "4",
    "groupKey": "test",
    "status": "firing",
    "alerts": [{
      "status": "firing",
      "labels": {"alertname": "HighCpuUsage", "severity": "critical"},
      "annotations": {},
      "startsAt": "2024-01-01T00:00:00Z",
      "endsAt": ""
    }]
  }'
```

## Shared Contract
`module2/schemas.py` is the single source of truth for all inter-module data shapes.
Copy it into module3/ and module4/ directories — or put it in a shared `common/` package.
