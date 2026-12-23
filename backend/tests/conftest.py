import os

os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://elitex:elitex@localhost:5432/elitex_test"),
    JWT_SECRET="test-secret-test-secret-test-secret-00", COOKIE_SECURE="false", SETUP_CODE="", TWELVEDATA_API_KEY="", ANTHROPIC_API_KEY="", OPENAI_API_KEY="", POLL="false",
)

import time

import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import Base, factory
from app.market import service as mk

from .synthetic import walk


@pytest.fixture
def db():
    f = factory()
    Base.metadata.drop_all(f.kw["bind"])
    Base.metadata.create_all(f.kw["bind"])
    with f() as s:
        yield s


@pytest.fixture
def client(db):
    for x in (main.login_limit, main.signup_limit, main.heavy, main.ai_limit):
        x.hits.clear()
    main._cache.clear()
    return TestClient(main.app)


@pytest.fixture
def owner(client):
    assert client.post("/api/auth/signup", json={"email": "Owner@example.com", "password": "correct horse"}).status_code == 200
    return client


NOW = int(time.time())
T0 = (NOW // 300 - 1000) * 300


@pytest.fixture
def filled(owner, db):
    """An owner account with 900 closed 5-minute candles of random practice data."""
    mk.store(db, "5m", walk(900, t0=T0), "csv")
    db.commit()
    return owner
