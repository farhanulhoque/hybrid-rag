import time

import pytest
from fastapi.testclient import TestClient

from hybridrag.api.app import create_app
from hybridrag.api.collections import UploadError, safe_filename

DOC_A = b"# Bananas\n\n" + b"Bananas ripen faster next to apples because apples release ethylene gas. " * 8
DOC_B = b"# Kites\n\n" + b"A kite needs steady wind of at least eight knots to fly well above the trees. " * 8


def _wait(client, job_id, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/jobs/{job_id}").json()
        if j["status"] in ("ready", "error"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_upload_index_query_rename_add_delete(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    r = client.post("/collections", data={"name": "Fruit notes"},
                    files=[("files", ("bananas.md", DOC_A, "text/markdown")),
                           ("files", ("../../escape.md", DOC_B, "text/markdown"))])
    assert r.status_code == 202, r.text
    job = _wait(client, r.json()["id"])
    assert job["status"] == "ready", job
    assert job["files"] == ["bananas.md", "escape.md"]  # directory parts stripped
    index = job["index"]
    entry = next(m for m in client.get("/indexes").json()["indexes"] if m["name"] == index)
    assert entry["display_name"] == "Fruit notes" and entry["uploaded"] and entry["available"]
    assert entry["chunker"] == "structural:300" and entry["examples"]
    folder = settings.data_dir / "uploads" / "fruit-notes"
    assert (folder / "escape.md").exists() and not (settings.data_dir / "escape.md").exists()

    q = client.post("/query", json={"question": "Why do bananas ripen faster?", "index": index, "variant": "hybrid"}).json()
    assert q["citations"] and q["citations"][0]["doc_id"] == "bananas"

    assert client.patch(f"/collections/{index}", json={"display_name": "Kitchen"}).json()["display_name"] == "Kitchen"

    r = client.post("/collections", data={"add_to": index},
                    files=[("files", ("kites.txt", DOC_B, "text/plain"))])
    job = _wait(client, r.json()["id"])
    assert job["status"] == "ready", job
    names = {m["name"]: m for m in client.get("/indexes").json()["indexes"]}
    new = names[job["index"]]  # a .txt among .md files switches to fixed windows: rebuilt
    assert new["display_name"] == "Kitchen" and new["num_docs"] == 3 and new["chunker"] == "fixed:200:0"
    assert index not in names or index == job["index"]

    assert client.delete(f"/collections/{job['index']}").status_code == 204
    assert job["index"] not in {m["name"] for m in client.get("/indexes").json()["indexes"]}
    assert not folder.exists()
    # built-in collections cannot be deleted, only renamed
    assert client.delete(f"/collections/{sample_index.name}").status_code == 400
    assert client.patch(f"/collections/{sample_index.name}", json={"display_name": "Sample"}).status_code == 200


def test_upload_rejects_bad_input(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    assert client.post("/collections", data={"name": "x"}, files=[("files", ("run.exe", b"MZ", "application/octet-stream"))]).status_code == 400
    assert client.post("/collections", data={"name": ""}, files=[("files", ("a.md", DOC_A, "text/markdown"))]).status_code == 400
    assert client.post("/collections", data={"name": "x"}, files=[("files", ("a.md", b"   ", "text/markdown"))]).status_code == 400
    with pytest.raises(UploadError):
        safe_filename("notes.docx")
    assert safe_filename("..\..\win.md") == "win.md"


def test_fast_check_uses_the_generator_model(settings, llm, store, sample_index):
    client = TestClient(create_app(settings, llm, store))
    body = {"question": "When does the bootstrap token expire?", "variant": "hybrid"}
    assert client.post("/query", json={**body, "check": "fast"}).json()["verification"]["num_claims"] >= 1
    assert client.post("/query", json={**body, "check": "nope"}).status_code == 422
