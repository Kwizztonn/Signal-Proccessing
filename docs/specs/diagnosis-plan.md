# Diagnosis Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ölçülen değerleri "hangi arızanın izi var, bunu hangi sayı söylüyor" tablosuna çeviren Diagnosis sekmesi.

**Architecture:** Hesap ve kurallar `dsp_core/bearing_score.py` (rulman puanı), `dsp_core/order_lines.py` (1×, ½× ve mertebe ölçümü) ve
`dsp_core/diagnostic_rules.py` (kurallar) içindedir; Qt ve dosya okuma yok. `gui_widgets/diagnosis_widget.py` yalnız tabloyu
çizer. Ana programa bağlantı satırları eklenir; hesap `PlotWorker` içinde koşar. Gerçek kayıtlarla sınav, arayüzden önce yapılır.

**Tech Stack:** Python 3.13, NumPy 2.5, SciPy 1.18, PyQt6 6.12, Matplotlib 3.11. Yeni bağımlılık yok.

**Spec:** `docs/specs/diagnosis.md`

## Global Constraints

- Sabitler, her biri birimi ve nedeniyle: `bearing_score.py`: `SLIP = 0.015`, `BEARING_LIMIT = 0.70` (Task 9'dan önce 0,75), `SCORE_SECONDS = 10.0`,
  `HALF_WIDTH = 0.01`. `order_lines.py`: `ORDERS = (1, 2, 3, 4, 5, 6)`, `LINE_RATIO = 5.0`, `NEIGHBOUR = 0.05`, `HALF_ORDER_REVOLUTIONS = 150`,
  `ORDER_WIDTH = 0.01`, `SAME_LINE = 0.002`. `diagnostic_rules.py`: `RAISED_RATIO = 2.0`, `MAX_LIMIT_RATIO = 3.0`, `CONFIDENCE = 0.99`, `MIN_HEALTHY = 3`,
  `MIN_REVOLUTIONS = 50`, `MAX_SAMPLES = 2**23`.
- Tur sayısı = kayıt süresi × girilen devir / 60.
- `Found` yalnız rulman bileziklerinde; üçüncü sınavdan sonra (2026-12-30) hiçbir satırda, bilezikler en çok `Check`. Aranamayan bir iz hiçbir zaman `No sign` olmaz.
- Kod, yorum, ekran metni, test ve commit iletisi İngilizce. Her docstring birim ve kaynak yazar; kaynak anahtarı `docs/references.bib`'te.
- Hazır yardımcılar kullanılır: `extract_bearing_fault_frequencies`,
  `get_window_and_corrections`, `single_sided_spectrum`, `get_amp_conv_factor_label`, `_err`. Yeni pencere, genlik tanımı veya hata yolu yok.
- Üç modülün hiçbiri 400 satırı, bir fonksiyon 50 satırı geçmez; satır ve dal kapsamı %100. `fail_under` düşmez (şimdi 73).
- Testler `TestRunner` ile, `--no-show` bayrağıyla, ekransız koşar. Her sayısal toleransın yanında nedeni yazar.
- Öbür sekmelerin görünümü ve sonuçları değişmez.
- **Üçüncü sınavın kayıtları** (UORED-VAFCLS) Task 11'den önce hiçbir kodla analiz edilmez. Paderborn ve MaFaulDa artık görülmüş veridir.
- Her commit iletisi oturumun iki satırlık imzasıyla biter. Yalnız `claude/trdsp-diagnostic-suite-YYwxr` dalına itilir, PR açılmaz.

## Review Focus

1. Sağlam kayıtlar sınanandan uzun: genlikler ortak en kısa boyda karşılaştırılır, gürültü "arttı" sayılmaz (Task 2).
2. Alçak örnekleme hızında 6× veya 3×BPFI, fs/2'nin üstünde kalır: sonuç buna bağlıysa `No verdict` ve nedeni, `No sign` değil (Task 2).
3. Devir %2'den fazla yanlış girilmiş: hiçbir satır `Found` veya `No sign` yazmaz, neden ekranda (Task 2).
4. İki ayrı klasörde aynı adlı sağlam dosya: ikisi de sayılır, biri sessizce düşmez (Task 4).
5. Yanlış makineden veya başka devirden sağlam kayıt: hangi dosya olduğu ekranda yazar (Task 2).

## Ben karar verdim, onaylanan tasarımda yoktu

Burak planı ve ilk beş kararı 2026-12-28'de onayladı; beşinin gerekçesi `docs/specs/diagnosis.md`'nin "Plan incelemesinden gelen beş değişiklik" bölümünde.

- **Devir doğrulanmadıysa** (sınananda 1× çizgisi yok) `Found` yerine `Check`, `No sign` yerine `No verdict`. Bir sağlam kayıtta 1× yoksa mertebe
  satırları yalnız `Check` veya `No verdict` olur.
- **En az 3 sağlam kayıt.** Bir veya iki kayıtta yalnız oran yazılır.
- **Mil katlarının yanında kalan rulman çizgileri** sınırı geçiyorsa `No sign` yerine `No verdict`.
- "Also" listeleri ve notlar Bently ve Hatch 2002'ye göre genişledi.
- Tutmayan ölçüt silinmez, `KNOWN MISS` diye basılır (Task 3, Step 5).
- 1× çizgisi: ±%2 içindeki en büyük tepe; çevre medyanının en az 5 katı ve ±0,1 mertebedeki en büyük değerin en az %5'i.
- 1×'in ±%4 yanındaki ikinci çizgi, 1×'in %5'ini ve çevre medyanının 5 katını geçerse uyarı olur.
- Kod denetiminden sonra değişen altı kural, `RAISED_RATIO` 1,3 yerine 2,0 ve sağlam kayıtların en az iki ayrı günden olması (hepsi 2026-12-28'de, sınavdan
  önce onaylandı): `docs/specs/diagnosis.md`, "Kod denetiminden sonra değişenler" ve "Günden güne oynama".
- Uyarılar tablonun altına `Note` satırları olarak yazılır; ayrı bir yazı alanı açılmaz, dışa aktarılan şekilde de aynı görünür.
- Sağlam dosyalar ekranda numaralıdır (`2: record.tdms`); hata ve uyarılar bu numarayla konuşur. Yeni dosya açılınca liste kalır.
- Sağlam dosyalar sınanan dosyanın kırpma aralığıyla kırpılır. Aralık başlamadan biten dosya hata verir; aralığın içinde biten dosya kısa hâliyle
  kullanılır ve `amplitudes compared on the first ... s` uyarısı çıkar.
- Örnekleme hızı denetimi, sağlam TDMS'in `wf_increment` değerini sınanan TDMS'inkiyle karşılaştırır; ikisinden birinde yoksa denetlenemez.
- 2²³ örnekten (50 kHz'de 168 s) uzun kayıt "crop" iletisiyle reddedilir; yoksa bellek dolar.
- `hypothesis` kurulu değil ve eklenmiyor; değişmezlik testleri sabit tohumlu döngüdür. `mutmut` yerine elle mutasyon adımı var.

Kurallar ve testler atılacak bir deneme kopyasında yazılıp sınandı (103 kontrol, %100 satır ve dal, 42 mutasyonun hepsi yakalandı). Aşağıdaki
sayılar oradan doğrulandı; depoya kod alınmadı, her task testinden başlar.

---

### Task 1: CWRU örnekleme hızı ve ortak rulman puanı

**Files:**
- Create: `dsp_core/bearing_score.py`, `tests/diagnosis_validation.py`
- Modify: `tests/real_data_validation.py`, `tests/wavelet_real_data_validation.py` (iki yerde demet açma), `CHANGELOG.md`, `docs/references.bib`

**Interfaces — Produces:**
```python
# dsp_core/bearing_score.py
def kurtogram_band_spectrum(x, fs) -> tuple[NDArray, NDArray]            # moved from tests/real_data_validation.py, unchanged
def line_score(freqs, spectrum, fault_hz, shaft_hz) -> tuple[float | None, str]   # (score, why it cannot be judged or "")
# tests/real_data_validation.py
Recording = tuple[str, str, FloatArray, float, dict[str, float], float]  # last: shaft speed [Hz]
def torino_recordings(cache_dir, channel, records=TORINO_RECORDS) -> Iterator[Recording]
```

- [ ] **Step 1: Örnekleme hızı için tutmayan testi yaz** (`tests/real_data_validation.py`). `comb_speed(x, fs, nominal_hz) -> float`: ortalaması
  alınmış, Hann pencereli, ×4 sıfır eklenmiş spektrumda, nominalin ±%3'ünde 0,002 Hz adımla, ilk 10 katın log-genlik toplamı en büyük olan hız.
  Önce `Recording`'e altıncı öğe (mil hızı) eklenir: `cwru_recordings`, `torino_recordings`, `evaluate`, wavelet suite'inde `test_amplitude` ve `test_dwt_energy`.
```python
def test_cwru_sampling_rate(runner, recordings):
    for name, truth, x, fs, _, shaft_hz in recordings:
        if truth == "healthy":
            speed = comb_speed(x, fs, shaft_hz)
            # A wrong sampling rate moves every line; 0.05 Hz is half a frequency step of 10 s.
            runner.check(f"{name}: running-speed harmonics match the nominal speed", abs(speed - shaft_hz) < 0.05, ...)
```
- [ ] **Step 2: Koştur, tutmadığını gör.** `python tests/real_data_validation.py` → 98 ve 99 FAIL.
- [ ] **Step 3: `cwru_recordings`'i düzelt.** Sağlam dosyalar (97-100) 48 kHz'dir (Smith ve Randall 2015); `scipy.signal.resample_poly(x, 1, 4)`
  ile 12 kHz'e indirilir, sonra ilk 120000 örnek alınır (97'de 5,1 s var). Dört kontrol de PASS olmalı.
- [ ] **Step 4: `line_score` için tutmayan testleri yaz** (`tests/diagnosis_validation.py`). Dizi: 0-1000 Hz, 0,1 Hz adım, zemin 1; mil 30 Hz.

| Test | Girdi | Beklenen |
|---|---|---|
| three lines with one slip | 107 Hz, üç çizgi +%1'de, 10 | 1.0 |
| lines with different slips do not add up | 107 Hz; +%1, −%1, +%1 | 2/3 |
| fault on a shaft harmonic | 90 Hz | `None`, `a multiple lies on a shaft harmonic` |
| third harmonic beyond the spectrum | 313 Hz | `None`, `its first three multiples and their surroundings do not fit below half the sampling rate` |
| shaft lines beside the fault are not counted | 90,6 Hz; 90, 180, 270 Hz'de 100 | neden `its lines cannot be told from shaft harmonics` |
| fault lines hidden by shaft harmonics | 90,6 Hz, üç çizgi −%0,5'te, 10 | aynı neden |
| no line beside a shaft harmonic | 90,6 Hz, çizgi yok | 0.0, neden boş |

  Tolerans 1e-12: sonuç 1 ve 10'un logaritmalarının ortalamasıdır.
- [ ] **Step 5: `line_score`'u yaz.** Kaynak: ortak kayma bu depoda ölçüldü (spec, "Onaydan sonra değişenler"); çizgiler SmithRandall2015.
```python
df = freqs[1]
ks = np.array([1, 2, 3])
zone = max(HALF_WIDTH * shaft_hz, 2 * df)
def on_shaft(f): return np.abs(f - shaft_hz * np.rint(f / shaft_hz)) <= zone
if 3.25 * fault_hz > freqs[-1]: return None, "its first three multiples and ..."
if on_shaft(ks * fault_hz).any(): return None, "a multiple lies on a shaft harmonic"
# Half a step of the third harmonic; the middle candidate is slip 0, so at least one stays free of shaft lines.
slips = np.linspace(-SLIP, SLIP, 2 * int(np.ceil(3 * SLIP * fault_hz / df)) + 1)
lines = np.outer(ks * fault_hz, 1 + slips)
bins = np.rint(lines / df).astype(int)
peaks = np.max([spectrum[bins + j] for j in (-1, 0, 1)], axis=0)
# background of harmonic k: median over k*fault_hz +-0.25*fault_hz without its own +-SLIP range
scores = np.log10(peaks / background[:, None]).mean(axis=0)
score, hidden = float(scores[~on_shaft(lines).any(axis=0)].max()), float(scores.max())
if score <= BEARING_LIMIT < hidden: return hidden, "its lines cannot be told from shaft harmonics"
return score, ""
```
- [ ] **Step 6: Gerçek kayıt testlerini yeni puana geçir.** `kurtogram_band_spectrum` ve `line_score` dsp_core'dan gelir; testteki eskileri, `N_LEVELS` ve
  `SLIP` silinir. `evaluate` mil hızını geçirir; nedeni boş olmayan puan 0 sayılır ve nedeni basılır. Torino ilk 10 s (`[:512000]`).
- [ ] **Step 7: Koştur.** `diagnosis_validation.py` hepsi PASS; `real_data_validation.py`: CWRU iç 4/4, dış 4/4, Torino y 4/5 ve 4/5, z 3/5 ve 3/5;
  `wavelet_real_data_validation.py` 12/12. Torino tabanı bugün iki kanalda da `hits >= 3`; ölçülen sonuca eşit tutulduğu için y'de 4'e çıkar, z'de 3 kalır.
  Başka eşik değişmez; sayı tutmazsa dur.
- [ ] **Step 8: Belgeler.** "WIDER RESULT" bölümü: CWRU 0,007-0,021 inç, 34/35/52, bilye 0/0/12, 2026-12-27. Torino'nun 23'lük sayımı (y 8/4, z 6/4) ve
  d5fad25 satırları yinelenmedi; yanlarına `score of 2026-12-22 (own slip per harmonic, 4 s)` yazılır. CHANGELOG: 48 kHz hatası, ortak kayma, 10 s ve
  4 s'deki 3'e 4 sonucu. `SmithRandall2015` ve `Daga2019` kaynakçaya. Commit: `Fix the sampling rate of the healthy CWRU records and share the bearing score`.

### Task 2: Kurallar

**Files:** Create: `dsp_core/order_lines.py`, `dsp_core/diagnostic_rules.py`. Modify: `tests/diagnosis_validation.py`, `docs/references.bib`

**Interfaces — Consumes:** Task 1'in iki fonksiyonu. **Produces:**
```python
@dataclass(frozen=True)
class Finding:
    fault: str; result: str; evidence: str            # result: "Found" | "Check" | "No sign" | "No verdict"

@dataclass(frozen=True)
class Diagnosis:
    findings: tuple[Finding, ...]                     # always the 8 rows below, in this order
    rpm: float                                        # used for the orders
    speed_found: bool
    amplitudes: tuple[float | None, ...]              # 1x-6x, peak, unit of x; None above fs/2
    raised: tuple[bool | None, ...]                   # 1x-6x; None = cannot be judged
    half_order_line: bool | None                      # None = not searched
    warnings: tuple[str, ...]

def healthy_limit(amplitudes) -> float                # needs MIN_HEALTHY or more positive values, else ValueError
def diagnose(x, fs, rpm, bearing: Mapping[str, float] | None = None, healthy: Mapping[str, NDArray] | None = None,
             factor: float = 1.0, unit: str = "") -> Diagnosis
# dsp_core/order_lines.py, also imported by the exam (Task 3)
def amplitude_spectrum(x, fs) -> tuple[NDArray, NDArray]                  # step 2: Hz, peak amplitude
def order_amplitudes(freqs, spectrum, shaft_hz) -> list[float | None]     # step 4: 1x-6x
```
`bearing`: `extract_bearing_fault_frequencies`'in `rpm` dışındaki dört girdisi. `healthy`: ekrandaki ad → sinyal, aynı fs. `factor` ve `unit`
yalnız metindeki genliklere uygulanır.

**Satırlar.** Metin parçaları `"; "` ile birleşir; sonra `. Also: ...` veya not gelir. İki iz birden varsa Also listeleri yinelenmeden birleşir.
Kısaltma: **E** = `electrical (motor or mains)`.

| `fault` | Karar | Also (yalnız `Check`/`Found`) | `No sign` notu |
|---|---|---|---|
| `Bearing, outer race` | aşağıda | `race waviness, wear, bad mounting, ball defect` | |
| `Bearing, inner race` | aşağıda | aynı | |
| `Bearing, ball` | her zaman `No verdict`; `2×BSF 141.4 Hz: score 0.35. Not reliable enough to judge` (puan yoksa nedeni) | | |
| `Unbalance` | 1× arttı | `misalignment, bow, rub, looseness, crack, coupling fault, loose rotating part, weak foundation, load, resonance,` E`, nearby machine` | |
| `Misalignment` | 2× arttı | `looseness, crack, rub, bow, coupling fault, pipe strain or soft foot, load, resonance,` E`, another shaft` | `Misalignment may raise only 1×, or show in the axial direction` |
| `Looseness` | 1×, 2×, 3× üçü de arttı, veya ½× | mertebe: `rub, bearing wear, gear error, load,` E; ½×: `rub, fluid whirl or whip, internal friction, another shaft` | `Looseness may change only 1×, or show only at some speeds` |
| `Rub` | 3×-6×'ten en az 2'si arttı, veya ½×; metin `Untested. ` ile başlar | mertebe: `looseness, blade pass, gear error, load,` E; ½×: `looseness, fluid whirl or whip, another shaft` | `Rub may change only 1× or 2×, and may come and go` |
| `Crack` | her zaman `No verdict`; 1×, 2×, 3×, sonda `No tested rule; a crack may change only 1×` | | |

- Bilezik: `BPFO 107.5 Hz: score 2.28, limit 0.80`. Puan > sınır ve öbüründen yüksek → `Found`; > sınır ama düşük → `Check`, Also başına
  `inner race defect (higher score)`; öbürünün puanı `None` → `Check`, sonda `The inner race cannot be judged`; puan ≤ sınır → `No sign`.
  `line_score` neden verdiyse → `No verdict` ve o neden. Rulman girilmedi → `No bearing data entered`. İlk 10 s'de 4096'dan az örnek varsa üç rulman satırı
  `No verdict`: `The bearing score needs 4096 samples, the record has 4000`; öbür satırlar hesaplanır.
- Mertebe: `1× 0.42 g (peak), healthy 0.18, limit 0.25` (healthy = geometrik ortalama, `.3g`). Bir veya iki sağlam kayıtta
  `1× 0.42 g (peak), 2.30 times healthy`. Sınananda veya bir sağlam kayıtta fs/2 üstünde kalırsa `6× is above half the sampling rate`, `raised` `None`.
  Çakışmada sonuna ` (shared with BPFO)`. Artmış ama çizgisi yoksa ` (no line at 3×)`, en yüksek tepe başka kaynağınsa ` (highest line at 100.0 Hz, not at 2×)`.
- ½×: `line at 0.500×, 9 times its surroundings` / `no ½× line (1/3× and 1/4× not searched)` / `½× not searched (95 of 150 revolutions)`.
- Bir izin üç değeri var. "En az n mertebe arttı": `True` sayısı ≥ n → var; `True` + `None` < n → yok; arada → bilinmiyor. Satırın izlerinden biri
  varsa `Check`; hepsi yoksa `No sign`; yoksa `No verdict`.
- **Devir doğrulanmadı** (sınananda 1× yok): `raised` ve `half_order_line` içindeki `False`'lar `None` olur, `True` kalır; bilezikte `Found` → `Check`,
  `No sign` → `No verdict`, sonda `No clear 1× line: speed not confirmed`. **Bir sağlam kayıtta 1× yok:** yalnız `raised` için aynısı.
- `No verdict` mertebe satırının sonu nedenleri sırayla yazar: `No clear 1× line: speed not confirmed`, `No clear 1× line in 2: b`, `Needs healthy recordings`
  (0) veya `Needs 3 or more healthy recordings` (1-2).

**Ölçüm sırası.**
1. Denetim: sinyaller 1 boyutlu, sonlu, sabit değil; `fs > 0`, `rpm > 0`; en çok `MAX_SAMPLES`. Hata sınanan için `tested signal`, sağlam için adını yazar.
2. Spektrum: ortalama çıkarılır, Hann, `nfft = next_fast_len(4 * n, real=True)`, tepe genliği.
3. Çizgi arama, 1× ve ½× için tek yardımcı: aralıktaki (`inside`) en büyük yerel tepe (`find_peaks`); çevrenin (`around`, `inside` hariç) medyanının en az
   `LINE_RATIO` katı ve `around` içindeki en büyük değerin en az `NEIGHBOUR` katı olmalı. 1×: girilen devrin 1 ± 0,02'si, çevre ± 0,1. ½×: bulunan devrin
   0,5 ± 0,01'i, çevre ± 0,25; 150 turdan kısa kayıtta aranmaz.
4. Genlik: k× ± 0,01·k mertebedeki en yüksek yerel tepe (`find_peaks`), tepe yoksa en büyük değer; aralık fs/2'yi geçerse `None`. Ekrandaki
   devir ve ½× sınananın bütün kaydından; genlikler bütün kayıtların en kısası kadar baştan (N örnek), her kaydın, sınanan dahil, bu N örnekteki kendi 1×'iyle. Sağlam kayıtta 1× yoksa sınananın N örnekteki
   1×'i, o da yoksa girilen devir. Sınananın N örneğinde 1× yoksa mertebe satırları için devir doğrulanmamıştır. En kısası 50 turdan azsa ValueError, adı ve turu yazar.
5. Rulman puanı ilk `SCORE_SECONDS` saniyeden, tek kurtogramla; rulman frekansları, mil katları ve "devir doğrulandı" bu saniyelerdeki 1×'ten.
6. Çakışma: BPFO, BPFI, 2×BSF'nin 1-3 katı, ±%1,5, ve BPFI ± 1×, BPFI'nin ±%1,5'i; k× ± 0,01·k mertebeye değerse artan mertebe `None` olur, artmayan `False` kalır.
7. Çizgi koşulu, sınananın N örneğinde, 3. adımın yardımcısıyla (aralık ±0,01·k, çevre ±0,1 mertebe): çizgi yoksa artan mertebe `None` olur, artmayan `False`
   kalır. Çizgi k × (bulunan 1×)'ten max(3·fs/N, `SAME_LINE`·k×)'ten uzaksa mertebe her durumda `None`; bu parçada 1× bulunamadıysa bu koşul aranmaz.

**`warnings`** (bu sırayla, koşul varsa): `no clear 1× line within 2 % of 1800 rpm; the entered speed is used` ·
`two lines near 1×: 29.70 Hz (used) and 30.10 Hz` (`find_peaks`; ±%4 içinde, kullanılandan 2·fs/N'den uzak, `NEIGHBOUR` katından ve çevre medyanının 5
katından büyük) · `½× line not searched: 95 of 150 revolutions` · `3 healthy recordings: 5 or more give a tighter limit` (1-4) ·
`2: b has no clear 1× line` · `2: b runs at 1746 rpm, the tested signal at 1800 rpm` (ikisinde de çizgi bulunduysa, fark > max(%0,5, fs/N); N ortak boy) ·
`tested signal: 3 or more equal samples in a row at its extreme value; sensor or input probably saturated` (her kayıt için) ·
`amplitudes compared on the first 6.67 s` (kayıt boyları farklıysa) · `bearing score from the first 10 s` (puan hesaplandıysa ve
kayıt 10 s'den uzunsa).

- [ ] **Step 1: Test sinyallerini yaz.** `machine(orders, revs=200, fr=30.0, fs=3000.0, noise=1e-3, seed=0)`: `{mertebe: tepe}` kosinüsleri, rastgele
  faz. `BASE = {1: 1.0, 2: 0.5, 3: 0.3, 4: 0.2, 5: 0.2, 6: 0.2}`; `family()`: 5 sağlam kayıt, genlikler × exp(−0,24; −0,12; 0; 0,12; 0,24), tohumlar farklı.
  Bu saçılmada sınır, sağlam ortalamanın 2,1788 katıdır. `modulated(outer, inner)`: 10 s, fs 12 kHz, 9 bilye, 7,94 / 39,04 mm, BPFO +%0,5 ve BPFI −%0,5
  kaymış: `cos(2π·30t) + (1 + Σ_{k≤3} outer·cos(2πk·BPFO·t) + inner·cos(2πk·BPFI·t))·cos(2π·3300t) + 0,05·gürültü`.
- [ ] **Step 2: Tutmayan testleri yaz.** Sonuçlar `{f.fault: f.result}` üzerinden denetlenir. Başka yazmıyorsa girilen devir 1800 rpm.

| Test | Girdi | Beklenen |
|---|---|---|
| prediction limit | `healthy_limit(exp([0, .12, .24, .36, .48]))` | 2.769837 (rtol 1e-6: t(0,99; 4) = 3,746947 tablodan) |
| ratio limit | `healthy_limit([2.0] * 5)` | 4.0 |
| limit input | `[1, 1]`, `[1, 1, 0]`, `[1, 1, nan]` | ValueError |
| amplitudes and speed | `{1: 2.0, 2: .5, 3: .25}`, 29,7 Hz; 60 ve 200 tur | genlik %1,1 içinde (×4 sıfır eklemede Hann kaybı en çok %1,0), devir ±0,25·60·fs/N |
| line outside ±2 % | tek çizgi 0,90…0,975 ve 1,025…1,10; 50, 100, 400 tur | `speed_found` False, uyarı var |
| 1× beside a stronger line | `{1: .4, 1.027: 1.0}`, 2920 rpm (şebeke 50 Hz), noise 0,05 | devir ±4 rpm, `two lines` |
| raised by the scatter | 1× = 2,1 ve 2,26 kat | Unbalance `No sign`, `Check` |
| raised by the ratio | saçılmasız 5 sağlam; 1,95 ve 2,05 kat | `No sign`, `Check` |
| own speed and full length | sağlam 1775 rpm, 100 tur; sınanan 1800 rpm, 200 tur, 0,5×'te 0,2; girilen 1788; 2,1 ve 2,26 kat | `No sign`, `Check`; ½× bulunur |
| each row | 2×; 1×+2×+3×; 3×+5×; yalnız 4×; hiçbiri (hepsi 3 kat) | Misalignment; Unbalance+Misalignment+Looseness; Rub `Check`; kalan her satır `No sign`; `raised` aynı mertebeler |
| crack and notes | aynı kayıtlar | Crack `No verdict`, metinde 1×, 2×, 3× ve `No tested rule`; üç `No sign` notu |
| too few healthy | 0, 1, 2 kayıt | mertebe satırları `No verdict`; `Needs healthy`, `Needs 3 or more`, `times healthy` |
| speed 3 % off | hepsi 3 kat, 0,5×'te 0,2; girilen 1860 | hiçbir satır `No sign` değil, `raised` ve `half_order_line`'da `False` yok, Rub'da `speed not confirmed`; `modulated(.2, 0)` → bileziklerde yalnız `Check` veya `No verdict` |
| race lines without 1× | `modulated(.2, 0)`, 30 Hz çizgisi çıkarılmış | dış `Check`, `speed not confirmed` |
| tested record without 1× | `BASE`'in 1×'siz hâli, 5 sağlam | dört mertebe satırı `No verdict`, `raised == (None,) * 6` |
| healthy record without 1× | `2: b` 29,1 Hz'de; 1× 3 kat | Unbalance `No verdict`, `No clear 1× line in 2: b`; `raised`'da `False` yok |
| ½× line | 0,2 genlikli 0,5×, sağlam kayıt yok | Looseness ve Rub `Check` |
| line ratio | 0,5×'te 0,002 ve 0,013, noise 0,1, 20 tohum (gürültü medyanının 1,4 ve 9 katı) | hep `False`; hep `True` |
| weak 1× | `{1: .0101}`, noise 0,1, 20 tohum | `two lines` uyarısı hiç yok |
| oil whirl is not ½× | 0,45; 0,47; 0,48; 0,485; 0,52 (genlik 1,0); 150, 155, 160, 300 tur | `half_order_line` False |
| short record | 0,5× çizgisi, 149 tur; artış yok. Ayrıca 150 tur | `None`, Looseness ve Rub `No verdict`, `150` geçer; 150 turda `True` |
| above fs/2 | fs = 320: 6× yok | `amplitudes[5]` ve `raised[5]` None; Rub, 3×-5× artmadıysa `No sign`, yalnız 4× arttıysa `No verdict`. fs = 366 ve sağlamlardan biri 1820 rpm: `raised[5]` None, hata yok |
| longer healthy records | sağlam 1800 tur, sınanan 180 tur, 4×-6× yok, noise 0,3, 20 tohum | 4×-6× için `raised` True en çok 3 / 60 (nominal %1) |
| collision, 6309 | 8 bilye, 17,462 / 72,5 mm; 3×-6× 3 kat | rulmansız Rub `Check`; rulmanla `No verdict`, `shared with`, `raised` = F, F, None ×4; artış yoksa `No sign` |
| collision, BPFI − 1× | 8 bilye, 10 / 40 mm; 4× 3 kat | yalnız `raised[3]` None, kalanı False |
| both races | (dış, iç) = (0,2; 0,1), (0,1; 0,2), (0,2; 0), (0; 0) | `Found`+`Check`; `Check`+`Found`; `Found`+(`Check` veya `No sign`); `No sign`+`No sign`; bilye hep `No verdict` |
| race on a shaft harmonic | 8 bilye, 10 / 40 mm: BPFO = 3,00×, BPFI = 5,00× | iki bilezik `No verdict`, `shaft harmonic` |
| ball on a shaft harmonic | 8 bilye, 9,448 / 40 mm | bilye satırında `shaft harmonic` |
| race beyond fs/2 | fs 1000, 10 s: gürültü × (1 + 0,6·Σ_{k≤3} cos(2πk·1,005·BPFO·t)) + 30 Hz, 9 bilye | iç `No verdict`, `half the sampling rate`; dış `Check`, `inner race cannot be judged` |
| score length | `modulated(0, 0)` ardından `modulated(.2, 0)`, 20 s | dış `No sign` |
| too few samples | fs 2000, 60 tur (4000 örnek), 1× 3 kat, rulman girili | bilezikler `No verdict`, `4096 samples`; Unbalance `Check` |
| no bearing | rulman girilmedi | iki bilezik `No verdict`, `No bearing data entered` |
| warnings | `2: b` 1746 rpm (girilen 1773); `2: b` 1×'siz; ±1,0'da kesilmiş sınanan ve sağlam; `1.008: .5`, 400 tur; 12 s kayıt; farklı boylar; 3 sağlam; 95 tur | ilgili ileti ve ad geçer |
| no warnings | temiz kayıt; 5 eşit boylu sağlam; ayrı üç örneği en büyük değere eşit kayıt | `warnings == ()` |
| errors | NaN, sabit, 2 boyutlu, `rpm` 0/−1/nan, `fs` 0, 49 tur (sınanan ve `2: b`), `MAX_SAMPLES` + 1, bölüm çapından büyük bilye, NaN'lı `2: b` | ValueError; iletide neden ve ad |
| speed change after 10 s | sağlam 6309, turda bir darbe, 60 s: 10 s 30,00 Hz, sonra 29,85 Hz | iki bilezik `No verdict`, `shaft harmonic` |
| speed change after the common part | sağlam 10 s, 1770 rpm; sınanan 60 s: 10 s 1800, sonra 1770 rpm, hepsi 3 kat; girilen 1785 | dört satır `Check` |
| healthy without 1×, speed entered wrong | sağlamlarda 1× = 0,0004; girilen 1773, gerçek 1800; yalnız 1× değişmiş | Misalignment, Looseness, Rub `Check` değil |
| only the noise rises | 3×-6× yok, noise × 3, 20 tohum | hiçbir `raised` True değil, `no line at` |
| another line in the range | fs 5000, 10 s, 2980 rpm, 100 Hz'de 1,0; 2× sağlam 0,1, sınanan 0,5; ayrıca 2,2 | Misalignment `No verdict`, `highest line at 100.0 Hz`; 2,2'de `Check` |
| line just outside the range | 200 tur, 2,024×'te ikinci çizgi. (a) her kayıtta 1,0; 2× sağlamda 0,1, sınananda 0,3. (b) 2× her kayıtta 0,3; çizgi sağlamda 0,5, sınananda 1,5 | Misalignment (a) `Check`, (b) `No sign` |
| weaker shaft line | fs 5000, 2955 rpm, 50 Hz'de 1,0, 1× = 0,15 | `two lines` |
| scaling | tohumlu 20 rastgele makine ve `modulated(.2, .1)`, bütün sinyaller × 1e-3 ve × 1e3 | sonuçlar ve `raised` aynı |
| unit | 1× 3 kat, `factor=1/√2, unit="g RMS"` | `1× 2.12 g RMS, healthy 0.707, limit 1.54`; `amplitudes` değişmez |

- [ ] **Step 3: Koştur, tutmadığını gör.** `python tests/diagnosis_validation.py --no-show` → `No module named 'dsp_core.diagnostic_rules'`.
- [ ] **Step 4: `healthy_limit`, sonra `diagnose` ve yardımcılarını yaz.** Mertebe satırları tek tablodan üretilir (ad, mertebeler, en az kaç tanesi, metinler).
- [ ] **Step 5: Koştur, hepsi PASS.** `python -m coverage run ...; python -m coverage report -m --include="dsp_core/bearing_score.py,dsp_core/order_lines.py,dsp_core/diagnostic_rules.py"` →
  %100 satır ve dal.
- [ ] **Step 6: Elle mutasyon.** Scratchpad'de bir betik kopyada teker teker değiştirir; her birinde en az bir test düşmeli, düşmeyen varsa test güçlenir.
  - Sayılar: `RAISED_RATIO` 1,92 ve 2,08; `CONFIDENCE` 0,95; `ddof` 0; `√(1 + 1/N)` yerine 1; `LINE_RATIO` 2 ve 10; `NEIGHBOUR` 0 ve 0,6; `SAME_LINE` 0
    ve 0,01; 3 adım yerine 0 ve 20; `MIN_HEALTHY` 2 ve 4; `HALF_ORDER_REVOLUTIONS` 149 ve 151; `MIN_SCORE_SAMPLES` yarısı; `BEARING_LIMIT` 0,2; `SLIP` 0,004; ½× aralığı 0,03; Rub için
    2 yerine 1 ve 3; tur sayısı × 0,99; 3,25 yerine 3,0; devir farkı %0,5 yerine %5.
  - Kurallar: çizgi koşulu kaldırılır; yabancı çizgi koşulu kaldırılır; genlik için tepe yerine aralığın en büyük değeri; puan, genlik ve sağlam kayıt için üç devir kaynağı bütün kaydınkiyle değiştirilir;
    çakışan artmış mertebe `False`, çakışan her mertebe `None`; `BPFI ± 1×` silinir; ortak boy kaldırılır; bütün kayıt puanlanır; sağlam kayıtta
    sınananın devri kullanılır; doğrulanmamış devirde `Found`, `No sign`, mertebe veya ½× `False` kalır (dört ayrı); sağlamda 1× yokken `No sign` kalır; öbür
    bilezik `None` iken `Found`; puanlar karşılaştırılmaz; gizli çizgi kuralı kaldırılır; atlanan kaymalar da sayılır; tepe yalnız kendi adımında; ikinci
    çizgide medyan tabanı kaldırılır; kesilmede art arda yerine toplam sayı.
- [ ] **Step 7: Commit.** `Yu2009`, `Yu2019`, `Yu2022`, `ISO13373-2`, `ISO13373-3`, `Grissom1985`, `Matsushita2019`, `BentlyHatch2002` kaynakçaya; doğrulanamayan alan
  `UNVERIFIED` yazar ve Burak'a söylenir. `Add the diagnosis rules`.

### Task 3: Gerçek kayıtlarla sınav

**Files:** Create: `tests/diagnosis_real_data_validation.py`. Modify: `tests/vmd_real_data_validation.py`
(`rotor_recordings(cache_dir, cases=None)`; `cases`: `(condition, speed_hz, number)` listesi, varsayılan bugünkü), `docs/specs/diagnosis.md`,
`docs/references.bib` (`Brito2023`, `MaFaulDa`, `Bruinsma2024`)

**Interfaces — Consumes:** `diagnose`, `BEARING_LIMIT`, `torino_recordings(..., records)`, `rotor_recordings(..., cases)`, `fetch_zip_member`.
Brito'nun kesintili yolu için ayrıca `order_lines.py`'den `amplitude_spectrum`, `order_amplitudes` ve `healthy_limit`.

**Sınav kayıtları:** Torino `C0A_{100,200,300}_{000,706,899}_1`, `C0A_400_{000,706}_1`, `C0A_500_000_1`; `C1A_{100,200,300}_{000,702,898}_2`,
`C1A_400_{000,702}_2`, `C1A_500_000_2`; kanal 1 ve 2. Zenodo 14388093: sağlam 003-012 (referans) ve 041-050, dört arıza koşulunda 041-050, dört devir.
MaFaulDa `normal/` içinde 30 Hz ve üstü: 30.72, 31.744, 32.9728, 33.5872, 34.2016, 35.4304, 36.4544, 37.6832, 38.2976, 39.3216, 40.3456, 41.7792,
42.3936, 43.6224, 44.6464, 45.4656, 46.2848, 47.7184, 48.9472, 49.5616, 51.8144, 52.4288, 53.8624, 54.6816, 55.7056, 56.7296, 57.9584, 58.7776, 59.5968, 60.416, 61.44.
Brito: yirmi arşivin hepsi (sağlam 1, 3, 6, 9, 17; eksen kaçıklığı 2, 10, 11, 13, 16; balanssızlık 4, 7, 15, 18, 20; gevşeklik 5, 8, 12, 14, 19).
Pompa seti: 2 numaralı motorun rulman arızaları (`bearing bpfo 1-3`, `bearing bpfi 1-3`; %100, %75, %50; %50'de `bearing bpfi 3` yok: 17 kayıt) ve `loose foot motor`
(%100, %75), 4 numaralı motorun bütün kayıtları. 2 numaralı motorun `healthy 1-3` kayıtlarının mertebe genlikleri görüldü (2,0 kat ayarı), rulman puanları görülmedi.

**Pompa kaydı.** 4TU, doi:10.4121/2b61183e-c14f-4131-829b-cc4822c369d0.v4 (CC0), tek arşiv 20,8 GB: elle indirilir, dosya `<cache-dir>/pump/` altına konur; `<ad>.npy`
yoksa `<ad>.csv` okunup yanına `.npy` yazılır; ikisi de yoksa `NOT RUN` ve adres basılır. Ad: `Vibration_Motor-4_70_time-healthy 1-ch3`. CSV: ilk sütun zaman (s), sonraki her
sütun 12 s'lik bir parça (g, 20 kHz, 240 000 örnek). `.npy`: float32, (parça, örnek). NaN'lı parça atılır, atılan sayı basılır. Sensör: ch1 motorun serbest ucu
yatay, ch2 kaplin ucu düşey, ch3 kaplin ucu eksenel, ch4 pompa kaplin ucu yatay, ch5 pompa serbest ucu düşey; motor rulman arızaları serbest uçta (makale), 3. ölçüt yalnız ch1.
Girilen devir, setin ölçüm çizelgesinden: 2 numaralı motor 1480 / 1110 / 740 rpm, 4 numaralı motor 2070 rpm. Rulman 6309: 8 bilye, 17,462 / 72,5 mm, 0° (makaledeki 3,037× ve 4,963×'i verir).

*Parçalardan duruma* (sinyaller açılmadan yazıldı): her parça ayrı bir kayıt gibi sınanır; durum, parçalarının **yarısından çoğu** aynı sonucu verince o sonucu almış sayılır.
`diagnose`'un ValueError verdiği parça "sonuç yok" sayılır, sayısı basılır. Yalnız raporlanan durumlarda ilk 3 parça yeter (en az 2'si).

**Brito kaydı.** Mendeley otomatik indirmeye izin vermiyor: arşivler `<cache-dir>/brito/01.zip … 20.zip` olarak elle konur, sha256'ları testteki listeyle
denetlenir; yoksa `NOT RUN` ve indirme adresi basılır. Yirmisi de bu oturumda hazır: `/tmp/claude-0/s/342283121306/scratchpad/brito/`; sha256'lar yanındaki
`mend/list.tsv`'nin ilk 20 satırında, 3. sütunda. Silindiyse Burak'ın Drive klasöründen yeniden indirilir; eksikken sınav koşulmaz. Üye `Test NN_<koşul>/YYYYMMDD-HHMMSS.npy`, `np.load(..., allow_pickle=False)`, (4, 25000), 25 kHz. Ada
göre ilk 30 dosya. Girilen devir 1238 rpm.

*Süreklilik kuralı* (sinyaller görülmeden yazıldı). Bir dosyanın son 64 örneğinden sonraki dosyanın ilk örneği kestirilir; hata, dosya içindeki hataların
medyanına bölünür. Karşılaştırma için aynısı bilerek bir dosya atlanarak (i → i + 2) yapılır.
```python
def join_errors(pieces: list[NDArray], step: int = 1) -> NDArray:
    """|one-step prediction error| at the first sample of pieces[i + step] after pieces[i], over the median error inside a piece."""
    x = np.concatenate(pieces); mean = x.mean()
    r = fftconvolve(x - mean, (x - mean)[::-1])[x.size - 1: x.size + 64]
    r[0] *= 1 + 1e-9                                 # keeps the Toeplitz system solvable for a noise-free line
    a = solve_toeplitz(r[:-1], r[1:])                # 64 coefficients, newest sample first
    def errors(p): return np.abs(p[64:] - fftconvolve(p, a)[63: p.size - 1])
    inside = np.median(np.concatenate([errors(p - mean) for p in pieces]))
    ends = [np.r_[pieces[i][-64:], pieces[i + step][:1]] - mean for i in range(len(pieces) - step)]
    return np.array([errors(p)[0] for p in ends]) / inside
```
Bir deney kesintisiz sayılır, ancak ve ancak: 29 ek × 4 kanalın medyanı ≤ 2; atlanmış eklerin medyanı ≥ 3 (değilse yöntem bu sinyalde ayıramıyordur); dört kanal
medyanı 5'i geçen tek ek yok. Görülmüş 14388093'ün 5 s'lik 40 dosyasında kural kesintisiz 1 s'lik parçaların 35'ini kesintisiz saydı, aralarında 0,5 s boşluk
bırakılan parçaların hiçbirini saymadı. Yanılınca güvenli yolu seçiyor.
Yirmi deneyin biri bile kesintili çıkarsa yirmisi de öbür yolla ölçülür, yoksa karşılaştırma eşit olmaz: her 1 s'lik parçanın 1×-6× genlikleri, mertebe başına
30 parçanın medyanı, sınır `healthy_limit`; satırlar yalnız artan mertebelerle, ½× yok. Bu yolda 1× aranmaz, girilen 1238 rpm kullanılır: 20,6 turluk parçada
Hann ana lobu ±0,1 mertebeyi doldurur ve 1× sınaması hiç geçemez.

- [ ] **Step 1: Sınır denetimi.** Ayar verisindeki 14 sağlam sinyalin (CWRU 97-100, Torino `C0A_*_505_1`, iki kanal) iki bilezik puanının en yükseği,
  0,05'e yukarı yuvarlanınca `BEARING_LIMIT` olmalı. Beklenen 0,764 → 0,80.
- [ ] **Step 2: Ölçütleri yaz.** Her satır bir `runner.check`; ayrıca sayılar basılır. Devir olarak nominal devir girilir; Torino'da kaydın kendisinden ölçülen
  devir (`_torino_shaft_hz`), çünkü gerçek devir nominalin %5,5-15,4 altında.

| Ölçüt | Hesap | Geçer |
|---|---|---|
| 1 | Torino 0A, 24 sinyal, herhangi bir bilezik `Found` | ≤ 1 |
| 2 | Torino 1A, 24 sinyal: iç `Found`; dış `Found` | ≥ 12; ≤ 1 |
| 3 | Pompa seti, 2 numaralı motor, ch1, 17 durum: arızalı bileziğin satırı `Found` (öbür bileziğin `Found` sayısı da basılır) | ≥ 9 |
| 3, sağlam | aynı sensör, `healthy 1-3`, üç devir: herhangi bir bilezik `Found` olan parça | ≤ %5 |
| 4 | sağlam 041-050: `raised` True, 10 × 4 devir × 4 sensör × 6 mertebe = 960 karar; 30 ve 40 Hz'de Looseness `Check`, 80 sinyal | ≤ 48; ≤ 4 |
| 4, ek denetim | aynı 960 kararın `None` sayısı (karar verilmeyen yer hatasız sayılmasın diye), nedenlerine göre ayrı da basılır. Çizgi koşulundan önce sınır 0'dı; bu koşul görülmüş kayıtlarda 895 çizginin 11'ini (%1,2) belirsiz bırakıyor | ≤ 48 |
| 5 | iki disk, 20/30/40 Hz, 60 dosya: en az bir sensörde `raised[0]` True (devir ve disk ayrı da basılır; 10 Hz'in 20 dosyası ayrıca basılır, ölçüte girmez) | ≥ 54 |
| 6 | eksen kaçıklığı ve rulman dosyaları: satır başına `Check` sayısı | tablo |
| 7 | 4 numaralı motor: referans `healthy 1` ve `healthy 2`'nin bütün parçaları, sınanan `healthy 3`'ün bütün parçaları, 5 sensör × 6 mertebe: `raised` True. Payda 4 ve 9'daki gibi bütün kararlar; `None` sayısı, karar verilenler içindeki pay ve 1×'inki ayrıca basılır | ≤ %5 |
| 7, ters | referans `healthy 2` ve `healthy 3`, sınanan `healthy 1`'in her 4. parçası (araya sökme ve hizalama girmiş) | tablo |
| 8 | aynı referans (`healthy 1` ve `2`); `unbalance motor 5` (80 g) ve `6` (120 g): en az bir sensörde `raised[0]` True | ikisi de |
| 8, yalnız rapor | `unbalance motor 1-4`, `unbalance pump 1-3`, `align angular 1-5`, `align parallel 1-4`, `align combination 1-4`; 2 numaralı motor `loose foot motor` (referans o devrin `healthy 1` ve `2`'si): en az bir sensörde `Check` veren satırlar | tablo |
| 9 | Brito, her sağlam deney öbür dördüyle: `raised` True, 5 × 4 sensör × 6 mertebe = 120 karar (`None` sayısı da basılır) | ≤ 6 |
| 10 | sağlam 5 deney referans; en az bir sensörde `Check` veren deney: Unbalance / Misalignment / Looseness kendi 5 deneyinde | ≥ 4 / ≥ 3 / ≥ 3 |
| 10, sağlam | 9'daki düzende Looseness'ı en az bir sensörde `Check` veren sağlam deney | ≤ 1 |
| 11 | MaFaulDa, 31 kayıt: 1×'i bulan bütün ivme kanalları takometreden ≤ 0,1 Hz ayrı ve en az biri buldu | ≥ 28 |
| 12 | 186 sinyalde `half_order_line` True (kaçında aranabildiği de basılır) | ≤ 9 |
| 13 | 186 sinyalde iki bilezik de `No verdict` ve metinde `shaft harmonic` | 186 |

  10'un tablosu, `Check`'i artan mertebelerin mi ½×'in mi verdiğini de yazar. Bu düzenekte sinyale bakmadan bilinen çakışmalar: motor milinin 3. katı 4×'te; kayış
  yalnız 0,37-0,42× diye bilindiğinden 5., 8., 10., 12., 13., 15. ve 16. katı 2×-6× aralıklarına düşebilir. ½× aralığına hiçbiri düşmez, şebekenin iki katı 5,82×'te.
  MaFaulDa: `https://www02.smt.ufrj.br/~offshore/mfs/database/mafaulda/normal.zip`, sütun 0 takometre, 1-6 ivme, 7 mikrofon; 51,2 kHz (site iki hız yazar, bkz. spec); rulman 8 bilye,
  0,7145 / 2,8519 cm, 0°. Takometre devri: yükselen kenarlar arası ortalama. Dosyalar 4 süreçle işlenir (`ProcessPoolExecutor(4)`).
- [ ] **Step 3: Prova.** Yalnız kodun koştuğuna bakılır. Sınav adları yerine geçici olarak görülmüş kayıtlar yazılır: Torino 500 N; 14388093'te referans sağlam 001,
  002 ve (üçe tamamlamak için) eksen kaçıklığı 001, sınav sağlam 002 ve dört arızanın 002'si; MaFaulDa'nın 30 Hz altı kayıtları; Brito için aynı biçimde yazılmış
  yapay `.npy` arşivleri (biri kesintisiz, biri kesintili takım; iki yol da koşar); pompa seti için 7 ve 8'de 2 numaralı motorun `healthy 1-3` kayıtları (ilk 10'ar
  parça), 3'te yalnız yapay sinyaller (`modulated`), çünkü sağlam kayıtların rulman puanı görülmemiş kalmalı. Süreklilik kuralı 14388093'ün 001 ve 002 dosyalarında sınanır: 1 s'lik
  kesintisiz parçalarda 40 dosyanın en az 30'u kesintisiz çıkar, 1 s'de bir alınan 0,5 s'lik parçalarda hiçbiri çıkmaz.
  Sonra adlar geri alınır, suite sınav koşulmadan commit edilir: `Add the acceptance checks of the diagnosis rules`.
- [ ] **Step 4: Sınavı bir kez koştur.** Pompa seti indirildi ve 2,0 kat onaylandı; `RAISED_RATIO` bundan sonra değişmez. Çıktı spec'e "Sonuçlar" başlığıyla, tutmayanlarla birlikte
  yazılır. Kural, sınır veya ölçüt değiştirilmez.
- [ ] **Step 5 (Task 7'de yapılır): Tutmayan varsa** ilgili satır `No verdict`'e çevrilir (önce testi) ve spec'e yazılır; 4, 9, 11 veya 12 tutmazsa hangi satırın kapanacağı Burak'a sorulur. Ölçüt
  silinmez, eşiği değişmez: dosyanın başına `MISSED: <sayı>` yazılır ve `runner.check` yerine `KNOWN MISS: <sayı>, limit <x>` basılır (`vmd_real_data_validation.py`,
  2. ölçüt gibi). Kapanan satırın `Found` veya `Check`'ini sayan bütün ölçütler, tutmuş olanlar da, artık yeniden hesaplanmaz: sınavda ölçülen sayı sabit metin
  olarak basılır, çünkü satır kapalıyken sayı hep 0 çıkar. Commit, push, **sonuçlar Burak'a gösterilir ve onay beklenir.**

## İkinci kural (Task 6-8)

Burak tasarımı 2026-12-29'da onayladı (`docs/specs/diagnosis.md`, "İkinci kural"). **Sıra: Task 6, 7, 8, sonuçlar Burak'a gösterilir, sonra 4 ve 5.** Task 3 Step 5'in
işi Task 7'dedir. Task 1-3'ün metni o günkü kuralı anlatır; çeliştiği yerde bu bölüm geçerlidir.

**Bu planda verilen kararlar:**

- `diagnose(..., rpm_measured=False)`: `True` ise rulman satırları verilen devri kullanır (bulunan 1× çizgisini değil; MaFaulDa'nın 31 kaydının 4'ünde o çizgi yanlıştı) ve devir
  doğrulanmış sayılır. Mertebe satırları yine 1× çizgisi arar.
- 2×-6× satırı: `Check` = 2× arttı veya 3×-6×'in en az ikisi arttı. `No sign` = açık kalan mertebeler de artmış olsa koşul sağlanamıyor. Kalanı `No verdict`.
- ½× çizgisi varsa yalnız Looseness ve Rub satırına yazılır. Yoksa hiçbir şey yazılmaz.
- En az örnek sayısı kuralı kalkar (kurtogramındı). Yalnız gürültüyle 50-300 tur ve 1-25 kHz'de en yüksek puan 0,51 çıktı; 50 tur sınırı durur.
- Paderborn'da okunamayan veya `diagnose`'un geri çevirdiği kayıt ölçütün aleyhine sayılır: sağlam rulmanda yanlış alarm, arızalıda "bulunamadı". MaFaulDa'da da böyle.
- Brito gerilemesinde 9. ve 10. ölçütün 30 dosyalık yolu ve süreklilik denetimi 420 dosyalık sayımla değişir; ilk sınavın sonuçları spec'te kalır.

### Task 6: İkinci kural, kod ve birim testleri

**Files:** Modify: `dsp_core/bearing_score.py`, `dsp_core/diagnostic_rules.py`, `tests/diagnosis_validation.py`, `tests/real_data_validation.py`,
`tests/diagnosis_real_data_validation.py` (yalnız `import` ve `test_bearing_limit`; kalanı Task 7), `docs/specs/diagnosis.md`, `CHANGELOG.md`

**Interfaces — Produces:**

```python
# dsp_core/bearing_score.py
BEARING_LIMIT = 0.75  # log10 ratio: highest healthy score of the tuning records, 0.731, rounded up to 0.05
def whitened_envelope_spectrum(x, fs) -> tuple[NDArray, NDArray]   # Hz; no unit
# dsp_core/diagnostic_rules.py
def diagnose(x, fs, rpm, bearing=None, healthy=None, factor=1.0, unit="", rpm_measured=False) -> Diagnosis
_ORDER_ROWS                       # two rows, .fault "1× vibration" and "2×-6× vibration"
def _order_finding(row, raised, texts, reasons) -> Finding
def _measure_healthy(x, fs, entered_hz, tested_hz) -> tuple[Line | None, list[float | None]]   # unchanged
def _judge_orders(freqs, spectrum, line, shaft_hz, healthy, step_hz, shared_lines, factor, unit) -> _Comparison
    # healthy: name -> what _measure_healthy returns; the judging half of today's _compare_orders, which now only measures and calls it
# tests/real_data_validation.py
N_LEVELS, kurtogram_band_spectrum  # moved here unchanged: the tests of the Kurtogram tab still use them
```

`Diagnosis.findings` yine 8 satır: outer race, inner race, ball, `1× vibration`, `2×-6× vibration`, `Looseness`, `Rub`, `Crack`. Öbür alanlar değişmez.

- [ ] **Step 1: Testleri yeni kurala göre yaz, eski kodda tutmadıklarını gör.** `tests/diagnosis_validation.py`'deki her test durur; eski satır adına, 0,80'e veya kurtograma bağlı
  beklenti yenisiyle değişir, konusu kalmayan (örnek sayısı, ½× ile Looseness/Rub `Check`) yerine yeni davranışın testi gelir. Raporda silinen ve değişen testler tek tek yazılır. Yeni testler:

| Test | Beklenen |
|---|---|
| `whitened_envelope_spectrum`, uzunluk 1000 ve 1001 | frekanslar `k·fs/n`, `n//2 + 1` değer; sonuç `x`'in 1000 katı ve ortalaması kaydırılmışında aynı (bağıl 1e-9) |
| aynı, mil çizgisi rulman darbesinden 100 kat güçlü | puan 0,75'in üstünde; aynı sinyalde `compute_envelope_spectrum` (bütün bant) sınırı geçemiyor |
| aynı, spektrumunda tam 0 olan çizgiler (tam periyotlu tek sinüs; çift uzunlukta) | sonuç sonlu, uyarı yok |
| yalnız gürültü, 50 tur, 1 kHz, 100 tohum | hiçbir puan 0,75'i geçmez |
| arızalı bilezik, sinyalde 1× yok, `rpm_measured` False / True | `Check` ve `No clear 1× line: speed not confirmed` / `Found`, o cümle yok |
| sağlam rulman, 1× yok, False / True | `No verdict` / `No sign` |
| `rpm_measured` True, verilen devrin %1 yanında daha güçlü yabancı çizgi | rulman frekansları verilen devirden; `Found` durur; mertebeler bulunan çizgiden |
| `rpm_measured` True, 1× yok | uyarı `no clear 1× line within 2 % of 1800 rpm; the measured speed is used` |
| yalnız 1× 3 kat | `1× vibration` `Check`, `2×-6× vibration` `No sign` |
| 2× 3 kat / 3× ve 5× 3 kat / yalnız 4× 3 kat | ikinci satır `Check` / `Check` / `No sign` |
| 2× arttı değil, 3× açık, 4× arttı / 3× ve 4× açık / yalnız 3× açık | `No verdict` / `No verdict` / `No sign` |
| 2× açık, kalanı artmamış; 2× açık, 3× ve 4× arttı | `No verdict`; `Check` |
| sağlam kayıt yok | iki satır `No verdict`, `Needs healthy recordings` |
| ½× çizgisi var / yok | Looseness ve Rub `No verdict`; `Line at 0.500×, 9 times its surroundings; healthy machines show it too. Needs phase or orbit` (sayı ölçülen) / `Cannot be told apart from one sensor's spectrum; needs phase or orbit`. Crack iki durumda da ikincisi |

- [ ] **Step 2: `whitened_envelope_spectrum`.** `x`'in ortalaması çıkarılır, tam uzunlukta (sıfır doldurma yok) dönüşümü alınır, her çizgi kendi büyüklüğüne bölünür (büyüklüğü 0 olan çizgi 0
  kalır), 0 Hz ve çift uzunlukta fs/2 sıfırlanır; yalnız pozitif frekanslardan geri dönülür, büyüklüğünün karesinden ortalaması çıkarılır, onun genlik spektrumu verilir:

```python
spectrum = fft.rfft(x - x.mean())
magnitude = np.abs(spectrum)
white = np.divide(spectrum, magnitude, out=np.zeros_like(spectrum), where=magnitude > 0)
white[0] = 0
if x.size % 2 == 0:
    white[-1] = 0
envelope = np.abs(fft.ifft(white, x.size)) ** 2
return np.arange(x.size // 2 + 1) * fs / x.size, np.abs(fft.rfft(envelope - envelope.mean()))
```

  Kaynak docstring'de: [SmithRandall2015] Method 2; öneren [Borghesani2013a] (makale okunmadı, öyle yazılır). `line_score` değişmez; yalnız sınır 0,75 olur.
- [ ] **Step 3: Kurallar.** Bir mertebenin ağırlığı 1× ve 2× için 2, 3×-6× için 1'dir; satır, artmış mertebelerin ağırlığı 2'yi bulunca `Check`, artmamış olmayanlarınki 2'yi bulmayınca
  `No sign`, arada `No verdict` olur (iki satır için tek fonksiyon). Kanıt: satırın bütün mertebe metinleri `; ` ile, sonra `Check`'te
  `Possible causes: ...`, `No sign`'da varsa not, `No verdict`'te nedenler. Metinler:
  - 1×: `unbalance, looseness, misalignment, bow, rub, crack, coupling fault, loose rotating part, weak foundation, load, resonance, electrical (motor or mains), nearby machine`.
  - 2×-6×: `misalignment, looseness, unbalance, rub, bearing defect, crack, bow, coupling fault, pipe strain or soft foot, blade pass, gear error, load, resonance, electrical (motor or mains), another shaft`;
    `No sign` notu: `Misalignment may raise only 1×, or show in the axial direction`.
  Kullanılmayan alanlar, sabitler ve metinler (`MIN_SCORE_SAMPLES`, `half_also`, `prefix` ...) silinir. Nedenlerin kaynağı: [ISO13373-3] Tablo B.1, [Matsushita2019], [BentlyHatch2002], [Muszynska1995];
  modül docstring'i yeni kurala göre düzeltilir.
- [ ] **Step 4: `test_bearing_limit`** (CWRU, Torino) yeni spektrumla koşar: en yüksek sağlam puan 0,731, yukarı yuvarlanınca 0,75. `tests/real_data_validation.py` (`--cache-dir` ile) sayıları değişmeden geçer.
- [ ] **Step 5: Bilinen sınırlar yeni puanla yeniden ölçülür** (betik scratchpad'de, yapay sinyal): spec'in "Bilinen sınırlar"ındaki tek örneklik sıçrama, turda bir darbe (6309, 30 s, 1× ve 4 katı, 100 makine),
  10 s içinde %0,08-0,33 devir kayması, iki turda bir sürtme. Eski sayılar yenileriyle değişir; konusu kalmayan (Gevşeklik, Sürtme, Balanssızlık satırları) yeni satır adlarıyla yazılır.
- [ ] **Step 6: Belgeler.** Spec: "Ekranda ne görünür" örneği ve "Kurallar" yeni kurala göre; "İkinci kural" bölümünün "Neden", "Yaklaşımlar", sonuç tabloları ve ölçütleri durur. CHANGELOG girdisi.
- [ ] **Step 7: Denetim.** `diagnosis_validation.py` ve `real_data_validation.py` geçer; `ruff` temiz; üç teşhis modülünde satır ve dal %100; `diagnostic_rules.py` 400 satırı geçmez. Elle mutasyon
  (yeni ve değişen satırlar: ağırlıklar, eşik, `rpm_measured`'ın üç etkisi, sıfırlanan iki çizgi, karesi) — yaşayan her mutasyon ya teste ya da gerekçeye bağlanır.
  Commit: `Name the sign, not the fault, and score bearings on the whitened signal`.

### Task 7: Gerileme denetimi ve yeni sınavın testi

**Files:** Modify: `tests/diagnosis_real_data_validation.py`, `docs/references.bib` (`Lessmeier2016`, doi:10.36001/phme.2016.v3i1.1577), `docs/specs/diagnosis.md` (ilgili sayılar), `CHANGELOG.md`. Create: `tests/diagnosis_second_exam.py`

**Bu taskta hiçbir kod şunları açmaz:** Paderborn'un `K*`, `KA*`, `KI*` arşivleri; MaFaulDa'nın `normal` dışındaki klasörleri ve `normal` içinde `MAFAULDA_HZ`'de olmayan 18 kayıt. Adları listelemek serbest.

- [ ] **Step 1: Eski suite.** Eşikler değişmez. Tutan ölçüt `runner.check` olarak kalır; tutmayan, `KNOWN MISS: <sayı>, limit <x>` diye o koşunun sayısıyla basılır ve dosyanın başında nedeniyle listelenir.
  Beklenen: 1 ve 2 tutar; 5 (40/60), 11 (27/31) ve 12 (13/186) tutmaz; 3 girilen devirle ölçülür. Beklenmeyen bir sonuç raporda yazılır, sessizce işaretlenmez.
  - 3'ün yanına, yalnız raporlanan ikinci sayım: `rpm_measured=True` ile doğru ve yanlış bilezik (deneme koşusunda 14 ve 3 / 17).
  - 4'ün Looseness yarısı ve 10'un Looseness satırı hesaplanmaz, çünkü satır hep `No verdict`: ilk sınavın sayısı sabit metin olarak basılır (`first rules, 2026-12-28; row closed`).
  - 6 ve 8 yeni iki satırla raporlanır; satırları kapanan sayımlar kalkar.
- [ ] **Step 2: Brito, 420 dosya.** Bir deneyin 420 dosyası, ada göre sıralı, 30'arlık 14 parça; her parça ve sensör için `piece_amplitudes`. Sınanan her parça, öbür sağlam deneylerin her birinin 14 parçasının
  geometrik ortalamasıyla (deney başına bir değer) yargılanır. Dört sensörden biri `Check` verirse parça sayılır. Sonuç birebir gerileme sayısıdır:

| Durum (70 parça) | 1× vibration | 2×-6× vibration |
|---|---|---|
| Healthy | 8 | 5 |
| Unbalance | 70 | 0 |
| Looseness | 70 | 48 |
| Misalignment | 0 | 43 |

  `join_errors`, `is_continuous`, `causes`, kesintisiz yol ve testleri silinir; arşiv denetimi 420 dosya ister. Dosyalar deney deney okunur (hepsi birden belleğe sığmaz), en çok 3 işçi.
- [ ] **Step 3: `tests/diagnosis_second_exam.py`.** Ölçütler 14-19, spec'teki eşiklerle; `--no-show`, `--cache-dir`, `--only paderborn,mafaulda`; eksik arşiv `NOT RUN` ve çıkış kodu 1 (eski suite'teki `NotRun` ve ana döngü
  yeniden kullanılır). Dosyanın başında ölçütlerin sinyaller açılmadan yazıldığı yazar.
  - **Paderborn.** `<cache-dir>/paderborn/<ad>.rar`; 28 ad ve md5 Zenodo 15845309 kaydından. Healthy: K001-K006; outer: KA01, KA03, KA04, KA05, KA06, KA07, KA09, KA15, KA16, KA22, KA30; inner: KI01, KI03, KI04, KI05,
    KI07, KI08, KI14, KI16, KI17, KI18, KI21. İndirme yok (4,7 GB): eksikse `NotRun` bağlantıyı yazar. Rulman başına `bsdtar -xf` (yoksa `tar`; Windows'unki bsdtar'dır) ile geçici klasöre açılır, okununca silinir; en çok 2 işçi.
    7z bu arşivlerde çöküyor ve yarım dosya bırakıyor. Dosyalar: `<ad>/<koşul>_<ad>_<1-20>.mat`, koşullar N15_M07_F10, N09_M07_F10, N15_M01_F10, N15_M07_F04. Okuma: `scipy.io.loadmat(f, squeeze_me=True, struct_as_record=False)`,
    dosya adıyla aynı anahtar, `.Y` içinde `Name == "vibration_1"` (64 kHz, yaklaşık 4 s) ve `Name == "speed"` (rpm).
    Kayıt başına `diagnose(vibration, 64000, speed.mean(), bearing=6203, rpm_measured=True)`; 6203: 8 bilye, 6,75 mm, 28,55 mm, 0° (3,054× ve 4,946×).
    14: outer veya inner `Found` olan sağlam kayıt ≤ 24/480. 15: doğru bilezik 80 kaydın 40'ından çoğunda `Found`, ≥ 11/22 rulman. 16: yanlış bilezik aynı biçimde ≤ 2/22. Rulman başına bir satır basılır; koşula göre ayrım ve
    devir doğrulanmamış sayılsaydı `Found` kalacakların sayısı yalnız raporlanır.
  - **MaFaulDa.** `<cache-dir>/mafaulda_full.zip`, üyeler diske açılmadan okunur; üye adları `normal/<Hz>.csv`, `imbalance/<g>g/<Hz>.csv`, `horizontal-misalignment/<mm>mm/<Hz>.csv`, `vertical-misalignment/<mm>mm/<Hz>.csv`.
    Devir her kayıtta takometreden (`tachometer_hz`). Komşu devirler %2'den uzak olduğu için `healthy=` kullanılamaz: 49 sağlam kaydın her biri `_measure_healthy(x, fs, kendi devri, kendi devri)` ile, sınanan kayıt
    `amplitude_spectrum`, `shaft_line` ve `_judge_orders` ile ölçülür; referans, takometre devri en yakın 6 sağlam kayıt (19'da kendisi hariç); satırlar `_order_finding`'den. Rulman girilmez (3× ve 5× BPFO ve BPFI ile ortak kalırdı). Böylece
    çizgi koşulları ve `MAX_LIMIT_RATIO` programdakiyle aynıdır. En çok 3 işçi.
    17: 20, 25, 30, 35 g'nin 188 kaydında `1× vibration` altı kanaldan birinde `Check`, ≥ 151. 18: yatay 2.0 mm ve dikey 1.90 mm'nin 99 kaydında `2×-6× vibration`, ≥ 50. 19: `MAFAULDA_HZ`'de olmayan 18 sağlam kayıtta iki satırın her biri ≤ 2.
    Yanlarında karar verilemeyen kayıtlar (`Check` yok ve en az bir kanal `No verdict`); 6, 10, 15 g ve küçük kaçıklıklar yalnız raporlanır. Klasörlerdeki kayıt sayısı 188, 99 ve 18 değilse test durur.
- [ ] **Step 4: Yapay verili denetimler** (dosyanın içinde, veri olmadan koşar): sayım ve eşik kenarları (40 ve 41 kayıt, 24 ve 25, 151 ve 150), okunamayan kaydın aleyhte sayılması, en yakın 6'nın seçimi ve kendisinin hariç tutulması,
  eksik arşiv ve yanlış md5, yapay bir MaFaulDa zip'inde 1×'i 3 kat artmış kaydın `Check`, artmamışın `No sign` vermesi.
- [ ] **Step 5: Prova.** Paderborn yolu yalnız `KB23.rar` ile (sınavda yok; iki bileziği de arızalı, ölçüt sayılmaz). MaFaulDa yolu, görülmüş 31 sağlam kayıttan yapılan ve üye adları gerçek zip'inkilere benzeyen küçük bir zip ile. Prova ölçülen süreyi de yazar.
- [ ] **Step 6: Koştur ve commit et.** Eski suite'in her veri kümesi, `diagnosis_validation.py`, `ruff`. Commit: `Add the acceptance checks of the second diagnosis rule`.

### Task 8: İkinci sınav

- [ ] **Step 1:** Task 6 ve 7'nin denetimi temiz ve commit'ler itilmiş. 28 arşivin md5'i tutuyor.
- [ ] **Step 2: Bir kez koştur** (Paderborn, MaFaulDa). Çıktı saklanır. Kural, sınır ve ölçüt bundan sonra değişmez.
- [ ] **Step 3:** Sonuçlar tutmayanlarla birlikte spec'e, "İkinci kural"ın altına "Yeni sınavın sonuçları" başlığıyla yazılır; ölçütlerin altındaki kapatma kuralı uygulanır (önce testi). Commit, push,
  **sonuçlar Burak'a gösterilir; Task 4 onun onayıyla başlar.**

## Üçüncü kural (Task 9-11)

Burak 2026-12-29'da onayladı (`docs/specs/diagnosis.md`, "Üçüncü kural"). **Sıra: Task 9, 10, 11, sonra 4 ve 5.** Task 1-8'in metni o günkü kuralı anlatır; çeliştiği yerde bu bölüm geçerlidir.

**Bu planda verilen kararlar:**

- Sınırın altında kalan bilezik, devir doğrulanmış olsa da `No verdict` verir. `No sign` yalnız iki mertebe satırında kalır.
- "No defect line seen" yalnız çizgiye bakılabildiyse yazılır. Bakılamadıysa (mil katı, fs/2 ...) bugünkü neden yazılır, ardından yalnız kontrol cümlesi gelir.
- Bilye satırı `Not reliable enough to judge` demeye devam eder, ardından kontrol cümlesi gelir. `No bearing data entered` satırları değişmez: yapılacak iş, veriyi girmektir.
- ½× çizgisi varsa cümlesi Looseness ve Rub satırının başında kalır; `Needs phase or orbit` yerine o satırın kontrol cümlesi gelir.
- Logaritmadan önce zarfa, ortalamasının 1e-6'sı eklenir: tam 0 olan örnekte logaritma sonlu kalır. Görülmüş kayıtlarda 1e-12 ile aynı sayıda kaydı bulur.

### Task 9: Üçüncü kural, kod, birim testleri ve gerileme

**Files:** Modify: `dsp_core/bearing_score.py`, `dsp_core/diagnostic_rules.py`, `tests/diagnosis_validation.py`, `tests/diagnosis_real_data_validation.py`, `tests/diagnosis_second_exam.py`,
`docs/references.bib`, `docs/specs/diagnosis.md`, `CHANGELOG.md`

**Interfaces — Produces** (imzalar değişmez):

```python
# dsp_core/bearing_score.py
BEARING_LIMIT = 0.70  # log10 ratio: highest judged healthy score of the seen records, 0.690 (Paderborn), rounded up to 0.05
LOG_FLOOR = 1e-6      # fraction of the mean squared envelope: keeps the logarithm finite where the envelope is 0
def whitened_envelope_spectrum(x, fs) -> tuple[NDArray, NDArray]   # now of the logarithm of the squared envelope
```

- [ ] **Step 1: Testleri yeni kurala göre yaz, eski kodda tutmadıklarını gör.** Her test durur; yalnız eski sınıra, kare zarfa ve bileziklerin `No sign`'ına bağlı beklenti değişir. Raporda değişen testler tek tek yazılır.

| Test | Beklenen |
|---|---|
| `whitened_envelope_spectrum`, uzunluk 1000 ve 1001 | terim terim toplanan tanım: `log(squared + 1e-6·ortalama)`'nın ortalaması çıkarılmış dönüşümü; 1000 katında ve ortalaması kaydırılmışında aynı |
| tek sinüs / tam 0 olan tek çizgi | sıfır spektrum / sonlu, uyarı yok (eskisi gibi) |
| gürültüde 50 tur, 100 tohum | hiçbir puan 0,70'i geçmez |
| arızalı bilezik + birkaç rasgele, çok sert tek darbe | puan 0,70'in üstünde; aynı kayıtta kare zarfın puanı daha düşük (logaritmanın nedeni; kare zarf testin içinde hesaplanır) |
| sağlam rulman, 1× yok, `rpm_measured` False / True | ikisi de `No verdict`; False'ta `No clear 1× line: speed not confirmed` sonda |
| verilen puanlarla satırlar (`test_race_rules`) | sınır 0,70; tam 0,70 `No verdict` |

  Kanıt metinleri birebir:
  - sınırın altındaki bilezik: `BPFO 107.5 Hz: score 0.31, limit 0.70. No defect line seen; this does not clear the bearing. Check: noise, bearing temperature, the trend against earlier recordings`
  - bakılamayan bilezik: `BPFO 107.5 Hz: a multiple lies on a shaft harmonic. Check: noise, bearing temperature, the trend against earlier recordings`
  - bilye: `2×BSF 141.4 Hz: score 0.35. Not reliable enough to judge. Check: noise, bearing temperature, the trend against earlier recordings`
  - Looseness: `Check: bolts and foot; amplitude and phase on both sides of each joint`; ½× varsa başında `Line at 0.500×, 9 times its surroundings; healthy machines show it too. ` (sayı ölçülen)
  - Rub: `Check: 1× phase over time at constant speed, run-up against run-down, orbit`; ½× varsa aynı baş cümle
  - Crack: `Check: 1× and 2× amplitude and phase over weeks at the same speed and load, run-down against an earlier run-down`
- [ ] **Step 2: Kod.** `whitened_envelope_spectrum`'da yalnız son iki satır değişir; gürültüsüz periyodik sinyalin sıfır spektrumu durur. `line_score` değişmez. Modül başlığı, docstring'ler ve `Finding.result`
  açıklaması yeni kurala göre düzelir. Kaynaklar: `[Borghesani2017]` doi:10.1016/j.ymssp.2016.12.033 ve `[Borghesani2016]` doi:10.1016/j.ymssp.2015.08.014 (künyeleri doğrulandı, okunmadı; öyle yazılır),
  `[Antoni2019]` doi:10.1016/j.ymssp.2018.05.012 (okundu); `docs/references.bib`'e eklenir. Kontrol cümlelerinin kaynağı: [ISO13373-3] Çizelge A.1 adım 4-5, [BentlyHatch2002] s. 464-469, 524-530.
- [ ] **Step 3: `tests/diagnosis_real_data_validation.py`** (`--cache-dir`). Eşikler değişmez. Beklenen: `test_bearing_limit` en yüksek 0,683, sınır 0,70; ölçüt 1 tutar; ölçüt 2 iç bilezik en az 12/24.
  *Düzeltme 2026-12-29:* burada 17/34 yazıyordu; o sayı ayar verisindeki 10 sinyali de sayar. Ölçülen 10/24, ölçüt tutmadı; ne yapılacağına Burak karar verir.
  Pompa sayıları yeniden yazılır. Beklenmeyen sonuç raporda yazılır, sessizce işaretlenmez.
- [ ] **Step 4: `tests/diagnosis_second_exam.py`** artık görülmüş verinin gerileme denetimidir. Dosyanın başı: sınav 2026-12-29'da ikinci kuralla bir kez koşturuldu, sonucu spec'tedir, 15 orada tutmadı; bu dosyanın
  bugünkü sayıları kanıt değildir, çünkü üçüncü kural bu kayıtlara bakılarak seçildi. Eşikler değişmez. Beklenen: 14: 0/480, 15: 12/22 rulman (863/1760 kayıt), 16: 0/22; MaFaulDa sayıları aynı (188/188, 56/99, 1/18, 0/18).
  Yapay denetimlerdeki bileziklerin `No sign`'ı `No verdict` olur.
- [ ] **Step 5: Bilinen sınırlar** (spec, "Bilinen sınırlar"): rulman puanına bağlı yapay sinyal sayıları (tek örneklik sıçrama, turda bir darbe, 10 s içinde devir kayması, iki turda bir sürtme) yeni puanla yeniden ölçülür
  (betik scratchpad'de, ~1 dk); eski sayılar yenileriyle değişir.
- [ ] **Step 6: Belgeler.** Spec "Ekranda ne görünür" ve "Kurallar" yeni kurala göre; ilk iki sınavın sonuçları, "İkinci kural" bölümü ve ölçütler durur. CHANGELOG girdisi (`## 2026-12-29`).
- [ ] **Step 7: Denetim.** `diagnosis_validation.py` geçer; `ruff` temiz; üç teşhis modülünde satır ve dal %100; `diagnostic_rules.py` 400 satırı geçmez. Elle mutasyon (logaritma, taban, sınır, `No verdict`, her kontrol cümlesinin
  doğru satırda olması); yaşayan her mutasyon ya teste ya gerekçeye bağlanır. Commit: `Score bearings on the log envelope and say what to check`.

### Task 10: Üçüncü sınavın testi (yapıldı, `69cb0fa`)

**Files:** Create: `tests/diagnosis_third_exam.py`. Modify: `docs/references.bib`, `CHANGELOG.md`

Burak'ın indireceği 60 `.mat` dosyası gelince başlar; `<cache-dir>/uored/` altına konur. Dosyalardan sınavdan önce yalnız değişken adları ve boyutları okunur, sinyale bakılmaz; sütunların sırası ve birimi
veri makalesinden (doi:10.1016/j.dib.2023.109327) alınır. Ölçütler 20-24 spec'teki gibi, ölçülmüş devirle (`rpm_measured=True`); sayımın kenarları, eksik ve bozuk dosya yapay verili denetimlerle sınanır.
Bu taskın ayrıntılı adımları dosyaların yapısı görülünce yazılır.

### Task 11: Üçüncü sınav (yapıldı, 2026-12-30; sonuç `diagnosis.md`)

- [ ] **Step 1:** Task 9 ve 10'un denetimi temiz, commit'ler itilmiş, 60 dosyanın yayımlanan özeti tutuyor.
- [ ] **Step 2: Bir kez koştur.** Çıktı saklanır; kural, sınır ve ölçüt bundan sonra değişmez.
- [ ] **Step 3:** Sonuçlar spec'e yazılır, ölçütlerin altındaki kural uygulanır (önce testi), Burak'a gösterilir.

### Task 4: Tablo ve ana programa bağlantı

**Files:** Create: `gui_widgets/diagnosis_widget.py`. Modify: `Son_wth_logo_alphav1.py`, `tests/gui_validation.py`

**Interfaces — Produces:** `class DiagnosisWidget(PlotStackWidget)`, `build_diagnosis_figure(state: dict) -> Figure`.
State: `kind "diagnosis"`, `key f"diagnosis|{group}|{name}"`, `name`, `short_title`, `title`, `xlabel ""`, `ylabel ""`, `fs`, `scale "Linear"`,
`rows: list[tuple[str, str, str]]` (8 bulgu, sonra uyarı başına `("Note", "", text)`), `stats_text`.
`title`: `file | group | Diagnosis | channel | 1782 rpm (found, entered 1800)`, `1800 rpm (entered)` veya `1800 rpm (measured)`.

- [ ] **Step 1: Tutmayan GUI testlerini yaz.** `GuiSession` `QFileDialog.getOpenFileNames`'i de yamalar (`gui.healthy_sources`). Test kendi TDMS'lerini yazar
  (`G`/`Acc`, 30 Hz ve katları, 8 s, `wf_increment`); ortak `synthetic.tdms`'e dokunulmaz, çünkü kanal listesi ekran görüntüsünü değiştirir.
  `test_diagnosis_tab` ve `test_diagnosis_reports`, `test_csv_file`'dan önce koşar; `test_canvas_guard` demetine `("diagnosis", plain_canvas)` eklenir.

| Test | Beklenen |
|---|---|
| 5 sağlam kayıt, sınananda 1× 3 kat | state var; `1× vibration` `Check`, `2×-6× vibration` `No sign`; birim `Amplitude convention` seçimine (`cmb_amp_conv`) uyar; hata yok |
| tablo | 8 + uyarı kadar satır, 3 sütun, hücreler düzenlenemez, tuvalin genişliğini doldurur; galeride, ayrıntıda, pencere daraltılınca ve `_refresh_plot_views_for_key`'den sonra her satırda \|`rowHeight(i)` − `sizeHintForRow(i)`\| ≤ 4 px |
| galeri: `Open Large`, sonra galerideki bir hücreye `QTest.mouseClick` | ayrıntı yeniden açılır |
| `Clear` | sonuç kapanır, durum yazısı `Diagnosis result cleared.` |
| zoom, reset, dikdörtgen zoom | hata yok |
| `.png`, `.pdf` | dosya var; şekilde her hücre metni kendi hücresinin içinde (`get_window_extent`), 40 `Note` satırıyla da |
| devir RPM kanalından, 1× yok, arızalı bilezik | `Check`, "speed not confirmed" yazmaz; başlıkta `(measured)` |
| devir kanalı penceredeki %1 ve %99'luk değerleri arasında ortalamanın %2'sinden çok değişiyor | bir hata; `The speed varies by 5.0 % in the window, at most 2 % is possible; crop it` |
| devir kanalı seçili değil | VMD sekmesindeki ileti |
| rpm 0 | bir hata iletisi, `rpm` geçer; önceki sonuç yerinde kalır (öbür sekmelerdeki gibi) |
| sınanan dosya sağlam listesinde | işçi başlamadan hata, dosya adı geçer |
| kanalı olmayan / NaN'lı / `wf_increment`'i farklı / sonradan silinmiş sağlam dosya | bir hata; `2: <ad>` geçer |
| iki klasörde aynı adlı dosya | `2 healthy recordings` notu |
| aynı dosya iki kez seçilir | listede bir kez |

- [ ] **Step 2: Koştur, tutmadığını gör.**
- [ ] **Step 3: Widget.** `panels={}`; `_row` içinde salt okunur `QTableWidget` (`Fault | Result | Evidence`, son sütun esner, sözcük kaydırma açık, renk yok),
  `self._row.setStretch(0, 0)`; `self.title.setVisible(self.mini)`; hücre tıklaması `clicked` yayar; `clear_plot` satırları siler. Satır yükseklikleri 0 ms'lik tek atımlık
  bir `QTimer` içinde `resizeRowsToContents` ile; zamanlayıcıyı `_draw` ve `horizontalHeader().sectionResized` başlatır. Şekil:
  `Figure(figsize=(14, max(8, 0.17 * toplam)))`, `ax.table`, 9 pt, metin `textwrap.fill`; bir satırın yüksekliği (metin satırı + 0,6) / toplam, `toplam` başlıkla
  birlikte bütün satırların (metin satırı + 0,6) toplamı.
- [ ] **Step 4: Ana program.** Sekme VMD'nin arkasına, `Waterfall View`'dan önce. `_build_diagnosis_tab_ui` VMD sekmesinin düzenini izler; denetimler:
  `lbl_diag_status`, `cmb_diag_channel`, `diag_fs_spin`, `chk_diag_crop`, `diag_t0_spin`, `diag_t1_spin`, `cmb_diag_speed` (`Constant speed`, `RPM channel of the Waterfall tab`), `diag_rpm_spin` (varsayılan 0),
  `diag_balls_spin` (0 = `No bearing`), `diag_ball_d_spin` (10), `diag_pitch_d_spin` (50), `diag_angle_spin`, `btn_diag_healthy`, `btn_diag_healthy_clear`,
  `list_diag_healthy`, `btn_diag_compute`, `btn_diag_clear`, `btn_diag_export`.
  Dokunulan yerler: import; `DEDICATED_CANVAS`; sekme kurulumu; düğme açma/kapama; `_on_plot_worker_finished` ve `_on_plot_worker_error` durum yazısı;
  `_export_current_plot` dalı (`get_view_range()` çağrılmaz); `_sync_diagnostic_channel_combos`; `PlotWorker` dağıtımı ve `_build_diagnosis_state`.
  - RPM kanalı: `_start_vmd_diagnostic`'teki kaynak seçimi ve denetimi ortak bir yardımcıya taşınır, iki sekme de onu kullanır. Devir, kırpılmış pencerede `speed_at`'in ortalaması; `rpm_measured=True` verilir.
  - Düğmenin ipucu: `Same machine, sensor, speed, load and warm-up state, from at least two separate days; 5 or more recordings`. Program günü denetleyemez.
  - `Add healthy recordings...` listeye ekler, aynı yolu iki kez almaz; liste yeni dosya açılınca kalır. Ekranda `1: a.tdms`, tam yol ipucunda.
  - `_load_diagnostic_signal`'daki kırpma ve NaN denetimi `_diagnostic_window(y, label)` olur; sağlam dosyalar da ondan geçer (aynı kırpma aralığı).
    Sağlam dosyanın türü `detect_file_type(path)`'ten gelir, aynı grup ve kanal `read_signal_from_source`'tan okunur. Dosyayı okurken ve denetlerken çıkan her `Exception`
    `raise ValueError(f"{label}: {exc}") from exc` ile adını taşır.
  - `wf_increment`, `TdmsFile.read_metadata(path)[group][channel].properties.get("wf_increment")` ile okunur; fark > %0,1 → `2: b.tdms: sampling interval 0.000122 s, the tested file has 0.000244 s`.
- [ ] **Step 5: Koştur, hepsi PASS.** `gui_validation.py` art arda 3 kez, çıkış kodu 0 (iş parçacığı kapanışı).
- [ ] **Step 6: Commit.** `Add the Diagnosis tab`.

### Task 5: Görünüm kanıtı ve kayıtlar

**Files:** Modify: `tests/ui_snapshot.py`, `.claude/skills/trdsp-verify/SKILL.md`, `AGENTS.md` ("This repo"), `CHANGELOG.md`, `pyproject.toml`

- [ ] **Step 1: Görünüm.** `trdsp-verify` bölüm 2, Task 4'ten önceki commit'e karşı. Yeni sekme çubuğu değiştirir ve sonraki `tab_i` numaralarını bir kaydırır:
  scratchpad'deki bir betik eski `tab_i`'yi yeni yerine eşler, iki görüntüde de yeni (geniş) sekme çubuğunun dikdörtgenini boyar. Beklenen: kalan her piksel ve
  bütün `export_*.png` aynı; `states.json`'da tek fark yeni `tab_8` anahtarı. Sekme çubuğunun önceki ve sonraki hâli ile yeni sekmenin ve tablonun görüntüsü
  Burak'a gösterilir.
- [ ] **Step 2: `ui_snapshot.py`** listesine `("diagnosis", w.btn_diag_compute)` eklenir (`Acc_tone`, 15000 rpm).
- [ ] **Step 3: `trdsp-verify`** üç yeni suite'i (`diagnosis_validation`, `diagnosis_real_data_validation`, `diagnosis_second_exam`) koşturur ve süresini yeniden yazar; `AGENTS.md` "This repo" sekmeyi, MaFaulDa ve Brito kayıtlarını ve yeni kapsam tabanını yazar;
  CHANGELOG tek girdide hepsini anlatır. `fail_under`, ölçülen değerin tam sayısına çıkar.
- [ ] **Step 4: `trdsp-verify`'ı baştan koştur,** bütün suite'ler `ok`, `ruff` temiz. Commit: `Verify and document the Diagnosis tab`. Push.
- [ ] **Step 5: Son denetim** (superpowers:requesting-code-review), bulgular düzeltilir, sonuç Burak'a sunulur.
