# 3. Yazılım Tasarımı

## 3.1 Yazılım mimarisi

Platform üç katmandan ve iki çalışan süreçten oluşur (Şekil 3.1, [bileşen diyagramı](../docs/uml/bilesen-diyagrami.md)):

1. **Sunum katmanı:** Kullanıcının tarayıcısında açılan web arayüzü (sunucu tarafında üretilen HTML sayfaları), diğer sistemler için JSON tabanlı REST API ve komut satırı arayüzü (CLI).
2. **Uygulama katmanı:** Test tanımlarını kaydeden, kuyruğa alan ve sonuçları sunan FastAPI uygulaması (Süreç 1). Testleri koşturan worker (Süreç 2) zamanlanmış testleri de kuyruğa ekler ve sonuç değişince bildirim üretir.
3. **Test motoru ve veri katmanı:** YAML'ı doğrulayan ve Playwright ile tarayıcıda uygulayan motor (`engine/`), SQLite veritabanı ve ekran görüntüsü/trace dosyalarının tutulduğu `artifacts/` klasörü.

**Neden iki ayrı süreç?** Bir uçtan uca test saniyeler, hatta dakikalar sürebilir. Testi web isteğinin içinde koşturmak isteği o süre boyunca açık tutar ve sunucuyu kilitlerdi. Bunun yerine web/API isteği koşuyu veritabanına `queued` (sırada) olarak yazar ve hemen **202 Accepted** ile döner. Asıl işi ayrı bir süreç olan worker yapar. Tarayıcı çökse bile web arayüzü ayakta kalır; ileride birden fazla worker çalıştırılarak ölçeklenebilir. Bu, klasik **üretici–tüketici (producer–consumer)** desenidir. Kuyruk ayrı bir servis değil, veritabanındaki `queued` satırlarıdır (K14, K15).

**İletişim:** Web/API süreci ile worker birbirine doğrudan mesaj göndermez. Tek ortak noktaları veritabanı ve `artifacts/` klasörüdür. Bu gevşek bağlılık sayesinde biri yeniden başlatılırken diğeri çalışmaya devam eder.

*Şekil 3.1 — Bileşen diyagramı* → `docs/uml/bilesen-diyagrami.md`

## 3.2 Kullanılan teknolojiler ve seçim gerekçeleri

| Teknoloji | Kullanım yeri | Neden seçildi | Değerlendirilen alternatif |
|-----------|--------------|---------------|----------------------------|
| **Python 3.12** | Tüm sunucu tarafı | Test otomasyonu ve web için olgun kütüphaneler; okunabilir sözdizimi savunmada her satırın açıklanmasını kolaylaştırır. | Node.js (Playwright'ın ana dili) |
| **Playwright** (senkron API) | Tarayıcı otomasyonu | Öğe hazır olana kadar kendiliğinden bekler (auto-wait), sabit bekleme gerektirmez; erişilebilirlik tabanlı locator'lar; trace kaydı; kendi kaydedicisi (codegen). Senkron API'si `async/await` gerektirmez (K10). | Selenium (bekleme elle yazılır, trace yok) |
| **Pydantic v2** | DSL doğrulama, sonuç modeli, API şemaları | Tip ve kural doğrulamasını sınıf tanımından üretir; hataları yapısal döndürdüğü için Türkçeye çevrilebilir (K2). JSON'a yazma/okuma tek satır. | Elle `if` kontrolleri; JSON Schema |
| **PyYAML** | Test dosyalarını okuma | YAML, kod bilmeyen birinin de okuyup yazabileceği bir format (K1). | JSON (yorum yazılamaz, tırnak yükü fazla) |
| **FastAPI + Uvicorn** | Web sunucusu, REST API | Pydantic ile doğal uyum; API belgelerini (`/docs`) otomatik üretir; bağımlılık enjeksiyonu (`Depends`) ile her isteğe ayrı veritabanı bağlantısı. | Flask, Django (ORM ve yönetim paneli gereksizdi) |
| **Jinja2** | Web sayfaları | Sunucu tarafında HTML üretir; JavaScript derleme adımı ve ayrı bir ön yüz projesi gerektirmez; metinleri otomatik kaçışlar (XSS koruması) (K23, K24). | React/Vue (ikinci dil, derleme zinciri) |
| **SQLite** | Testler, koşular, bildirimler | Kurulum gerektirmeyen tek dosyalık veritabanı; WAL modu ile web ve worker aynı anda erişebilir; `UPDATE … RETURNING` ile atomik kuyruk (K15, K16). | PostgreSQL (ayrı sunucu), Redis (ayrı kuyruk servisi) |
| **Pillow** | Görsel regresyon | Piksel karşılaştırmasını ~20 satırla yapmaya yeter (K31). | pixelmatch (kenar yumuşatma ayıklama burada gereksiz) |
| **pytest, pytest-playwright, pytest-html** | Platformun kendi testleri | Python'un fiilî test aracı; fixture'larla geçici veritabanı ve sunucu; HTML/JUnit test raporu (K22, K28, K30). | unittest |
| **Git, GitHub, GitHub Actions** | Sürüm kontrolü, sürekli entegrasyon | Her push'ta 147 testin temiz bir Ubuntu makinesinde otomatik koşması (K30). | Elle test |

## 3.3 UML use case diyagramı

Üç insan aktörü (test uzmanı, geliştirici, proje yöneticisi) ve üç sistem aktörü (CI, worker, hedef web sitesi) vardır. 13 kullanım durumunun ortak noktası **"Test tanımını doğrula"**dır: test kaydedilirken, CLI'dan koşturulurken ya da kaydediciden gelirken her seferinde dahil edilir (`«include»`). "Hata kanıtını incele" ise rapor görüntülemeyi sadece test kaldığında genişletir (`«extend»`).

*Şekil 3.2 — Use case diyagramı* → `docs/uml/use-case-diyagrami.md` (kullanım durumlarının açıklamaları ve gereksinim eşlemesi aynı dosyada)

## 3.4 UML sınıf diyagramı

Motorun tasarımında üç fikir öne çıkar (Şekil 3.3):

- **Doğrulama ile uygulamanın ayrılması:** Pydantic modelleri (`TestHeader`, `LocatorSpec`) YAML'ı doğrular. Sonuç, tarayıcıdan bağımsız temiz bir veri nesnesidir (`TestDefinition`, `StepSpec`). Bu sayede doğrulama tarayıcı açmadan, milisaniyeler içinde test edilebilir ve web editörünün canlı doğrulamasında da aynen kullanılır (K5).
- **Command (komut) tasarım deseni:** Her adım tipi ayrı bir sınıftır (`GotoStep`, `ClickStep`, `FillStep`, `ExpectTextStep`, `ExpectScreenshotStep`…). Hepsi aynı arayüze sahiptir: `execute(page, timeout)` ve `describe()`. Koşucu adımın ne yaptığını bilmez, sırayla `execute` çağırır. Yeni bir adım tipi eklemek koşucuyu değiştirmez; açık/kapalı ilkesi (K4) [2].
- **Kendini içeren sonuç modeli:** `RunResult` hem tek bir koşuyu, hem de önceki denemeleri (tekrar deneme) ve veri satırlarını (veri odaklı test) aynı modelle ifade eder. Rapor ekranı, API ve CLI aynı yapıyı okur.

*Şekil 3.3 — Test motorunun sınıf diyagramı* → `docs/uml/sinif-diyagrami.md`

## 3.5 Sequence diyagramları

İki temel akış sequence diyagramıyla gösterildi:

- **Bir testin koşturulması (Şekil 3.4):** CLI → doğrulama → tarayıcı ve izole oturum açılır → her adım için `timeout = min(adım süresi, testin kalan süresi)` hesaplanır → adım uygulanır. Kalırsa ekran görüntüsü alınır ve kalan adımlar atlanır → trace kaydedilir → `result.json` yazılır.
- **API üzerinden koşu (Şekil 3.5):** İstemci testi kaydeder (geçersizse 422 + Türkçe hata listesi) → koşu isteği 202 ile hemen döner → worker kuyruktan işi atomik olarak alır → motor koşturur → sonuç veritabanına yazılır → istemci rapor ve ekran görüntüsü adreslerini alır.

*Şekil 3.4* → `docs/uml/sequence-test-kosturma.md` · *Şekil 3.5* → `docs/uml/sequence-api-kosu.md`

## 3.6 Veritabanı ve veri modeli

**İlişkisel model (Şekil 3.6):** Üç tablo vardır.
- `tests`: Kullanıcının YAML'ı yorumlarıyla birlikte saklanır; zamanlama ayarı da buradadır.
- `runs`: Hem koşu geçmişi hem iş kuyruğudur. Durum makinesi: `queued → running → passed | failed | error`. Koşu, kuyruğa alındığı andaki YAML'ın **kopyasını** saklar; test sonradan düzenlense de raporun "ne koşturuldu?" sorusuna cevabı değişmez (izlenebilirlik, K17). Adım sonuçları ayrı bir tabloya bölünmeden tek bir JSON sütununda (`result_json`) tutulur, çünkü her zaman koşuyla birlikte okunurlar (K18).
- `notifications`: Bir koşunun sonucu bir öncekine göre değiştiğinde oluşur.

Yeni sütunlar sonradan eklendiğinde mevcut veritabanları bir **şema göçü** ile güncellenir: `migrate()` eksik sütunları `ALTER TABLE` ile ekler, veri korunur (K33, K36).

`failed` ile `error` bilinçli olarak ayrılmıştır: `failed` testin sitede bir hata bulduğunu, `error` testin hiç çalışamadığını (platform sorunu) söyler (K19).

**Test tanım dili (DSL) — veri modeli:** Bir test; `name`, `baseUrl` ve `steps` alanlarından ve isteğe bağlı ayarlardan (`timeout`, `stepTimeout`, `retries`, `failOnPageErrors`, `data`) oluşur. 8 adım tipi (`goto`, `click`, `fill`, `expectVisible`, `expectText`, `expectUrl`, `screenshot`, `expectScreenshot`) ve 5 locator türü (`role`+`name`, `label`, `testId`, `text`, `css`) vardır. Her adımda tam olarak bir locator bulunmalıdır. Locator öncelik sırası Playwright'ın önerisini izler: kullanıcının gördüğüne en yakın olan (rol, etiket) en sağlam, CSS en kırılgan seçimdir (K3) [10].

*Şekil 3.6 — ER diyagramı ve koşu durum makinesi* → `docs/uml/er-diyagrami.md`

## 3.7 Kullanılan tasarım desenleri ve ilkeler (özet)

| Desen / ilke | Nerede | Kazanç |
|--------------|--------|--------|
| Command | Test adımları (`engine/steps.py`) | Koşucu adım türlerinden bağımsız; yeni adım = yeni sınıf |
| Üretici–tüketici, veritabanı kuyruğu | API ↔ worker | Uzun işler web isteğini kilitlemez |
| Post/Redirect/Get | Web formları | Sayfa yenilenince form ikinci kez gönderilmez (K24) |
| Tek doğrulama kaynağı | `engine/dsl.py` | CLI, API, web editörü ve kaydedici aynı kuralları ve Türkçe mesajları kullanır |
| Kanıt saklama | Kalan adımda ekran görüntüsü + trace | Hata tekrar üretilmeden incelenebilir (K8) |
| Görünür kılma, gizlememe | Tekrar deneme, sayfa hataları | Kararsız testler ve sayfa hataları raporda ayrıca işaretlenir (K32, K33) |
