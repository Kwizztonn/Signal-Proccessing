# UNV / UFF okuma

Durum: istek 2026-12-28 ("unv okuma kısmının da trdsp içine gelmesi"). Kararlar ve ölçütler kod yazılmadan yazıldı.

## Amaç

Testlab, ARTeMIS, BK Connect gibi programların verdiği `.unv` / `.uff` dosyaları ayrı bir çeviriciden geçmeden,
TDMS gibi "Open File" ile açılır ve bütün sekmelerde kullanılır.

## Kapsam

| Dosyadaki | Programda |
|---|---|
| Dataset 58 (metin) ve 58b (ikili), gerçek sayılı, eşit aralıklı, saniye eksenli zaman sinyali | Kanal olarak listelenir |
| Örnekleme aralığı | Grup adı (`25600 Hz`) ve ilgili `Fs` alanı; farklı hızlar ayrı gruplardır |
| Birim | Kanal adının sonunda köşeli parantezde: `Bearing 1 +X [g]` |
| m/s² | Okurken g'ye çevrilir (9,80665), çünkü program genlikleri g olarak yazar |
| Boş veya NONE birim | `[unit ?]`; tahmin edilmez, çevrilmez |
| Payda birimi olan sinyal (darbe yanıtı) | `[m/s2/N]` gibi yazılır, g'ye çevrilmez |
| FRF, PSD, karmaşık, düzensiz aralıklı, darbe zamanı listesi | Listelenmez; sayısı ekranda yazar |
| Geometri, mod şekli ve diğer datasetler | Atlanır |

- Kaydı sıfırdan başlamayan kanalların grup adında başlangıç yazar (`25600 Hz, starts at 12.5 s`): programın zaman ekseni hep 0'dan başlar.
- Waterfall ve hız kanallı VMD iki kaydı ilk örneklerinden hizalar. Dosyalar farklı başlangıç zamanı yazıyorsa (yavaş kaydın bir
  örneğinden fazla) hesap hatayla durur. TDMS, CSV ve Excel başlangıç zamanı vermez, onlarda denetim yoktur.
- UNV'den sonra açılan TDMS, CSV veya Excel dosyasında `Fs` alanları (ana sekme, Waterfall, Envelope, Wavelet, VMD) kullanıcının
  her birine yazdığı değere döner; UNV'nin hızı kalmaz.
- `Fs` alanı iki ondalıklıdır. Dosyanın hızı alana 10⁻⁴'ten büyük hatayla sığıyorsa (4,16667 → 4,17 Hz) hata verilir.
- Aynı adlı kanallara ölçüm noktası, o da aynıysa sıra numarası eklenir.
- Kapsam dışı: UNV yazma, frekans fonksiyonlarını çizme. UNV'yi TDMS'e çevirmek için mevcut "Export Cropped TDMS" açık dosyayla çalışır.

## Kararlar

- Biçim kaynağı: "Universal File Dataset 58, Function at Nodal DOF" (SDRC, 30 Haziran 1999),
  https://www.ceas3.uc.edu/sdrluff/files/58.asc. Bu belgede ikili biçim (58b) yok. 58b için pyuff'ın taşıdığı tanım
  kullanıldı (`pyuff/datasets/dataset_58.py`, `91c2869`); o tanımın asıl sayfası erişime kapalı.
- Okuyucu `file_io/unv_reader.py`. `main` dalındaki `unv_reader.py`'den uyarlandı, yalnız gereken kısmı alındı. O sürüm ikili verinin
  ardından gelen `-1` satırını kaçırınca sıradaki kanalı sessizce atlıyordu (BK_4_channels.uff: 4 kanaldan 2'si).
  Oysa 58b tanımı bu satırın verinin hemen ardından, satır sonu olmadan gelmesini istiyor. Yeni okuyucu verinin bittiği yeri örnek sayısından hesaplar.
- Örnekleme aralığı dosyada 6 hanelidir (1,95313e-05). 1/dx bir tam sayıya 5·10⁻⁶ oranında yakınsa o tam sayı alınır (51200 Hz).
- Bozuk dosya kısmen okunmaz: eksik veri, okunamayan sayı ya da başlık hata verir (CSV kararıyla aynı: "Hata vermesi yeterli").
  Dosya bir dataset ile başlar ve datasetler arasında boşluktan başka bir şey bulunmaz; aksi hatadır, çünkü ilk satırları bozulan
  bir kanal yoksa sessizce kaybolur.

## Doğrulama verisi

pyuff deposundaki gerçek dosyalar (MIT, https://github.com/ladisk/pyuff, `91c2869`): Brüel & Kjær LAN-XI, ARTeMIS, HBM catman, DT9837A,
Testlab benzeri 18 kanallı araç kaydı ve diğerleri. Depodaki tek Testlab dosyası yalnız geometri içeriyor; Testlab'dan bir zaman kaydı yok, Burak'tan istenecek.
Sentetik dosyalar yalnız gerçek örneği bulunmayan durumlar için: büyük uçlu ikili, bozuk ve kesilmiş dosyalar.

## Geçme ölçütleri (sonuçlar görülmeden yazıldı)

1. Deponun zaman sinyali içeren her dosyasında listelenen kanal sayısı, dosyadaki uygun sinyal sayısına eşittir; eksik kanal yoktur.
2. Her kanalın her örneği pyuff 2.8.2'nin okuduğuyla aynıdır (m/s² olanlarda 9,80665'e bölünmüş hali).
3. Aynı sinyalin metin ve ikili kopyası dosyadaki 6 hane içinde aynıdır.
4. Kesilmiş, bozuk, boş veya zaman sinyali içermeyen dosya hata verir; hiçbiri kısmen okunmaz.
5. Dosya açılınca `Fs` alanı dolar; binary8byte.uff'taki 5 Hz sinüs, spektrumda 5 Hz'de okunur.
6. 25600 Hz ivme ve takometre kanalları Waterfall'da elle hiçbir şey yazmadan çizilir.
7. Arayüzde istenen metinler dışında fark yoktur; diğer testlerin hepsi geçer.

## Sonuçlar (28 Aralık 2026)

| Ölçüt | Sonuç |
|---|---|
| 1, 2 | Depodaki 37 dosyada 41 zaman sinyali var. 40'ı listelendi ve her örneği pyuff ile aynı. 41'incinin dosyası (`dataset_milestone_in_header.uff`) tamamlanmamış: adı listeleniyor, çizilmek istenince hata veriyor. Fazla listelenen kanal yok |
| 3 | Sağlandı |
| 4 | Bir istisnayla sağlandı: metin dosyasında verinin sonundan sıradaki başlığın içine uzanan hasar o kanalı uyarısız düşürebilir (aşağıda). İkili veride 1-7 bayt silme, kesme, bozuk başlık, bozuk açılış satırı ve boş dosya denendi |
| 5 | 5,00 Hz, 0,7070 g RMS (beklenen 0,7071) |
| 6 | 60,21-60,85 rpm aralığında çizildi |
| 7 | 35 görüntünün 3'ü farklı: üç düğmenin ve Waterfall bilgisinin dosya türleri, Help metni. 13 test paketinin hepsi geçti |

`tests/unv_import_validation.py` 208, `tests/gui_validation.py` 112 kontrol; `file_io/unv_reader.py` satır ve dal kapsamı %100.
Aynı testler NumPy 2.2.6 ile de geçti. Suite, pyuff'ın okuduğu değerlerin md5'ini saklar; pyuff projeye bağımlılık olarak eklenmedi.

## Bilinen sınırlar

- Testlab'dan bir zaman kaydıyla denenmedi.
- Metin dosyasında bir fonksiyonun kapanış satırıyla sıradakinin başlığı birlikte silinmişse iki fonksiyon tek sanılır. İlki listelenen
  bir sinyalse çizilirken hata çıkar; listelenmeyen bir fonksiyonsa (FRF gibi) sıradaki kanal uyarısız kaybolur.
- Büyük uçlu ikili dosyada bir kanalın 1-2 baytı eksik ve veriden sonra satır sonu varsa eksik fark edilmez, örnekler yanlış okunur.
- Yalnız IEEE 754 ikili sayılar okunur; DEC VMS ve IBM biçimi hata verir.
- Başlığı sütun sütun değil boşluklardan ayırır. Bitişik yazılmış örnek sayısı hata verir; bitişik yazılmış fonksiyon numarası o sinyali
  listeden düşürür; başlangıç alanı boş bırakılmış başlıkta örnekleme hızı yanlış okunur.
- Son metin satırını sıfırla altı değere tamamlayan ve üç haneli üssü harfsiz yazan (`1.00000-100`) dosya hata verir.
- Eksen adı 20 sütunu tam dolduruyor, içinde Türkçe gibi ASCII dışı karakter var ve birim boşsa ya da boşluk içeriyorsa birim yanlış görünebilir.
- Dosyadaki birim yalnız kanal adında yazar. Eksenlerin birimi eskisi gibi seçilen sinyal türünden gelir (ivme g, hız mm/s).
- Dosya okunurken başka bir program üzerine yazarsa Linux'ta program kapanabilir (bellek eşleme).
