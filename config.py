import os
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "shri-daneshwari-agro-kendra-secret-key-2026")
    DB_TYPE = os.environ.get("DB_TYPE", "sqlite").lower()  # 'sqlite' or 'mysql'

    # SQLite configuration (zero-config default)
    SQLITE_DB_PATH = os.environ.get(
        "SQLITE_DB_PATH",
        os.path.join(BASE_DIR, "database", "shri_daneshwari_agro_kendra.db"),
    )

    # MySQL configuration
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", 3306))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "shri_daneshwari_agro_kendra")

    # Pagination & Defaults
    ITEMS_PER_PAGE = 20
    EXPIRY_ALERT_DAYS = int(os.environ.get("EXPIRY_ALERT_DAYS", 30))
