# Yol haritası

29 Aralık 2026, incelenen commit `87af195`. Durum: **onay bekliyor.** Her fazın sonunda sonuçlar gösterilir, onay alınmadan
sonraki faza geçilmez. Geçme ölçütleri işe başlamadan yazıldı. Her hata düzeltmesi önce onu yakalayan bir testle başlar.
Görünüm yalnız onaylanan yerde değişir (`tests/ui_snapshot.py` farkı başka yerde 0).

Sıranın nedeni: teşhis tablosu da örnekleme hızını ve birimi kullanıyor. İkisi yanlışken doğru kural da yanlış sonuç verir.

## Faz 1. Uyarısız yanlış sayı kalmasın

Yeni özellik yok.

- [x] 1. Dosyadaki örnekleme hızı kullanılmıyor (kritik)
- [x] 2. m/s² kanal g diye gösteriliyor (kritik)
- [x] 3. Kırpılmış TDMS: yanlış zaman aralığı, ölçek iki kez (kritik)
- [x] 5. Okunamayan CSV sayıları sıfıra dönüyor (önemli)
- [x] 6. Başlığın altındaki birim satırı başa sahte örnek ekliyor (önemli)
- [x] 7. Sinyaldeki boşluk (NaN) sıfır oluyor (önemli)
- [x] 8. Eski .tdms_index dosyası sessizce okunuyor (önemli)
- [x] 9. Mertebe izi genliği düşük; doğru seçenek gizli (önemli)
- [x] 10. Devir değişince rulman çizgileri eski kalıyor (önemli)
- [x] 11. Export Figure yanlış grafiği kaydediyor (önemli)
- [x] 12. Yakınlaşınca mertebe izinin değer okuması kayboluyor (önemli)
- [x] 13. Waterfall süzgeci açık ama hedef "None"; uyarı yok (önemli)
- [x] 14. Butterworth açık ama kaynak "Unfiltered"; uyarı yok (önemli)
- [x] 15. Varsayılan 10–30 s kırpma kısa dosyada 0,1 s bırakıyor (önemli)
- [x] 16. Farklı uzunlukta ivme ve devir uyarısız eşleniyor (önemli)
- [x] 17. Mertebe süzgecindeki hata gizleniyor (önemli)
- [x] 18. Sayı adlı Excel sütunu çizilemiyor, ilk örnek kayboluyor (önemli)
- [x] 19. Kalkış ve duruş aynı waterfall'da karışıyor, yalnız durum satırında yazıyor (önemli)
- [x] 20. Uzantısız dışa aktarma adı var olan dosyanın üstüne yazıyor (önemli)
- [x] 21. Farklı örnekleme hızlı kanallar tek hızla çiziliyor (önemli)

Kararlar: örnekleme hızı ve birim dosyadan alınır, dosyada yoksa program söyler; m/s² okurken g'ye çevrilir (UNV'deki gibi);
mertebe izinin varsayılanı 0,4 mertebe genişlikte "RMS band power" olur.

Bitti sayılması için:

- `Rotor_unbalance_30Hz.tdms` (Zenodo 14388093, 6000 Hz) hiçbir kutuya dokunmadan çizilince en güçlü çizgi 416,7 Hz'de (±1 frekans adımı).
- m/s² ile kayıtlı 1 g genlikli sinüs 0,707 g RMS okunur (±%0,5).
- Kırpılmış TDMS üç durumda da 0,707 RMS yazar (±%0,5): kutu değiştirilmemiş, hız elle yazılmış, ölçekli tamsayı kanal.
- `1.234,50` biçimli CSV, NaN boşluklu kayıt ve eski `.tdms_index`: sıfır çizilmez, anlaşılır mesaj çıkar.
- 500 rpm/s'ye kadar 1× ve 2× genlik hatası en fazla %2 (10 kHz, NFFT 8192); RK-4 rotor kitinin (Zenodo 23187169) gerçek kalkışında en fazla %5.

## Faz 2. Kararlılık ve günlük kullanım

- [x] 22. Her waterfall yaklaşık 1 GB bellek bırakıyor (önemli)
- [x] 23. Hızlı art arda çizimde program kapanabiliyor (ben tekrarlayamadım) (önemli)
- [x] 24. İç hatalar ekranda görünmüyor, günlük dosyası yok (önemli)
- [x] 25. Yardımda 18 yanlış ifade (önemli)
- [x] 27. Etkisiz düğmeler: extracted trace, Num Spectra (küçük)
- [x] 28. Seçim temizlenince Plot yine ilk kanalı çiziyor (küçük)
- [x] 29. Mertebe izi eksen yazısı kesik (küçük)
- [x] 30. Yeni çizim yazılan mertebeleri ve renk haritasını sıfırlıyor (küçük)
- [x] 31. Seçilen renk haritası dışa aktarmada kayboluyor (küçük)
- [x] 32. Türkçe Windows kodlamalı CSV ham Python hatası veriyor (küçük)
- [x] 33. RPM 0 iken rulman frekansları uyarısız 0 Hz (küçük)
- [x] 34. Bant geçirende üst sınır "None" reddediliyor (küçük)
- [x] 35. Kısa sinyal sıfırla doldurulurken söylenmiyor (küçük)
- [x] 36. Zarf ve kurtogram: çift başlık, üst üste adlar (küçük)
- [x] 37. (x0.001) çarpanı kolay gözden kaçıyor (küçük)
- [x] 38. Yardım başlıklarında "amp;" yazısı (küçük)
- [x] 39. .xls sunuluyor ama açılamıyor (küçük)
- [x] Testler GitHub'da her push'ta çalışır, paket sürümleri sabitlenir, sürüm numarası programda görünür.
- [x] AGENTS.md "This repo" bölümündeki eski sayılar yenilenir (test/kaynak oranı 0,58 ölçüldü).

Bitti sayılması için: art arda 20 waterfall (30 s, 51,2 kHz) sonunda bellek, ilk çizimden sonrakinin 1,5 katını geçmez; otomatik kontrol yeşil.

## Faz 3. Teşhis sekmesi

- [ ] 4. Teşhis tablosu iki kat titreşimde sessiz kalabiliyor (kritik)
- [ ] "Toplam titreşim (RMS)" satırı: sınır aşılınca "Kontrol et" der, arıza adı vermez.
- [ ] Teşhis tablosu arayüzde (`docs/specs/diagnosis-plan.md`, Task 4 ve 5).
- [ ] UORED-VAFCLS sınavı, bir kez (Task 10 ve 11; ölçütler planda).

Dayanak: Zenodo 14388093'te toplam titreşimi sağlamın en az 2 katı olan 285 arızalı sinyalin 187'sinde tablo uyarmıyor; sağlam
kontrol sinyallerinde 2 kat artış 192'de 0. Tek düzenek ve görülmüş veri: satır, başka düzeneklerin sağlam kayıtlarında yanlış
alarm yönünden de sınanır.

Torino ölçütü (24'te 10, hedef 12): üç düzeltme denendi, üçü de önceden yazılan koşullardan kaldı (`diagnosis.md`, 2026-12-30); kural değişmedi.

Önce gereken: UORED'in 60 `.mat` dosyası; mümkünse kendi makinelerimizden en az iki farklı günde alınmış en az 5 sağlam kayıt.

## Faz 4. Faz araçları

- [ ] Bode, polar, yörünge, 1× faz izi, yavaş dönüş (runout) düzeltmesi. İlk sınama RK-4 kitinin keyphasor'lu kaydıyla.
- [ ] Eğrileri CSV olarak kaydetme, iki kalkışı üst üste çizme.
- [ ] 26. Sabit bir çizginin kesişmesi rezonans gibi görünüyor (önemli)
- [ ] 40. Gizli Order Waterfall bozuk (küçük)
- [ ] 41. rotating_machinery_core.py programa bağlı değil (küçük)

Ekran tasarımı için önce kısa röportaj yapılır. Geçme ölçütleri o belgede yazılır.

## Faz 5. Yardım, kılavuz ve kod yapısı

- [ ] HTML yardım ve PDF kılavuz (`docs/specs/help-manual.md`), ekranlar oturduktan sonra.
- [ ] 42. PyQt6 lisansı ve üçüncü taraf bildirimi eksik (önemli)
- [ ] 43. Ana dosya 9.926 satır; 40 fonksiyon aşırı karmaşık (önemli)
- [ ] Kritik fonksiyon listesi, `mypy --strict`, `lint-imports`.

## Şimdilik yapılmayacaklar

Yapay sinir ağı (yeterli etiketli veri yok), döngüsel durağan analiz, VMD için ikinci mil hızı, PySide6'ya geçiş, arayüzün yeniden tasarımı.
