"""Application configuration loaded from environment variables or defaults."""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env", override=True)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-building-committee-secret-key-change-in-prod")
    SOCIETY_NAME = os.getenv("SOCIETY_NAME", "Greenview Residency Co-op Housing Society")

    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DB = os.getenv("MYSQL_DB", "building_committee")
