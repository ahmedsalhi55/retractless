"""M6: API tests, including the end-to-end upload -> report flow."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from retractless.interface.api import create_app
from tests.support.docx_samples import Para, build_docx

CLIENT = TestClient(create_app())
RELEASE = "Acme's world-class project: hole AB-25-01 intersected 12.4 g/t Au over 3.0 m."


def test_health_questions_privacy_and_catalog() -> None:
    assert CLIENT.get("/api/health").json() == {"status": "ok"}
    assert [q["id"] for q in CLIENT.get("/api/questions").json()] == [
        "regime",
        "doc_type",
        "first_disclosure",
        "material_project",
    ]
    privacy = CLIENT.get("/api/privacy").json()
    assert privacy["ai_provider"] == "none"
    assert "not stored" in privacy["storage"]
    packs = {p["id"]: p for p in CLIENT.get("/api/rulepacks").json()}
    assert packs["ca-ni43101-2016"]["rule_count"] >= 50
    rule = CLIENT.get("/api/rules/CA-QP-01").json()
    assert rule["source_ref"] == "NI 43-101 s.3.1"
    assert CLIENT.get("/api/rules/NOPE-01").status_code == 404


def test_end_to_end_upload_docx_to_report() -> None:
    data = build_docx([Para("Acme Drilling Update", style="Heading 1"), Para(RELEASE)])
    response = CLIENT.post(
        "/api/check",
        data={
            "regime": "ca",
            "doc_type": "news_release",
            "first_disclosure": "true",
            "material_project": "true",
        },
        files={
            "file": (
                "draft.docx",
                data,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 200
    payload = response.json()
    report, document = payload["report"], payload["document"]
    assert document["source_format"] == "docx"
    assert document["has_style_info"] is True
    ids = {f["rule_id"]: f for f in report["findings"]}
    # Checklist mode: an unproven rule asks the user to confirm; a proven one reports a problem.
    assert ids["CA-QP-01"]["status"] == "needs_review"
    assert ids["CA-QP-01"]["decided_by"] == "rules"
    assert ids["CA-QP-01"]["message"].startswith("Please confirm:")
    assert ids["CA-LN-02"]["status"] == "fail"
    assert report["counts_by_category"]["problem"] >= 1
    for finding in report["findings"]:
        for ev in finding["evidence"]:
            assert document["text"][ev["start"] : ev["end"]] == ev["quote"]
    assert "not a compliance opinion" in report["summary"]


def test_paste_text_and_exports() -> None:
    form = {"regime": "both", "text": RELEASE}
    assert CLIENT.post("/api/check", data=form).json()["report"]["regimes"] == ["AU", "CA"]
    html = CLIENT.post("/api/check", data={**form, "format": "html"})
    assert html.headers["content-type"].startswith("text/html")
    assert "attachment" in html.headers["content-disposition"]
    pdf = CLIENT.post("/api/check", data={**form, "format": "pdf"})
    assert pdf.content.startswith(b"%PDF")


def test_input_errors() -> None:
    assert CLIENT.post("/api/check", data={"text": "   "}).status_code == 400
    bad = CLIENT.post("/api/check", files={"file": ("x.xls", b"123", "application/octet-stream")})
    assert bad.status_code == 415
    corrupt = CLIENT.post("/api/check", files={"file": ("x.docx", b"not a zip", "application/zip")})
    assert corrupt.status_code == 422
    big = CLIENT.post(
        "/api/check", files={"file": ("x.txt", b"a" * (10 * 1024 * 1024 + 1), "text/plain")}
    )
    assert big.status_code == 413


def test_upload_leaves_no_temp_files() -> None:
    temp = Path(tempfile.gettempdir())
    before = set(temp.iterdir())
    data = b"Drilling continues at the Main zone this winter. " * 24_000  # ~1.2 MB: spooled to disk
    assert (
        CLIENT.post("/api/check", files={"file": ("big.txt", data, "text/plain")}).status_code
        == 200
    )
    assert set(temp.iterdir()) - before == set()


def test_openapi_schema_has_check_response() -> None:
    schema = CLIENT.get("/openapi.json").json()
    assert "CheckResponse" in schema["components"]["schemas"]
    assert "Finding" in schema["components"]["schemas"]
