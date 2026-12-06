"""Bildirimler (B5): bir testin sonucu bir önceki koşusuna göre DEĞİŞİNCE haber verir.

Neden sadece değişince? Her 5 dakikada bir koşan, kalmaya devam eden bir test her seferinde
bildirim gönderseydi kısa sürede kimse bildirimlere bakmazdı ("alarm yorgunluğu").
Bu yüzden iki an önemlidir:
  - geçiyordu (ya da hiç koşmamıştı) -> kaldı   : "failed" bildirimi
  - kalıyordu -> geçti                          : "recovered" bildirimi

Bildirim her zaman veritabanına yazılır (web'de "Bildirimler" sayfası). UITP_WEBHOOK_URL
ortam değişkeni ayarlıysa ayrıca o adrese JSON olarak gönderilir (Slack/Discord uyumlu).
Webhook hatası worker'ı asla durdurmaz; sonucu bildirim kaydına yazılır.
"""

import json
import os
import urllib.request
from typing import Optional

from api import db

BAD = ("failed", "error")


def decide(previous: Optional[str], current: str) -> Optional[str]:
    """Bildirim türünü belirler; bildirim gerekmiyorsa None. Saf fonksiyon (kolay test edilir)."""
    if current in BAD and previous not in BAD:
        return "failed"
    if current == "passed" and previous in BAD:
        return "recovered"
    return None


def build_message(kind: str, run, base_url: str) -> str:
    link = f"{base_url}/runs/{run['id']}"
    if kind == "failed":
        return f"⚠ Kaldı: {run['test_name']} — {run['error'] or 'hata ayrıntısı yok'} ({link})"
    return f"✓ Düzeldi: {run['test_name']} yeniden geçiyor ({link})"


def send_webhook(url: str, payload: dict, timeout: float = 5) -> str:
    """JSON gönderir; sonucu Türkçe kısa bir metin olarak döndürür (asla istisna fırlatmaz)."""
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return f"gönderildi (HTTP {response.status})"
    except Exception as e:  # ağ hatası, 4xx/5xx, zaman aşımı...
        return f"gönderilemedi: {e}"


def notify_run(conn, run_id: int) -> Optional[int]:
    """Biten koşu için gerekiyorsa bildirim oluşturur; oluşturulan bildirimin numarası ya da None."""
    run = db.get_run(conn, run_id)
    previous = db.previous_final_status(conn, run["test_id"], run_id)
    kind = decide(previous, run["status"])
    if kind is None:
        return None

    base_url = os.environ.get("UITP_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")
    message = build_message(kind, run, base_url)
    webhook_status = None
    webhook_url = os.environ.get("UITP_WEBHOOK_URL")
    if webhook_url:
        payload = {
            "text": message,  # Slack
            "content": message,  # Discord
            "event": kind,
            "test": run["test_name"],
            "status": run["status"],
            "run_url": f"{base_url}/runs/{run_id}",
        }
        webhook_status = send_webhook(webhook_url, payload)
    return db.add_notification(conn, run, kind, message, webhook_status)
