# Veritabanı (ER) Diyagramı

```mermaid
erDiagram
    TESTS ||--o{ RUNS : "koşuları"
    RUNS ||--o| NOTIFICATIONS : "sonuç değişince"
    TESTS {
        INTEGER id PK
        TEXT name "YAML'daki name"
        TEXT yaml "kullanıcının YAML'ı"
        TEXT created_at
        TEXT updated_at
        INTEGER schedule_minutes "NULL = zamanlama kapalı (B5)"
        TEXT last_scheduled_at "B5"
    }
    RUNS {
        INTEGER id PK
        INTEGER test_id FK "ON DELETE CASCADE"
        TEXT test_name "kuyruğa alındığı andaki ad"
        TEXT yaml "kuyruğa alındığı andaki kopya"
        TEXT status "queued, running, passed, failed, error"
        TEXT created_at
        TEXT started_at
        TEXT finished_at
        INTEGER duration_ms
        TEXT error
        TEXT result_json "motorun RunResult çıktısı"
        INTEGER flaky "1 = kararsız (B2)"
        TEXT trigger "manual, schedule (B5)"
    }
    NOTIFICATIONS {
        INTEGER id PK
        INTEGER run_id FK "ON DELETE CASCADE"
        INTEGER test_id
        TEXT test_name
        TEXT kind "failed, recovered"
        TEXT message
        TEXT created_at
        TEXT webhook_status "NULL = webhook kapalı"
        INTEGER seen
    }
```

## Koşu durum makinesi

```mermaid
stateDiagram-v2
    [*] --> queued : elle (web/API) ya da zamanlayıcı
    queued --> running : worker işi alır
    running --> passed : tüm adımlar geçti
    running --> failed : bir adım kaldı
    running --> error : tarayıcı açılamadı / worker durdu
    passed --> [*]
    failed --> [*]
    error --> [*]
```
