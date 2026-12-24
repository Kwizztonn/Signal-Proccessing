# Teşhis sekmesi (Diagnosis)

Durum: yaklaşım 2026-12-24'te onaylandı, bu belge onay bekliyor. Ölçütler, sınav kayıtlarının hiçbiri analiz
edilmeden yazıldı.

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
- İsteğe bağlı sağlam kayıtlar: aynı makine, sensör ve devir. Dosyalarda aynı grup ve kanal adı aranır; bulunmazsa
  hata verilir.

## Kurallar

Genlikler Hann pencereli spektrumdan, k× çevresinde ±0,01·k mertebedeki en büyük değerdir.

| Satır | Kural |
|---|---|
| Rulman, dış/iç bilezik | Kurtogram bandının zarf spektrumunda BPFO/BPFI'nin ilk üç katının puanı (log10 çizgi / çevre medyanı, ortalama) sınırı geçer ve iki bilezik arasında en yükseğidir → `Found` |
| Rulman, bilye | Yalnız puan gösterilir, `No verdict`: CWRU'da 12 bilye arızasının 1'i bulunabilmişti |
| Balanssızlık | 1× sağlam kayda göre arttı → `Check` |
| Eksen kaçıklığı | 2× arttı → `Check` |
| Sürtme | 3×-6× mertebelerinden en az ikisi arttı → `Check` |
| Gevşeklik | 0,5 ± 0,01 mertebede çevresinin en az 5 katı çizgi → `Check`; sağlam kayıt gerekmez |
| Yağ girdabı (yalnız kaymalı yatak) | 0,35-0,47 mertebede aynı koşul → `Check` |
| Çatlak | 2× ve 3× değişimi gösterilir, her zaman `No verdict` |

- **"Arttı" ne demek.** N sağlam kaydın genlik logaritmasından tek yanlı %99 öngörü sınırı:
  ortalama + t(0,99; N-1) · s · √(1 + 1/N). Kayıt hem bu sınırı hem de sağlam ortalamanın 1,3 katını geçmelidir.
  1,3 katın nedeni: aynı durumun iki ayrı günde ölçülen 1× genliği 1,27 kata kadar değişti (F3HSNJ verisi).
- **Sağlam kayıt yoksa** yalnız ölçülen değer, **bir tane varsa** oran gösterilir; ikisinde de sonuç `No verdict`.
  İki-üç kayıtta sınır kendiliğinden çok geniş çıkar; 5 veya fazlası önerilir ve ekranda yazar.
- **Çakışma.** Rulman çizgisi hesaplanan frekansın ±%1,5'inde aranır. Tam bir k× bu aralığa düşerse rulman satırı
  `No verdict` olur. Aralık k× arama aralığına (±0,01·k) değerse o mertebe öbür satırlarda sayılmaz ve nedeni
  yazar: F3HSNJ verisinde dış bilezik frekansı 3,05× idi ve 3× sanılabiliyordu.
- **Çevre.** 1× için ±0,1 mertebe, 0,5× ve yağ girdabı için 0,30-0,70 mertebe arasındaki medyan; aranan çizginin
  kendi aralığı sayılmaz.
- **Kısa kayıt.** 0,5 mertebeyi 0,47'den ayırmak için en az 150 tur gerekir; altında bu iki satır `No verdict`.
- **Hata verilenler:** NaN, sabit sinyal, sıfır devir, geçersiz rulman geometrisi, örnekleme hızı farklı sağlam kayıt.

## Dayanaklar

- ½× sahada çoğunlukla gevşeklik veya geniş yatak boşluğudur; sürtmede 3×-6× gövde sensöründe görünebilir, hafif
  sürtmede hiç görünmeyebilir: Yu 2022, Orbit, "Rub Diagnostics Based on Vibration Data".
- Yağ girdabı 0,35-0,47×: Yu 2019, Texas A&M ders sunumu.
- Eksen kaçıklığı için evrensel kural yoktur: Kumar 2021, doi:10.21595/vp.2021.22195.
- Eşik sağlam kayıtların dağılımından kurulur, az kayıtla belirgin oynar: Schmidt ve Gryllias 2021,
  doi:10.1016/j.ymssp.2021.107770. Buradaki öngörü sınırı onların yöntemi değil, daha basit bir karşılığıdır.
- Rulman puanı ve %1,5 kayma payı: `tests/real_data_validation.py`.
- Okunmadı, metin gelince kurallar gözden geçirilecek: Smith ve Randall 2015 (rulman ölçütleri), Muszynska 1995 ve
  Yu 2024 (sürtme).

## Yaklaşımlar

1. **Kural tablosu, sağlam kayıt isteğe bağlı (seçilen).** Her sonuç bir sayıya bağlıdır ve denetlenebilir.
2. **Sağlam kayıt zorunlu.** Daha güvenilir, ama kaydı olmayan kullanıcı rulmanı bile göremez.
3. **Öğrenen model.** Aynı makineden etiketli arıza kaydı ister; elde yok.

## Kapsam dışı

Hızlanma ve yavaşlama, 1× fazının zamanla kayması (sürtmenin en güçlü izi; programda tur darbesi girdisi yok),
birden fazla kanalı birleştirme, olasılık yüzdesi, öğrenen model, sağlam kayıtları kalıcı saklama.

## Geçme ölçütleri

**Rulman sınırı.** Ayar verisi, sonuçları daha önce görülmüş 26 kayıt: CWRU 16 dosya, Torino 0A ve 1A, 500 N sınıfı 10 dosya
(iki kanal). Sınır, ayar verisindeki sağlam kayıtların iki bilezik için en yüksek puanıdır, 0,05'e yukarı
yuvarlanır. Sonra değişmez.

1. Torino 0A, öbür yükler (12 dosya, 2 kanal, 24 sinyal): en çok 1 sinyalde `Found`.
2. Torino 1A, öbür yükler (24 sinyal): en az yarısında iç bilezik `Found`; dış bilezik en çok 1 sinyalde `Found`.
3. Başka makine: ISAC (doi:10.5281/zenodo.17653852) sağlam ve dış bilezik kayıtları. Rulman geometrisi belgeliyse
   sağlamda en çok %5 `Found`, bulunan arıza oranı raporlanır. Belgeli değilse bu sınav yapılamadı diye yazılır.

**Sağlam kayda göre değişim.** Zenodo 14388093; her devirde (10, 20, 30, 40 Hz) sağlam 003-012 referans, 041-050
sınav. 001 ve 002 daha önce kullanıldığı için dışarıda. Dört ivmeölçer ayrı ayrı değerlendirilir.

4. Sağlam sınav kayıtlarında 1×-6× "arttı" kararlarının en çok %5'i yanlış. 30 ve 40 Hz'dekilerde (150 turdan uzun)
   gevşeklik satırı da sinyallerin en çok %5'inde `Check` verir.
5. Balanssızlık (iki disk, 041-050): 20, 30 ve 40 Hz'de dosyaların en az %90'ında, en az bir ivmeölçerde 1× "arttı". 10 Hz yalnız
   raporlanır; kuvvet devrin karesiyle büyür.
6. Eksen kaçıklığı ve rulman arızası dosyalarında hangi satırların `Check` verdiği tablo olarak raporlanır; geçme
   ölçütü yoktur.

Tutmayan ölçüt gevşetilmez; ilgili satır `No verdict`e çevrilir ve burada yazılır.

**Bu verinin sınırı.** Aynı koşulun 50 dosyası büyük olasılıkla art arda alınmış, arızalar için makine sökülüp
takılmıştır. Bu yüzden gerçek makinede günden güne oynama daha büyük olabilir. Ayrı zamanlarda üç sağlam kaydı olan
pompa seti (doi:10.1016/j.dib.2023.109987, 20,8 GB) bunu ölçebilir; ayrı karar.
Gevşeklik, yağ girdabı ve sürtmenin yakalandığını gösterecek uygun gerçek kayıt yok; bu satırlarda ekranda
"untested" yazar.

Sentetik sinyal yalnız genel kontroldür: bilinen genlikler, sınır değerleri, hatalı girdiler.

## Adımlar

1. `dsp_core/diagnostic_rules.py`: ölçüm, sağlam kayıt sınırı, kurallar; testler `tests/diagnosis_validation.py`.
2. `tests/diagnosis_real_data_validation.py`: yukarıdaki ölçütler. Tutmayan satır arayüzden önce düzeltilir.
3. `gui_widgets/diagnosis_widget.py`: tablo ve dışa aktarma şekli; ana programda yalnız bağlantı satırları.
4. `tests/gui_validation.py`, `tests/ui_snapshot.py`, `trdsp-verify`, `docs/references.bib`, CHANGELOG, AGENTS.
