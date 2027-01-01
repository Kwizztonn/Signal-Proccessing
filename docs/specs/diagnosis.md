# Teşhis sekmesi (Diagnosis)

Durum: sınav yapıldı, 1, 3, 5, 10, 11 ve 12 tutmadı ("Sonuçlar"). Kural bu yüzden değişiyor: "İkinci kural" bölümünü Burak 2026-12-29'da
onayladı ve aynı gün kodlandı. Yeni sınavda 15 tutmadı; Burak aynı gün "Üçüncü kural" bölümünü onayladı, o da kodlandı. "Ekranda ne görünür",
"Kurallar" ve "Bilinen sınırlar" üçüncü kuralı anlatır; üçüncü sınav henüz yapılmadı.
"Onaydan sonra değişenler"den "Kod denetiminden sonra değişenler"e kadarki bölümler, 1-13. ölçütler ve "Sonuçlar" ilk kuralla yazıldı. 2026-12-27'de yağ girdabı satırı çıkarılarak onaylandı; aynı gün planı yazarken bulunanlarla düzeltildi ("Onaydan
sonra değişenler"). Plan incelemesinden ve Bently ve Hatch 2002'den gelen beş değişiklik 2026-12-28'de onaylandı.
Kural kodunun denetimi beş kuralı daha değiştirdi ("Kod denetiminden sonra değişenler"); Burak bunları ve 4. ölçütün ek denetimindeki
0 yerine 48 sınırını 2026-12-28'de, sınavdan önce onayladı. Aynı gün, yine sınavdan önce üç karar daha onaylandı: "arttı" için 1,3 yerine
2,0 kat, sağlam kayıtların en az iki ayrı günden olması ve altıncı kural (sağlam kayıtlar birbirini tutmuyorsa "artmadı" denmez).
Ölçütler, sınav kayıtlarının hiçbiri analiz edilmeden yazıldı ve düzeltmelerde değişmedi; 3, 7 ve 8'in ayrıntıları pompa setinin dosya adları
ve makalesi okunduktan sonra, sinyaller açılmadan eklendi.

## Amaç

Programın ölçtüğü değerleri okunur bir tabloya çevirmek: hangi arızanın izi var, bunu hangi sayı söylüyor, ne
kadar güvenilir. Karar mühendisindir; program yalnız kanıtı toplar ve dayanağı olmayan yerde "bilmiyorum" der.

## Ekranda ne görünür

Yeni "Diagnosis" sekmesi VMD sekmesinin arkasına gelir; öbür sekmelerin görünümü değişmez. Sonuç, öbür
sekmelerdeki gibi Plot View'da açılır ve dışa aktarılır. Örnek (sayılar uydurma):

| Fault | Result | Evidence |
|---|---|---|
| Bearing, outer race | Check | BPFO 107.3 Hz: score 1.12, limit 0.70. Also: race waviness, wear, bad mounting, ball defect. Healthy bearings can show it too |
| Bearing, inner race | No verdict | BPFI 162.1 Hz: score 0.31, limit 0.70. No defect line seen; this does not clear the bearing. Check: noise, bearing temperature, the trend against earlier recordings |
| Bearing, ball | No verdict | 2×BSF 141.4 Hz: score 0.35. Not reliable enough to judge. Check: noise, bearing temperature, the trend against earlier recordings |
| 1× vibration | Check | 1× 0.42 g (peak), healthy 0.18, limit 0.36. Possible causes: unbalance, looseness, misalignment, bow, rub, ... |
| 2×-6× vibration | No sign | 2× 0.05 g (peak), healthy 0.05, limit 0.10; 3× ...; 6× .... Misalignment may raise only 1×, or show in the axial direction |
| Overall level | Check | RMS 2.31 times the healthy mean, limit 2.00 times. No fault is named: compare the spectrum with a healthy recording to see where it rose |
| Looseness | No verdict | Line at 0.500×, 9 times its surroundings; healthy machines show it too. Check: bolts and foot; amplitude and phase on both sides of each joint |
| Rub | No verdict | Line at 0.500×, 9 times its surroundings; healthy machines show it too. Check: 1× phase over time at constant speed, run-up against run-down, orbit |
| Crack | No verdict | Check: 1× and 2× amplitude and phase over weeks at the same speed and load, run-down against an earlier run-down |

Sonuçlar (`Found` üçüncü sınavdan sonra kalktı): `Check` (iz var, nedeni tek değil), `No sign` (yalnız iki mertebe satırı ve, Faz 3'ten beri, toplam titreşim satırı: genlik
artmadı; arıza yok demek değildir), `No verdict` (karar verilemez; nedeni, arıza satırlarında neyin kontrol edileceği yazar).

## Girdiler

- Bir ivme kanalı, örnekleme hızı, kırpma aralığı: öbür sekmelerdeki aynı grup.
- Mil devri (rpm). 1× çizgisi girilen değerin ±%2'sinde aranır: çevresinin en az 5 katı ve ±0,1 mertebedeki en güçlü çizginin en
  az %5'i olmalıdır. Bulunursa mertebeler ona göre hesaplanır. Bulunamazsa girilen değer kullanılır, ama devir doğrulanmamış
  sayılır: rulman satırına "speed not confirmed" eklenir, hiçbir satır `No sign` yazmaz. Kullanılan devir ekranda yazar. Devir ölçülmüşse (RPM kanalı) rulman satırları
  çizgiye bakmadan onu kullanır ve doğrulanmış sayar; mertebe satırları yine 1× çizgisini arar.
- İsteğe bağlı rulman bilgisi: bilye sayısı, çaplar ve temas açısı. Boşsa rulman satırları `No verdict` olur.
- İsteğe bağlı sağlam kayıtlar: aynı makine, sensör, devir, yük ve ısınma durumu (yük, genlikleri eksen kaçıklığından çok
  değiştirebilir: Szewczyk 2025), en az iki ayrı günden. Program günü denetleyemez, ekranda önerir. Dosyalarda aynı grup ve kanal adı aranır; bulunmazsa hata verilir.

## Kurallar

Genlikler Hann pencereli spektrumdan, k× çevresinde ±0,01·k mertebedeki en yüksek tepedir (tepe yoksa en büyük değer).
Her ölçüm, yapıldığı kayıt parçasının kendi 1× çizgisini kullanır: rulman satırları ilk 10 s'nin (devir ölçülmüşse ölçülen devri),
genlikler karşılaştırılan ortak boyun, ½× bütün kaydın devrini.

| Satır | Kural |
|---|---|
| Rulman, dış/iç bilezik | Önbeyazlatılmış sinyalin bütün bandındaki kare zarfın logaritmasının spektrumunda BPFO/BPFI'nin ilk üç katının puanı (log10 çizgi / çevre medyanı, ortalama) 0,70 sınırını geçer → `Check`; sağlam rulman da geçebilir (üçüncü sınav). Üç kat aynı kayma oranında aranır; kaydın en çok ilk 10 s'si kullanılır. Sınırı geçip öbüründen düşük kalan bilezik `Check` olur; öbür bileziğin puanı hesaplanamıyorsa veya devir doğrulanmadıysa da en çok `Check`. Sınırın altında, devir doğrulanmış olsa da `No verdict`: "No defect line seen; this does not clear the bearing" ve kontrol cümlesi. Çizgiye bakılamadıysa (mil katı, fs/2 ...) nedeni ve yalnız kontrol cümlesi |
| Rulman, bilye | 2×BSF puanı yalnız gösterilir, `No verdict`: CWRU'da 12 bilye arızasının hiçbiri bulunamadı, 3'ü iç bilezik gibi göründü; bilye arızası BPFO/BPFI çizgisi de verebilir (Smith ve Randall 2015). Aynı kontrol cümlesi yazar |
| 1× titreşimi | 1× sağlam kayda göre arttı → `Check`. "Possible causes": unbalance, looseness, misalignment, bow, rub, crack, coupling fault, loose rotating part, weak foundation, load, resonance, electrical (motor or mains), nearby machine |
| 2×-6× titreşimi | 2× arttı ya da 3×-6×'in en az ikisi arttı → `Check`. "Possible causes": misalignment, looseness, unbalance, rub, bearing defect, crack, bow, coupling fault, pipe strain or soft foot, blade pass, gear error, load, resonance, electrical (motor or mains), another shaft. `No sign` yanında "Misalignment may raise only 1×, or show in the axial direction" yazar |
| Gevşeklik, sürtme, çatlak | Her zaman `No verdict`; her satır kendi kontrol cümlesini yazar ("Üçüncü kural"). ½× çizgisi varsa gevşeklik ve sürtme satırının başına yüksekliğiyle yazılır, sonucu değiştirmez |

- **"Arttı" ne demek.** N sağlam kaydın genlik logaritmasından tek yanlı %99 öngörü sınırı:
  ortalama + t(0,99; N-1) · s · √(1 + 1/N). Kayıt hem bu sınırı hem de sağlam ortalamanın 2,0 katını geçmelidir.
  Bedeli: 2 katın altındaki artışlar bildirilmez. 2,0 katın nedeni ve ayarı: "Günden güne oynama".
- **Sağlam kayıtlar birbirini tutmuyorsa "artmadı" denmez.** Bir mertebe artmamış görünüyor ama sınırı sağlam ortalamanın 3 katından
  yüksekse o mertebe belirsiz sayılır, metin "healthy records differ too much" yazar: böyle bir sınır 3 kat artışı bile gizler. Genlik
  logaritmasının standart sapması 3 kayıtta 0,14'ü, 5 kayıtta 0,27'yi geçince olur. Sınırı geçen mertebe yine "arttı" sayılır.
  Görülen nedenler: kısa kayıtta mertebeye en çok 2 frekans adımı uzakta duran sabit bir çizgi (100 Hz gibi; ikisi fazlarına göre tek
  ya da iki tepe verir), 1×'ten ayrılamayan 50 Hz çizgisi, mertebenin yalnız gürültü olması.
- **Artan mertebenin kendi çizgisi olmalı.** Çizgi, 1×'teki ölçüyle aranır: aralıktaki en yüksek tepe, ±0,1 mertebedeki çevre medyanının en
  az 5 katı ve oradaki en güçlü çizginin en az %5'i. Çizgi yoksa artış belirsiz sayılır (yalnız gürültü yükselmiştir); "artmadı" kalır.
  En yüksek tepe k×'ten hem 3 frekans adımından hem k×'in %0,2'sinden uzaksa başka bir kaynağın çizgisidir: o mertebe belirsiz sayılır, metin
  çizginin frekansını yazar (iki kutuplu motorda 2×'in yanındaki 100 Hz gibi). Devir doğrulanmadıysa yalnız ilk koşul aranır.
- **Sağlam kayıt yoksa** yalnız ölçülen değer, **bir veya iki tane varsa** oran gösterilir; sonuç `No verdict`. İki kayıtta sınır
  ortalamanın 39 standart sapma üstüne çıkar, yani 10 kat artış bile "artmadı" görünür. En az 3 gerekir (8,0 standart sapma); 5 veya
  fazlası önerilir (4,1) ve ekranda yazar.
- **½× çizgisi.** 0,49-0,51 mertebe arasında bir tepe; çevresinin en az 5 katı ve 0,25-0,75 mertebedeki en güçlü çizginin en az %5'i.
  Yalnız bulunursa gevşeklik ve sürtme satırına yazılır. 1/3× ve 1/4× aranmaz.
- **1× bulunamadıysa** (sınananda veya bir sağlam kayıtta) "artmadı" kararı verilmez; sınananda bulunamadıysa "½× yok" kararı da
  verilmez: yanlış yerde aranıp bulunamayan çizgi, olmayan çizgi demek değildir. "Arttı" kararı kalır. Neden ve kayıt adı ekranda yazar.
  1×'i bulunamayan sağlam kaydın genlikleri sınananın bulunan devrinde ölçülür; o da yoksa girilen devirde.
- **Karar verilemeyen mertebe artmış da olabilir.** `No sign` yalnız, açık kalan mertebeler artmış olsa bile satırın koşulu
  sağlanamıyorsa yazılır (3×-6×'ten yalnız biri açık, 2× ve öbürleri artmamış gibi); sağlanabiliyorsa sonuç `No verdict` olur ve nedeni yazar.
- **Çakışma.** Rulman çizgisi hesaplanan frekansın ±%1,5'inde aranır; bu aralıkta tam k× çizgisinin ±0,01 mertebe
  (en az iki frekans adımı) yakını atlanır. Hesaplanan frekansın kendisi atlanan yere düşerse, ya da puan yalnız atlanan yerdeki
  çizgilerle sınırı geçiyorsa satır `No verdict` olur. Bu yakınlık sık görülür: 6309 rulmanında 3,037× ve 4,963×.
  Rulman aralıkları (BPFO, BPFI ve 2×BSF'nin ilk üç katı, ±%1,5; BPFI ± 1×, BPFI'nin ±%1,5'i) bir k× arama aralığına (±0,01·k) değerse o
  mertebenin artışı belirsiz sayılır: artmadıysa "artmadı" kalır, arttıysa ne kanıt ne de temize çıkarma olur. Sonuç buna bağlıysa
  satır `No verdict` olur ve nedeni yazar.
- **Çevre.** 1× için ±0,1 mertebe, 0,5× için 0,25-0,75 mertebe arasındaki medyan; aranan çizginin kendi aralığı
  sayılmaz.
- **Kısa kayıt.** ½× çizgisini 0,48× ve altındaki yağ girdabı çizgisinden ayırmak için en az 150 tur gerekir; altında ½×
  aranmaz ve ekranda yazar. 0,49×'teki yağ girdabı veya kırbaçlaması tek sensörle ayrılamaz. 50 turdan
  kısa kayıt hata verir.
- **Kayıt boyu.** Genlikler, seçilen bütün kayıtların en kısası kadar süreyle karşılaştırılır: 60 s'lik sağlam kayıtlara karşı
  6 s'lik kayıtta gürültü, arıza yokken sınavların %78'inde "arttı" dedirtti; eşit boyda %0.
- **Ekrandaki uyarılar.** 1× çizgisi bulunamadı; 1×'in yanında (±%4), 1×'in en az %5'i kadar ikinci bir çizgi var (şebeke hattı,
  kayıt içinde değişen devir, motor rotor arızası, gevşek dönen parça veya komşu makine olabilir; 2/T Hz'den yakın iki çizgi
  ayrılamaz, 0,25 Hz için en az 8 s gerekir); sağlam kaydın devri
  sınanandan %0,5'ten (kısa kayıtta bir frekans adımından) çok farklı.
- **Kesilmiş sinyal.** En büyük veya en küçük değerde art arda en az 3 eşit örnek varsa ekranda uyarı çıkar: sensör veya giriş
  büyük olasılıkla doymuştur, ölçüm aralığı denetlenmelidir.
- **Hata verilenler:** NaN, sabit sinyal, sıfır devir, 50 turdan kısa kayıt, geçersiz rulman geometrisi, örnekleme hızı farklı
  sağlam kayıt (yalnız TDMS'te denetlenebilir), sınanan dosyanın sağlam listesinde olması.

## Dayanaklar

- Gevşeklik azalan 1×, 2×, 3×... dizisi verir ve ½× çizgisi hiç olmayabilir: ISO 13373-3:2015 Şekil B.3 ve Tablo B.1;
  gerçek ölçüm: Brito ve ark. 2023, Şekil 5d, doi:10.1016/j.eswa.2023.120860. Bu belgenin ilk hâli yalnız ½×'e bakıyordu.
- Tam ½× sertliği turda bir değişen rotordan gelir; en sık nedenleri gevşeklik ve sürtmedir: Yu 2009, doi:10.1115/1.3155794.
  Kısmi sürtme deneyinde 1/2×, 1/3× ve 1/4× görüldü: Grissom 1985, NASA NTRS 19860020725. ½×'in iki sensör yönündeki payı 18-19
  kat farklı olabilir ve yağ kırbaçlaması 0,49×'e çıkabilir: Matsushita ve ark. 2019, s. 349-350, doi:10.1007/978-4-431-55453-0. Sürtmede
  3×-6× gövde sensöründe görünebilir, hafif sürtmede hiç görünmeyebilir: Yu 2022, Orbit, "Rub Diagnostics Based on
  Vibration Data"; Jacquet-Richardet ve ark. 2013. Yaklaşma (proximity) sensöründe 2×-4× yüzey kaçıklığından da gelir.
- Yağ girdabı 0,35-0,47× verir (Yu 2019, Texas A&M ders sunumu); Bently ve Hatch 2002, doi:10.1115/1.801frm: çoğunlukla 0,3× ile 0,5×'in
  biraz altı (s. 446), tam yağlı düz yatakta yaklaşık 0,48× (s. 476). ½× çizgisinin ±0,01 mertebelik dar aralığı bundan gelir.
  Girdap sürtmeye yol açarsa çizgi tam ½×'e kilitlenebilir (s. 486); tek spektrum ½× sürtmeyi girdaptan ayıramaz (s. 471).
- Aynı kitap tablonun temkinini destekler: tek devirdeki ölçüm "dar bir pencere"dir ve arızaların belirtileri örtüşür (s. 388); ağır
  sürtmede de yalnız 1× değişebilir (s. 474); ½× sürtmede yalnız devir kritik devrin iki katından büyükken çıkar (s. 464-465); gevşeklik
  yalnız 1×'i değiştirebilir (s. 529); çatlakta en iyi gösterge 1×'tir ve belirtileri başka arızalarla ortaktır (s. 524-533). Her yük
  durumu için ayrı kabul bölgesi ister (s. 532). Kitapta tek mertebe için genlik sınırı yok.
- İkinci cilt (Matsushita ve ark. 2019) toplam titreşim için sağlam değerin 2-3 katını alarm sayar (s. 173); tek mertebe için sayı
  vermez. 2×'in eksen kaçıklığına özgü olmadığını (s. 183, 194) ve BPFO/BPFI çizgisinin bilezik dalgalılığı, aşınma ve kötü
  montajdan da gelebileceğini (s. 103, 113) yazar. Kitaplarda çatlak veya sürtme için genlik sınırı yok.
- 1× artışı balanssızlığa özgü değildir; eğrilik, eksen kaçıklığı, boru gerilmesi ve yatak boşluğu da 1× verir: ISO 13373-3 Tablo B.1,
  Bachschmid ve ark. 2002, doi:10.1006/jsvi.2001.4116. Eksen kaçıklığı için evrensel kural yoktur: Kumar 2021,
  doi:10.21595/vp.2021.22195.
- Sağlam sınır: ISO 13373-2:2016 madde 4.2.5 ortalama + 2,5-2,8 standart sapma ve en az 4-5 spektrum önerir. Buradaki öngörü
  sınırı aynı fikrin az kayıtta daha temkinli hâlidir (5 kayıtta 4,1 standart sapma). Eşik az kayıtla belirgin oynar: Schmidt ve Gryllias 2021,
  doi:10.1016/j.ymssp.2021.107770.
- Sınır her çalışma durumu için ayrı kurulur: Toshkova ve ark. 2020, doi:10.1016/j.ymssp.2019.106417. Yük değişirken eksen
  kaçıklığı spektrumdan güvenilir okunamaz: Szewczyk 2025, doi:10.3390/s25216764.
- Rulman puanı ve %1,5 kayma payı: `tests/real_data_validation.py`; veriler CWRU ve Daga ve ark. 2019,
  doi:10.1016/j.ymssp.2018.10.010. CWRU'dan yeni kayıt eklenirse Smith ve Randall 2015'in Tablo
  6'sında hiçbir yöntemle teşhis edilemeyen kayıtlar dışarıda kalır.
- Önce kural, sonra öğrenen model: laboratuvar verisiyle (CWRU) eğitilen ağlar sahadaki pompalarda %19-30 doğruluğa düştü: Law ve
  ark. 2023, doi:10.1109/IECON51785.2023.10312154.
- ISO 20816-2 şiddet bölgeleri kullanılmaz: toplam şiddeti söyler, arızanın türünü değil; kapsamı da 40 MW üstü kara
  türbinleridir, uçak motorundan türetilenleri dışarıda bırakır.
- Okunmadı: Yu 2024 (sürtme); Bently ve Hatch 2002'nin yalnız 17-22, 24 ve 26-28. bölümleri okundu.

## Onaydan sonra değişenler (2026-12-27)

Hepsi yalnız sonuçları önceden görülmüş kayıtlarda ölçüldü.

- **CWRU'nun sağlam kayıtları 97-100, 12 değil 48 kHz.** Testlerimiz 12 kHz sayıyordu (Smith ve Randall 2015: "fs = 48 kHz"; 48 kHz
  ile dördünün de devri tutuyor, 12 kHz ile 98 ve 99 tutmuyor). Testlerin sonucu değişmiyor; geniş sayım 35/52'den 34/52'ye, bilye
  1/12'den 0/12'ye iniyor.
- **Rulman puanı.** Eski puan üç katı ayrı kaymalarla arıyordu ve iç bilezik arızasının m·1× ± n·BPFI tarağından çizgi
  topluyordu: Torino'nun görülmüş 10 iç bilezik sinyalinin yaklaşık 3'ünde dış bilezik öne geçiyordu, yani 2. ölçüt büyük
  olasılıkla tutmazdı. Ortak kaymayla 10'da 1.
- **Kayıt boyu ve sınır.** Puan kayıt uzadıkça büyür; sınır, sekmenin kullandığı boyda (en çok 10 s) ölçülmelidir. En yüksek sağlam
  puan 0,764, sınır 0,80. Testlerdeki Torino kayıtları bu yüzden 4 yerine 10 s okunur. 4 s'de yeni puanla bir karşılaştırma testi
  tutmuyor (radyal z: kurtogram bandı 3, tam bant 4), 10 s'de tutuyor (3'e 3).
- **½× çizgisi.** Eski kural 150 turda 0,48×'teki güçlü çizgiyi de ½× sanıyordu (60 denemede 60); yeni kural 0,45-0,485× ve
  0,52× için hiç yanılmadı.
- **Çakışma.** Onaylanan "o mertebe sayılmaz" ifadesi, rulman bilgisi girilince 6309'da 3×-6×'in dördünü de susturuyordu;
  sürtme ve gevşeklik (a) hiç sonuç veremezdi. Ayrıca BPFI ± 1× yan bantları 4× ve 6×'e düşüp sürtmeyi taklit edebiliyor.
- **½× sürtme satırına da yazılır** (Grissom 1985; Matsushita ve ark. 2019).

## Plan incelemesinden gelen beş değişiklik (2026-12-28'de onaylandı)

Beşi de deneme kopyasında yazıldı ve sınandı (103 kontrol, 42 elle mutasyon); depodaki kod değişmedi.

1. **Devir doğrulanmadıysa** hiçbir satır `Found` veya `No sign` yazmaz; bir sağlam kayıtta 1× yoksa mertebe satırları da `No sign`
   yazmaz. Neden: 16 CWRU dosyasına 1800 rpm girilince 8'inde 1× bulunamadı; bunlardan biri (133, dış bilezik arızası) iç bilezik
   için `Found`, üçü iki bilezik için de `No sign` verdi.
2. **En az 3 sağlam kayıt.** Onaylanan tasarım 2'yi de kabul ediyordu; 2 kayıtla bütün mertebeler 10 kat arttığında bile `No sign` çıkıyor.
3. **Atlanan çizgiler.** Puan yalnız mil katlarının yanındaki çizgilerle sınırı geçiyorsa `No sign` yerine `No verdict`. Görülmüş 76 sinyalin
   hiçbirinde sonuç değişmiyor.
4. **Metinler.** "Also" listeleri ve notlar Bently ve Hatch 2002'ye göre genişledi, çatlak satırı 1×'i de gösteriyor. Karar kuralı değişmiyor.
5. **Tutmayan ölçüt** testlerden silinmez: eşik aynı kalır, sonuç `KNOWN MISS` diye sayısıyla basılır (VMD ölçütlerindeki gibi).

## Kod denetiminden sonra değişenler (2026-12-28)

Üç denetçi kural kodunu okudu, bulguları bir karşı denetçi çürütmeye çalıştı; 5. madde, düzeltmeyi yazan ajanın uyarısıdır.
Aşağıdakiler tasarımın boşluklarıydı. Sınav kayıtlarına bakılmadı; sayılar görülmüş kayıtlardandır (CWRU 56, 14388093'ten 160, Torino'dan 20 sinyal).

1. **Devir, ölçülen parçadan.** 60 s'lik kayıtta devir 10 s'den sonra %0,5 değişince sağlam 6309 rulmanı `Found` oluyordu: puan ilk 10 s'den,
   mil katlarının yeri bütün kayıttan geliyordu. Aynı nedenle %1,1'den büyük değişimde 3 kat artmış mertebeler `No sign` çıkıyordu.
2. **Artan mertebenin kendi çizgisi olmalı.** Sentetik kayıtta yalnız gürültü 3 katına çıkınca Sürtme satırı 20 denemenin 19'unda `Check`
   verdi. Görülmüş kayıtlarda artan 311 mertebenin yalnız 1'inde çizgi yok, yani kural gerçek artışları eksiltmiyor.
3. **Başka kaynağın çizgisi.** İki kutuplu motorda (2980 rpm) 100 Hz çizgisi 2×'in 5 kat artışını gizliyor, satır `No sign` yazıyordu. CWRU'da
   332 çizginin 16'sı (çoğu 4×'in yanındaki 120 Hz), 14388093'te 895'in 11'i böyle. %0,2'lik pay, devri 60 s içinde %0,3'e kadar oynayan
   sentetik kayıtlarda (240 çizgi) hiç yanlış alarm vermedi; yalnız 3 adımla 15 verdi.
4. **İkinci çizgi uyarısı %20 yerine %5'ten başlar:** şebeke çizgisi milinkinden güçlüyse 1× sanılıyor, zayıf kalan gerçek 1× için uyarı
   çıkmıyordu. Uyarı CWRU'nun 52 arızalı kaydında 7 yerine 24, 14388093'te 0, Torino'da 1 kez çıkıyor. Satırlar değişmiyor.
5. **Genlik, aralıktaki en yüksek tepedir;** önceden aralıktaki en büyük değerdi. Aralığın hemen dışındaki güçlü bir çizginin eteği içeri
   taşınca o etek ölçülüyordu: sentetik kayıtta yalnız 2,024×'teki çizgi 3 katına çıkınca Eksen kaçıklığı `Check` verdi; sabit kalan
   çizgi de gerçek artışı gizleyebilir. CWRU'nun 312 mertebe değerinin 48'i böyle ölçülmüştü, çoğu 4,94× ve 5,94×'teki çizgilerden (öbür
   uçtaki 6203 rulmanının BPFI'si 4,95×); 14388093'te 576'nın 1'i, Torino'da 60'ın 2'si. Değişen satır: CWRU'da Sürtme 3 kayıtta `No sign`
   yerine ikisinde `Check`, birinde `No verdict`; 6. maddeden sonra üçünde de `No verdict`.
6. **Sağlam kayıtlar birbirini tutmuyorsa "artmadı" denmez.** Bir mertebenin sınırı sağlam ortalamanın 3 katını aşıyorsa ve mertebe artmamışsa
   karar verilmez. Önceden böyle bir sınırın altında kalan 5 kat artış bile `No sign` yazıyordu (sentetik kayıt, 2×'in yanında 100 Hz çizgisi).

## Bilinen sınırlar

`tests/real_data_validation.py`'nin kayıtları önbeyazlatılmış spektrumla ayrıca puanlandı (betiğin kendisi yalnız kurtogram ve tam bant
sonuçlarını yazar): 14 iç bilezik sinyalinin 11'inde iç bilezik sınırı geçti ve yüksek puanlı çıktı, 3'ünde (Torino) hiçbir
bilezik sınırı geçmedi; 4 dış bilezik kaydının hepsi doğru. Bu 18 sinyalin 5'inde öbür bilezik de sınırı geçiyor; bu yüzden ekranda ikincisi
`Check` yazar. Geniş kümeler "Görülmüş kayıtlarda ne veriyor" bölümünde.

Yapay sinyalde ölçülen ve kural eklenmeyen durumlar (üçüncü kuralın puanıyla, 2026-12-29):

- İlk 10 s içindeki tek bir vuruş (kapı, çekiç) arızayı artık kolay gizlemez: tek örneklik sıçramada 10 000 standart sapmaya, 900 Hz'te çınlayan vuruşta
  rulman darbesinin 1000 katına kadar 8 denemenin 8'i `Found` kaldı (puan 1,3-1,7); 10 000 katta hepsi `Check`. Birkaç vuruş üst üste gelince gizleyebilir:
  4 s'lik kayıtta 5 vuruş rulmanla aynı biçimde çınlayınca 30 katta puan 0,75-0,84, 100 katta 0,46-0,74.
  Beş tek örneklik sıçrama 100 katta gizlemedi (8 denemede 1,03-1,17), 10 000 katta hepsinde gizledi (0,27-0,65). İlk denenen test sinyali de böyleydi: milin
  1×'i rulman darbesinin 100 katı, sıçramalar da 1×'in 100 katı, puan 0,60. 1× çizgisi olmadan da gizlenir; neden sıçramaların boyudur. Kayıt yine de vuruşsuz
  bir aralıktan kırpılmalıdır.
- Turda bir, hep aynı biçimde vuran darbe, çizgileri mil katlarına yakın sağlam rulmanda (6309, 30 s, 100 makine, sabit devir) 1×'in 1 ve 4 katıyken
  (gürültünün 20 ve 80 katı) sınırı hiç geçmedi; 16 katında 1'i, 64 katında 4'ü geçti, hepsi `Check`. Gürültü patlaması biçimindeki darbede (1 ve 4 kat) hiçbiri.
- **Devir ilk 10 s'nin içinde değişir ve milde turda bir darbe varsa aynı sağlam rulman `Found` olabilir** (30 Hz mil, 8'er deneme, darbe 1×'in 1 ve 4 katı):
  %0,33'e kadar hiçbiri (yalnız 1 kat denendi); %0,5'te 6-8'i sınırı geçti, hepsi `Check`; %0,7'de 1-8'i, %1'de 8'i `Found`. Onda biri kadar darbede %0,5'e kadar hiçbiri.
- İki turda bir vuran sürtme zarfta (k+½)× çizgileri bırakır. Üç katından biri bunlara denk gelen rulmanlarda (3,17×, 3,83×, 4,17×, 5,83×; 20'şer
  deneme, darbe gürültünün 3, 20 ve 80 katı) hiçbir deneme sınırı geçmedi.
- Önbeyazlatma tam periyotlu her şeyi bastırır, kaymasız rulman darbesini de: darbe aralığı hiç oynamayan yapay sinyalde puan 0,2-0,4, %0,2 oynamada
  yaklaşık 1,0. Gerçek rulman kayar; kaymasız üretilmiş bir sinyalle sınama yanıltır. Hiç gürültüsü olmayan periyodik (hesaplanmış) sinyalde rulman
  satırları `No verdict` olur: "its spectrum is zero or missing around a multiple".
- Karşılaştırılan sürenin içinde yavaşça değişen devir sınanan kaydın çizgilerini yayar, tepeler alçalır ve ekranda uyarı çıkmaz. Bütün
  mertebeler 3 kat artmışken 60 s'de %0,3 değişim (1800 rpm'de 5 rpm): 1× satırı `Check`, 2×-6× satırı `No sign`; 60 s'de %0,2: iki satır da
  `Check`, ama 3×-6× artmamış görünür. 10 s'lik kayıtta %0,5'te iki satır da `Check` kalır.
- Yaklaşık 300 rpm'in altında ilk 10 s'de 50 turdan az vardır; 1× orada seçilemezse gerçek rulman arızası `Found` yerine `Check` olur;
  devir ölçülmüşse `Found` kalır (240 rpm'de denendi).
- Girilen devrin ±%2'sinde mil çizgisinden güçlü bir başka çizgi varsa 1× o sanılır; ekranda yalnız ikinci çizgi uyarısı çıkar.
  Devir ölçülmüşse rulman satırları bundan etkilenmez; mertebeler o zaman da bu yanlış devirde ölçülüp karşılaştırılır, bu yüzden öyle bir
  mertebeye düşen rulman çizgisi "shared with" diye işaretlenmez.
- Sağlam kayıtta bir mertebe aralığının en büyüğü başka kaynağın çizgisiyse sınır ona göre kurulur; o mertebenin çizgisi yabancı çizgiyi
  geçip sınırın altında kaldıysa `No sign` yazar.
- Başka kaynağın çizgisinin hemen yanında (0,02-0,03 mertebe) ve onun %2,7'sinden zayıf olan mertebe, sağlam kayıtta olduğundan yüksek
  ölçülür (Hann penceresinin yan lobu); 200 turda 0,01'den 0,03'e çıkan 2×, 2,03×'teki 1,0'lık çizginin yanında `No sign` çıktı.

## Yaklaşımlar

1. **Kural tablosu, sağlam kayıt isteğe bağlı (seçilen).** Her sonuç bir sayıya bağlıdır ve denetlenebilir.
2. **Sağlam kayıt zorunlu.** Daha güvenilir, ama kaydı olmayan kullanıcı rulmanı bile göremez.
3. **Öğrenen model.** Aynı makineden etiketli arıza kaydı ister; elde yok.

## Kapsam dışı

Yağ girdabı (sınayacak uygun gerçek kayıt yok), kafes arızası (FTF), azalan genlik (gevşek dönen parça veya sürtme 1×'i düşürebilir:
Bently ve Hatch 2002, s. 399-400), hızlanma ve yavaşlama, 1× fazının zamanla kayması (sürtmenin seyrek görülen ve yalnız ona özgü olmayan
bir izi, s. 400 ve 423; programda tur darbesi girdisi yok), birden fazla kanalı birleştirme,
olasılık yüzdesi, kalan ömür tahmini, öğrenen model, sağlam kayıtları kalıcı saklama.
Seçenek olarak duruyor: ISO 13373-3 Şekil D.2'deki rulman şiddet çizelgesi (ivme r.m.s. ve tepe, 10 Hz-10 kHz). Sağlam kayıt istemez,
ama dişli kutusu olan veya gürültülü makinede önerilmez.

## Geçme ölçütleri

**Rulman sınırı.** Ayar verisi, sonuçları daha önce görülmüş 26 kayıt: CWRU 16 dosya, Torino 0A ve 1A, 500 N sınıfı 10 dosya
(iki kanal). Sınır, ayar verisindeki sağlam kayıtların iki bilezik için en yüksek puanıdır, 0,05'e yukarı
yuvarlanır: 0,764 → 0,80. Sonra değişmez.

1. Torino 0A, öbür yükler (12 dosya, 2 kanal, 24 sinyal): en çok 1 sinyalde `Found`.
2. Torino 1A, öbür yükler (24 sinyal): en az yarısında iç bilezik `Found`; dış bilezik en çok 1 sinyalde `Found`.
3. Başka makine: pompa seti (aşağıda), 2 numaralı motor. Sensör arızalı yatağa en yakın olandır. Dış ve iç bilezik
   arızası (3 ağırlık, 3 devir, 17 durum; yarım devirde üçüncü iç bilezik arızasının titreşim kaydı arşivde yok): en az yarısında
   (9 durum) doğru bilezik `Found`. Sağlam sinyallerin en çok %5'inde `Found`.

**Sağlam kayda göre değişim.** Zenodo 14388093; her devirde (10, 20, 30, 40 Hz) sağlam 003-012 referans, 041-050
sınav. 001 ve 002 daha önce kullanıldığı için dışarıda. Dört ivmeölçer ayrı ayrı değerlendirilir.

4. Sağlam sınav kayıtlarında 1×-6× "arttı" kararlarının en çok %5'i yanlış. 30 ve 40 Hz'dekilerde (150 turdan uzun)
   gevşeklik satırı da sinyallerin en çok %5'inde `Check` verir.
5. Balanssızlık (iki disk, 041-050): 20, 30 ve 40 Hz'de dosyaların en az %90'ında, en az bir ivmeölçerde 1× "arttı". 10 Hz yalnız
   raporlanır; kuvvet devrin karesiyle büyür.
6. Eksen kaçıklığı ve rulman arızası dosyalarında hangi satırların `Check` verdiği tablo olarak raporlanır; geçme
   ölçütü yoktur.

**Günden güne oynama.** Pompa seti: Bruinsma ve ark. 2024, doi:10.1016/j.dib.2023.109987; verinin lisansı CC0.
Veri indirildi; yalnız 2 numaralı motorun sağlam kayıtları analiz edildi. Seri boyunca üç ayrı zamanda sağlam kayıt var ve arızaların çoğundan
sonra hizalama yenilenmiş. 5 ivmeölçer, 20 kHz, 12 s'lik parçalar.

- Ayar (yapıldı): yazılı kural, 2 numaralı motorun sağlam kayıtlarında ayrı zamanlar arasındaki 1×-6× genlik oranlarının %95'lik değeriydi:
  5,47, yani 5,5 kat. Bu değer kullanılamıyor: sınır hep 3 katı aşar ve 6. kural kararların %98-100'ünü siler. 1× tek başına en çok 2,9 kat
  değişti ve beş sensörde birlikte değişti; yani gürültü değil, yeniden kurulumun etkisi.
- **2,0 kat yazılı kuraldan gelmiyor.** Aynı ayar verisinde denenen dört değerden (1,3; 2,0; 3,0; 5,5) seçildi ve Burak sınavdan önce onayladı. Altı sağlam referansla 1×
  için yanlış "arttı", referanslar sınananla aynı zamandan / başka bir zamandan / öbür iki zamandan alınınca: 1,3 katta %0 / 19,2 / 8,3; 2,0
  katta %0 / 6,7 / 3,3. Karar verilemeyen pay ikisinde de aynı (%47 / 46 / 73). En az iki ayrı gün koşulu bu farktan gelir.

7. 4 numaralı motor: ilk iki sağlam zamanın bütün 12 s'lik parçaları referans, üçüncününkiler sınav. "Arttı" kararlarının en çok %5'i yanlış.
   Ölçüm çizelgesine göre 2. ve 3. zaman aynı hizalamada, art arda alınmış; yani bu ölçüt yeniden kurulumun etkisini tam sınamaz. Bu yüzden
   2. ve 3. zaman referansken 1. zamanın sonucu da raporlanır.
8. 4 numaralı motor: motor tarafına 80 g ve 120 g eklenen durumlarda en az bir ivmeölçerde 1× "arttı". Daha küçük
   ağırlıklar, eksen kaçıklığı ve 2 numaralı motorun gevşek ayağı yalnız raporlanır.

**Sökülüp yeniden kurulan düzenek.** Brito ve ark., doi:10.17632/zx8pfhdtnb.3, CC BY 4.0: sağlam, balanssızlık, eksen kaçıklığı ve
gevşeklik için 5'er deney, rastgele sırada, milden ölçülen 1238 rpm, 4 ivmeölçer, 25 kHz. Yirmi dosya indirildi, boyları ve sha256
değerleri Mendeley'dekilerle aynı; sinyaller analiz edilmedi. Yalnız makaledeki birer örnek spektrum görüldü (Şekil 5 ve 10). Mil kayışla döner: motor
4/3×'te, 3. harmoniği 4×'in yanındadır; hangi izin (a veya b) `Check` verdirdiği raporlanır. Her deneyin ilk 30 dosyası (30 s) tek kayıt sayılır. Dosyaların
kesintisiz olduğu önce zaman sinyalinden denetlenir (kuralı planda, sinyaller görülmeden yazıldı); değilse 1 s'lik genliklerin medyanı
alınır ve ½× izi sınanmaz.

9. Her sağlam deney öbür dördüyle yargılanır (5 deney, 4 sensör, 6 mertebe, 120 karar): en çok 6 karar yanlış "arttı".
10. Sağlam 5 deney referansken, 5 deneyin en az 4'ünde balanssızlık, en az 3'ünde eksen kaçıklığı, en az 3'ünde gevşeklik satırı en az
    bir ivmeölçerde `Check` verir. Sağlam deneylerin en çok 1'inde gevşeklik satırı `Check` verir.

**Takometreli kayıt.** MaFaulDa (UFRJ, 1951 kayıt, 51,2 kHz, 250 000 örnek, 6 ivme kanalı + takometre) indirildi, sınav sinyalleri analiz
edilmedi. Sitesi iki hız yazıyor (NI 9234 modülleri 51,2 kHz, kayıtlar 50 kHz). Görülmüş dokuz kayıt (30 Hz altı) 51,2'yi gösteriyor: 50 kHz ile şebeke
çizgisi 60 yerine 58,6 Hz'e düşüyor, takometre de dosya adındaki devirden %1,8-2,7 sapıyor. Karar sınavdan önce verildi. Her
devirde tek sağlam kayıt var; "arttı" sınanamaz. 30 Hz ve üstündeki 31 sağlam kayıt kullanılır:

11. Dosya adındaki devir girildiğinde bulunan devir, kayıtların en az %90'ında takometreden en çok 0,1 Hz sapar.
12. ½× izi 186 sinyalin (31 kayıt, 6 kanal) en çok 9'unda çizgi bulur.
13. Bu düzenekte BPFO 2,998×, BPFI 5,002×: iki bilezik satırı da `No verdict` verir ve nedenini yazar.

Tutmayan ölçüt gevşetilmez ve silinmez; ilgili satır `No verdict`e çevrilir, burada yazılır ve testte `KNOWN MISS` diye basılır. 4, 9, 11 veya 12
tutmazsa hangi satırın kapanacağına Burak karar verir.

**Verinin sınırı.** 14388093'te aynı koşulun 50 dosyası büyük olasılıkla art arda alınmış; günden güne oynamayı yalnız
pompa seti ve Brito seti gösterir. İkisi de indirildi. 2,0 kat sınavdan sonra değişmez.
Sürtmenin yakalandığını gösterecek uygun gerçek kayıt yok; bu satırda ekranda "untested" yazar.
Gevşekliğin (b) izi için de yok. ISAC setinde her devirde iki sağlam kayıt var, sınır çok geniş çıkar; ölçüt konmadı.

Sentetik sinyal yalnız genel kontroldür: bilinen genlikler, sınır değerleri, hatalı girdiler.

## Sonuçlar

Sınav 2026-12-28'de, `4991d0b` sürümüyle bir kez koşturuldu. Eksik kayıt ve hesaplanamayan sinyal yok. Kural ve ölçüt sonuçlardan sonra değişmedi.
"Açık": karar verilemeyen; 7, 9 ve 12'nin ölçütü bunları saymaz, sayıları bu yüzden yanlarında yazar.

| Ölçüt | İstenen | Sonuç | |
|---|---|---|---|
| 1. Torino sağlam, `Found` | ≤ 1 / 24 | 2 / 24 | **tutmadı** |
| 2. Torino iç bilezik: iç / dış `Found` | ≥ 12 / ≤ 1 | 12 / 0 (24 sinyalde) | tuttu, tam sınırda |
| 3. Pompa, arızalı bilezik | ≥ 9 / 17 | 5 / 17; %100, 75, 50 devirde 0/6, 5/6, 0/5; hiçbirinde öbür bilezik | **tutmadı** |
| 3. Pompa sağlam parçalar | ≤ %5 | 14 / 533 (%2,6) | tuttu |
| 4. Zenodo sağlam, "arttı" / gevşeklik | ≤ 48 / ≤ 4 | 17 / 960 (18 açık); 0 / 80 | tuttu |
| 5. Zenodo balanssızlık 1× | ≥ 54 / 60 | 40 / 60; 20, 30, 40 Hz'de 0, 20, 20 (20'şer dosya) | **tutmadı** |
| 7. Pompa motor 4 sağlam, "arttı" | ≤ %5 | 0 / 1800, ama 1210 açık (%67) | tuttu, zayıf kanıt |
| 8. Pompa 80 g ve 120 g, 1× | ikisi de | ikisi de | tuttu |
| 9. Brito sağlam, "arttı" | ≤ 6 / 120 | 2 / 120, ama 75 açık | tuttu, zayıf kanıt |
| 10. Brito balanssızlık / eksen kaçıklığı | ≥ 4 / ≥ 3 | 5 / 4 (5'er deneyde) | tuttu |
| 10. Brito gevşeklik / sağlamda gevşeklik | ≥ 3 / ≤ 1 | 1 / 0 (5'er deneyde) | **tutmadı** |
| 11. MaFaulDa bulunan devir | ≥ 28 / 31 | 27 / 31 | **tutmadı** |
| 12. MaFaulDa sağlamda ½× | ≤ 9 / 186 | 13 / 186 (179'unda arandı) | **tutmadı** |
| 13. MaFaulDa bilezikler `No verdict` | hepsi | 186 / 186 | tuttu |

**Yalnız raporlananlar.**

- 6 (Zenodo, 10'ar dosya; 10, 20, 30, 40 Hz). Eksen kaçıklığı dosyalarında Misalignment 0, 0, 10, 10; Rub 10, 4, 10, 0. Rulman arızası
  dosyalarında Misalignment, Unbalance ve Looseness 0; Rub 10, 10, 10, 0. Sürtme olmayan dosyaların çoğunda sürtme satırı `Check` verdi.
- 7'nin tersi (arada yeniden kurulum var): 1., 2. ve 3. sensörde 6× on beş parçanın hepsinde "arttı" (15 / 90'ar), 4. sensörde 0, 5.'de 1.
- 8 (pompa). Unbalance: motor tarafı 1-4 yok, pompa tarafı 1-3 var. Misalignment: açısal 1-5 yok, paralel ve birleşik 3-4 var. Rub: paralel ve
  birleşik 2-4'te yanlış. Gevşek ayak (iki devir): Looseness yalnız 1. sensörde; Unbalance, Misalignment ve Rub da `Check`.

**Koşu notları.** Brito'da 20 deneyin 3'ü kesintisizlik denetimini geçti; plan gereği hepsi 1 s'lik genliklerin medyanıyla yargılandı, ½× aranmadı. MaFaulDa'nın
30,72 Hz'lik kaydı 150 turun hemen altında kaldığından ½× en çok 180 sinyalde aranabilirdi. Pompa parçalarından NaN veya sabit olan atılır; atılan çıkmadı.

**Tutmayanların ölçülen nedeni** (sınavdan sonra bakıldı; kural değişmedi).

- 5: 20 Hz'de ağırlık eklenince 1× sekiz sensör-ağırlık çiftinin yedisinde azaldı (0,29-0,99 kat), birinde 1,45-1,58 kat arttı. Disklerden
  birinin on dosyasında hiçbir sensörde artış yok; yalnız artışa bakan bir kural en çok 50'ye ulaşır, 54'e değil. Var olan balanssızlığı kısmen götürmüş olabilir; bunu göstermek için faz gerekir.
- 10: gevşeklikte 1× dört sensörde de arttı, ama 2× ve 3× çoğunlukla ya artmadı ya da sağlam deneyler arasındaki oynama kararı engelledi.
  Beş deneyin beşinde Unbalance da `Check`: bu düzenekte 1× artışı gevşekliği balanssızlıktan ayırmıyor.
- 11: dört kaçağın dördü de 5. kanalda; mil çizgisinden 0,25-0,49 Hz uzaktaki daha yüksek çizgi seçildi. İki çizgi uyarısı yalnız birinde çıktı.
- 12: 13 çizginin 5'i tek kayıtta (34,2 Hz, altı kanalın beşi); orada gerçek bir ½× titreşimi olabilir. Kalan 8'i sekiz ayrı kayda dağılmış.

**Satırlara etkisi.** Yazılı kurala göre (1, 3, 5, 10) iki bilezik, Unbalance ve Looseness satırları `No verdict` olur; ölçülen sayı ve sınır yine
yazılır. Misalignment ölçütünü tuttu. 11 ve 12 için karar Burak'ta; öneri: Rub da kapanır (½× yanlış alarmı ve 6'daki yanlış `Check`ler), 11 satır
kapatmaz, kullanılan devir tabloda yazar. Bu kayıtlar artık görülmüştür: kural değişirse yeni sınav başka kayıt ister.

## İkinci kural (2026-12-28, onay 2026-12-29)

**Neden.** Sınavda iki şey görüldü. Rulman puanı iyi ayırıyor, ama 1× çizgisi zayıf makinede sonuç `Check`te kalıyor. Mertebeler ise arızanın
adını söylemiyor: aynı düzenekte gevşeklik de balanssızlık da 1×'i artırıyor. Muszynska 1995 (doi:10.1155/S1023621X95000108) aynı şeyi yazar:
radyal yük artınca 1×'in yanına 2× eklenir (s. 243, Şekil 4), sürtme ve gevşek yatak ayağı ikisi de ½×, ⅓× ve katlar verir (s. 244, 249; Şekil 6-8, 14),
bol yatağın spektrumu sürtmeninkine benzer, ayıran mil merkezinin yeri ve yörüngedir (s. 249-250, Şekil 15).

**Yaklaşımlar.** A: satır görülen belirtiyi adlandırır, olası nedenleri sıralar. B: satırlar arıza adıyla kalır, sınavda tutmayanlar hep
`No verdict` yazar. **Burak A'yı seçti:** B'de balanssızlık ve gevşeklik satırları bir şey ölçülse de boş kalır.

### Satırlar

| Satır | Kural |
|---|---|
| Bearing, outer race / inner race | Puan artık önbeyazlatılmış sinyalin bütün bandındaki kare zarf spektrumundan; sınır 0,80 yerine 0,75. Yüksek puanlı bilezik, devir doğrulanmışsa `Found`, değilse `Check`. Kalan kurallar aynı |
| Bearing, ball | Değişmez, `No verdict` |
| 1× vibration (Unbalance yerine) | 1× arttı → `Check`. "Possible causes: unbalance, looseness, misalignment, bow, rub, crack, ..." |
| 2×-6× vibration (Misalignment yerine) | 2× arttı ya da 3×-6×'in en az ikisi arttı → `Check`. "Possible causes: misalignment, looseness, unbalance, rub, bearing defect, crack, ..." |
| Looseness, Rub, Crack | Her zaman `No verdict`: "Cannot be told apart from one sensor's spectrum; needs phase or orbit". ½× çizgisi varsa ölçülen değeri yazılır, sonuç değişmez |

Örnek (sayılar uydurma):

| Finding | Result | Evidence |
|---|---|---|
| 1× vibration | Check | 1× 0.42 g (peak), healthy 0.18, limit 0.36. Possible causes: unbalance, looseness, misalignment, bow, rub, crack, ... |
| 2×-6× vibration | No sign | 2× 0.05 g (peak), healthy 0.05, limit 0.10; ... |
| Looseness | No verdict | Line at 0.500×, 9 times its surroundings; healthy machines show it too. Needs phase or orbit |

- **Önbeyazlatma.** Spektrumun her çizgisi kendi büyüklüğüne bölünür, yalnız faz kalır; geri dönülen sinyalin kare zarfının spektrumuna bugünkü
  puan uygulanır. Kaynak: Smith ve Randall 2015, 2. yöntem; ilk öneren Borghesani ve ark. 2013, doi:10.1016/j.ymssp.2012.11.001
  (künyesi doğrulandı, makalenin kendisi okunmadı). Kurtogram kendi sekmesinde değişmeden kalır.
- **Doğrulanmış devir.** Ya 1× çizgisi görülür ya da devir RPM kanalından ölçülür (VMD sekmesindeki seçim gibi). Ölçülmüş devir yalnız rulman
  satırlarında kullanılır. Elle girilen devir 1× çizgisi olmadan `Found` vermez: %3-4 yanlış girilmiş devirle sağlam 1224 denemenin 207'si sınırı geçti
  (%1-2 yanlışta 1'i).
- **Değişmeyenler.** Mertebeler için 2,0 ve 3,0 kat, en az 3 sağlam kayıt, çizgi koşulları, uyarılar.
- **Eski sınavın açık kararları.** Bu tasarım 12'nin önerisini uygular (Rub kapanır); 11 satır kapatmaz, kullanılan devir ekranda yazar.

### Görülmüş kayıtlarda ne veriyor

Bunlar ayar verisidir, kanıt sayılmaz.

| Rulman (1× koşulu aranmadan, sınır 0,75) | Bugünkü kural | Yeni puan |
|---|---|---|
| Sağlam sinyalde yanlış (CWRU, Torino, pompa) | 10 / 306 | 0 / 306 |
| Torino iç bilezik | 19 / 34 | 21 / 34 |
| Pompa, doğru bilezik | 5 / 17 | 14 / 17; kalan 3'ünde yanlış bilezik (hepsi "bpfo 1") |
| CWRU geniş küme, dış bilezik | 23 / 28 | 21 / 28 |
| CWRU geniş küme, bilye arızasına "iç bilezik" | 3 / 12 | 0 / 12 |

Pompadaki kazancın tamamı ancak devir ölçülmüşse `Found` olur; elle girilen devirle 1×'i görünmeyenler `Check` kalır.

**0,75 nereden geliyor.** Borghesani ve ark. 2013 (doi:10.1016/j.ymssp.2013.05.012, denklem 24-26, Şekil 12-18) sınırı gürültü kuramından türetir. Aynı fikir
bu puana uygulanınca %99,9'luk değer 0,44-0,47 çıkar. Sağlam gerçek kayıtlar bunu aşıyor (en yükseği 0,731): sınır 0,50 olsa sağlam 306 sinyalin 22'si,
0,60'ta 3'ü geçer. Bu yüzden sınır ölçülmüş en yüksek sağlam puandan alındı: 0,731, 0,05'e yukarı yuvarlanır.

**Brito, 420 dosyanın hepsi** (20 deney, 30 s'lik 14'er parça; her deney öbür sağlam deneylerle yargılandı, dört sensörden biri yeter):

| Durum | 1× vibration | 2×-6× vibration |
|---|---|---|
| Sağlam | 8 / 70 | 5 / 70 |
| Balanssızlık | 70 / 70 | 0 / 70 |
| Gevşeklik | 70 / 70 | 48 / 70 |
| Eksen kaçıklığı | 0 / 70 | 43 / 70 |

Burada iki satır birlikte balanssızlığı gevşeklikten kısmen ayırıyor, ama bu başka makineye taşınmıyor: Zenodo'da balanssız sinyallerin 191 / 320'si 2×-6×'i de
artırdı. O yüzden program neden seçmez, sıralar.

**Bilinen sınır.** Brito'daki 13 yanlış alarmın hepsi 1 numaralı deneyden: sağlam makinede 1×, 420 saniyelik kayıt boyunca yaklaşık iki katına çıkıyor. Sağlam kayıtlar sınanan
kayıtla aynı ısınma durumunda alınmalıdır; ekranda yazar.

**Gerileme denetimi, 2026-12-29** (`tests/diagnosis_real_data_validation.py`, ilk sınavın kayıtları ve sınırları, yeni kural). Kanıt sayılmaz.

| Ölçüt | İstenen | İlk kural | Yeni kural | |
|---|---|---|---|---|
| 1. Torino sağlam, `Found` | ≤ 1 / 24 | 2 | 0; sınır bu kayıtlardan alındı | tutuyor |
| 2. Torino iç bilezik: iç / dış `Found` | ≥ 12 / ≤ 1 | 12 / 0 | 12 / 0 (24 sinyalde) | tutuyor, tam sınırda |
| 3. Pompa, arızalı bilezik, girilen devir | ≥ 9 / 17 | 5 | 4; hiçbirinde öbür bilezik | **tutmuyor** |
| 3. Aynısı, devir ölçülmüş sayılırsa | yalnız rapor | | 14; 3'ünde öbür bilezik | |
| 3. Pompa sağlam parçalar | ≤ %5 | 14 / 533 | 0 / 533 | tutuyor |
| 4. Zenodo sağlam, "arttı" | ≤ 48 / 960 | 17 | 17 (18 açık) | tutuyor |
| 5. Zenodo balanssızlık 1× | ≥ 54 / 60 | 40 | 40 | **tutmuyor** |
| 7. Pompa motor 4 sağlam, "arttı" | ≤ %5 | 0 / 1800 | 0 / 1800 (1210 açık) | tutuyor, zayıf kanıt |
| 8. Pompa 80 g ve 120 g, 1× | ikisi de | ikisi de | ikisi de | tutuyor |
| 11. MaFaulDa bulunan devir | ≥ 28 / 31 | 27 | 27 | **tutmuyor** |
| 12. MaFaulDa sağlamda ½× | ≤ 9 / 186 | 13 | 13; artık hiçbir satır kullanmıyor | **tutmuyor** |
| 13. MaFaulDa bilezikler `No verdict` | hepsi | 186 / 186 | 186 / 186 | tutuyor |

4'ün gevşeklik yarısı ile 10'un gevşeklik ölçütü hesaplanmaz, çünkü satır hep `No verdict`. 9 ve 10'un kalanının yerini yukarıdaki 420 dosyalık Brito tablosu aldı.
Yalnız raporlanan 6 (Zenodo, 10'ar dosya; 10, 20, 30, 40 Hz): eksen kaçıklığı dosyalarında 2×-6× 10, 4, 10, 10; rulman arızası dosyalarında 10, 10, 10, 0; 1× hiçbirinde. Yani
2×-6× satırı rulman arızasında da `Check` verir; "bearing defect" bu yüzden olası nedenler arasındadır.

### Yeni sınavın ölçütleri

Aşağıdaki kayıtların sinyallerine bakılmadan yazıldı. Bir kez koşturulur.

**Paderborn** (Lessmeier ve ark. 2016, CC BY-NC 4.0, doi:10.5281/zenodo.15845309): 6203 rulmanı, 64 kHz, tek ivme kanalı, ölçülmüş devir. Her
rulman için 4 koşul × 20 kayıt = 80 kayıt. İki bileziği de arızalı üç rulman (KB) dışarıda.

14. Sağlam 6 rulman: 480 kaydın en çok 24'ünde (%5) bir bilezik `Found`.
15. Arızalı 22 rulman (11 dış, 11 iç): en az 11'inde kayıtların yarısından çoğu doğru bileziği `Found` verir.
16. Aynı 22 rulmanın en çok 2'sinde kayıtların yarısından çoğu yanlış bileziği `Found` verir.

**MaFaulDa** (arızalı klasörlere hiç bakılmadı): referans, devri en yakın 6 sağlam kayıt; altı kanaldan biri yeter.

17. Balanssızlık 20, 25, 30, 35 g: 188 kaydın en az 151'inde (%80) 1× satırı `Check`. 6, 10 ve 15 g yalnız raporlanır.
18. Eksen kaçıklığı, yatay 2,0 mm ve dikey 1,90 mm: 99 kaydın en az 50'sinde 2×-6× satırı `Check`. Daha küçükleri yalnız raporlanır.
19. Önceki sınavda kullanılmayan 18 sağlam kayıt: iki satırın her biri en çok 2'sinde `Check`. Dokuzunun yalnız şebeke çizgisine ve takometresine bakılmıştı.

Okunamayan veya yargılanamayan kayıt ölçütün aleyhine sayılır (sağlamda yanlış alarm, arızalıda bulunamadı).
md5'i doğru olan bir arşivi açma programı açamazsa bu kural hakkında bir şey söylemez: Paderborn yargılanmadan durur (`NOT RUN`). Bütün arşivler ilk
kayıttan önce bir kez açılıp denenir.
Karar verilemeyenlerin sayısı 17, 18 ve 19'un yanına yazılır. Bruinsma, CWRU, Torino, Zenodo ve Brito kayıtları yeni kuralla yeniden koşturulur, ama yalnız
gerileme denetimi olarak; Brito'da 30 yerine 420 dosyanın hepsi kullanılır. Yeni sınavın testi: `tests/diagnosis_second_exam.py`. TRMOTOR'un sağlam kayıtları gelirse ayrı ölçüt yazılır.
14, 15 veya 16 tutmazsa iki bilezik, 17 tutmazsa 1×, 18 tutmazsa 2×-6× satırı `No verdict` olur; 19 tutmazsa yanlış alarm veren satır kapanır.

### Yeni sınavın sonuçları (2026-12-29)

`tests/diagnosis_second_exam.py`, `8c229ae`, bir kez koşturuldu. Bütün kayıtlar okundu ve yargılandı; sonuçsuz kayıt yok. Paderborn ve MaFaulDa artık görülmüş
veridir, yeni bir kuralın kanıtı olamaz.

| Ölçüt | İstenen | Çıkan | |
|---|---|---|---|
| 14. Paderborn sağlam, bir bilezik `Found` | ≤ 24 / 480 | 0 / 480 | tuttu |
| 15. Arızalı rulmanda doğru bilezik `Found` | ≥ 11 / 22 rulman | 4 / 22 (KA01, KA04, KA16, KI01) | **tutmadı** |
| 16. Arızalı rulmanda yanlış bilezik `Found` | ≤ 2 / 22 rulman | 0 / 22 (1760 kaydın hiçbirinde) | tuttu |
| 17. MaFaulDa balanssızlık 20-35 g, 1× `Check` | ≥ 151 / 188 | 188 / 188 | tuttu |
| 18. Eksen kaçıklığı 2,0 ve 1,90 mm, 2×-6× `Check` | ≥ 50 / 99 | 56 / 99 (yatay 22 / 49, dikey 34 / 50); 43 karar verilemedi | tuttu, az farkla |
| 19. Sağlam 18 kayıt, 1× `Check` | ≤ 2 | 1; 17 karar verilemedi | tuttu, zayıf kanıt |
| 19. Sağlam 18 kayıt, 2×-6× `Check` | ≤ 2 | 0; 18 karar verilemedi | tuttu, zayıf kanıt |

- **15.** Doğru bilezik kayıt olarak 354 / 1760'ta `Found`: KI18 33, KA06 14, KA07 11, KI04 5, KI21 4 kayıtla yarının altında kaldı, 13 rulman hiç bulunamadı. Kural
  bilezik karıştırmadı, arızayı kaçırdı; kaçırılanların çoğunda "No sign" yazıyor, bu yanıltıcıdır.
- **Neden kaçırıldı** (sınavdan sonra bakıldı, her rulmanın 80 kaydından 20'si; ayar verisidir): önbeyazlatma bu rulmanların arıza çizgisini de zayıflatıyor. Aynı
  puan, aynı 0,75 sınırıyla önbeyazlatılmamış sinyalin zarf spektrumunda 12 / 22 rulmanda doğru bileziği buluyor, yanlış bilezikte çoğunluk yok, sağlam 120 kaydın
  4'ü sınırı geçiyor. Bu bir sonuç değil, denenecek bir fikirdir: başka, görülmemiş kayıt ister.
- **17 ve 18 arızanın adını söylemiyor.** Aynı 188 balanssızlık kaydının 186'sında 2×-6× de, 99 eksen kaçıklığı kaydının 44'ünde 1× de `Check`. Satırların arıza
  yerine belirtiyi adlandırması bu yüzden gerekli.
- **19.** MaFaulDa'da sağlam kayıtların hızları farklı olduğundan sınır geniş kalıyor ve neredeyse hiçbir sağlam kayda "No sign" denemiyor. Yanlış alarm yok, ama sağlam
  makineyi tanıdığı da gösterilmedi.

Yukarıdaki kapatma kuralına göre 15 tutmadığı için iki bilezik satırı `No verdict` olur. Bu, koda henüz uygulanmadı; program teşhis kurallarını henüz kullanmıyor.

## Üçüncü kural (onay 2026-12-29)

**Karar (Burak, 2026-12-29).** Program bir arıza gördüğünde söyler; görmediğinde "sorun yok" demez, kullanıcıya neyi kontrol edeceğini söyler. Ölçüt 15
tutmamış sayılmaya devam eder. Sınavdan önce yazılan "15 tutmazsa iki bilezik kapanır" kuralı bu kararla gevşetildi: 14 ve 16 tuttuğu, yani `Found`
dediğinde yanılmadığı için bilezik satırları açık kalır, yalnız "No sign" yazmaz.

### Satırlar ne der

| Satır | Bir şey görülünce | Görülmeyince ya da karar verilemeyince |
|---|---|---|
| Bearing, outer / inner race | `Found` ya da `Check`, bugünkü gibi | `No verdict`: "No defect line seen; this does not clear the bearing. Check: noise, bearing temperature, the trend against earlier recordings" |
| Bearing, ball | yok | `No verdict`: aynı kontrol cümlesi |
| 1× vibration, 2×-6× vibration | `Check` ve olası nedenler, bugünkü gibi | `No sign` kalır: ölçülen genliğin artmadığını söyler, arızayı değil |
| Looseness | yok | `No verdict`: "Check: bolts and foot; amplitude and phase on both sides of each joint" |
| Rub | yok | `No verdict`: "Check: 1× phase over time at constant speed, run-up against run-down, orbit" |
| Crack | yok | `No verdict`: "Check: 1× and 2× amplitude and phase over weeks at the same speed and load, run-down against an earlier run-down" |

Bugün `Found` yalnız bileziklerde olabilir. Çatlak, sürtme ve gevşeklik tek ivmeölçerin tek kaydından adlandırılamaz; bu bir ayar değil, ölçüm sorunudur. Kaynaklar:

- Ses, sıcaklık ve önceki ölçüme göre değişim: ISO 13373-3:2015, Çizelge A.1, adım 4-5.
- Gevşeklik: ISO 13373-3:2015 arıza çizelgesi; Bently ve Hatch 2002 s. 464-465, 529.
- Sürtme: Bently ve Hatch 2002 s. 464-469. 1× vektörü sabit hızda yavaşça döner; tam ½× ancak faz işaretli yörüngeyle gösterilir.
- Çatlak: Bently ve Hatch 2002 s. 524-530. 1×'in genliği ve fazı baş belirtidir; 2× çoğu zaman çalışma hızında görünmez, tek başına kullanılmaz.

### Rulman puanı: zarfın logaritması

Önbeyazlatılmış sinyalin kare zarfı yerine **kare zarfın logaritmasının** spektrumu alınır; puanın kalanı değişmez. Sınır 0,75 yerine **0,70**.
Dayanak: Borghesani ve Antoni 2017 (doi:10.1016/j.ymssp.2016.12.033) ve Borghesani ve Shahriar 2016 (doi:10.1016/j.ymssp.2015.08.014); ikisinin künyesi doğrulandı,
kendileri okunmadı. Okunan: Antoni ve Borghesani 2019 (doi:10.1016/j.ymssp.2018.05.012). Logaritma, arızadan gelmeyen tek tük sert darbeleri bastırır. Bedeli: düzgün
gürültüde 1-3,5 dB daha az duyarlıdır.

Görülmüş kayıtlarda (29 yöntem denendi, en iyisi seçildi: **bu bir kanıt değildir**, görülmemiş kayıtta daha düşük çıkması beklenir):

| | İkinci kural (kare, 0,75) | Üçüncü kural (log, 0,70) |
|---|---|---|
| Paderborn, kayıtlarının yarısından çoğunda bulunan rulman | 4 / 22 | 12 / 22 |
| Paderborn, doğru bilezik (kayıt) | 354 / 1760 | 863 / 1760 |
| CWRU geniş küme, iç ve dış bilezik | 33 / 40 | 36 / 40 |
| Torino iç bilezik | 21 / 34 | **17 / 34** |
| Pompa, doğru / yanlış bilezik | 215 / 33 (272'de) | 234 / 38 |
| Sağlam sinyalde yanlış alarm | 0 / 786 | 0 / 786 |

- 0,70, görülmüş sağlam kayıtların en yüksek puanından alındı: 0,690, Paderborn K006, N15_M07_F04, 6. tekrar, dış bilezik; 0,05'e yukarı yuvarlandı.
  CWRU ve Torino'nun en yükseği 0,682, aynı sınırı verir. 0,65'te 5 yanlış alarm çıkıyor. K004'ün iki kaydında iç bilezik puanı 0,72'dir, ama çizgisi mil
  katından ayrılamadığı için program zaten karar vermez.
- Pompadaki 38 yanlışın hepsi "bearing bpfo 1" kayıtlarından; etiketin mi yanlış, arızanın mı karışık olduğu bilinmiyor.
- Bulunan çizgiler gerçekten arıza çizgisi: 13 rulmanın her birinde kayma bütün kayıtlarda aynı yerde (%-0,98 ile %+0,96 arasında), üç katın üçü de yüksek, öbür
  bilezik hiçbir kayıtta sınırı geçmiyor. 6203'ün 5×'e yakın iç bilezik çizgisi (4,95×) mil çizgisiyle karışmıyor; `line_score` mil katlarının ±%1'ini zaten atlıyor.
- Dokuz rulman (KA15, KA22, KA30, KI03, KI05, KI07, KI08, KI14, KI17) hiçbir yöntemde görünmüyor; başka çalışmalar da çoğunda çizgi bulamıyor
  (doi:10.5281/zenodo.24003347). Paderborn'da daha fazla ayar yapılmaz.
- Kayıt boyu: 4 s'de 12 / 22, 2 s'de 8 / 22, 1 s'de 0 / 22. Devir %3 yanlışsa sonuç güvenilmez.

### Gerileme denetimi (2026-12-29)

`tests/diagnosis_real_data_validation.py` ve `tests/diagnosis_second_exam.py`, üçüncü kuralın koduyla, ölçütler ve sınırları değişmeden. Kayıtların hepsi görülmüştür;
kanıt sayılmaz. Yalnız rulman puanına bağlı satırlar değişti: 4, 5, 7, 8, 11, 12, 13 ve Brito tablosu ikinci kuraldakiyle aynı.

| Ölçüt | İstenen | İkinci kural | Üçüncü kural | |
|---|---|---|---|---|
| 1. Torino sağlam, `Found` | ≤ 1 / 24 | 0 | 0; en yüksek puan 0,682; sınır seçilirken bu kayıtlar da görülmüştü | tutuyor |
| 2. Torino iç bilezik: iç / dış `Found` | ≥ 12 / ≤ 1 | 12 / 0 | **10** / 0 (24 sinyalde) | **tutmuyor** |
| 3. Pompa, arızalı bilezik, girilen devir | ≥ 9 / 17 | 4 | 5; hiçbirinde öbür bilezik | **tutmuyor** |
| 3. Aynısı, devir ölçülmüş sayılırsa | yalnız rapor | 14; 3'ünde öbür bilezik | 14; 3'ünde öbür bilezik ("bpfo 1") | |
| 3. Pompa sağlam parçalar | ≤ %5 | 0 / 533 | 0 / 533 | tutuyor |
| 14. Paderborn sağlam | ≤ 24 / 480 | 0 | 0 | tutuyor |
| 15. Paderborn doğru bilezik | ≥ 11 / 22 rulman | 4 (354 kayıt) | 12 (863 / 1760 kayıt) | görülmüş veri; sınavda tutmadı |
| 16. Paderborn yanlış bilezik | ≤ 2 / 22 rulman | 0 | 0 | tutuyor |
| 17-19. MaFaulDa | | 188 / 188; 56 / 99; 1 ve 0 / 18 | aynı | tutuyor |

- **2 neden tutmuyor.** Yukarıdaki 17 / 34, ayar verisindeki 10 sinyali de sayar: onlarda 7, ölçütün saydığı 24 sinyalde 10. İkinci kuralda 21, 9 + 12 idi. Geçme
  sınırı değiştirilmedi ve `KNOWN MISS` diye işaretlenmedi: test bu ölçütte kalır, betik hata koduyla biter. Ne yapılacağına Burak karar verir.

### Torino ölçütü için düzeltme (2026-12-30)

**Neden kaçırılıyor.** Ölçütün 24 sinyalinden 10'u bulunuyor. Kaçan 14 sinyal üç ayrı nedene ayrılıyor:

- **Yüksüz çalışan 10 sinyal** (`_000_`): zarf spektrumunda iç bilezik çizgisi yok, puan 0,37-0,47; sağlam kayıtlar da bu aralıkta. Titreşim yüklü olanın 4-10'da biri.
- **300 Hz, 898 mV'luk 2 sinyal** (puan 0,68 ve 0,70): devir 10 s içinde %0,18 artıyor. Çizgi bu yüzden onlarca frekans adımına yayılıyor, tepesi düşüyor.
- **400 Hz, 702 mV'luk 2 sinyal** (0,44 ve 0,40): çizgi keskin ama hesaplanan yerin %1,9 üstünde; kural ±%1,5 içinde arıyor.

**Denenecek iki değişiklik**, ayrı ayrı: (A) devrin yavaş kayması 1× çizgisinin fazından ölçülür ve zarfın logaritması eşit mil açısına çevrilir; (B) kayma payı %1,5
yerine %2 olur.

**Geçme koşulları** (öbür kayıtların sonucu görülmeden yazıldı). Bir değişiklik ancak hepsini tutarsa kalır:

- Torino: iç bilezik ≥ 12 / 24, dış bilezik ≤ 1.
- Görülmüş hiçbir sağlam sinyal 0,70'i geçmez; sınır yükseltilmez, düşürülmez.
- Doğru bulunanlar azalmaz: CWRU 36 / 40, Paderborn 12 / 22 rulman ve 863 kayıt, pompa 14 / 17. Yanlış bilezik artmaz.
- UORED ölçütleri (20-24) değişmez. Torino artık ayar verisidir: burada tutması kanıt değildir.

**İlk deneme: ikisi de kaldı.** A Torino'yu 12'ye çıkardı ama Paderborn'da doğru bulunan kayıt 863'ten 818'e indi; B Torino'da tek başına yetmedi,
Paderborn'da 862 verdi. A'nın Paderborn'da ölçtüğü kaymalar %11'e varıyor: 1× çizgisi zayıfken fazdaki gürültü kayma sanılıyor.

**İkinci deneme (A2, sonucu görülmeden yazıldı).** Kayma ancak fazdaki eğilme, eğrinin çevresindeki dağılımın (etkin değer) en az 3 katıysa düzeltilir; yoksa
zarf olduğu gibi kalır. 3 değeri taranmadı. Paderborn'da devir ölçülüdür ve kural orada 1× çizgisine bakmaz, yani A2 oraya hiç uygulanmaz; yine de koşul orada
da 1× çizgisinden ölçerek sınanır, çünkü devri ölçülmemiş zayıf çizgili bir kayıt böyle görünür.

**A2 de kaldı.** 1× çizgisi olan 706 Paderborn kaydında doğru bulunan 291'den 262'ye indi. Deney düzeneğinin ölçtüğü kaymanın ortancası %0,03; "güvenilir" sayılan
kestirimlerinki %0,76, yani kestirim orada milin kaymasını ölçmüyor. Fazın düzgün eğilmesi tek başına güvence değil.

**Üçüncü ve son deneme (A3, Paderborn sonucu görülmeden yazıldı).** Mil kayıyorsa bütün katları aynı yüzdeyle kayar. Kayma 1×, 2× ve 3×'ten ayrı ayrı ölçülür;
ancak üçü de ortalamalarının %10'u içindeyse düzeltilir. Torino'da (ayar verisi) kayan kayıtlarda bu üçü birbirini %1-2 içinde tutuyor; %10 taranmadı. Koşul:
706 kayıtta 291 azalmaz, sağlamlarda 0,70 aşılmaz. Bu da kalırsa kural değişmez ve ölçüt "bilinen eksik" olarak durur.

**A3 bir kayıtla kaldı; kural değişmedi.** Aynı kayıtlarda, sınır 0,70:

| Görülmüş set | Şimdiki kural | A3 | Koşul |
|---|---|---|---|
| Torino, iç bilezik / dış bilezik (24 sinyal) | 10 / 0 | 12 / 0 | tuttu |
| CWRU geniş (40 bilezik arızalı kayıt), doğru | 36 | 36 | tuttu |
| Pompa, zarfı puanlanan 272 arızalı parça, doğru / yanlış | 234 / 38 | 234 / 38 | tuttu |
| Paderborn, devri 1× çizgisinden ölçülen 706 kayıt, doğru | 291 | **290** | **tutmadı** |
| Sağlamda yanlış `Found` | 0 | 0 | tuttu |

- Kazanılan 2 sinyal tek ölçümün iki kanalıdır (`C1A_300_898_2`; puan 0,68 → 0,83 ve 0,70 → 0,92). Ölçüt dışındaki 500 N sınıfında da
  1 sinyal kazanılıyor (`C1A_300_502_2`, 2. kanal; 0,67 → 0,74).
- Kaybedilen kayıt Paderborn `N15_M01_F10_KI16_1`: düzeneğin ölçtüğü kayma %0,17, 1×-3× çizgilerinden kestirilen %0,56; puan 0,73'ten 0,66'ya indi.
- Koşul sonuç görülmeden yazıldığı için sonradan gevşetilmedi. İki ölçümden gelen kazanç da kuralı büyütmeye yetecek kanıt değil. 2. ölçüt "bilinen
  eksik" olarak 10 / 24'te durur.

**Kullanıcı için anlamı.** Yüksüz çalışan rulmanda arıza bulunmayabilir. Devir ölçüm boyunca kayıyorsa ya da çizgi hesaplanan yerden %1,5'ten fazla uzaksa
arıza kaçabilir. `No verdict` "sağlam" demek değildir; yardıma böyle yazılır.

### Üçüncü sınavın ölçütleri

Aşağıdaki kayıtların sinyallerine bakılmadan yazıldı; bir kez koşturulur. Sayım kayda değil **rulmana** göredir.

**UORED-VAFCLS** (Ottawa, sabit hız; CC BY 4.0, doi:10.17632/y2px5tg92h): 20 rulman (6203), 42 kHz, 10 s, ölçülmüş devir. Arızalar kesilmedi, çalışırken
büyüdü. Her rulmanın sağlam (`H_n_0`), başlangıç (`_1`) ve ilerlemiş (`_2`) kaydı var. 5'er iç bilezik, dış bilezik, bilye ve kafes.

20. Sağlam 20 rulman: en çok 1'inde bir bilezik `Found`.
21. İlerlemiş bilezik arızalı 10 rulman: en az 5'inde doğru bilezik `Found`.
22. Aynı 10 rulman: en çok 1'inde yanlış bilezik `Found`.
23. İlerlemiş bilye ve kafes arızalı 10 rulman: en çok 2'sinde bir bilezik `Found`.
24. Yalnız rapor: başlangıç kayıtları; aynı kayıtlarda ikinci kuralın puanı (kare, 0,75).

Okunamayan kayıt ölçütün aleyhine sayılır. 20, 22 veya 23 tutmazsa bilezik satırları `Found` demez, en çok `Check` der. 21 tutmazsa satır açık kalır ve kaçırma
oranı yardımda yazar. Log puanı 21'de ikinci kuralınkinden az rulman bulursa ikinci kuralın puanına dönülür. 0 yanlış alarm bile 20 rulmanda gerçek oranın %14'e kadar
olabileceği anlamına gelir (%95 güven).

**Sınavdan hemen önce görülenler (2026-12-30; titreşim sütunu açılmadı).** 60 dosyanın özeti yayımlananla aynı. Devir sütununda kayıt başına tek sayı var; aynı
sayı bir rulmanın birkaç kaydında tekrarlanıyor (rulman 1'in üç kaydında 1819), yani her kayıtta yeniden ölçülmemiş olabilir. `O_7_2`'de 2190 yazıyor, aynı rulmanın öbür
kayıtlarında 1880, anma devri 1750. Ölçütler ve "ölçülmüş devir" kararı değişmedi. Aynı sayının "girilmiş devir" sayıldığı sonuç da yalnız rapor olarak yazılır.
Test: `tests/diagnosis_third_exam.py`.

### Üçüncü sınavın sonucu (2026-12-30, bir kez koşturuldu, commit `69cb0fa`)

| Ölçüt | Sınır | Sonuç | |
|---|---|---|---|
| 20. Sağlam rulmanda bir bilezik `Found` | ≤ 1 / 20 | **8 / 20** | **tutmadı** |
| 21. İlerlemiş arızada doğru bilezik | ≥ 5 / 10 | 8 / 10 | sayıca tuttu, aşağıya bakın |
| 22. Aynı 10 rulmanda yanlış bilezik | ≤ 1 / 10 | 1 / 10 | tuttu |
| 23. Bilye ve kafes arızasında bir bilezik | ≤ 2 / 10 | 0 / 10 | tuttu |
| 21. İkinci kuraldan az değil | ≥ 8 | 8 | tuttu |

24, yalnız rapor. Başlangıç kayıtları: doğru 7 / 10, yanlış 0 / 10. İkinci kural: sağlamda 6 / 20, öbürleri aynı. Devir "girilmiş" sayılırsa: sağlamda 8 / 20, doğru
2 / 10, yanlış 2 / 10.

**Uygulanan sonuç.** Önceden yazıldığı gibi bilezik satırları artık `Found` demez, en çok `Check` der; kanıt cümlesine "Healthy bearings can show it too" eklendi.
Eski sınavların testleri aynı koşulu `names_race` ile saymayı sürdürür, eşikleri değişmedi.

**Sınavdan sonra bakılanlar** (ölçütü değiştirmez):

- **Devir sütunu yanlış.** Titreşimdeki 1× çizgisi kayıtların çoğunda 1768-1785 rpm; sütunda 1700-2190 yazıyor. `O_7` ve `O_8` bu yüzden aranan yerde değildi.
- **21'deki 5 iç bilezik kanıt sayılmaz.** Bulunan çizgiler milin tam 5, 10 ve 15 katında (BPFI 4,95×). Kural mil katlarını dışarıda bırakır, ama devir %1 yanlış olunca
  bırakamadı. Kesin sayılabilecek olanlar 3 dış bilezik (`O_6`, `O_9`, `O_10`; puan 1,9-2,0).
- **Sağlam rulmanlardaki çizgiler gerçek bilezik çizgisi.** Dış ≈ 3,09× ve iç ≈ 4,91×; toplamları 8, bilye sayısı. Sağlamda puan 1,11'e çıkıyor, `I_2_2`'de arıza 0,84.
  Yani sorun sınırın yeri değil: bilezik çizgisinin varlığı tek başına arıza demek değildir. Aynı makinenin sağlam kaydıyla karşılaştırma gerekir.
- Çizgiler hesaplanan yerin %2,05 üstüne kadar çıkıyor (`O_6_2`); kayma payı %1,5.

Bu kayıtlar artık görülmüş veridir; yeni bir kural için sınav olamaz.

## Dördüncü kural: Faz 3 eklemeleri (2027-01-01)

Yol haritasının Faz 3 maddeleri. Burak "Faz 3 başlasın" dedi; aşağıdaki ayrıntılar benim kararım, faz sonunda onaya sunulur. Ölçütler
kurallar kodlanmadan ve sonuçlar görülmeden yazıldı.

### Ekranda ne değişir

Tablo 9 satır olur: `2×-6× vibration`'dan sonra **`Overall level`** gelir. `No sign` artık üç satırda yazabilir (iki mertebe satırı ve bu).

| Durum | Sonuç | Yazı |
|---|---|---|
| Toplam titreşim sınırın üstünde | `Check` | `RMS 2.31 times the healthy mean, limit 2.00 times. No fault is named: compare the spectrum with a healthy recording to see where it rose` |
| Sınırın altında | `No sign` | `RMS 1.05 times the healthy mean, limit 2.00 times. A fault can be present without a higher overall level` |
| Sağlam kayıtlar birbirinden çok farklı (sınır > 3 kat) ve artış yok | `No verdict` | `RMS 1.52 times the healthy mean, limit 3.40 times (healthy records differ too much)` |
| 1-2 sağlam kayıt | `No verdict` | `RMS 1.90 times healthy. Needs 3 or more healthy recordings` |
| Sağlam kayıt yok | `No verdict` | `Needs healthy recordings` |
| Sınırın altında, ama sınanan ya da bir sağlam kayıtta 1× çizgisi bulunamadı | `No verdict` | `RMS 1.00 times the healthy mean, limit 2.18 times. No clear 1× line in the tested signal` |

- **Toplam titreşim**, sinyalin ortalaması çıkarıldıktan sonraki RMS değeridir; mertebe genlikleriyle aynı ortak sürede ölçülür. Sınır, mertebelerdeki
  `healthy_limit`'tir: sağlam kayıtların geometrik ortalamasının 2 katı ile %99'luk kestirim sınırının büyüğü. Matsushita ve ark. 2019 (s. 173) toplam
  titreşimde sağlam değerin 2-3 katını alarm sayar. Değer yalnız oran olarak yazılır: satır genlik tanımı seçiminden (peak, RMS, p-p) etkilenmez.
- **Rulman puanı, sağlam kayıtlarınkiyle yan yana.** Rulman bilgisi ve sağlam kayıt varsa her bilezik satırına sağlam kayıtların puan aralığı eklenir:
  `BPFO 107.3 Hz: score 1.12, limit 0.70, healthy recordings 0.31 to 0.52`. Karar değişmez; okuyan karşılaştırır. Üçüncü sınavda sağlam 20 rulmanın
  8'i sınırı geçmişti: çizginin varlığı tek başına arıza değildir. Puan kayıt uzadıkça büyüdüğü için sağlam kayıtlar, sınanan kaydın puanlanan
  süresi kadar (en çok ilk 10 s) puanlanır; bundan kısa sağlam kayıt aralığa girmez ve not düşülür:
  `2: b: shorter than the scored 10 s, its bearing score is not shown`. Devir ölçülmüşse sağlam kayıtlar da o devirle puanlanır; devri farklı
  sağlam kayıtta puan düşük çıkar ve bunu `... runs at ... rpm, the tested signal at ... rpm` notu haber verir.
- **Verilen devir ile bulunan 1× çizgisi.** İkisi %0,5'ten ve bir frekans adımından fazla ayrıysa not düşülür:
  `1× line at 60900 rpm, 1.5 % above the measured 60000 rpm: the orders are read from the line, the bearing lines from the measured speed`
  (girilen devirde: `... above the entered 60000 rpm: the orders are read from the line`). Başlık ölçülen devirde de ikisini yazar:
  `60900 rpm (found, measured 60000)`. Hangisinin mil devri olduğuna program karar vermez.
- **3×-6×'te tek başına yükselen mertebe.** Bugün satır `No sign` diyor. Artık `No verdict`: `5× alone is above its limit: one order of 3×-6× is not
  counted as a sign. Check: the spectrum at 5× against a healthy recording`. `Check` olmaz: iki mertebe koşulu sağlam kayıtlardaki yanlış alarmı tutan kuraldır.
- **Sabit sinyal.** Bir kayıtta (sınanan ya da sağlam) birbirine eşit örnekler milin bir turundan uzun sürüyorsa hata verilir:
  `tested signal: constant from 12.3 s to 20 s, counted from the start of the analysed part; crop the record`. Süre, kırpma açıksa kırpma
  aralığının başından sayılır. Dönen bir makinenin titreşimi bir tur boyunca sabit kalamaz; sabit bölüm genlikleri sulandırır. Tam bir tur
  süren eşitlik (ve kaba çözünürlükte rastlantı olabilecek 4 eşit örnek) hata değildir. İlk 10 s'ye bakan eski denetim bunun özel durumuydu ve kalkar.

### Geçme ölçütleri

Toplam titreşim satırı (Zenodo görülmüş veri; pompa ve Brito'da toplam titreşim daha önce hesaplanmadı):

21. Zenodo, sağlam 041-050, referans 003-012 (4 devir, 4 sensör, 160 sinyal): `Overall level` en çok 8 sinyalde `Check` (%5).
22. Zenodo, arızalı 041-050 (eksen kaçıklığı, iki balanssızlık, rulman; 640 sinyal): toplam titreşimi sağlam geometrik ortalamanın en az 2 katı
    olan sinyallerin en çok %10'unda tabloda hiç `Check` yok (kural öncesi: 285'te 187, %66).
23. Pompa, 4 numaralı motor, 7. ölçütün düzeni (ilk iki sağlam zaman referans, üçüncü sınav): `Overall level` parçaların en çok %5'inde `Check`.
    Yalnız raporlanan: 2. ve 3. zaman referansken 1. zaman (yeniden kurulumun etkisi).
24. Brito, 9. ölçütün düzeni (her sağlam deney öbür dördüyle, 4 sensör, 20 karar): en çok 1 `Check`.

Tutmayan ölçütte sınır sonradan ayarlanmaz; satır o veriyle birlikte "bilinen kaçak" olarak yazılır ve Burak'a sunulur.

Verilen devir ve bulunan 1× (açılmamış iki kayıt: Safran uçak motoru "Surveillance 8" ve "CMMNO 2014" rüzgâr türbini; kodlayıcı hızı referans).
Pencereler yalnız kodlayıcı hızına bakılarak seçildi, titreşim sinyalleri açılmadan: Surveillance 8'de art arda 2 s'lik, CMMNO'da 5 s'lik pencereler;
pencere içinde hızın %1 ve %99'luk değerleri arası Surveillance 8'de en çok %0,5, CMMNO'da en çok %1 (rüzgâr türbininde hız daha çok oynuyor).
Bu koşulu 78 ve 28 pencere sağlıyor. Her pencere, kodlayıcı ortalaması ölçülmüş devir olarak verilip yargılanır.

25. 1× çizgisi bulunan pencerelerin en az %90'ında çizgi kodlayıcı hızıyla uyuşur (uyuşmazlık notu çıkmaz). Çizgi bulunan pencere 10'dan azsa o kayıt
    yalnız raporlanır. Çizgi bulunamayan pencere sayısı raporlanır, ölçüt değildir: o sensörde 1× olmayabilir ve tablo bunu zaten yazar.
26. Aynı pencerelere kodlayıcı hızının 1,015 katı verilince (%1,5 yanlış "ölçülmüş" devir), 25'te çizgisi bulunan pencerelerin en az %90'ında tablo
    bunu söyler: uyuşmazlık notu ya da `no clear 1× line` notu.

Sabit sinyal ve öbür üç değişiklik: görülmüş bütün gerçek kayıtlarda eski ölçütlerin sayıları değişmez (hiçbir gerçek kayıt sabit sinyal hatasına
takılmaz; takılırsa kayıt adıyla raporlanır). Gerçek bir kaydın 10 s'den sonrası sabitlenince hata çıkar.

### Dördüncü sınavın sonuçları (2027-01-01, bir kez koşturuldu)

Kural ve `tests/diagnosis_fourth_exam.py`, iki kaydın titreşim sinyali açılmadan önce c64f3a9 ile depoya itildi.

| Ölçüt | Sonuç | |
|---|---|---|
| 21 Zenodo, sağlam sinyalde `Overall level` `Check` | 160'ta 0 | geçti |
| 22 Zenodo, 2 kat titreşimde hiç `Check` yok | 234'te 0 (satırdan önce 285'te 187) | geçti |
| 23 Pompa, sağlam parçada `Overall level` `Check` | 300 parçada 0 (ters düzen, yalnız rapor: 75'te 0) | geçti |
| 24 Brito, sağlam deneyde `Overall level` `Check` | 20 kararda 1 (11 `No sign`, 8 `No verdict`) | geçti, sınırda |
| 25 CMMNO, 1× çizgisi kodlayıcıyla uyuşuyor | çizgisi bulunan 12 pencerenin 11'i | geçti |
| 26 CMMNO, %1,5 yanlış devir söyleniyor | 12'de 11 | geçti |
| 25 Surveillance 8 | 78 pencerenin 0'ı | **kaldı** |
| 26 Surveillance 8 | 78 pencerenin 0'ı | **kaldı** |

22'deki 234, bu testin yargıladığı 640 arızalı sinyalden (041-050) toplam titreşimi 2 katı geçenlerdir; 285 sayısı bütün dosyalarla
ve bütün kayıt boyuyla sayılmıştı. CMMNO'da 28 pencerenin 16'sında 1× çizgisi bulunamadı ve tablo bunu yazdı; uyuşmayan tek pencerede
çizgi arama aralığının ucunda (%2,0). Brito'da (yalnız rapor) arızalı 15 deneyin hiçbirinde toplam titreşim satırı `Check` vermedi: o
düzenekte balanssızlık, gevşeklik ve eksen kaçıklığı toplam düzeyi sınıra taşımıyor. Satır "iki kat titreşimde sessizlik" açığını
kapatır; küçük artışları mertebe satırları yakalar ya da hiçbiri yakalamaz.

**Surveillance 8 neden kaldı.** 78 pencerenin hepsinde program, kodlayıcı hızının 1,0140 katındaki çizgiyi 1× saydı (en az 1,0136, en çok
1,0144). Spektrumlara bakıldı: o çizgi temiz, 1,000×'teki düzeyin 65 katı ve 2,028×, 3,042×, 4,056×'te katları var; kodlayıcı hızının
kendisinde çizgi yok. Yani ivmeölçer başka bir mili görüyor. Antoni ve ark. 2017'ye göre takometre aksesuar dişli kutusundaki L4 milinde,
ivmeölçerde görünen harmonikler ise yüksek basınç (HP) milinin. Makaledeki diş sayılarıyla (HP 47 → 35 RDS 31 → 32 HDS 47) ve L4'te 62 diş
varsayımıyla HP/L4 = 1,01403 çıkar; 62 makaleden okunmadı, orandan çıkarıldı. Oran rampada da sabit kaldığı için örnekleme hızı hatası değil.

Ölçütlerim "kodlayıcı, sensörün gördüğü mildedir" varsayımıyla yazılmıştı; bu makinede değil. Programın yaptığı: HP milinin çizgisini
buldu ve 78 pencerenin 78'inde `1× line at ..., 1.4 % above the measured ...` notunu düştü, yani farkı söyledi. 26 şundan kaldı: "yanlış"
diye verilen 1,015 kat, HP milinin gerçek devrine denk geldi, not çıkmadı. Kural sınavdan sonra değiştirilmedi.

Açık karar (Burak): devir ölçülmüşse mertebe satırları çizgiyi ±%2'de aramayı bırakıp ölçülen devri mi kullansın? Bu makinede o zaman
L4'ün mertebelerine bakılır ve orada çizgi yoktur; bugünkü kural HP'yi bulur ve farkı söyler. İkinci mil işiyle (Faz 4) birlikte karara
bağlanmalı. Açılmamış Ottawa değişken devir seti (ivmeölçer ve kodlayıcı) bir sonraki kuralın sınavı olabilir.

## Adımlar

Ayrıntılı uygulama planı: `docs/specs/diagnosis-plan.md`.

1. `dsp_core/bearing_score.py`: rulman puanı; `dsp_core/diagnostic_rules.py`: ölçüm, sağlam kayıt sınırı, kurallar; testler
   `tests/diagnosis_validation.py`.
2. `tests/diagnosis_real_data_validation.py`: yukarıdaki ölçütler. Tutmayan satır arayüzden önce `No verdict`e çevrilir.
3. `gui_widgets/diagnosis_widget.py`: tablo ve dışa aktarma şekli; ana programda yalnız bağlantı satırları.
4. `tests/gui_validation.py`, `tests/ui_snapshot.py`, `trdsp-verify`, `docs/references.bib`, CHANGELOG, AGENTS.
