"""J&J Packaging Materials Tracker — FastAPI entrypoint.

Backend storage is pluggable. Set STORE_BACKEND=lakebase or STORE_BACKEND=uc_delta
in app.yaml; the route handlers don't change.
"""
import logging
import pathlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from . import db
from .routes import products, materials, packaging, suggest, stats

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="J&J Packaging Tracker", version="2.0.0")


@app.on_event("startup")
def _startup() -> None:
    try:
        db.get_pool()
    except Exception:
        # First request will retry; don't crash on cold-start auth blips
        logging.exception("startup warm-up failed")


@app.on_event("shutdown")
def _shutdown() -> None:
    db.close_pool()


app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["*"], allow_headers=["*"]
)

app.include_router(products.router)
app.include_router(materials.router)
app.include_router(packaging.router)
app.include_router(suggest.router)
app.include_router(stats.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/_diag")
def diag():
    """Backend identity + connection state — useful when swapping configs."""
    return db.health()


# ---- static React build (built into app/static/ at deploy time) -------------
STATIC = pathlib.Path(__file__).resolve().parent.parent / "app" / "static"
if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "not found"}
        target = STATIC / full_path
        if target.exists() and target.is_file():
            return FileResponse(target)
        return FileResponse(STATIC / "index.html")
