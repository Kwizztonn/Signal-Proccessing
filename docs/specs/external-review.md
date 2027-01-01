# Dış incelemeler: bulguların denetimi

## Birinci inceleme (sürüm 6a2b001)

30 Aralık 2026. İnceleme raporu ve betikleri Burak'tan geldi; depoya konmadı. Betikler okunup bu ortamda koşturuldu: `check_review.py` ve `check_rotor.py`'nin kod
deneyleri raporla satır satır aynı çıktıyı verdi. Çift milli ölçüm setinin (751 satır, 750 CSV) sayımı ve Zenodo RMS sayımı burada tekrarlanmadı.

### Kabul edilenler (yol haritası, Faz 2b)

| | Bulgu | Tekrarlanan sayı | Yorum |
|---|---|---|---|
| R1 | Devir boşluğu dolduruluyor | 3 s'lik kayıtta 2 s devir yok; waterfall 32 500'den 57 500 rpm'e 11 pencere çiziyor, uyarı yok | Yardımda yazıyor ama ekranda söylenmiyor. En ciddi bulgu |
| R2 | "Trim only" devri temizlemiyor | pencereler −1000, −499,8, 0, 30 014,6 ve 60 000 rpm | Öbür iki yol temizliyor |
| R3 | `wf_start_time` okunmuyor | 250 µs fark kayboluyor | Bugün faz çizilmediği için 250 µs'nin etkisi küçük. Asıl risk ayrı başlatılmış kayıtlar: saniyelerce fark da fark edilmez |
| R4 | Mertebe izinin birimi | PSD'de `(g)²/Hz`, ASD'de `g/√Hz` yazıyor; değer g² ve g RMS | Yalnız "RMS band power" yolunda |
| R5 | Mertebe süzgeci ve Nyquist | 48 000-72 000 rpm, 10 kHz, 5×: 20 000 örneğin hepsi dönüyor | 60 000 rpm'in üstü anlamsız |
| R6 | CSV | `Acc [g]` ve `Acc [m/s2]` birlikte: `AttributeError`; `BAD` ve boş satır sessizce atılıyor | İlki Faz 1'deki birim çevirmenin yan etkisi, bizim hatamız |
| R7 | Kırpılmış TDMS özellikleri | 100 örnek yazılıyor, `wf_samples` 1000 | Hesabı bozmuyor, dosyayı okuyanı yanıltır |
| R8 | RMS'te uç çizgiler | sabit 2 ve 2·(−1)ⁿ: 1,414 | Yalnız 0 Hz ve Nyquist çizgisi; öbürleri doğru |
| R9 | Zarf bandı | 200-30 000 Hz isteği 51,2 kHz'de aynen yazılıyor | |

### Faz 3 ve 4'e bırakılanlar

- Ölçülen devir yanında daha güçlü çizgi: 60 000 rpm girilince mertebeler 60 900 rpm'deki çizgiden okunuyor (tekrarlandı; iki çizgi uyarısı var). Üçüncü sınav tersini de
  gösterdi: ölçülmüş sayılan devir yanlış olabiliyor. İkisi de Faz 3'te yan yana yazılacak. **Yapıldı (0.3.0):** başlık ve not ikisini de yazar; 60 000 / 60 900 durumu
  artık `1× line at ..., 1.5 % above the entered ...` notunu verir. Surveillance 8 sınavı aynı durumu gerçek bir motorda gösterdi (`diagnosis.md`).
- İki mil: LP ve HP 1×'i aynı ±0,4 mertebelik banda düşünce iz ikisinin toplamıdır (1 ve 2 g → 2,236 g). Hesap doğru, tek mile yazılırsa yanlış. İkinci mil hızı Faz 4 röportajına.
- STFT zaman etiketi (yarım örnek), kalkış, bekleme ve duruşun ayrılması, faz için saat belirsizliği: Faz 4. Çift milli CSV biçimi: ihtiyaç olursa.
- Bloklu waterfall ve iptal, README, lisanslar: Faz 5.

### Katılmadıklarım ve tekrarlayamadıklarım

- **Grafik testi (16 piksel).** Bu ortamda ve GitHub'da 43/43 geçiyor; raporun ortamında üç kez kaldı. Neden bilinmiyor; o ortamın yazı tipi ve eksen genişliği gerekir.
- **R3'ün ve iki milin "P0" sayılması.** Faz ölçümü başlayınca doğru; bugünkü genlik grafikleri için değil.
- **187/285 sayısı.** İnceleme 185/280 buldu. Farkın bir nedeni kesim olabilir: inceleme ilk ve son darbe arasını, bizim betik bütün dosyayı alıyor. Sonuç aynı; tanım, RMS
  satırının testine yazılacak.
- **NaN rulman çapı, tek uzunlukta DWT enerjisi.** Çekirdek işlevlerde doğru; arayüzdeki kutular NaN kabul etmiyor, enerji uç durumu tek örneklik darbe. Sıraya konmadı.

## İkinci inceleme (sürüm 69cb0fa)

31 Aralık 2026. Kod okumasına dayanan bir inceleme; yazarı testleri koşturamadığını belirtiyor. İstediği UORED sınavı aynı gün yapılmıştı (`diagnosis.md`).
R5 ve R6 ile bellek bulgusu birinci incelemedekilerle aynı.

### Kabul edilen yeni bulgular (Faz 2b)

| | Bulgu | Nasıl denetlendi | Yorum |
|---|---|---|---|
| R10 | Zarf ve kurtogram dışa aktarması ekrandaki yakınlaştırmayı taşımıyor | Kod: o dalda `get_view_range()` yok, wavelet ve VMD dallarında var | Kurtogramın renk haritası Spectrogram sekmesinin kutusundan geliyor |
| R11 | Hız (mm/s) modundaki 10 Hz yüksek geçiren sabit | Hesap: süzgeç 10 Hz'de −6 dB, 5 Hz'de −48 dB | Başlıkta "HP 10 Hz" yazıyor; eksik olan, mil 600 rpm'in altındayken 1×'in bastırıldığını söylemek. Kesimin seçilebilir olması ayrı karar |
| R12 | UNV ya da CSV'den kırpılan TDMS'e birim yazılmıyor | Kod: özellikler yalnız kaynak TDMS ise taşınıyor | |
| R13 | Dosya açılırken ilerleme çubuğu, sayfa yüklenmeden kayboluyor | Kod: sinyal sırası; ekranda denenmedi | Görünüm kusuru |
| R14 | 1× çizgisinin komşusu tam 0 ise frekans NaN çıkıyor | Denendi: `shaft_line` `hz=nan` döndürdü | Yalnız gürültüsüz yapay sinyalde |

### Faz 3 ve 5'e bırakılanlar

- Sabit sinyal denetimi yalnız ilk 10 s'ye bakıyor; sonradan susan sensör yakalanmaz (Faz 3).
- `.gitattributes`, `LICENSE`, `THIRD_PARTY_NOTICES.md` yok, README boş; PyQt6 GPLv3 (madde 42); testler yalnız Linux'ta ve yalnız push'ta koşuyor; `mypy --strict` ve
  `lint-imports` kurulmadı (Faz 5; hepsi bilinen eksik).
- 2026 Mayıs'ından kalan üç açık çekme isteği (#16-#18): kapatılmaları Burak'ın kararı.

### Katılmadıklarım

- **`1,234` binlik ayraç sanılmalı.** Türkçe dosyada bu 1,234'tür; dosyadan ayırt edilemez. Program yalnız virgül ve nokta birlikteyse durur. Yapılabilecek olan, virgülün
  ondalık okunduğunu durum satırında söylemek.
- **`line_score`'da eksi indeks, VMD'de 7'den çok mod.** `diagnose` en az 50 tur ister, arıza frekansı o zaman en az 150 frekans adımıdır; mod kutusu 7'de biter.
- **Rulman puanı için öneriler** (beyazlatmayı geçirme bandıyla sınırlamak, BPFI ± 1× yan bantları, sınırı taranan kayma sayısına bağlamak): makul, ama UORED asıl sorunun
  duyarlılık olmadığını gösterdi; sağlam rulmanlar da bilezik çizgisi veriyor. Yeni bir kural yeni, görülmemiş veri ister; elde kalmadı.

## Kaynak paketi (RK-4 ve yapay zekâ, v2)

31 Aralık 2026. 83 makale, 24 veri kaydı ve 28 depoluk katalog, RK-4 kalkış kaydı ve küçük bir sınıflandırma deneyi. Depoya konmadı. Atıfların kendisi denetlenmedi.

- **RK-4** (Zenodo 23187169, CC BY 4.0). `check_rk4.py` burada koşturuldu: yazarın yayımladığı 1× eğrisiyle fark 6·10⁻⁹ rpm, 2·10⁻¹³ V ve 2·10⁻⁹ derece. Faz 4'ün 1× genlik ve
  faz hesabı için hazır referans: keyphasor'ın düşen kenarı −1,0 V'ta, turda 256 nokta, 251 rpm'de yavaş dönüş kaydı.
- **Deney** (Zenodo 14388093, 240 dosya, 5 koşul). Burada tekrarlandı, sayılar aynı: eğitimde olmayan devirde macro-F1 lojistik regresyonda 0,35, Extra Trees'te 0,19
  (rastgele tahmin 0,20); 48 sağlam kaydın 33'ü dengesizlik sanıldı. "Yapay sinir ağı şimdilik yok" kararını destekliyor: sınıflandırıcı görmediği devre taşınmıyor.

## Faz 2b sonucu (sürüm 0.2.1)

31 Aralık 2026. R1-R14'ün hepsi düzeltildi; her biri önce kırmızı görülen bir testle başladı. İncelemecilerin denemeleri yeniden koşturuldu.

- **R1, sonradan bulunan açık.** İlk düzeltme yalnız bütünüyle boşlukta kalan kareleri atıyordu. İncelemecinin denemesi, tek ölçülmüş örneği olan
  karenin o örneğin hızıyla çizildiğini gösterdi. Kural şimdi: bir kare ancak hızı baştan sona ölçülmüşse çizilir. Boşluğun iki yanında birer kare daha
  kaybedilir; kısa ölçülmüş parçalar "yeterli kare yok" hatası verebilir.
- **R3, karar.** `wf_start_time` okunuyor ve kanallar arasındaki fark ekranda yazıyor, ama kanallar kaydırılmıyor ve dosya reddedilmiyor: UNV2TDMS ile
  çevrilmiş gerçek bir dosya, aynı anda ölçülmüş kanalları 1 s arayla tarihliyor. Tarihe güvenmek o dosyaları bozardı. Hizalama Faz 4'te, faz çizilirken yeniden ele alınır.
- **R5.** Mertebe kaydın bir yerinde Nyquist'i aşıyorsa süzgeç hata verir (5×, 10 kHz: en çok 60 000 rpm). Maskeleme yapılmadı: yarım sonuç fark edilmez.
- **R6.** Değerlerin arasındaki boş satır ve sütunun sonundaki yazı hata. Adın hemen altındaki yazı eskisi gibi birim satırı sayılıyor ve notta gösteriliyor.
- **R8.** Ekran görüntüsü karşılaştırmasındaki bütün sonuç farkları bu düzeltmeden: 0 Hz ve fs/2 çizgileri, oran tam √2; başka hiçbir sayı değişmedi.
- **R10.** Yakınlaştırma yokken dışa aktarılan şekil eskisiyle aynı (görüntü farkı 0); yalnız yakınlaştırılan panel ekranın sınırlarını alır.
- **R11.** Yalnız yazı: 10 Hz süzgeci duruyor. Kesim frekansının seçilebilmesi ayrı karar.

## 31 Aralık'ta gelen kaynaklar

On iki makale ve iki veri klasörü. Makaleler okundu, veri kayıtları açılmadı (sınav için saklanıyor). Depoya konmadı.

- **Surveillance 8** (Antoni ve ark. 2017, MSSP 97, 112-144, doi 10.1016/j.ymssp.2017.01.037): Safran sivil uçak motoru, yer testi. İki ana mil ve aksesuar
  dişli kutusu; 50 kHz, 200 s; hasarlı iki rulman (dış bilezik). Yedi ekibin değişken devirde rulman teşhisi. Elimizdeki kayıt bunun hız kestirimi için
  küçültülmüş hali (Peeters ve ark., "Review and comparison of tacholess instantaneous speed estimation methods on experimental vibration data", MSSP):
  bir ivmeölçer ve kodlayıcı hızı, 180-244 Hz; yanında CMMNO 2014 rüzgâr türbini kaydı, 20-29 Hz. Kullanım: Faz 3'teki "ölçülen devir ile bulunan 1×" satırının sınavı.
  Yarışmanın ikinci alıştırması (takometre ve iki ivmeölçer, hasarlı rulmanlar) elimizde yok; makalenin ek dosyalarında.
- **İki milli rotor.** Wang ve Jiang 2018 (doi 10.1016/j.mechmachtheory.2018.03.009): dengesizlik ve eksen kaçıklığı birlikteyken N1, N2 ve 2N1 öne çıkıyor;
  iki devir yakınsa vuru. Wu ve ark. 2024 (doi 10.1016/j.ijnonlinmec.2024.104757): miller arası sürtmede bileşim çizgileri (4fl − fh, 3fl, 2fl + fh, fl + 2fh).
  İkisi de model ve düzenek; Faz 4'teki ikinci mil işinin dayanağı, kural değil.
- **Tek kalkıştan dengesizlik** (Ibn Shamsah, Sinha ve Mandal 2019, doi 10.1016/j.measurement.2018.11.044): yatak başına tek sensör ve mertebe izlenmiş 1× ile
  dengesizlik kestirimi; rotor modeli ister. Faz 4'ün 1× genlik ve faz izinin ne işe yaradığını gösteriyor; model TRDSP'nin kapsamı dışında.
- **Sürtme ve çatlak** (doi 10.1177/14759217231188141, 10.1016/j.conengprac.2022.105190, 10.1016/j.cja.2021.09.010): yöntemler model ya da eğitim verisi istiyor;
  tablodaki "Rub" ve "Crack" satırlarını değiştirecek ölçüm içermiyor.
- **Sinir ağı makaleleri** (doi 10.1016/j.measurement.2020.108778, 10.1016/j.aei.2025.103310, 10.1109/TASE.2024.3523417, 10.1109/TII.2024.3396335,
  10.1177/14759217231163081): "şimdilik yok" kararı değişmedi. Yörünge görüntüsüyle sınıflandırma, Faz 4'teki yörünge çizimi bittikten sonra yeniden bakılır.
- **uOttawa değişken devirli rulman seti** (Huang ve Baddour 2018, Data in Brief 21, 1745-1749; ivmeölçer ve kodlayıcı): 60 kayıt, klasörde duruyor, açılmadı. Tablo sabit devir istediği için bugün sınav olamaz.

