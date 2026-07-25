import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .model import metrics, predict
from .schemas import InviteCreateRequest, InviteResponseRequest, PredictionRequest

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="Affinity API", version="1.0.0", description="Data-backed relationship trajectory prototype")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "templates")
DB_PATH = ROOT / "affinity.sqlite3"


def db_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("""CREATE TABLE IF NOT EXISTS invites (
        token TEXT PRIMARY KEY,
        owner_name TEXT NOT NULL,
        owner_answers TEXT NOT NULL,
        partner_answers TEXT,
        created_at TEXT NOT NULL
    )""")
    connection.commit()
    return connection


def couple_comparison(owner: dict, partner: dict) -> dict:
    dimensions = {
        "Качество отношений": "relationship_quality",
        "Доверие": "trust_reliability",
        "Восстановление после конфликтов": "conflict_repair",
        "Общие цели": "shared_goals",
        "Эмоциональная поддержка": "emotional_support",
        "Личные границы": "boundaries",
    }
    items = []
    for name, key in dimensions.items():
        first, second = int(owner[key]), int(partner[key])
        difference = abs(first - second)
        items.append({"name": name, "first": first, "second": second, "difference": difference})
    alignment = round(sum(max(0, 100 - item["difference"] * 25) for item in items) / len(items))
    perception_gaps = []
    for view, perceiver, target in (("Вы о партнёре", owner, partner), ("Партнёр о вас", partner, owner)):
        perceived = int(perceiver.get("perceived_partner_engagement", 7))
        actual = int(target.get("own_engagement", 7))
        perception_gaps.append({
            "view": view,
            "perceived": perceived,
            "actual": actual,
            "gap": perceived - actual,
        })
    return {
        "alignment": alignment,
        "matches": [item for item in items if item["difference"] <= 1],
        "blind_spots": [item for item in items if item["difference"] >= 2],
        "perception_gaps": perception_gaps,
        "note": "Совпадения и слепые зоны показывают разницу ответов, а не оценивают, кто из партнёров прав.",
    }


@app.middleware("http")
async def disable_local_cache(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={"metrics": metrics})


@app.get("/health")
async def health():
    return {"status": "ok", "model_loaded": True}


@app.get("/api/runtime")
async def runtime_info():
    return {"public_base": os.getenv("AFFINITY_PUBLIC_BASE", "")}


@app.get("/api/model-card")
async def model_card():
    return metrics


@app.post("/api/predict")
async def prediction(payload: PredictionRequest):
    return predict(payload)


@app.post("/api/invites")
async def create_invite(payload: InviteCreateRequest):
    token = secrets.token_urlsafe(9)
    with db_connection() as connection:
        connection.execute(
            "INSERT INTO invites(token, owner_name, owner_answers, created_at) VALUES (?, ?, ?, ?)",
            (token, payload.owner_name.strip() or "Партнёр", payload.answers.model_dump_json(), datetime.now(timezone.utc).isoformat()),
        )
    return {"token": token, "path": f"/?invite={token}"}


@app.get("/api/invites/{token}")
async def invite_status(token: str):
    with db_connection() as connection:
        row = connection.execute("SELECT owner_name, partner_answers, created_at FROM invites WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Приглашение не найдено")
    return {"owner_name": row["owner_name"], "answered": bool(row["partner_answers"]), "created_at": row["created_at"]}


@app.post("/api/invites/{token}/respond")
async def respond_to_invite(token: str, payload: InviteResponseRequest):
    with db_connection() as connection:
        row = connection.execute("SELECT owner_answers FROM invites WHERE token = ?", (token,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Приглашение не найдено")
        owner_answers = json.loads(row["owner_answers"])
        partner_answers = payload.answers.model_dump()
        connection.execute("UPDATE invites SET partner_answers = ? WHERE token = ?", (json.dumps(partner_answers, ensure_ascii=False), token))
    if partner_answers["safety_concern"] or partner_answers["physical_violence"]:
        return {"safety_gate": True}
    return {"safety_gate": False, "comparison": couple_comparison(owner_answers, partner_answers)}


@app.get("/api/invites/{token}/comparison")
async def get_comparison(token: str):
    with db_connection() as connection:
        row = connection.execute("SELECT owner_answers, partner_answers FROM invites WHERE token = ?", (token,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Приглашение не найдено")
    if not row["partner_answers"]:
        return {"ready": False}
    return {"ready": True, "comparison": couple_comparison(json.loads(row["owner_answers"]), json.loads(row["partner_answers"]))}
