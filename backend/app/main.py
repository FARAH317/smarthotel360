import logging
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from .api import auth, bridge, bridge_zones, manage, rooms, zones
from .core.config import ROOT, settings
from .database import SessionLocal
from .services.seed import seed
from .zones.service import seed_zones

(ROOT / "logs").mkdir(exist_ok=True)
(ROOT / "data").mkdir(exist_ok=True)
handler = RotatingFileHandler(ROOT / "logs" / "smarthotel.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
logger = logging.getLogger("smarthotel")
logger.addHandler(handler)
logger.setLevel(logging.INFO)


def migrate():
    cfg = Config()
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(_: FastAPI):
    migrate()
    with SessionLocal() as db:
        seed(db)
        seed_zones(db)
    logger.info("Démarrage de SmartHotel 360")
    yield


app = FastAPI(title="SmartHotel 360", description="Intelligent Hotel Management System", version="1.0.0",
              lifespan=lifespan)
for module in (auth, rooms, zones, manage, bridge, bridge_zones):
    app.include_router(module.router)
app.mount("/static", StaticFiles(directory=ROOT / "frontend" / "static"), name="static")


@app.exception_handler(IntegrityError)
async def integrity(_: Request, exc: IntegrityError):
    return JSONResponse({"detail": "Conflit : cet élément existe déjà ou est encore utilisé"}, status_code=409)


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.method not in ("GET", "HEAD"):
        logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
    return response


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "frontend" / "templates" / "index.html")
