"""
ASGI entry point.

Every standard host wants ``module:app``:

    uvicorn asgi:app --host 0.0.0.0 --port $PORT
    gunicorn asgi:app -k uvicorn.workers.UvicornWorker

Keeping it here rather than in main.py means importing the application never
executes the Click CLI, and the CLI stays a CLI.
"""
from src.app_factory import create_app

app = create_app()
