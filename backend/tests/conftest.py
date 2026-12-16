import os
import tempfile

_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + _dir + "/test.db"
os.environ["ADMIN_TEMP_PASSWORD"] = "Temporaire-123"
os.environ["PT_BRIDGE_TOKEN"] = "jeton-de-test-0123456789"

import pytest
from fastapi.testclient import TestClient
from app.database import Base, engine
from app.main import app

H = {"X-Requested-With": "SmartHotel"}


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with engine.begin() as c:
        c.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    with TestClient(app, headers=H) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "Temporaire-123"}).status_code == 200
        assert c.post("/api/auth/password", json={"current": "Temporaire-123", "new": "Definitif-12345"}).status_code == 200
        yield c
