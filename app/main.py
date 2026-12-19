"""Local, single-process pilot for one retailer."""
from contextlib import asynccontextmanager, nullcontext
import logging
import os
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, BackgroundTasks, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import select
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .monitor import baseline, compare
from .report import workbook
from .sources import collect
from .database import engine, metadata, migrate, runs

root = Path(__file__).resolve().parent
read_only = os.getenv("READ_ONLY", "false").lower() == "true"
lock = Lock()
state = {"running": False, "error": None}


def save(offers, mode, connection=None):
    with (engine.begin() if connection is None else nullcontext(connection)) as db:
        prior = {}
        for old in db.scalars(select(runs.c.snapshot).order_by(runs.c.id.desc())):
            for row in old["rows"]:
                for offer in row["offers"]:
                    if not offer["error"] and offer["url"] not in prior:
                        prior[offer["url"]] = {k: offer[k] for k in ("price", "stock", "checked")}
            if len(prior) == 15:
                break
        snapshot = compare(offers, prior)
        snapshot["mode"] = mode
        result = db.execute(runs.insert().values(snapshot=snapshot, xlsx=b""))
        snapshot["id"] = result.inserted_primary_key[0]
        db.execute(runs.update().where(runs.c.id == snapshot["id"]).values(
            snapshot=snapshot, xlsx=workbook(snapshot)))
        return snapshot


@asynccontextmanager
async def lifespan(app):
    migrate(engine)
    with engine.connect() as db:
        empty = db.scalar(select(runs.c.id).limit(1)) is None
    if empty:
        save(baseline(), "Archived baseline")
    yield
    engine.dispose()


app = FastAPI(title="Price Monitor", lifespan=lifespan)
hosts = ["localhost", "127.0.0.1", "testserver"]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    hosts.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)


@app.get("/healthz")
def health():
    with engine.connect() as db:
        db.execute(select(runs.c.id).limit(1))
    return {"status": "ok"}


@app.get("/")
def index():
    return FileResponse(root / "index.html")


@app.get("/api/v1/runs")
def history():
    with engine.connect() as db:
        items = [{key: run[key] for key in ("id", "mode", "status", "verified", "created")}
                 for run in db.scalars(select(runs.c.snapshot).order_by(runs.c.id.desc()))]
    return {**state, "runs": items, "read_only": read_only}


def execute():
    try:
        save(collect(), "Live check")
    except Exception:
        logging.exception("Collection failed")
        state["error"] = "Unable to save this run. Previous reports are available."
    finally:
        state["running"] = False
        lock.release()


@app.post("/api/v1/runs", status_code=202)
def start(request: Request, tasks: BackgroundTasks):
    if read_only or request.headers.get("X-Price-Monitor") != "local":
        raise HTTPException(403, "Use the local dashboard")
    if lock.acquire(blocking=False):
        state.update(running=True, error=None)
        tasks.add_task(execute)
    return {"running": True}


def read(column, run_id):
    with engine.connect() as db:
        result = db.scalar(select(column).where(runs.c.id == run_id))
        if result is None:
            raise HTTPException(404, "Run not found")
        return result


@app.get("/api/v1/comparisons")
def comparisons(run_id: int):
    return read(runs.c.snapshot, run_id)


@app.get("/api/v1/reports/{run_id}")
def report(run_id: int):
    return Response(read(runs.c.xlsx, run_id),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="Neo-Macro-{run_id}.xlsx"'})
