from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def app() -> FastAPI:
    # A fresh app per test: its own in-memory store and metrics registry, so
    # tests cannot leak state into each other.
    return create_app(Settings(environment="test", log_json=True))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # Using the client as a context manager runs the lifespan (startup and
    # shutdown), which is what flips /ready to 200.
    with TestClient(app) as c:
        yield c
