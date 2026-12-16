import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")


class Settings:
    def __init__(self):
        url = os.getenv("DATABASE_URL", "sqlite:///data/smarthotel.db")
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            path = Path(url[len("sqlite:///"):])
            if not path.is_absolute():
                url = "sqlite:///" + (ROOT / path).as_posix()
        self.database_url = url
        self.admin_temp_password = os.getenv("ADMIN_TEMP_PASSWORD", "")
        self.bridge_token = os.getenv("PT_BRIDGE_TOKEN", "")
        self.heartbeat_timeout = int(os.getenv("PT_HEARTBEAT_TIMEOUT", "15"))
        self.command_timeout = int(os.getenv("PT_COMMAND_TIMEOUT", "20"))
        self.host = os.getenv("HOST", "127.0.0.1")
        self.port = int(os.getenv("PORT", "8000"))
        self.cookie_secure = os.getenv("COOKIE_SECURE", "false").lower() == "true"


settings = Settings()
