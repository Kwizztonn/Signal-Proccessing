# Teşhis sekmesi (Diagnosis)

Durum: yaklaşım 2026-12-24'te onaylandı, bu belge onay bekliyor. 2026-12-27'de Drive'daki kaynaklar grafikleriyle
okunup kurallar güncellendi. Ölçütler, sınav kayıtlarının hiçbiri analiz edilmeden yazıldı.

## Amaç

Programın ölçtüğü değerleri okunur bir tabloya çevirmek: hangi arızanın izi var, bunu hangi sayı söylüyor, ne
kadar güvenilir. Karar mühendisindir; program yalnız kanıtı toplar ve dayanağı olmayan yerde "bilmiyorum" der.

## Ekranda ne görünür

Yeni "Diagnosis" sekmesi VMD sekmesinin arkasına gelir; öbür sekmelerin görünümü değişmez. Sonuç, öbür
sekmelerdeki gibi Plot View'da açılır ve dışa aktarılır. Örnek (sayılar uydurma):

| Fault | Result | Evidence |
|---|---|---|
| Bearing, outer race | Found | BPFO 107.3 Hz: score 1.12, limit 0.70 |
| Bearing, inner race | No sign | BPFI 162.1 Hz: score 0.31, limit 0.70 |
| Unbalance | Check | 1× 0.42 g, healthy 0.18 g (limit 0.25 g). Also: misalignment, bow, load |
| Misalignment | No sign | 2× 0.05 g, healthy 0.05 g (limit 0.07 g) |
| Looseness | Check | Line at 0.500×, 9 times its surroundings. Also: rub |
| Rub | No verdict | 3×-6× need healthy recordings |
| Crack | No verdict | 2× 0.05 g, 3× 0.02 g. No tested rule |

Sonuçlar: `Found` (yalnız rulman), `Check` (iz var, tek nedeni bu değil), `No sign` (iz yok; arıza yok demek
değildir), `No verdict` (bu girdiyle karar verilemez, nedeni yazar).

## Girdiler

- Bir ivme kanalı, örnekleme hızı, kırpma aralığı: öbür sekmelerdeki aynı grup.
- Mil devri (rpm). 1× çizgisi girilen değerin ±%2'sinde aranır; çevresinin 5 katını geçiyorsa mertebeler ona
  göre hesaplanır, yoksa girilen değer kullanılır. Kullanılan devir ekranda yazar.
- Yatak türü: rulman veya kaymalı. Rulmanda bilye sayısı, çaplar ve temas açısı.
- İsteğe bağlı sağlam kayıtlar: aynı makine, sensör, devir ve yük (yük, genlikleri eksen kaçıklığından çok
  değiştirebilir: Szewczyk 2025). Dosyalarda aynı grup ve kanal adı aranır; bulunmazsa hata verilir.

## Kurallar

Genlikler Hann pencereli spektrumdan, k× çevresinde ±0,01·k mertebedeki en büyük değerdir.

| Satır | Kural |
|---|---|
| Rulman, dış/iç bilezik | Kurtogram bandının zarf spektrumunda BPFO/BPFI'nin ilk üç katının puanı (log10 çizgi / çevre medyanı, ortalama) sınırı geçer ve iki bilezik arasında en yükseğidir → `Found` |
| Rulman, bilye | Yalnız puan gösterilir, `No verdict`: CWRU'da 12 bilye arızasının 1'i bulunabilmişti; bilye arızası BPFO/BPFI çizgisi de verebilir (Smith ve Randall 2015) |
| Balanssızlık | 1× sağlam kayda göre arttı → `Check`. "Also" listesi: misalignment, bow, looseness, load, resonance |
| Eksen kaçıklığı | 2× arttı → `Check` |
| Sürtme | 3×-6× mertebelerinden en az ikisi arttı → `Check`. "Also: looseness". `No sign` yanında "light rub may show only 1×/2×" yazar |
| Gevşeklik | İki izden biri yeter → `Check`: (a) 1×, 2× ve 3×'in üçü de arttı, (b) 0,5 ± 0,01 mertebede çevresinin en az 5 katı çizgi ("Also: rub"; sağlam kayıt gerekmez) |
| Yağ girdabı (yalnız kaymalı yatak) | 0,30-0,47 mertebede (b)'deki koşul → `Check` |
| Çatlak | 2× ve 3× değişimi gösterilir, her zaman `No verdict` |

- **"Arttı" ne demek.** N sağlam kaydın genlik logaritmasından tek yanlı %99 öngörü sınırı:
  ortalama + t(0,99; N-1) · s · √(1 + 1/N). Kayıt hem bu sınırı hem de sağlam ortalamanın 1,3 katını geçmelidir.
  1,3 katın nedeni: aynı durumun iki ayrı günde ölçülen 1× genliği 1,27 kata kadar değişti (F3HSNJ verisi).
- **Sağlam kayıt yoksa** yalnız ölçülen değer, **bir tane varsa** oran gösterilir; ikisinde de sonuç `No verdict`.
  İki-üç kayıtta sınır kendiliğinden çok geniş çıkar; 5 veya fazlası önerilir ve ekranda yazar.
- **Çakışma.** Rulman çizgisi hesaplanan frekansın ±%1,5'inde aranır; bu aralıkta tam k× çizgisinin ±0,01 mertebe
  (en az iki frekans adımı) yakını atlanır. Hesaplanan frekansın kendisi atlanan yere düşerse satır `No verdict`
  olur. Bu yakınlık sık görülür: 6309 rulmanında 3,037× ve 4,963×. Rulman aralığı bir k× arama aralığına
  (±0,01·k) değerse o mertebe öbür satırlarda sayılmaz ve nedeni yazar.
- **Çevre.** 1× için ±0,1 mertebe, 0,5× ve yağ girdabı için 0,25-0,75 mertebe arasındaki medyan; aranan çizginin
  kendi aralığı sayılmaz.
- **Kısa kayıt.** 0,5 mertebeyi 0,47'den ayırmak için en az 150 tur gerekir; altında bu iki satır `No verdict`.
- **Kesilmiş sinyal.** En büyük veya en küçük değerde art arda en az 3 eşit örnek varsa ekranda uyarı çıkar: sensör
  doymuş olabilir ya da sürtme/gevşeklik dalgayı kırpıyordur; program ikisini ayıramaz.
- **Hata verilenler:** NaN, sabit sinyal, sıfır devir, geçersiz rulman geometrisi, örnekleme hızı farklı sağlam kayıt.

## Dayanaklar

- Gevşeklik azalan 1×, 2×, 3×... dizisi verir ve ½× çizgisi hiç olmayabilir: ISO 13373-3:2015 Şekil B.3 ve Tablo B.1;
  gerçek ölçüm: Brito ve ark. 2023, Şekil 5d, doi:10.1016/j.eswa.2023.120860. Bu belgenin ilk hâli yalnız ½×'e bakıyordu.
- Tam ½× sertliği turda bir değişen rotordan gelir, yani gevşeklik veya sürtme: Yu 2009, doi:10.1115/1.3155794. Sürtmede
  3×-6× gövde sensöründe görünebilir, hafif sürtmede hiç görünmeyebilir: Yu 2022, Orbit, "Rub Diagnostics Based on
  Vibration Data"; Jacquet-Richardet ve ark. 2013. Yaklaşma (proximity) sensöründe 2×-4× yüzey kaçıklığından da gelir.
- Yağ girdabı 0,35-0,47×: Yu 2019, Texas A&M ders sunumu. Yağ kırbacında çizgi ilk rezonansta kalır, devir arttıkça
  mertebesi düşer; ISO 13373-3 Şekil C.7'de yaklaşık 0,33×. Alt sınır bu yüzden 0,30.
- 1× artışı balanssızlığa özgü değildir; eğrilik, eksen kaçıklığı, boru gerilmesi ve yatak boşluğu da 1× verir: ISO 13373-3 Tablo B.1,
  Bachschmid ve ark. 2002, doi:10.1006/jsvi.2001.4116. Eksen kaçıklığı için evrensel kural yoktur: Kumar 2021,
  doi:10.21595/vp.2021.22195.
- Sağlam sınır: ISO 13373-2:2016 madde 4.2.5 ortalama + 2,5-2,8 standart sapma ve en az 4-5 spektrum önerir. Buradaki öngörü
  sınırı aynı fikrin az kayıtta daha temkinli hâlidir (5 kayıtta 4,1 standart sapma). Eşik az kayıtla belirgin oynar: Schmidt ve Gryllias 2021,
  doi:10.1016/j.ymssp.2021.107770.
- Sınır her çalışma durumu için ayrı kurulur: Toshkova ve ark. 2020, doi:10.1016/j.ymssp.2019.106417. Yük değişirken eksen
  kaçıklığı spektrumdan güvenilir okunamaz: Szewczyk 2025, doi:10.3390/s25216764.
- Rulman puanı ve %1,5 kayma payı: `tests/real_data_validation.py`. CWRU'dan yeni kayıt eklenirse Smith ve Randall 2015'in Tablo
  6'sında hiçbir yöntemle teşhis edilemeyen kayıtlar dışarıda kalır.
- Önce kural, sonra öğrenen model: laboratuvar verisiyle (CWRU) eğitilen ağlar sahadaki pompalarda %19-30 doğruluğa düştü: Law ve
  ark. 2023, doi:10.1109/IECON51785.2023.10312154.
- ISO 20816-2 şiddet bölgeleri kullanılmaz: kapsamı 40 MW üstü kara türbinleridir, uçak motorundan türetilenleri dışarıda bırakır.
- Okunmadı: Muszynska 1995 ve Yu 2024 (sürtme), Bently ve Hatch 2002'nin 17-24. bölümleri (balanssızlık, sürtme, yağ girdabı, çatlak).

## Yaklaşımlar

1. **Kural tablosu, sağlam kayıt isteğe bağlı (seçilen).** Her sonuç bir sayıya bağlıdır ve denetlenebilir.
2. **Sağlam kayıt zorunlu.** Daha güvenilir, ama kaydı olmayan kullanıcı rulmanı bile göremez.
3. **Öğrenen model.** Aynı makineden etiketli arıza kaydı ister; elde yok.

## Kapsam dışı

Hızlanma ve yavaşlama, 1× fazının zamanla kayması (sürtmenin en güçlü izi; programda tur darbesi girdisi yok),
birden fazla kanalı birleştirme, olasılık yüzdesi, kalan ömür tahmini, öğrenen model, sağlam kayıtları kalıcı saklama.
Seçenek olarak duruyor: ISO 13373-3 Şekil D.2'deki rulman şiddet çizelgesi (ivme r.m.s. ve tepe, 10 Hz-10 kHz). Sağlam kayıt istemez,
ama dişli kutusu olan veya gürültülü makinede önerilmez.

## Geçme ölçütleri

**Rulman sınırı.** Ayar verisi, sonuçları daha önce görülmüş 26 kayıt: CWRU 16 dosya, Torino 0A ve 1A, 500 N sınıfı 10 dosya
(iki kanal). Sınır, ayar verisindeki sağlam kayıtların iki bilezik için en yüksek puanıdır, 0,05'e yukarı
yuvarlanır. Sonra değişmez.

1. Torino 0A, öbür yükler (12 dosya, 2 kanal, 24 sinyal): en çok 1 sinyalde `Found`.
2. Torino 1A, öbür yükler (24 sinyal): en az yarısında iç bilezik `Found`; dış bilezik en çok 1 sinyalde `Found`.
3. Başka makine: pompa seti (aşağıda), 2 numaralı motor. Sensör arızalı yatağa en yakın olandır. Dış ve iç bilezik
   arızası (3 ağırlık, 3 devir, 18 durum): en az yarısında doğru bilezik `Found`. Sağlam sinyallerin en çok %5'inde
   `Found`.

**Sağlam kayda göre değişim.** Zenodo 14388093; her devirde (10, 20, 30, 40 Hz) sağlam 003-012 referans, 041-050
sınav. 001 ve 002 daha önce kullanıldığı için dışarıda. Dört ivmeölçer ayrı ayrı değerlendirilir.

4. Sağlam sınav kayıtlarında 1×-6× "arttı" kararlarının en çok %5'i yanlış. 30 ve 40 Hz'dekilerde (150 turdan uzun)
   gevşeklik satırı da sinyallerin en çok %5'inde `Check` verir.
5. Balanssızlık (iki disk, 041-050): 20, 30 ve 40 Hz'de dosyaların en az %90'ında, en az bir ivmeölçerde 1× "arttı". 10 Hz yalnız
   raporlanır; kuvvet devrin karesiyle büyür.
6. Eksen kaçıklığı ve rulman arızası dosyalarında hangi satırların `Check` verdiği tablo olarak raporlanır; geçme
   ölçütü yoktur.

**Günden güne oynama.** Pompa seti: Bruinsma ve ark. 2024, doi:10.1016/j.dib.2023.109987; verinin lisansı CC0.
Makalesi okundu, veri henüz indirilmedi. Seri boyunca üç ayrı zamanda sağlam kayıt var ve her arızadan sonra hizalama yenilenmiş. 5
ivmeölçer, 20 kHz.

- Ayar: 2 numaralı motorun sağlam kayıtlarında, ayrı zamanlar arasındaki 1×-6× genlik oranlarının %95'lik değeri
  yukarıdaki 1,3 katın yerine geçer (0,1'e yukarı yuvarlanır, 1,3'ün altına inmez). 4 ve 5'ten önce yapılır.

7. 4 numaralı motor: ilk iki sağlam zamanın bütün 12 s'lik parçaları referans, üçüncününkiler sınav. "Arttı" kararlarının en çok %5'i yanlış.
8. 4 numaralı motor: motor tarafına 80 g ve 120 g eklenen durumlarda en az bir ivmeölçerde 1× "arttı". Daha küçük
   ağırlıklar, eksen kaçıklığı ve 2 numaralı motorun gevşek ayağı yalnız raporlanır.

**Sökülüp yeniden kurulan düzenek.** Brito ve ark., doi:10.17632/zx8pfhdtnb.3, CC BY 4.0: sağlam, balanssızlık, eksen kaçıklığı ve
gevşeklik için 5'er deney, rastgele sırada, 1238 rpm, 4 ivmeölçer, 25 kHz. Veri henüz indirilmedi; yalnız makaledeki
birer örnek spektrum görüldü (Şekil 5 ve 10). Her deneyin ilk setinden art arda 30 dosya (30 s) tek kayıt sayılır. Dosyaların
kesintisiz olduğu önce zaman sinyalinden denetlenir; değilse 1 s'lik genliklerin medyanı alınır ve ½× izi sınanmaz.

9. Her sağlam deney öbür dördüyle yargılanır (5 deney, 4 sensör, 6 mertebe, 120 karar): en çok 6 karar yanlış "arttı".
10. Sağlam 5 deney referansken, 5 deneyin en az 4'ünde balanssızlık, en az 3'ünde eksen kaçıklığı, en az 3'ünde gevşeklik satırı en az
    bir ivmeölçerde `Check` verir. Sağlam deneylerin en çok 1'inde gevşeklik satırı `Check` verir.

**Takometreli kayıt.** MaFaulDa (UFRJ, 1951 kayıt, 50 kHz, 5 s, 6 ivme kanalı + takometre) indirildi, sinyaller analiz edilmedi. Her
devirde tek sağlam kayıt var; "arttı" sınanamaz. 30 Hz ve üstündeki 31 sağlam kayıt kullanılır:

11. Dosya adındaki devir girildiğinde bulunan devir, kayıtların en az %90'ında takometreden en çok 0,1 Hz sapar.
12. ½× izi 186 sinyalin (31 kayıt, 6 kanal) en çok 9'unda çizgi bulur.
13. Bu düzenekte BPFO 2,998×, BPFI 5,002×: iki bilezik satırı da `No verdict` verir ve nedenini yazar.

Tutmayan ölçüt gevşetilmez; ilgili satır `No verdict`e çevrilir ve burada yazılır.

**Verinin sınırı.** 14388093'te aynı koşulun 50 dosyası büyük olasılıkla art arda alınmış; günden güne oynamayı yalnız
pompa seti ve Brito seti gösterir. Pompa setine erişilemezse 3, 7 ve 8, Brito setine erişilemezse 9 ve 10 yapılmadı diye yazılır; 1,3 kat kalır.
Yağ girdabı ve sürtmenin yakalandığını gösterecek uygun gerçek kayıt yok; bu satırlarda ekranda "untested" yazar.
Gevşekliğin (b) izi için de yok. ISAC setinde her devirde iki sağlam kayıt var, sınır çok geniş çıkar; ölçüt konmadı.

Sentetik sinyal yalnız genel kontroldür: bilinen genlikler, sınır değerleri, hatalı girdiler.

## Adımlar

1. `dsp_core/diagnostic_rules.py`: ölçüm, sağlam kayıt sınırı, kurallar; testler `tests/diagnosis_validation.py`.
2. `tests/diagnosis_real_data_validation.py`: yukarıdaki ölçütler. Tutmayan satır arayüzden önce düzeltilir.
3. `gui_widgets/diagnosis_widget.py`: tablo ve dışa aktarma şekli; ana programda yalnız bağlantı satırları.
4. `tests/gui_validation.py`, `tests/ui_snapshot.py`, `trdsp-verify`, `docs/references.bib`, CHANGELOG, AGENTS.
