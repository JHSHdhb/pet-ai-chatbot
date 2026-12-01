"""Exercise native libraries in fresh processes so import-order crashes surface."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest

from backend.knowledge import EMBEDDING_MODEL, MODEL_CACHE


ROOT = Path(__file__).resolve().parent.parent
BLOCK_NETWORK = """
import socket
def no_network(*args, **kwargs):
    raise AssertionError("Offline integration test attempted a network call")
socket.create_connection = no_network
socket.socket.connect = no_network
socket.socket.connect_ex = no_network
"""


def test_cached_model_build_and_api_search_in_fresh_processes(tmp_path):
    for module in ("faiss", "numpy", "sentence_transformers"):
        if importlib.util.find_spec(module) is None:
            pytest.skip(f"Install {module} to run the native retrieval integration test")
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    try:
        snapshot_download(EMBEDDING_MODEL, cache_dir=str(MODEL_CACHE),
                          local_files_only=True, token=False,
                          allow_patterns=["*.json", "model.safetensors", "vocab.txt", "README.md", "LICENSE"])
    except LocalEntryNotFoundError:
        pytest.skip("Build the index once to cache the embedding model")

    def run(script, *args):
        result = subprocess.run(
            [sys.executable, "-X", "faulthandler", "-c", BLOCK_NETWORK + script, *args],
            cwd=ROOT, env={**os.environ, "HF_HUB_OFFLINE": "1", "TRIAGE_PROVIDER": "stub"},
            capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    output = run("""
import runpy
runpy.run_module("backend.build_index", run_name="__main__")
""", "--offline", "--output", str(tmp_path))
    assert "Built 14 cards, dimension=384" in output

    # A second process reproduces API startup without the builder's imports.
    # The endpoint also exercises encoding in its asyncio worker thread.
    run("""
import sys
from pathlib import Path
from fastapi.testclient import TestClient
import backend.main as api
from backend.retrieval import load_retriever
api.create_retriever = lambda: load_retriever(index_dir=Path(sys.argv[1]))
question = "Should supplements be included on the medication list for a vet visit?"
with TestClient(api.app) as client:
    response = client.post("/api/knowledge/search", json={"species": "dog", "query": question})
    assert response.status_code == 200, response.text
    matches = response.json()["matches"]
    assert matches[0]["card"]["id"] == "prep_medication_list", matches
    response = client.post("/api/chat/rag", json={"species": "dog", "message": question})
    assert response.status_code == 200, response.text
    assert response.json()["source_ids"] == ["prep_medication_list"], response.text
""", str(tmp_path))
