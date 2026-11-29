import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file if present
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

# Telegram Bot token
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# WebApp URL (Public HTTPS URL where FastAPI is accessible)
WEBAPP_URL = os.getenv("WEBAPP_URL", "http://localhost:8000")

# Server host & port
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

# Database path (defaults to data/hisky.db)
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = os.getenv("DB_PATH", str(DATA_DIR / "hisky.db"))

# Default currency & minimum interval
DEFAULT_CURRENCY = os.getenv("DEFAULT_CURRENCY", "EUR")
MIN_CHECK_INTERVAL_MINUTES = int(os.getenv("MIN_CHECK_INTERVAL_MINUTES", "10"))
