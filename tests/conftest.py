import socket

import pytest
from fastapi.testclient import TestClient

from backend.main import app, get_provider, get_retriever
from backend.retrieval import UnavailableRetriever


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    monkeypatch.setenv("TRIAGE_PROVIDER", "stub")
    monkeypatch.setattr("backend.main.create_retriever", lambda: UnavailableRetriever("test_index_not_built"))

    def fail(*args, **kwargs):
        raise AssertionError("Tests must not make network calls")

    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(socket.socket, "connect_ex", fail)


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def use_provider():
    def override(provider):
        app.dependency_overrides[get_provider] = lambda: provider
        return provider

    yield override
    app.dependency_overrides.pop(get_provider, None)


@pytest.fixture
def use_retriever():
    def override(retriever):
        app.dependency_overrides[get_retriever] = lambda: retriever
        return retriever

    yield override
    app.dependency_overrides.pop(get_retriever, None)
