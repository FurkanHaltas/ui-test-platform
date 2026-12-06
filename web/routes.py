"""Web arayüzü: sunucu tarafında Jinja2 ile üretilen HTML sayfaları.

Sayfalar veritabanına doğrudan `api/db.py` üzerinden erişir (kendi API'mize HTTP isteği atmaz).
Doğrulama yine motorun `parse_test` fonksiyonuyla yapılır; yani CLI, API ve web aynı kuralları
ve aynı Türkçe hata mesajlarını kullanır.

Formlar klasik HTML formudur: POST -> işlem -> 303 ile yönlendirme (Post/Redirect/Get).
Böylece sayfa yenilenince form tekrar gönderilmez. JavaScript sadece editördeki canlı
doğrulama için kullanılır (web/static/editor.js); o olmadan da her şey çalışır.
"""

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from api import db
from api.artifacts import add_artifact_urls
from api.db import get_conn
from engine.dsl import DslError, parse_test
from engine.page_errors import KIND_LABELS
from engine.recorder import RecorderError, convert_codegen, record
from engine.runner import DEFAULT_BASELINES_DIR

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
router = APIRouter(include_in_schema=False)  # /docs'ta görünmesin, orası JSON API için

NEW_TEST_TEMPLATE = """name: Yeni test
baseUrl: http://127.0.0.1:8000/demo
steps:
  - goto: /
  - fill: { label: Kullanıcı adı, value: demo }
  - fill: { label: Şifre, value: demo123 }
  - click: { role: button, name: Giriş yap }
  - expectUrl: /urunler.html
  - expectVisible: { role: heading, name: Ürünler }
"""

# ---------------------------------------------------------------------------
# Şablonlarda kullanılan küçük biçimlendiriciler
# ---------------------------------------------------------------------------

STATUS_LABELS = {
    "queued": "Sırada",
    "running": "Koşuyor",
    "passed": "Geçti",
    "failed": "Kaldı",
    "error": "Hata",
    "skipped": "Atlandı",
}


def format_ms(ms: Optional[int]) -> str:
    if ms is None:
        return "—"
    return f"{ms} ms" if ms < 1000 else f"{ms / 1000:.1f} sn".replace(".", ",")


def format_time(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M:%S")


templates.env.filters["ms"] = format_ms
templates.env.filters["time"] = format_time
templates.env.globals["STATUS_LABELS"] = STATUS_LABELS
templates.env.globals["PAGE_ERROR_LABELS"] = KIND_LABELS
templates.env.globals["SCHEDULE_CHOICES"] = db.SCHEDULE_CHOICES


def unseen_notifications() -> int:
    """Menüdeki "Bildirimler" rozeti için. Her sayfada çağrıldığı için şablon geneli olarak
    tanımlı; kısa ömürlü kendi bağlantısını açar."""
    conn = db.connect()
    try:
        return db.count_unseen_notifications(conn)
    finally:
        conn.close()


templates.env.globals["unseen_notifications"] = unseen_notifications
templates.env.filters["schedule_label"] = lambda m: "kapalı" if m is None else ("her gün" if m == 1440 else f"her {m} dk")


def render(request: Request, name: str, status_code: int = 200, **context) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def redirect(url: str) -> RedirectResponse:
    # 303 See Other: "işlem tamam, şimdi şu sayfayı GET ile aç"
    return RedirectResponse(url, status_code=303)


def test_or_404(conn, test_id: int):
    row = db.get_test(conn, test_id)
    if row is None:
        raise HTTPException(404, f"{test_id} numaralı test bulunamadı")
    return row


# ---------------------------------------------------------------------------
# Testler
# ---------------------------------------------------------------------------

@router.get("/")
def tests_page(request: Request, conn=Depends(get_conn)):
    tests = db.list_tests(conn)
    queued = conn.execute("SELECT COUNT(*) FROM runs WHERE status IN ('queued', 'running')").fetchone()[0]
    return render(request, "tests.html", tests=tests, active_runs=queued)


@router.get("/tests/new")
def new_test_page(request: Request):
    return render(request, "test_edit.html", test=None, yaml_text=NEW_TEST_TEMPLATE, errors=[], runs=[])


@router.post("/tests/record")
def record_test(request: Request, url: str = Form(...), name: str = Form("Kaydedilen test"),
                channel: str = Form("chrome")):
    """Kaydediciyi (B4) bu bilgisayarda açar; tarayıcı kapanınca kaydı editöre doldurur.
    İstek, kullanıcı tarayıcıyı kapatana kadar sürer. Test KAYDEDİLMEZ: kullanıcı önce
    editörde kontrol eder, sonra "Kaydet"e basar."""
    form = {"url": url, "name": name, "channel": channel}
    try:
        source = record(url, channel=channel if channel in ("chrome", "msedge") else None)
        result = convert_codegen(source, url, name=name)
    except RecorderError as e:
        return render(request, "test_edit.html", 422, test=None, yaml_text=NEW_TEST_TEMPLATE,
                      errors=[], runs=[], record_error=str(e), record_form=form)
    return render(request, "test_edit.html", test=None, yaml_text=result.yaml, errors=[], runs=[],
                  recorded=result, record_form=form)


@router.post("/tests/new")
def create_test(request: Request, yaml: str = Form(...), conn=Depends(get_conn)):
    try:
        test = parse_test(yaml, source="editör")
    except DslError as e:
        # Hatalıysa kaydetmeden aynı sayfayı, kullanıcının yazdıklarıyla ve hatalarla geri göster.
        return render(request, "test_edit.html", 422, test=None, yaml_text=yaml, errors=e.errors, runs=[])
    test_id = db.create_test(conn, test.name, yaml)
    return redirect(f"/tests/{test_id}?saved=1")


@router.get("/tests/{test_id}")
def edit_test_page(request: Request, test_id: int, conn=Depends(get_conn)):
    test = test_or_404(conn, test_id)
    runs = db.list_runs(conn, test_id=test_id, limit=10)
    return render(request, "test_edit.html", test=test, yaml_text=test["yaml"], errors=[], runs=runs,
                  saved=request.query_params.get("saved") == "1",
                  scheduled=request.query_params.get("scheduled") == "1",
                  next_run=db.next_scheduled_at(test))


@router.post("/tests/{test_id}")
def update_test(request: Request, test_id: int, yaml: str = Form(...),
                conn=Depends(get_conn)):
    test = test_or_404(conn, test_id)
    try:
        parsed = parse_test(yaml, source="editör")
    except DslError as e:
        runs = db.list_runs(conn, test_id=test_id, limit=10)
        return render(request, "test_edit.html", 422, test=test, yaml_text=yaml, errors=e.errors, runs=runs)
    db.update_test(conn, test_id, parsed.name, yaml)
    return redirect(f"/tests/{test_id}?saved=1")


@router.post("/tests/{test_id}/delete")
def delete_test(test_id: int, conn=Depends(get_conn)):
    test_or_404(conn, test_id)
    db.delete_test(conn, test_id)
    return redirect("/")


@router.post("/tests/{test_id}/run")
def run_test(test_id: int, conn=Depends(get_conn)):
    run_id = db.create_run(conn, test_or_404(conn, test_id))
    return redirect(f"/runs/{run_id}")


@router.post("/tests/{test_id}/schedule")
def set_schedule(test_id: int, minutes: str = Form(""), conn=Depends(get_conn)):
    """Zamanlamayı açar/kapatır (B5). Boş değer = kapalı; sadece listedeki değerler kabul edilir."""
    test_or_404(conn, test_id)
    value = int(minutes) if minutes.isdigit() and int(minutes) in db.SCHEDULE_CHOICES else None
    db.set_schedule(conn, test_id, value)
    return redirect(f"/tests/{test_id}?scheduled=1")


@router.get("/notifications")
def notifications_page(request: Request, conn=Depends(get_conn)):
    items = db.list_notifications(conn)
    db.mark_notifications_seen(conn)  # sayfa açılınca okundu sayılır
    return render(request, "notifications.html", items=items,
                  webhook_configured=bool(os.environ.get("UITP_WEBHOOK_URL")))


@router.post("/run-all")
def run_all(conn=Depends(get_conn)):
    for test in db.list_tests(conn):
        db.create_run(conn, test)
    return redirect("/runs")


# ---------------------------------------------------------------------------
# Koşular ve rapor
# ---------------------------------------------------------------------------

@router.get("/runs")
def runs_page(request: Request, test_id: str = "", status: str = "", conn=Depends(get_conn)):
    # Süzgeç formunda "Tüm testler" seçiliyken tarayıcı `test_id=` (boş) gönderir.
    # Bu yüzden parametreleri metin olarak alıp kendimiz çeviriyoruz (bkz. hata kaydı H-10).
    test_id = int(test_id) if test_id.isdigit() else None
    if status not in STATUS_LABELS:
        status = ""
    runs = db.list_runs(conn, test_id=test_id, status=status or None, limit=100)
    has_active = any(r["status"] in ("queued", "running") for r in runs)
    return render(request, "runs.html", runs=runs, tests=db.list_tests(conn),
                  test_id=test_id, status=status or "", has_active=has_active)


@router.get("/runs/{run_id}")
def run_report_page(request: Request, run_id: int, conn=Depends(get_conn)):
    run = db.get_run(conn, run_id)
    if run is None:
        raise HTTPException(404, f"{run_id} numaralı koşu bulunamadı")
    result = add_artifact_urls(json.loads(run["result_json"])) if run["result_json"] else None
    accepted = request.query_params.get("accepted")
    return render(request, "run_detail.html", run=run, result=result,
                  accepted=int(accepted) if accepted and accepted.isdigit() else None)


@router.post("/runs/{run_id}/steps/{number}/accept")
def accept_screenshot(run_id: int, number: int, conn=Depends(get_conn)):
    """Görsel farkın bilinçli bir değişiklik olduğunu onaylar: bu koşunun görüntüsü yeni referans olur."""
    run = db.get_run(conn, run_id)
    if run is None or not run["result_json"]:
        raise HTTPException(404, f"{run_id} numaralı bitmiş koşu bulunamadı")
    step = next((s for s in json.loads(run["result_json"])["steps"] if s["number"] == number), None)
    if step is None or step["kind"] != "expectScreenshot" or not step.get("screenshot"):
        raise HTTPException(400, "Bu adım bir görsel karşılaştırma adımı değil")

    target = Path(step["baseline_source"])
    # Güvenlik: sadece referans klasörünün içine yazılabilir (yol kaydırma / path traversal önlemi).
    if not target.resolve().is_relative_to(DEFAULT_BASELINES_DIR.resolve()):
        raise HTTPException(400, "Geçersiz referans yolu")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(step["screenshot"], target)
    return redirect(f"/runs/{run_id}?accepted={number}")

