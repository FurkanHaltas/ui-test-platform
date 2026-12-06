"""Zamanlama ve bildirimler (B5) — tarayıcı açmaz.

Worker'ın test koşturan kısmı (run_tests) sahte bir sonuçla değiştirilir; böylece "koşu bitti ->
bildirim" akışı saniyenin altında, tarayıcısız sınanır.
"""

import json
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import worker.main as worker
from api import db
from engine.results import RunResult
from worker.notify import decide, send_webhook

YAML = "name: A\nbaseUrl: https://a.com\nsteps:\n  - goto: /\n"


# --- Bildirim kararı ---------------------------------------------------------

@pytest.mark.parametrize("previous, current, expected", [
    (None, "passed", None),          # ilk koşu geçti: haber verilecek bir değişiklik yok
    (None, "failed", "failed"),      # ilk koşu kaldı
    ("passed", "failed", "failed"),  # bozuldu
    ("passed", "error", "failed"),   # platform hatası da haber verilir
    ("failed", "failed", None),      # kalmaya devam ediyor: tekrar bildirim YOK (alarm yorgunluğu)
    ("error", "failed", None),
    ("failed", "passed", "recovered"),  # düzeldi
    ("error", "passed", "recovered"),
    ("passed", "passed", None),
])
def test_decide(previous, current, expected):
    assert decide(previous, current) == expected


# --- Webhook -----------------------------------------------------------------

@pytest.fixture
def webhook_server():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            received.append(json.loads(self.rfile.read(length).decode("utf-8")))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/hook", received
    server.shutdown()


def test_send_webhook_success(webhook_server):
    url, received = webhook_server
    assert send_webhook(url, {"text": "merhaba"}) == "gönderildi (HTTP 204)"
    assert received == [{"text": "merhaba"}]


def test_send_webhook_failure_does_not_raise():
    status = send_webhook("http://127.0.0.1:9/hook", {"text": "x"}, timeout=2)
    assert status.startswith("gönderilemedi:")


# --- Worker: koşu bitince bildirim ----------------------------------------------

def fake_result(status: str) -> RunResult:
    now = datetime.now()
    return RunResult(run_id="r", test_name="A", source="s", base_url="https://a.com", status=status,
                     started_at=now, finished_at=now, duration_ms=5,
                     error="1. adım (goto): sayfa açılmadı" if status == "failed" else None, steps=[])


def run_once(conn, monkeypatch, status: str):
    monkeypatch.setattr(worker, "run_tests", lambda tests, **kw: [fake_result(status)])
    test = db.list_tests(conn)[0]
    db.create_run(conn, test)
    worker.process_next(conn)


def test_worker_creates_notifications_only_on_change(conn, monkeypatch, webhook_server):
    url, received = webhook_server
    monkeypatch.setenv("UITP_WEBHOOK_URL", url)
    db.create_test(conn, "A", YAML)

    run_once(conn, monkeypatch, "passed")   # ilk koşu geçti -> bildirim yok
    run_once(conn, monkeypatch, "failed")   # bozuldu -> bildirim
    run_once(conn, monkeypatch, "failed")   # hâlâ kalıyor -> bildirim yok
    run_once(conn, monkeypatch, "passed")   # düzeldi -> bildirim

    items = db.list_notifications(conn)
    assert [n["kind"] for n in items] == ["recovered", "failed"]  # yeniden eskiye
    failed = items[1]
    assert failed["message"].startswith("⚠ Kaldı: A — 1. adım (goto): sayfa açılmadı")
    assert failed["webhook_status"] == "gönderildi (HTTP 204)"
    assert [p["event"] for p in received] == ["failed", "recovered"]
    assert received[0]["text"] == received[0]["content"] == failed["message"]  # Slack + Discord
    assert received[0]["run_url"].startswith("http://127.0.0.1:8000/runs/")


def test_without_webhook_notification_is_still_stored(conn, monkeypatch):
    monkeypatch.delenv("UITP_WEBHOOK_URL", raising=False)
    db.create_test(conn, "A", YAML)
    run_once(conn, monkeypatch, "failed")
    [n] = db.list_notifications(conn)
    assert n["webhook_status"] is None and n["seen"] == 0
    assert db.count_unseen_notifications(conn) == 1
    db.mark_notifications_seen(conn)
    assert db.count_unseen_notifications(conn) == 0


# --- Zamanlayıcı ---------------------------------------------------------------

def test_scheduler_queues_due_tests(conn):
    test_id = db.create_test(conn, "A", YAML)
    t0 = datetime(2026, 12, 6, 10, 0, 0)
    assert db.enqueue_due_tests(conn, t0) == []  # zamanlama kapalı

    db.set_schedule(conn, test_id, 15)
    [run_id] = db.enqueue_due_tests(conn, t0)  # açılınca ilk koşu hemen
    assert db.get_run(conn, run_id)["trigger"] == "schedule"

    db.claim_next_run(conn)
    db.finish_run(conn, run_id, "passed", 1, None, "{}")
    assert db.enqueue_due_tests(conn, t0 + timedelta(minutes=14)) == []  # vadesi gelmedi
    assert len(db.enqueue_due_tests(conn, t0 + timedelta(minutes=15))) == 1  # geldi


def test_scheduler_does_not_pile_up_when_run_is_pending(conn):
    test_id = db.create_test(conn, "A", YAML)
    db.set_schedule(conn, test_id, 1)
    t0 = datetime(2026, 12, 6, 10, 0, 0)
    assert len(db.enqueue_due_tests(conn, t0)) == 1
    # koşu hâlâ sırada; 10 dk geçse de ikinci koşu eklenmez
    assert db.enqueue_due_tests(conn, t0 + timedelta(minutes=10)) == []


def test_disabling_schedule(conn):
    test_id = db.create_test(conn, "A", YAML)
    db.set_schedule(conn, test_id, 5)
    db.set_schedule(conn, test_id, None)
    assert db.enqueue_due_tests(conn) == []
    assert db.next_scheduled_at(db.get_test(conn, test_id)) is None


def test_manual_runs_are_marked_manual(conn):
    run_id = db.create_run(conn, db.get_test(conn, db.create_test(conn, "A", YAML)))
    assert db.get_run(conn, run_id)["trigger"] == "manual"
