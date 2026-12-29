# Yardım sayfası ve kullanım kılavuzu

Durum: TASLAK, 2026-12-29. İstek: "html üzerinden bir help ve pdf olarak user manuel yazalım". Onay bekliyor.

## Amaç

TRDSP'yi ilk kez açan bir mühendis, dosyasını açıp doğru grafiği alabilsin ve programın ne söyleyip ne söyleyemediğini bilsin.

## Yaklaşımlar

| | Nasıl | Bedel |
|---|---|---|
| **A (öneri)** | Tek kaynak `help/index.html`. Tarayıcıda açılır, F1 açık sekmenin bölümüne gider. PDF aynı dosyadan Chromium ile üretilir | Yardım ayrı pencerede; PDF'i üreten kısa bir betik |
| B | Yardım programın içinde (`QTextBrowser`), PDF Qt ile | Denendi: formüller bozuk, resimler bulanık, PDF'te yer imi ve sayfa numaralı içindekiler yok |
| C | HTML ve ayrı bir Word kılavuzu | Aynı bilgi iki yerde; biri eskir |

A programa yeni paket eklemez. Chromium yalnız PDF'i üreten bilgisayarda gerekir.

## İçerik

1. Başlarken  2. Dosya açma  3. Sinyal ayarları  4. Spektrum ayarları  5. Grafiklerle çalışma  6. Waterfall ve mertebeler  7. Zarf ve kurtogram  8. Wavelet
9. VMD  10. Teşhis (sekme bitince yazılır; o zamana dek konmaz)  11. Dışa aktarma  12. Görev tarifleri  13. Hata iletileri  14. Yöntemler ve formüller  15. Ekler

- Grafik okuma anlatan her bölüm yayımlanmış gerçek ölçümle (CWRU, Zenodo) gösterilir; veri lisansının istediği atıf yazılır. Lisanslı standart ve kitaplardan metin ya da şekil alınmaz.
- Ekrandaki "?" anahtarları (31 tane) HTML'de aynı adla bulunur; eksik olanı bir test yakalar.

## Önce düzeltilecekler

- Bugünkü "Help / Info" sekmesinde programa uymayan 18 cümle var (örnek: sabit frekans çizgileri "yatay" diyor, dikeydir).
- Yazım sırasında 18 program hatası bulundu; biri (waterfall'da beyaz şerit) düzeltildi. Kalanlar kılavuzda "böyle davranır" diye anlatılmaz, önce düzeltilir.
  En önemlileri: "Export Figure" teşhis sekmelerinde başka grafiği kaydediyor; Butterworth açık ama veri kaynağı Unfiltered iken süzgeç sessizce uygulanmıyor;
  "Num Spectra" ve "Show extracted trace vs RPM" hiçbir şey yapmıyor; sütun adı sayı olan Excel açılmıyor.
  (Faz 1 ve Faz 2'de düzeltildi; bkz. `docs/specs/roadmap.md`.)

## Açık kararlar

- Dil: öneri Türkçe; düğme adları ekrandaki gibi İngilizce kalır.
- "Help / Info" sekmesi: öneri, sekme kalır, içinde iki düğme olur (yardımı aç, PDF'i aç). Görünüm değişir, bu yüzden Burak onaylar.

## Nasıl doğrulanır

Her "?" anahtarının hedefi var; HTML içindeki bütün bağlantı ve resimler bulunuyor; her görev tarifi programda adım adım yapılıyor; PDF'in her sayfasına bakılıyor.
Windows'ta tarayıcının doğru bölüme gitmesi burada denenemez.
