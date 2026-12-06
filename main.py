"""The application that `fastapi dev main.py` serves."""

from app.api.app import create_app

app = create_app()
