import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn
from app.core.config import settings

if __name__ == "__main__":
    # Un seul processus : l'automatisation est protégée par un verrou en mémoire.
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, app_dir=str(ROOT / "backend"))
