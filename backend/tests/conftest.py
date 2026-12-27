"""Shared pytest fixtures for LaunchLoop backend tests."""

import os
import sys
from pathlib import Path

# Ensure backend/ is on sys.path and test env defaults are set before importing app
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("LLM_PROVIDER", "none")

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.main import create_app


@pytest.fixture
def app():
    """Return a fresh FastAPI app instance for testing."""
    get_settings.cache_clear()
    return create_app()


@pytest_asyncio.fixture
async def client(app):
    """Return an async HTTP test client wired to the FastAPI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
