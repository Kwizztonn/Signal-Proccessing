# VMD sekmesi

Durum: tasarım 2026-12-23'te onaylandı. Ölçütler aynı gün, hiçbir gerçek kayda VMD uygulanmadan yazıldı.

## Amaç

1×, 2×, 3× ... bileşenlerini ayrı sinyaller olarak göstermek. Çatlak için asıl soru: 2× genliği kritik hızın
yarısında büyüyor mu?

## Kapsam

| Girdi | Hesap | Alt grafik |
|---|---|---|
| Devir yok | Zaman ekseni, K = 5, α = 1000, başlangıç: en büyük K spektrum tepesi | genlik - zaman |
| Sabit devir | Mil açısı, başlangıç 1×...K×, α = 10000 | genlik - zaman |
| Waterfall sekmesindeki RPM kanalı | Mil açısı, başlangıç 1×...K×, α = 10000 | devir %5'ten çok değişiyorsa genlik - devir, yoksa genlik - zaman |

- Sol panel modları alt alta (her biri kendi ölçeğinde, tepe değeri yanında), sağ panel mod spektrumlarını (Hz veya mertebe) gösterir.
- Hata verilenler: NaN, çok kısa kayıt, sabit sinyal, sıfır veya geçersiz devir. Titreşimden erken biten RPM kaydı da hatadır.
  Yakınsamayan sonuç ve %1'den farklı kayıt süreleri başlıkta uyarı olarak yazar.
- Kapsam dışı: otomatik K, RPM kanalı olmadan hızlanma analizi, otomatik çatlak teşhisi.

## Kararlar

- Kendi yazdığımız çözüm (Dragomiretskiy ve Zosso 2014, doi:10.1109/TSP.2013.2288675). `vmdpy` her adımı bellekte
  tutuyor (12 kHz'de 10 s için 9,6 GB), tek sayılı kaydın son örneğini atıyor ve yakınsamayı bildirmiyor;
  yalnız testte karşılaştırma için kullanılır.
- Açıda devir başına 16 örnek. Bir modun yarı kazanç genişliği ±16/√α mertebedir: α = 1000 için ±0,5, α = 10000 için ±0,16. K ≤ 7.
- Açıda yalnız 0,5 ile K + 0,5 mertebe arası ayrıştırılır. Yoksa son mod daha yüksek mertebelere kayar.
- Mod etiketi istenen değil bulunan merkezdir (ör. "2.41×"), böylece kayan bir mod 2× sanılmaz.

## Doğrulama verisi

Asıl hedef çatlak verisiydi (doi:10.21950/F3HSNJ). Site otomatik indirmeyi "bot değilsin" sayfasıyla engelliyor;
aşılmadı. Dosyalar elle indirilip verilirse eklenecek.

Kullanılan: Lucatto Marra ve Garcia, "Vibration signals of different fault conditions in a generic rotating
machine", doi:10.5281/zenodo.14388093, CC BY 4.0. İki diskli rotor, iki yatakta dört ivmeölçer, tur başına bir
darbe, 6 kHz, 6 s. Sağlıklı, eksen kaçıklığı, balanssızlık; 10, 20, 30, 40 Hz; her durumdan ilk iki dosya
(24 dosya, 96 kanal kaydı). Çatlak ve hızlanma içermez.

## Geçme ölçütleri (sonuçlar görülmeden yazıldı)

Referans: k× genliği, tur darbelerinden bulunan açıyla Hann ağırlıklı en küçük kareler. "Görünen" çizgi: referans genliği, k±0,2...0,4
arasındaki tamsayı olmayan mertebelerin medyan genliğinin en az 5 katı.

1. VMD (K = 3, α = 1000) 96 kaydın hepsinde yakınsar.
2. Görünen çizgilerin en az %95'inde mod merkezi k'dan en çok 0,02 mertebe sapar.
3. Görünen çizgilerin en az %95'inde modun içindeki k× genliği referanstan en çok %5 sapar.
4. Aynı ayarlarla modlar `vmdpy` ile aynıdır.
5. Mertebe filtresiyle karşılaştırma (geçme ölçütü değil, raporlanacak karar kuralı): ekranda okunan mod genliğinin
   (zarfın medyanı) referanstan medyan sapması, aynı yarı genişlikteki mevcut mertebe filtresininkinden en az %20
   küçükse "VMD fark yaratıyor", değilse "fark yok" yazılır.

### İlk koşudan sonra (2026-12-23)

- **Referans düzeltildi.** Darbe sütunu ivmelerden farklı bir saatle kaydedilmiş: mile bağlı çizgiler darbelere göre
  0,99612 kat yavaş (20-40 Hz, bütün durumlar, sapma ±0,00004). Oran yalnız 1× fazından ölçüldü; 2×-7× fazı da aynı
  oranla sabitleniyor. Geçme eşikleri değişmedi.
- **Tutmayan ölçütler (α = 1000).** 96 kaydın 94'ü yakınsadı, merkezlerin %89,8'i ±0,02 içindeydi. 3× çok güçlüyse
  zayıf 2× modu 3×'e kaydı (285 çizginin 6'sı).
- **Karar.** Devirli hesapta varsayılan α = 10000 (±0,16 mertebe): bu dosyalarda hiçbir mod kaymayan en küçük değer.
  Başlangıcından 0,25 mertebeden çok uzaklaşan mod ekranda uyarı olarak yazılır. Devirsiz hesap α = 1000'de kalır.
- **Asıl sınav.** α bu 24 dosyaya bakılarak seçildi. Bu yüzden 1-3 ve 5 numaralı ölçütler, sonuçlarına bakılmamış
  iki durumda aranır: NDE diskinde balanssızlık ve rulman arızası (16 dosya, 64 kanal kaydı).
- **Sınavın sonucu.** 64/64 yakınsadı; k× genliği çizgilerin %98,9'unda %5 içinde. 2 numaralı ölçüt **tutmadı**:
  %94,7 (istenen %95), en kötü 0,036 mertebe; zayıf çizgilerin yanındaki gürültü merkezi çekiyor. Eşik değişmedi, sonuç
  her koşuda yazılıyor; koşu ancak bir mod çizgisinden ayrılırsa (0,25 mertebe) başarısız sayılıyor.
- **Mertebe filtresiyle karşılaştırma.** Okunan genliğin medyan sapması VMD'de %1,3, programdaki filtrede %5,6: kural
  gereği "fark yaratıyor". Ama farkın çoğu filtrenin 0,5 s'lik bloklarından: 2 s blokla filtre %1,7'ye iniyor.
  *2026-12-28:* filtre artık bloksuz (`dsp_core/order_filter.py`): sapması %1,7, VMD'ninki %1,2. Kural hâlâ "fark
  yaratıyor" diyor, fark ise yalnız 0,5 puan; α'nın seçildiği 24 dosyada (%1,8'e %1,6) kurala göre fark yok.
- **Kayıt uçları.** Kayıt uçlarda aynalandığı için genlik ilk ve son yaklaşık 5 turda hatalı, çoğunlukla düşük okunur (α = 10000, saf
  1×: %1 hataya inmesi en çok 4,5 tur). Arayüzde alpha ipucunda yazıyor.
- **Seçenek.** Merkezleri k×'te sabit tutmak bu 24 dosyada her çizgiyi %3,7 içinde verdi. O zaman hesap sabit bir
  filtre bankasına döner; onaylanan tasarım bu değildi, kullanıcıya sorulacak.

Sentetik sinyal yalnız genel kontroldür: bilinen genlikler, rezonanstan geçen hızlanma, hatalı girdiler.

## Adımlar

1. `dsp_core/vmd_decomposition.py`: `compute_vmd`, `resample_to_orders`; testler `tests/vmd_validation.py`.
2. `tests/vmd_real_data_validation.py`: yukarıdaki ölçütler.
3. `gui_widgets/vmd_widget.py`: `VmdWidget`, `build_vmd_figure`; ana programda yalnız bağlantı satırları.
4. `tests/gui_validation.py`, `tests/ui_snapshot.py`, `trdsp-verify`, CHANGELOG, AGENTS.
