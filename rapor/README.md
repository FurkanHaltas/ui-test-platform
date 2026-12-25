# Proje Raporu — Çalışma Klasörü

Bu klasör, teslim edilecek **proje dokümanının** (12–20 sayfa) ve **sunumun** ham maddesidir. Bölümler Markdown olarak burada yazılır, teslimden önce tek bir Word/PDF belgesinde birleştirilir.

- Kod ve teknik tasarım belgeleri `docs/` altında kalır (`kararlar.md`, `uml/`). Bu klasör onlara bağlantı verir, içeriği kopyalamaz.
- **Sürekli güncellenen iki dosya:** [hata-kaydi.md](hata-kaydi.md) (her yeni hata) ve [kaynakca.md](kaynakca.md) (her yeni kaynak).

## Hocanın şablonuna göre durum

Durum: ✅ yazıldı · 🟡 malzeme hazır, rapor diline çevrilecek · ⏳ ilgili aşamada · ⬜ henüz yok

### 1. Çalışan yazılım uygulaması
| Kriter | Durum | Nerede |
|--------|-------|--------|
| Temel işlevler çalışıyor | ✅ | Motor, API, worker, web arayüzü |
| Veri saklama | ✅ | SQLite (`data/platform.db`), JSON sonuçlar, `artifacts/` |
| Arayüz (web/CLI/API) | ✅ | Web arayüzü + CLI + REST API |
| En az 3 fonksiyonel gereksinim | ✅ | 19 gereksinim gerçekleşti (bonuslar FR-14, FR-15, FR-17, FR-19…FR-21 dahil) → [02-gereksinim-analizi.md](02-gereksinim-analizi.md) |
| En az bir hata/istisna yönetimi | ✅ | Türkçe doğrulama hataları, 404/422, timeout, `failed`/`error` ayrımı |
| Otomatik testler | ✅ | 147 test (`python -m pytest`): 114 birim, 25 entegrasyon, 8 E2E → [05-yazilim-testleri.md](05-yazilim-testleri.md) |
| Sürüm kontrolü | ✅ | Git + [GitHub](https://github.com/FurkanHaltas/ui-test-platform), her push'ta CI |
| Kurulum/çalıştırma belgesi | ✅ | [../README.md](../README.md) |

### 2. Proje dokümanı
| Bölüm | Alt başlık | Durum | Kaynak |
|-------|-----------|-------|--------|
| **1. Proje tanıtımı** | Ad, problem, amaç, hedef kullanıcılar, kapsam | ✅ | [01-proje-tanitimi.md](01-proje-tanitimi.md) |
| **2. Gereksinim analizi** | Fonksiyonel / fonksiyonel olmayan gereksinimler | ✅ | [02-gereksinim-analizi.md](02-gereksinim-analizi.md) |
| | ≥3 kullanıcı hikâyesi + kabul kriterleri | ✅ | aynı dosya (6 hikâye, testlere bağlı) |
| | MoSCoW önceliklendirme | ✅ | aynı dosya |
| **3. Yazılım tasarımı** | Mimari | ✅ | [03-yazilim-tasarimi.md](03-yazilim-tasarimi.md) 3.1 |
| | Teknolojiler ve seçim gerekçeleri | ✅ | aynı dosya 3.2 |
| | UML use case | ✅ | [use-case-diyagrami.md](../docs/uml/use-case-diyagrami.md) |
| | UML sınıf / bileşen | ✅ | [sinif-diyagrami.md](../docs/uml/sinif-diyagrami.md), [bilesen-diyagrami.md](../docs/uml/bilesen-diyagrami.md) |
| | Sequence | ✅ | [motor](../docs/uml/sequence-test-kosturma.md), [API üzerinden](../docs/uml/sequence-api-kosu.md) |
| | Veritabanı / veri modeli | ✅ | [er-diyagrami.md](../docs/uml/er-diyagrami.md) + DSL formatı (README) |
| **4. Uygulama geliştirme** | Geliştirme ortamı, klasör yapısı | ✅ | [04-uygulama-gelistirme.md](04-uygulama-gelistirme.md) 4.1–4.2 |
| | Temel algoritmalar | ✅ | aynı dosya 4.3 (7 algoritma) |
| | API / modül yapısı | ✅ | aynı dosya 4.4 |
| | Önemli kod bölümleri | ✅ | aynı dosya 4.5 |
| | Ekran görüntüleri | ✅ | [ekran-goruntuleri/](ekran-goruntuleri/) (20 görüntü, görsel regresyon, sayfa hataları, kararsız test, veri odaklı test, kaydedici, zamanlama/bildirim ve CI dahil); seçki ve şekil numaraları 4.6'da |
| **5. Yazılım testleri** | Test stratejisi | ✅ | [05-yazilim-testleri.md](05-yazilim-testleri.md) |
| | Birim / entegrasyon / E2E testleri | ✅ | aynı dosya, 5.2–5.4 |
| | Fonksiyonel test senaryoları | ✅ | aynı dosya, 5.5 |
| | Test sonuçları | ✅ | 5.6: yerel koşu + ilk CI koşusu, `reports/test-raporu.html`, CI ekran görüntüsü |
| | Tespit edilen ve giderilen hatalar | ✅ | [hata-kaydi.md](hata-kaydi.md) (14 kayıt), özeti 5.7 |
| **6. Sonuç ve değerlendirme** | Gerçekleşen gereksinimler, sorunlar, çözümler, sınırlılıklar, iyileştirmeler | ✅ | [06-sonuc-ve-degerlendirme.md](06-sonuc-ve-degerlendirme.md) |
| | Sınırlılık notu | ✅ (6.4'e işlendi) | **Test kâhini (oracle) problemi:** platform sadece kullanıcının tanımladığı beklentileri kontrol eder, siteyi gezip iş kuralı hatalarını kendi başına bulamaz (doğrunun ne olduğunu bilemez). Görsel regresyon sorulmayan görsel değişiklikleri yakalayarak bunu kısmen genişletir. Konsol/ağ hatalarının otomatik yakalanması (B1, K32) bu sınırı biraz daha genişletir: doğrunun ne olduğunu bilmeden de hata sayılabilen türleri test yazılmadan yakalar. |
| **7. Kaynakça** | | ✅ | [kaynakca.md](kaynakca.md) (sürekli güncellenir) |
| **Birleştirme** | Tek Word/PDF belge, ekler, şekil numaraları | ✅ | `cikti/UI-Test-Platformu-Proje-Raporu.docx` ve `.pdf` — yeniden üretmek için: `python rapor/derle.py --pdf` (gövde ~21 sayfa, ekler 12 sayfa) |

### 3. Sunum (10–15 dk, uygulama canlı test edilecek)
| Konu | Durum |
|------|-------|
| İnternetten bağımsız yerel demo sitesi | ✅ `/demo` (Sürüm 1.0) ve `/demo-v2` (bilerek hatalı 2.0), bkz. K25 |
| Demo senaryosu | ✅ Adımlar 9. slaytın notlarında ([sunum/konusma-notlari.md](sunum/konusma-notlari.md)); demo testleri 25.12'de doğrulandı |
| Görünür tarayıcı: `--channel chrome` | ⚠️ bkz. [H-02](hata-kaydi.md) |
| Slaytlar | ✅ 15 slayt: [sunum/UI-Test-Platformu-Sunum.pdf](sunum/UI-Test-Platformu-Sunum.pdf), notlar [sunum/konusma-notlari.md](sunum/konusma-notlari.md) |
