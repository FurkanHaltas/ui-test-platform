# 4. Uygulama Geliştirme

## 4.1 Geliştirme ortamı

| Öğe | Kullanılan |
|-----|-----------|
| İşletim sistemi | Windows 11 (geliştirme), Ubuntu (CI, GitHub Actions) |
| Dil ve ortam | Python 3.12, proje başına sanal ortam (`.venv`), bağımlılıklar `requirements.txt` |
| Tarayıcı | Playwright'ın Chromium'u (görünmez mod); görünür mod için kurulu Chrome (`--channel chrome`, bkz. H-02) |
| Sürüm kontrolü | Git, GitHub (`FurkanHaltas/ui-test-platform`); 30'u aşkın anlamlı commit |
| Sürekli entegrasyon | GitHub Actions: her push'ta kurulum + 147 test, ~2 dakika |
| Belgeler | Markdown; diyagramlar Mermaid (kod olarak, sürüm kontrolünde) |

**Geliştirme süreci:** Proje beş aşamada, her aşama çalışan ve test edilmiş bir artımla (increment) kapanacak şekilde geliştirildi: (1) test motoru, (2) API + veritabanı + worker, (3) web arayüzü + demo sitesi (MVP), (4) platformun kendi testleri + CI, ardından bonuslar ve (5) rapor/sunum. Her özellik için tasarım kararı `docs/kararlar.md`'ye (K1–K36), bulunan hatalar `rapor/hata-kaydi.md`'ye yazıldı.

## 4.2 Proje klasör yapısı

```
ui-test-platform/
├── engine/        Test motoru (1.614 satır)
│   ├── dsl.py           YAML okuma, Pydantic doğrulama, Türkçe hatalar, veri tablosu
│   ├── steps.py         Adım komutları (Command deseni), görsel regresyon adımı
│   ├── locators.py      YAML locator → Playwright locator
│   ├── runner.py        Koşturma, timeout, tekrar deneme, veri satırları, kanıt
│   ├── page_errors.py   Otomatik sayfa hatası yakalama
│   ├── visual.py        Görüntü karşılaştırma (Pillow)
│   ├── recorder.py      Kaydedici: codegen → YAML (ast)
│   ├── results.py       Sonuç modeli (RunResult, StepResult)
│   └── cli.py           python -m engine run | validate | record | convert
├── api/           FastAPI uygulaması, SQLite katmanı (db.py), şemalar (647 satır)
├── worker/        Kuyruk işleyici, zamanlayıcı, bildirimler (175 satır)
├── web/           Sayfa rotaları, Jinja2 şablonları, CSS, editör betiği
├── demo_site/     Yerel demo mağaza "Mini Market" (Sürüm 1.0 ve bilerek hatalı 2.0)
├── examples/      14 örnek YAML test (demo sitesi, saucedemo, platformun kendisi, hatalı örnek)
├── tests/         Platformun kendi testleri: unit/, integration/, e2e/ (2.113 satır)
├── docs/          Tasarım kararları ve UML diyagramları
├── rapor/         Bu dokümanın bölümleri, hata kaydı, kaynakça, ekran görüntüleri
└── .github/       CI iş akışı
```

Uygulama kodu ~2.700 satır Python ve ~1.000 satır HTML/CSS/JS'dir; test kodu (~2.100 satır) uygulama kodunun yaklaşık %80'i kadardır.

## 4.3 Temel algoritmalar

**(1) İki aşamalı doğrulama ve Türkçe hata üretimi** (`engine/dsl.py`). YAML önce sözdizimi için okunur, sonra kök alanlar tek bir Pydantic modeliyle doğrulanır. Adımlar ise döngüyle **tek tek** doğrulanır: önce adım tipi bilinen bir tip mi, sonra içeriği o tipin modeline uyuyor mu. Bu sayede hata "3. adım (fill): 'value' alanı zorunlu" gibi kesin bir konumla verilir ve bütün adım hataları tek seferde listelenir. Pydantic'in İngilizce hata kayıtları türüne göre (`missing`, `extra_forbidden`…) Türkçe mesajlara çevrilir. Sık yapılan iki YAML hatası için ipucu eklenir: tırnaksız virgüllü değer ve süslü parantez içinde tırnaksız `${…}` (H-07, K34).

**(2) Adım zaman aşımı hesabı** (`engine/runner.py`). Her testin toplam bir süre sınırı, her adımın kendi süresi vardır. Adıma verilen süre:

```
timeout = min(adımın süresi ?? testin varsayılan adım süresi, testin kalan süresi)
```

Kalan süre sıfırsa adım hiç başlatılmaz. Thread ya da sinyal kullanmadan, sadece kalan süre hesaplanarak test bazında sınır uygulanır. Bu yaklaşım Windows'ta da sorunsuz çalışır (K7).

**(3) Atomik iş kuyruğu** (`api/db.py → claim_next_run`). Worker işi tek bir SQL cümlesiyle alır:

```sql
UPDATE runs SET status = 'running', started_at = ?
WHERE id = (SELECT id FROM runs WHERE status = 'queued' ORDER BY id LIMIT 1)
  AND status = 'queued'
RETURNING *
```

Tek cümle olduğu için SQLite onu bölünmez (atomik) çalıştırır: iki worker aynı anda sorsa bile aynı işi ikisi birden alamaz. İlk giren ilk çıkar (FIFO).

**(4) Tekrar deneme ve kararsızlık** (`run_with_retries`). Test en fazla `retries + 1` kez, her seferinde temiz bir tarayıcı oturumuyla baştan koşturulur; geçtiği anda durulur. Son deneme ana sonuç olur, öncekiler kanıtlarıyla saklanır; "önce kaldı, sonra geçti" ise `flaky = true` (K33).

**(5) Görüntü karşılaştırma** (`engine/visual.py`). İki görüntünün her pikselinde üç renk kanalı farkının en büyüğü alınır. 16'dan büyükse piksel "değişmiş" sayılır (gözle görülmeyen çizim farkları elenir). Değişen oran %0,01'i aşarsa adım kalır. Fark görüntüsünde değişen pikseller kırmızıya boyanır. Ölçüm: aynı sürümde 0 piksel, hatalı sürümde 681 piksel fark (K31).

**(6) Sözdizim ağacıyla kod dönüştürme** (`engine/recorder.py`). Kaydedicinin ürettiği Python kodu `ast.parse` ile ağaca çevrilir. Her ifade için ağaçta bilinen kalıplar aranır; örneğin `Call(func=Attribute(value=Call(get_by_role, …), attr="click"))` → `click: { role: …, name: … }`. Çevrilemeyen ifadeler kaynak kodlarıyla yorum satırına dönüşür. Üretilen YAML, motorun doğrulayıcısından geçirilerek her zaman geçerli olması garanti edilir (K35).

**(7) Bildirim kararı** (`worker/notify.py → decide`). Bildirim sadece durum değişince üretilir; bu, saf bir fonksiyondur ve dokuz durum geçişi tablo testiyle sınanır:

```python
def decide(previous, current):
    if current in ("failed", "error") and previous not in ("failed", "error"):
        return "failed"      # bozuldu
    if current == "passed" and previous in ("failed", "error"):
        return "recovered"   # düzeldi
    return None              # değişiklik yok: bildirim yok (alarm yorgunluğu önlenir)
```

## 4.4 API ve modül yapısı

**REST API** (otomatik belgeler: `/docs`):

| Yöntem ve adres | Görevi |
|----------------|--------|
| `GET /api/health` | Sağlık durumu, kuyruktaki iş sayısı |
| `POST /api/validate` | YAML'ı kaydetmeden doğrular (web editörünün canlı doğrulaması bunu kullanır) |
| `GET/POST /api/tests`, `GET/PUT/DELETE /api/tests/{id}` | Test listeleme, kaydetme, okuma, güncelleme, silme; geçersiz YAML'da 422 + Türkçe hata listesi |
| `PUT /api/tests/{id}/schedule` | Zamanlamayı aç/kapat |
| `POST /api/tests/{id}/runs` | Testi kuyruğa al (**202**) |
| `GET /api/runs?test_id=&status=`, `GET /api/runs/{id}` | Koşu geçmişi; koşu ayrıntısı (adımlar, ekran görüntüsü ve trace adresleri) |
| `GET /api/notifications` | Bildirimler |
| `GET /artifacts/…` | Ekran görüntüsü ve trace dosyaları |

**Web sayfaları:** Testler (`/`), test editörü (`/tests/{id}`, yeni test ve kaydedici `/tests/new`), koşu geçmişi (`/runs`), rapor (`/runs/{id}`), bildirimler (`/notifications`). Demo sitesi `/demo/` ve `/demo-v2/` altında aynı sunucudan yayınlanır.

**Modüller arası bağımlılık** tek yönlüdür: `web` ve `api` → `engine` (doğrulama) ve `api/db`; `worker` → `engine` (koşturma) ve `api/db`; `engine` hiçbir şeye bağımlı değildir. Bu sayede motor tek başına CLI olarak da kullanılabilir.

## 4.5 Önemli kod bölümleri

**Bir adım komutu** (`engine/steps.py`). Command deseninin bütün sınıfları bu kadar kısadır:

```python
class FillStep(Step):
    kind = "fill"

    def execute(self, page, timeout):
        # Playwright öğe görünür ve düzenlenebilir olana kadar kendisi bekler (auto-wait).
        build_locator(page, self.spec).fill(self.spec.value, timeout=timeout)

    def describe(self):
        return f'fill {describe_locator(self.spec)} = "{self.spec.value}"'
```

**Adımın koşturulup kanıt toplanması** (`engine/runner.py → _run_step`, kısaltılmış):

```python
timeout = min(step.timeout or test.step_timeout, remaining_ms)
try:
    screenshot = step.execute(page, timeout)
except Exception as e:            # Playwright zaman aşımı, beklenti tutmadı…
    error = short_error(e)        # uzun "Call log" atılır, özet kalır
    screenshot = _failure_screenshot(page, run_dir, step.number)
fields = {"screenshot": screenshot, **step.evidence()}   # ör. görsel karşılaştırma kanıtları
```

**Kuyruktan iş alma** (yukarıdaki SQL) ve **bildirim kararı** (4.3/7) savunmada ayrıca açıklanacak diğer iki kritik kod bölümüdür.

## 4.6 Uygulama ekran görüntüleri

Bütün ekran görüntüleri `rapor/ekran-goruntuleri/` klasöründedir; dokümanda aşağıdaki seçki kullanılır:

| Şekil | Dosya | İçerik |
|-------|-------|--------|
| 4.1 | `01-test-listesi.png` | Testler sayfası: son durumlar, koştur butonları |
| 4.2 | `03-editor-canli-dogrulama.png` | YAML editörü: yazarken Türkçe ve adım numaralı hata mesajları |
| 4.3 | `06-rapor-kalan-test.png` | Kalan testin raporu: hata kutusu, kalan adımın ekran görüntüsü, atlanan adımlar, trace |
| 4.4 | `10-gorsel-fark-yakin.png` | Görsel regresyon: referans / bu koşu / fark (kırmızı) |
| 4.5 | `14-veri-odakli-test.png` | Veri odaklı test: hangi ürün kombinasyonlarında hatanın çıktığı |
| 4.6 | `13-kararsiz-test.png` | Kararsız test: önceki denemenin kanıtıyla birlikte |
| 4.7 | `12-sayfa-hatalari.png` | Test yazılmadan yakalanan sayfa hataları |
| 4.8 | `16-bildirimler.png` | Bildirimler: bozuldu / düzeldi |
| 4.9 | `15-kaydedici.png` | Kaydedici: tarayıcıda tıklayarak test oluşturma |
| 4.10 | `07-api-belgeleri.png` | Otomatik üretilen API belgeleri |
