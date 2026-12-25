# Sunum konuşma notları

Toplam yaklaşık 10 dakika (4 dakikası canlı demo), geçişler ve sorular hariç.

## 1. Otomatik UI Test Platformu

(20 sn) Merhaba, ben Furkan. Bugün size Otomatik UI Test Platformu projemi anlatacağım. Sağda gördüğünüz, platformun gerçek bir koşusunun kısaltılmış hali: ilk adımlar geçmiş, sepet toplamında bir hata yakalanmış. Birazdan bu hatanın nasıl yakalandığını canlı göreceğiz.

## 2. Her güncellemede aynı soru: temel akışlar hâlâ çalışıyor mu?

(20 sn) Bir web sitesi güncellendiğinde giriş, arama, sepet gibi akışların bozulmadığından emin olmak gerekir. Bugün iki yol var. Elle test yavaş ve kanıt bırakmıyor. Kodla yazılan testler güçlü ama programlama istiyor; test uzmanı geliştiriciye bağımlı kalıyor. Benim hedefim bu ikisinin arasındaki boşluk.

## 3. Test, okunabilir bir adım listesidir

(25 sn) Soldaki dosya gerçek bir test. Kod değil, adım listesi: siteye git, kullanıcı adını yaz, giriş yap, ürünleri sepete ekle, toplam 3.650 lira olmalı. Son satır önemli: doğrunun ne olduğunu biz söylüyoruz, platform kontrol ediyor. Yanlış yazarsak platform hangi adımda ne hata olduğunu Türkçe söylüyor ve tarayıcıyı hiç açmıyor.

## 4. Gereksinimler MoSCoW ile önceliklendirildi

(25 sn) Gereksinimleri MoSCoW yöntemiyle önceliklendirdim. Olmazsa olmaz on gereksinimin tamamı ve olması gereken üç gereksinim bitti. İsteğe bağlı yedi özellikten altısını yaptım. Yapay zekâ ile açıklamayı bilinçli olarak bıraktım: dış servise ve internete bağımlıydı. Raporda her gereksinimin hangi testle doğrulandığını gösteren bir izlenebilirlik matrisi var.

## 5. İki ayrı süreç, aralarında bir kuyruk

(30 sn) Sistemin kalbindeki karar bu: iki ayrı süreç. Bir uçtan uca test saniyeler, bazen dakikalar sürer. Bunu web isteğinin içinde yapsaydık sunucu kilitlenirdi. Bunun yerine web sunucusu koşuyu veritabanına “sırada” diye yazar ve hemen döner. Worker sırayı izler, işi alır, tarayıcıda koşturur, sonucu ve kanıtları yazar. İki süreç birbiriyle doğrudan konuşmaz; tarayıcı çökse bile web arayüzü ayakta kalır. Bu, üretici–tüketici deseni.

## 6. Bir satırın tarayıcıya yolculuğu

(30 sn) Tek bir satırı takip edelim. Önce Pydantic ile doğrulanıyor: alanlar doğru mu, tam olarak bir öğe bulma yöntemi verilmiş mi. Sonra bir komut nesnesine dönüşüyor. Burada Command tasarım desenini kullandım: her adım türü ayrı bir sınıf ve hepsinin execute metodu var. Son olarak Playwright butonun görünür ve tıklanabilir olmasını kendisi bekleyip tıklıyor. Testlerde sabit bekleme, yani sleep, hiç yok.

## 7. Kuyruktan iş almak tek bir SQL cümlesi

(30 sn) Projedeki en önemli algoritmalardan biri bu kısa sorgu. Worker “sıradaki en eski işi bul ve benim diye işaretle” diyor ve bunu tek cümlede yapıyor. Önce okuyup sonra yazsaydık, araya başka bir worker girip aynı işi alabilirdi. Tek cümle olduğu için veritabanı bunu bölünmez çalıştırıyor. Şu an tek worker kullanıyorum; birden fazla worker mimaride mümkün ama o senaryoyu test etmedim.

## 8. Teknolojiler ve seçim gerekçeleri

(30 sn) Hepsini tek tek okumayacağım. Ortak ölçütüm şuydu: az parça, açıklanabilir kod. Playwright’ı seçtim çünkü öğelerin hazır olmasını kendisi bekliyor; Selenium’da bunu elle yazmak gerekir ve kararsız testlerin en büyük kaynağı budur. SQLite’ı seçtim çünkü bu kadar küçük bir veri modeli için ayrı veritabanı sunucusu ve kuyruk servisi kurmak gereksizdi. Alınan 36 tasarım kararının gerekçesi depoda yazılı.

## 9. Canlı demo

(4 dk) HAZIRLIK (sunumdan önce): iki terminalde uvicorn api.main:app ve python -m worker çalışıyor olmalı; tarayıcıda http://127.0.0.1:8000 açık olmalı.

1. Yeni test sayfasını aç, click yerine tikla yaz. Alttaki kırmızı kutuyu göster.
2. Testler sayfasında “Demo - Sipariş akışı (Sürüm 1.0)” için Koştur. Geçti rozetini bekle.
3. “Demo - Sipariş akışı (Sürüm 2.0)” için Koştur. Kalan adımı, ekran görüntüsünü ve alttaki sayfa hatalarını göster.
4. “Demo - Sepet görsel kontrol” testini bir kez koştur (geçer). Editörde adresi /demo-v2 yapıp kaydet ve yeniden koştur; üç görüntüyü göster.

Bir şey ters giderse: sonraki iki slaytta aynı sonuçların görüntüleri var, onlardan devam et.

## 10. Yeni sürümdeki hata, kanıtıyla yakalandı

(20 sn) Demoda gördüğümüz sonucun özeti. Platform sadece “kaldı” demiyor: ne beklendiğini, ne geldiğini, hangi adımda olduğunu ve o anki ekranı veriyor. Geliştirici hatayı tekrar üretmeye uğraşmadan doğrudan sepet toplamı koduna gidebilir. Demo çalışmazsa bu slayttan anlat.

## 11. Asgari kapsamın ötesinde altı özellik

(30 sn) Asgari kapsam bittikten sonra altı özellik ekledim. Yukarıdaki görüntü görsel karşılaştırma: solda referans, ortada yeni sürüm, sağda fark. Burada toplam alanından bir kesit var; sayfanın altındaki sürüm etiketinin değiştiğini de yakalıyor. Benim en önemsediğim ikisi: sayfa hatalarını kimse sormadan yakalaması ve kararsız testleri gizlemeyip işaretlemesi. Bildirimde de alarm yorgunluğunu önlemek için sadece durum değişince haber veriyoruz.

## 12. Test aracının kendisi de 147 testle sınanıyor

(30 sn) Bir test aracı hatalı olursa ona kim güvenir? Bu yüzden platformun kendisini de test ettim. Test piramidini izledim: altta çok sayıda hızlı birim testi, üstte az sayıda gerçekçi uçtan uca test. Hiçbir otomatik test internete çıkmıyor. Her değişiklik GitHub’da temiz bir makinede baştan sınanıyor. Hoşuma giden ayrıntı: platform kendi web arayüzünü kendi diliyle test edebiliyor.

## 13. 14 hata kaydedildi, dördünü kendi testlerimiz buldu

(25 sn) Geliştirme boyunca her hatayı belirtisi, kök nedeni ve çözümüyle kaydettim. Üç örnek göstereyim. Birincisi en öğreticisi: birim testlerim süzgeci hep bir test seçerek denemişti, hatayı kaçırdı. Uçtan uca test ise gerçek tarayıcının ne gönderdiğini gördü ve ilk koşusunda yakaladı. Test piramidinin üst katmanı bu yüzden gerekli.

## 14. Sınırlar ve sonraki adımlar

(25 sn) Sınırları açıkça söylemek istiyorum. En temel olanı test kâhini problemi: bir programın “bu yanlış” diyebilmesi için doğrunun ne olduğunu bilmesi gerekir. O bilgi iş kuralıdır, sitede yazmaz. Görsel karşılaştırma ve sayfa hatası yakalama bu sınırı biraz genişletiyor ama ortadan kaldırmıyor. Sonraki adımda ilk ekleyeceğim şey yapay zekâ ile hata açıklama olurdu.

## 15. Sorularınız

Olası sorular ve kısa cevaplar

**Neden Selenium değil?** Playwright öğelerin hazır olmasını kendisi bekliyor, trace kaydı tutuyor.

**Siteyi kendisi gezip hata bulabilir mi?** İş kuralı hatalarını bulamaz, doğruyu bilmesi gerekir. JavaScript hatalarını ve kırık kaynakları kendiliğinden yakalar.

**Worker çökerse ne olur?** Web arayüzü çalışmaya devam eder. Worker yeniden açılınca yarıda kalan koşuyu “hata” olarak işaretler.

**Kaldı ile hata farkı?** Kaldı: sitede sorun bulundu. Hata: test hiç çalışamadı, sorun platformda.

**Neden kendi demo siten var?** Dış site yavaşlayınca testler sebepsiz kaldı; sunumun internete bağlı olmaması gerekiyordu.
