"""Web arayüzü sayfalarının testleri (HTML çıktısı, formlar, yönlendirmeler)."""

import json

import pytest
from fastapi.testclient import TestClient

from api import db
from api.main import app

VALID = """name: Web testi
baseUrl: http://127.0.0.1:8000/demo
steps:
  - goto: /
  - click: { role: button, name: Giriş yap }
"""


@pytest.fixture
def client(conn):
    with TestClient(app) as c:
        yield c


def create(client, yaml_text=VALID) -> int:
    r = client.post("/tests/new", data={"yaml": yaml_text}, follow_redirects=False)
    assert r.status_code == 303, r.text
    return int(r.headers["location"].split("/")[2].split("?")[0])


def test_empty_test_list_shows_hint(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Henüz test yok" in r.text
    assert "python -m api.seed" in r.text


def test_new_test_page_has_editor_with_template(client):
    r = client.get("/tests/new")
    assert r.status_code == 200
    assert '<textarea id="yaml" name="yaml"' in r.text
    assert "baseUrl: http://127.0.0.1:8000/demo" in r.text


def test_create_test_redirects_and_appears_in_list(client):
    test_id = create(client)
    page = client.get(f"/tests/{test_id}?saved=1").text
    assert "Kaydedildi" in page
    assert "Web testi" in client.get("/").text


def test_invalid_test_shows_errors_and_keeps_text(client):
    bad = VALID.replace("click", "tikla")
    r = client.post("/tests/new", data={"yaml": bad})
    assert r.status_code == 422
    assert "Test tanımı geçersiz" in r.text
    assert "bilinmeyen adım tipi" in r.text
    assert "tikla" in r.text  # kullanıcının yazdığı kaybolmadı
    assert db.list_tests(db.connect()) == []


def test_user_text_is_escaped(client):
    # Kullanıcının YAML'ı sayfaya HTML olarak değil, düz metin olarak basılmalı (XSS koruması).
    r = client.post("/tests/new", data={"yaml": VALID + "  - foo: <script>alert(1)</script>\n"})
    assert "<script>alert(1)</script>" not in r.text
    assert "&lt;script&gt;" in r.text


def test_update_and_delete(client):
    test_id = create(client)
    r = client.post(f"/tests/{test_id}", data={"yaml": VALID.replace("Web testi", "Yeni ad")},
                    follow_redirects=False)
    assert r.status_code == 303
    assert "Yeni ad" in client.get(f"/tests/{test_id}").text
    r = client.post(f"/tests/{test_id}/delete", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert client.get(f"/tests/{test_id}").status_code == 404


def test_run_button_queues_and_redirects_to_report(client):
    test_id = create(client)
    r = client.post(f"/tests/{test_id}/run", follow_redirects=False)
    assert r.status_code == 303
    report = client.get(r.headers["location"]).text
    assert "Sırada" in report
    assert 'http-equiv="refresh"' in report  # bitene kadar otomatik yenilenir
    assert "python -m worker" in report  # worker ipucu


def test_run_all_queues_every_test(client):
    create(client)
    create(client, VALID.replace("Web testi", "İkinci"))
    r = client.post("/run-all", follow_redirects=False)
    assert r.headers["location"] == "/runs"
    assert len(db.list_runs(db.connect(), status="queued")) == 2


def test_finished_report_shows_steps_screenshot_and_trace(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    result = {
        "base_url": "http://127.0.0.1:8000/demo",
        "trace": "artifacts/runs/1/x/trace.zip",
        "steps": [
            {"number": 1, "description": "goto http://127.0.0.1:8000/demo/", "status": "passed",
             "duration_ms": 120, "error": None, "screenshot": None},
            {"number": 2, "description": 'click role=button[name="Giriş yap"]', "status": "failed",
             "duration_ms": 3000, "error": "zaman aşımı", "screenshot": "artifacts/runs/1/x/hata-adim-2.png"},
        ],
    }
    db.finish_run(conn, run_id, "failed", 3200, "2. adım (click): zaman aşımı", json.dumps(result))

    page = client.get(f"/runs/{run_id}").text
    assert "Kaldı" in page
    assert "Testin kaldığı yer" in page
    assert 'src="/artifacts/runs/1/x/hata-adim-2.png"' in page
    assert 'href="/artifacts/runs/1/x/trace.zip"' in page
    assert "3,2 sn" in page
    assert 'http-equiv="refresh"' not in page  # bitmiş koşu yenilenmez


def test_runs_page_filters(client, conn):
    a = create(client)
    b = create(client, VALID.replace("Web testi", "Diğer test"))
    db.create_run(conn, db.get_test(conn, a))
    db.create_run(conn, db.get_test(conn, b))
    page = client.get(f"/runs?test_id={b}").text
    # Tablo satırlarında sadece süzülen testin koşusu olmalı (açılır listede ise tüm testler var).
    assert 'class="strong">Diğer test</a>' in page
    assert 'class="strong">Web testi</a>' not in page
    assert client.get("/runs?status=yanlis").status_code == 200  # geçersiz süzgeç yok sayılır


def test_runs_filter_form_with_all_tests_selected(client, conn):
    # "Tüm testler" seçiliyken form test_id'yi boş gönderir (E2E testinin bulduğu hata, H-10).
    db.create_run(conn, db.get_test(conn, create(client)))
    r = client.get("/runs?test_id=&status=queued")
    assert r.status_code == 200
    assert 'class="strong">Web testi</a>' in r.text


def test_missing_pages_are_404(client):
    assert client.get("/tests/999").status_code == 404
    assert client.get("/runs/999").status_code == 404


def test_demo_site_is_served_in_two_versions(client):
    assert "Mini Market" in client.get("/demo/").text
    assert "Mini Market" in client.get("/demo-v2/").text
    assert client.get("/demo/app.js").status_code == 200


def test_accept_screenshot_refuses_paths_outside_baselines(client, conn):
    # Kayıttaki referans yolu baselines klasörünün dışını gösterirse yazılmamalı (path traversal).
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    step = {"number": 1, "kind": "expectScreenshot", "status": "failed", "description": "x",
            "screenshot": "artifacts/x.png", "baseline_source": "../../kotu.png"}
    db.finish_run(conn, run_id, "failed", 1, "x", json.dumps({"steps": [step]}))
    r = client.post(f"/runs/{run_id}/steps/1/accept", follow_redirects=False)
    assert r.status_code == 400


def test_accept_screenshot_only_for_visual_steps(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    step = {"number": 1, "kind": "click", "status": "failed", "description": "x", "screenshot": "a.png"}
    db.finish_run(conn, run_id, "failed", 1, "x", json.dumps({"steps": [step]}))
    assert client.post(f"/runs/{run_id}/steps/1/accept").status_code == 400


def test_report_shows_page_errors(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    result = {
        "steps": [{"number": 1, "kind": "goto", "description": "goto /", "status": "passed",
                   "duration_ms": 10, "screenshot": None}],
        "page_errors": [
            {"kind": "http", "message": "HTTP 404 Not Found", "url": "http://x/img/a.png", "step": 1, "count": 1},
            {"kind": "console", "message": "<b>kalın</b> hata", "url": None, "step": 1, "count": 3},
        ],
    }
    db.finish_run(conn, run_id, "passed", 10, None, json.dumps(result))

    page = client.get(f"/runs/{run_id}").text
    assert "Sayfa hataları (2)" in page
    assert "HTTP 404 Not Found" in page and "http://x/img/a.png" in page
    assert "×3" in page  # tekrarlanan hata sayısı
    assert "&lt;b&gt;kalın&lt;/b&gt;" in page  # sayfadan gelen mesaj HTML olarak yorumlanmaz


def test_report_without_page_errors_has_no_section(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    db.finish_run(conn, run_id, "passed", 10, None, json.dumps({"steps": [], "page_errors": []}))
    assert "Sayfa hataları" not in client.get(f"/runs/{run_id}").text


def test_flaky_run_shows_badge_and_previous_attempts(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)
    previous = {
        "attempt": 1, "status": "failed", "duration_ms": 600, "error": "2. adım (expectVisible): zaman aşımı",
        "trace": "artifacts/runs/9/a/trace.zip",
        "steps": [{"number": 2, "kind": "expectVisible", "description": 'expectVisible text="X"',
                   "status": "failed", "screenshot": "artifacts/runs/9/a/hata-adim-2.png"}],
    }
    result = {"attempt": 2, "flaky": True, "steps": [], "previous_attempts": [previous]}
    db.finish_run(conn, run_id, "passed", 900, None, json.dumps(result), flaky=True)

    report = client.get(f"/runs/{run_id}").text
    assert "Kararsız" in report
    assert "Önceki denemeler (1)" in report
    assert "2. denemede geçti" in report
    assert 'src="/artifacts/runs/9/a/hata-adim-2.png"' in report
    assert 'href="/artifacts/runs/9/a/trace.zip"' in report
    assert "Kararsız" in client.get("/runs").text  # koşu listesinde rozet
    assert "Kararsız" in client.get("/").text  # test listesinde son durum


def test_data_driven_report_shows_rows(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.claim_next_run(conn)

    def row(n, status, toplam, error=None):
        return {"test_name": f"Sepet [{n}. satır]", "status": status, "duration_ms": 1000, "error": error,
                "data_row": {"urun1": "kulaklik", "toplam": toplam},
                "trace": f"artifacts/runs/7/r{n}/trace.zip" if error else None,
                "steps": [{"number": 1, "kind": "expectText", "description": f'expectText = "{toplam}"',
                           "status": status, "duration_ms": 10, "error": error, "screenshot": None}]}

    result = {"steps": [], "rows": [row(1, "failed", "3.650 TL", "Actual value: 1.250 TL"),
                                    row(2, "passed", "2.500 TL")]}
    db.finish_run(conn, run_id, "failed", 2000, "1/2 satır kaldı", json.dumps(result))

    page = client.get(f"/runs/{run_id}").text
    assert "Veri satırları (2) · 1 geçti, 1 kaldı" in page
    assert "<code>toplam=3.650 TL</code>" in page
    assert "Actual value: 1.250 TL" in page
    assert 'href="/artifacts/runs/7/r1/trace.zip"' in page  # satırın trace adresi çevrildi
    assert "<h2>Adımlar</h2>" not in page  # ana sonuçta adım yok, adımlar satırlarda


def test_recorder_fills_editor_without_saving(client, monkeypatch):
    from tests.unit.test_recorder import CODEGEN
    import web.routes as routes

    calls = {}

    def fake_record(url, channel=None, test_id_attribute="data-testid", timeout_s=1800):
        calls.update(url=url, channel=channel)
        return CODEGEN  # gerçek tarayıcı açmak yerine hazır codegen çıktısı

    monkeypatch.setattr(routes, "record", fake_record)
    r = client.post("/tests/record", data={"url": "http://127.0.0.1:8000/demo", "name": "Kayıttan test",
                                           "channel": "chrome"})
    assert r.status_code == 200
    assert calls == {"url": "http://127.0.0.1:8000/demo", "channel": "chrome"}
    assert "Kayıt tamamlandı: 11 adım" in r.text
    assert "name: &#34;Kayıttan test&#34;" in r.text  # YAML editöre geldi (HTML kaçışlı)
    assert client.get("/").text.count("Kayıttan test") == 0  # kendiliğinden kaydedilmedi


def test_recorder_error_is_shown(client, monkeypatch):
    import web.routes as routes
    from engine.recorder import RecorderError

    def failing_record(*args, **kwargs):
        raise RecorderError("Kayıt alınamadı: tarayıcı açılamadı")

    monkeypatch.setattr(routes, "record", failing_record)
    r = client.post("/tests/record", data={"url": "http://x", "name": "A", "channel": "chromium"})
    assert r.status_code == 422
    assert "Kayıt yapılamadı" in r.text and "tarayıcı açılamadı" in r.text


def test_schedule_form_and_labels(client, conn):
    test_id = create(client)
    r = client.post(f"/tests/{test_id}/schedule", data={"minutes": "15"}, follow_redirects=False)
    assert r.status_code == 303
    page = client.get(f"/tests/{test_id}?scheduled=1").text
    assert "Zamanlama güncellendi" in page and "Sonraki otomatik koşu" in page
    assert "⏱ her 15 dk" in client.get("/").text
    client.post(f"/tests/{test_id}/schedule", data={"minutes": "7"})  # listede yok -> kapalı
    assert db.get_test(conn, test_id)["schedule_minutes"] is None


def test_notifications_page_and_unseen_badge(client, conn):
    test_id = create(client)
    run_id = db.create_run(conn, db.get_test(conn, test_id))
    db.add_notification(conn, db.get_run(conn, run_id), "failed", "⚠ Kaldı: Web testi", None)
    assert 'aria-label="1 okunmamış"' in client.get("/").text
    page = client.get("/notifications").text
    assert "⚠ Kaldı: Web testi" in page and "Webhook: kapalı" in page
    assert "okunmamış" not in client.get("/").text  # sayfa açılınca okundu sayıldı


def test_api_schedule_and_notifications(client):
    test_id = client.post("/api/tests", json={"yaml": VALID}).json()["id"]
    r = client.put(f"/api/tests/{test_id}/schedule", json={"minutes": 30})
    assert r.status_code == 200 and r.json()["schedule_minutes"] == 30
    assert client.put(f"/api/tests/{test_id}/schedule", json={"minutes": 7}).status_code == 422
    assert client.put(f"/api/tests/{test_id}/schedule", json={"minutes": None}).json()["schedule_minutes"] is None
    assert client.get("/api/notifications").json() == []
