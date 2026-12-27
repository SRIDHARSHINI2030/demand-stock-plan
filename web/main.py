"""Start with: uvicorn web.main:app"""
import os

from web.app import create_app

app = create_app(os.environ.get("DATABASE", "data/planner.db"))
