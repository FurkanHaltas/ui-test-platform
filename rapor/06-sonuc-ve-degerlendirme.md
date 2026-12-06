# 6. Sonuç ve Değerlendirme

## 6.1 Gerçekleştirilen gereksinimler

Ders tanımındaki asgari kapsamın üç parçası (test tanımı, tarayıcı otomasyonu, rapor) eksiksiz gerçekleştirildi. Gereksinim analizindeki (Bölüm 2) durum:

| Öncelik | Gereksinim | Gerçekleşen |
|---------|-----------|-------------|
| Must | FR-01 … FR-09, FR-12 (test tanımı, doğrulama, koşturma, timeout, kanıt, rapor, test yönetimi, kuyruk, web arayüzü) | 10 / 10 |
| Should | FR-10, FR-11, FR-13 (koşu geçmişi, CLI, CI) | 3 / 3 |
| Could (bonus) | FR-14 görsel regresyon, FR-15 kaydedici, FR-17 zamanlama + bildirim, FR-19 sayfa hatası yakalama, FR-20 tekrar deneme, FR-21 veri odaklı test | 6 / 7 (FR-16 yapay zekâ ile hata açıklama yapılmadı, bkz. 6.5) |
| Won't | FR-18 (Firefox/WebKit, kullanıcı hesapları, paralel koşu) | bilinçli olarak kapsam dışı |

Fonksiyonel olmayan gereksinimlerin (NFR-01 … NFR-09) her biri ölçülebilir bir karşılıkla sağlandı. Örnekler: test adımlarında sabit bekleme yok; her test izole oturumda; tarayıcı açmayan 114 birim testi ~5 saniyede koşuyor; testler Windows'ta ve Linux'ta (CI) aynı sonucu veriyor. Hocanın teslim şartlarının tamamı karşılandı: çalışan uygulama, veri saklama, üç arayüz (web, API, CLI), hata yönetimi, 147 otomatik test, Git/GitHub ve kurulum belgesi.

## 6.2 Proje kapsamında karşılaşılan sorunlar

Geliştirme boyunca 14 hata kaydedildi (`rapor/hata-kaydi.md`). Dördü (H-04, H-10, H-13, H-14) doğrudan platformun kendi otomatik testleri tarafından bulundu; H-07'yi ise platformun doğrulayıcısı, örnek bir test yazılırken yakaladı. Öğretici olan başlıcaları:

- **Dış siteye bağımlılık (H-08):** Örnek testlerin koşturulduğu saucedemo.com bir gün yavaşladığında testler daha sayfa açılırken kaldı. Aynı anda yerel demo sitesindeki testler sorunsuz geçti.
- **Görünmeyen sıralama bağımlılıkları (H-11, H-13):** E2E testleri entegrasyon testlerinden önce koşunca iki Playwright örneği çakıştı. Sayfa hatası yüzünden kalan testte trace, kontrol sırası yanlış olduğu için kaydedilmiyordu.
- **Kullanıcı tarafından görülen belirsizlikler (H-07, H-14):** YAML'da virgüllü bir değer "bilinmeyen alan" sanılıyordu; test sayfasındaki iki "Kaydet" butonu hem otomatik testi hem ekran okuyucuyu şaşırtıyordu.
- **Ortam sorunları (H-02, H-05):** Playwright'ın indirdiği Chromium bu makinede görünür modda açılmıyor. Windows konsolu ✓ karakterinde çöküyordu.

## 6.3 Kullanılan çözüm yaklaşımları

- **Ölçerek karar vermek:** Görsel karşılaştırmanın eşiği, gürültü filtresinin doğruluğu (temiz sitede 0 sayfa hatası) ve test süreleri tahminle değil ölçümle belirlendi.
- **Kök nedene inmek:** H-08'de zaman aşımı süresini büyütmek yerine `goto`'nun neyi beklediği değiştirildi (`domcontentloaded`). H-11'de testlerin sırası bir kancayla garanti altına alındı.
- **Hatayı kullanıcıya anlatan mesajlar:** Doğrulama hataları adım numarası, sebep ve gerekiyorsa ne yapılacağı (ör. "değeri tırnağa alın") ile verilir.
- **Bağımlılığı azaltmak:** Kendi yerel demo sitesi (internetsiz canlı demo), veritabanı tabanlı kuyruk (ek servis yok), Pillow ile basit görüntü karşılaştırma (ek kütüphane yok).
- **Her değişikliği test ve CI ile güvenceye almak:** Her özellik kendi birim, entegrasyon ve gerekiyorsa E2E testiyle geldi; GitHub Actions her push'ta hepsini koşturdu.

## 6.4 Projenin sınırlılıkları

- **Test kâhini (oracle) problemi:** Platform, iş kurallarının doğruluğunu ancak kullanıcının yazdığı beklentilerle kontrol edebilir; siteyi kendi başına gezip "fiyat yanlış" gibi hataları bulamaz. Görsel regresyon (sorulmayan görsel değişiklikler) ve otomatik sayfa hatası yakalama (JavaScript hataları, kırık kaynaklar) bu sınırı kısmen genişletir, ortadan kaldırmaz.
- **Tek tarayıcı motoru:** Sadece Chromium tabanlı tarayıcılar (Chromium, Chrome, Edge) desteklenir; Firefox ve Safari (WebKit) testleri yoktur.
- **Tek kullanıcılı, yerel kullanım:** Kullanıcı hesabı ve yetkilendirme yoktur. Platform internete açık bir sunucuda çalıştırılacak şekilde güvenlik açısından sertleştirilmemiştir. Kaydedici sunucunun çalıştığı bilgisayarda tarayıcı açar.
- **Sıralı koşu:** Tek worker testleri sırayla koşturur. Mimari birden fazla worker'a izin verse de (atomik kuyruk) bu senaryo test edilmedi.
- **DSL'in kapsamı:** Bilinçli olarak basit tutulan dil; koşullu adım, döngü, değişken (veri tablosu dışında), dosya yükleme, sürükle-bırak, açılır pencere ve klavye kısayolu gibi işlemleri desteklemez. Metin kontrolü tam eşleşmedir ("içerir" kontrolü yoktur).
- **Görsel karşılaştırma aynı ortama bağlı:** Referans görüntü başka bir işletim sisteminde ya da tarayıcı sürümünde alınırsa yazı tipi farkları yanlış alarm üretebilir.
- **Kaydedicinin kapsamı:** Kaydedicinin ürettiği bazı işlemler (tuşa basma, sıralı öğe seçimi) DSL'e çevrilemez ve yorum olarak bırakılır. Kaydedicinin uçtan uca kullanımı etkileşimli olduğu için otomatik testlerle değil, gidiş-dönüş testi ve elle denemeyle doğrulandı.

## 6.5 Gelecekte yapılabilecek iyileştirmeler

1. **Yapay zekâ ile hata açıklama** (planlanan 6. bonus, zaman kutusu kararıyla bu sürüme alınmadı): Kalan adımın hatası, ekran görüntüsü ve sayfa içeriği bir dil modeline gönderilerek Türkçe sade bir açıklama ve düzeltme önerisi üretilmesi.
2. **Paralel koşu:** Birden fazla worker ile testlerin aynı anda koşturulması; atomik kuyruk buna hazır.
3. **Firefox ve WebKit desteği:** Playwright üç motoru da desteklediği için motor tarafında küçük bir değişiklik; asıl iş görsel referansların tarayıcı başına ayrılması.
4. **DSL'in genişletilmesi:** "İçerir" metin kontrolü, tuşa basma, seçim kutusu, dosya yükleme; kaydedicinin daha fazla işlemi çevirebilmesi.
5. **Kullanıcı hesapları ve takım kullanımı:** Giriş, rol tabanlı yetki, testlerin projelere ayrılması.
6. **CI entegrasyonu:** Platformun, kullanıcının kendi projesinin CI hattından bir komutla tetiklenip sonucu pull request'e yorum olarak yazması.

## 6.6 Değerlendirme

Proje, "kod bilmeyen birinin güvenilir bir uçtan uca test yazıp çalıştırabilmesi ve sonucunu kanıtıyla görebilmesi" problemine çalışan bir çözüm üretti. Asgari kapsamın ötesinde altı bonus özellikle platform; sadece tanımlanan beklentileri değil, sorulmayan görsel değişiklikleri ve sayfa hatalarını da yakalayabilen, kararsız testleri görünür kılan, verilerle çoğaltılabilen ve tıklayarak oluşturulabilen testler sunuyor.

Yazılım mühendisliği açısından en önemli kazanım, platformun kendisinin de aynı titizlikle test edilmesi oldu. 147 otomatik test, bulunan 14 hatanın dördünü doğrudan yakaladı. Her değişiklik bir CI hattından geçti. Alınan 36 tasarım kararı gerekçeleriyle yazıya döküldü. Platformun kendi web arayüzünü yine kendi YAML diliyle test edebilmesi, tasarlanan dilin gerçek bir uygulamayı sınamaya yettiğinin de somut bir göstergesidir.
