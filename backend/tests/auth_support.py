from contextlib import contextmanager

from fastapi.testclient import TestClient

from app.auth import Principal, current_user


def authenticated_client(test, app):
    """Isolate service fixtures from the credential transport used in the security suite."""
    def fixture_principal():
        owner = getattr(test, "owner", None)
        return Principal(owner.id if owner is not None else getattr(test, "user_id", 1))

    app.dependency_overrides[current_user] = fixture_principal
    test.addCleanup(app.dependency_overrides.pop, current_user)
    client = TestClient(app)
    test.addCleanup(client.close)
    return client


@contextmanager
def authenticate_as(app, owner):
    previous = app.dependency_overrides[current_user]
    app.dependency_overrides[current_user] = lambda: Principal(owner.id)
    try:
        yield
    finally:
        app.dependency_overrides[current_user] = previous
