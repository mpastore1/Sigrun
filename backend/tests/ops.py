from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.main import app


@contextmanager
def ops_client():
    """A test client signed in as the concierge operator."""
    with TestClient(app) as c:
        token = c.post("/api/auth/login", json={"password": "changeme"}).json()["token"]
        c.headers["X-Operator-Token"] = token
        yield c
