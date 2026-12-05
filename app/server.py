import os
from .application import create_app

MODE = os.getenv("APP_MODE", "fixed")
DB_PATH = os.getenv("DB_PATH", "./runtime_app.db")
ENABLE_TEST_ENDPOINTS = os.getenv("ENABLE_TEST_ENDPOINTS", "0").lower() in {"1", "true", "yes"}
app = create_app(mode=MODE, db_path=DB_PATH, enable_test_endpoints=ENABLE_TEST_ENDPOINTS)
