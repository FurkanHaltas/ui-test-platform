"""API'nin istek ve yanıt modelleri (Pydantic). FastAPI bunlardan /docs sayfasını otomatik üretir."""

from typing import Any, Optional

from pydantic import BaseModel


class TestIn(BaseModel):
    """Test oluşturma/güncelleme isteği: sadece YAML metni. Ad YAML'daki `name` alanından alınır."""

    __test__ = False  # pytest bu sınıfı test sanmasın
    yaml: str


class TestOut(BaseModel):
    __test__ = False
    id: int
    name: str
    yaml: str
    created_at: str
    updated_at: str
    last_run_id: Optional[int] = None
    last_run_status: Optional[str] = None
    last_run_flaky: Optional[bool] = None
    schedule_minutes: Optional[int] = None  # B5


class ValidationOut(BaseModel):
    valid: bool
    errors: list[str] = []
    step_count: int = 0


class RunOut(BaseModel):
    id: int
    test_id: int
    test_name: str
    status: str
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: Optional[int] = None
    error: Optional[str] = None
    flaky: bool = False  # önce kaldı, tekrar denemede geçti (B2)
    trigger: str = "manual"  # B5: manual | schedule


class RunDetailOut(RunOut):
    """Tek koşu: adım sonuçları ve ekran görüntüsü/trace adresleri dahil."""

    yaml: str
    result: Optional[dict[str, Any]] = None


class ScheduleIn(BaseModel):
    """Zamanlama (B5): dakika ya da null (kapalı). İzin verilen değerler: 1, 5, 15, 30, 60, 1440."""

    minutes: Optional[int] = None


class NotificationOut(BaseModel):
    id: int
    run_id: int
    test_id: int
    test_name: str
    kind: str  # failed | recovered
    message: str
    created_at: str
    webhook_status: Optional[str] = None
    seen: bool

