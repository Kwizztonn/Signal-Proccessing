# Değişiklik günlüğü

## 2026-12-06 — Agent kuralları

- Hookify kuralları `.claude/` altında (Kwizztonn/Agents `70f0dda`): CLAUDE.md düzenleme, test atlama /
  `pragma: no cover`, sessiz hata ve onaysız force-push/merge için uyarı.
- AGENTS.md eklendi: Kwizztonn/Agents ana kural dosyası (`7569c82`) + bu reponun "This repo" bölümü. CLAUDE.md
  yalnız `@AGENTS.md`.
- `scripts/check_critical_coverage.py`, `scripts/check_test_ratio.py` (Agents'tan birebir).
  `pyproject.toml` yalnız araç ayarları: `selftest.py` altında UNV2TDMS dal kapsamı, taban %59, önerilen
  kritik hedefler (`legacy_targets`, %98, yalnız rapor). TRDSP kodu için test yok.
- `.gitignore` ve `.gitattributes` eklendi. `Son_base.py` CRLF ile kayıtlı; bir sonraki değişikliğinde LF'e
  döner (yalnız satır sonu farkı).
- Ölçüm (6 Aralık 2026): `selftest.py` başarılı; `converter.py` + `unv_reader.py` dal kapsamı %59,07.
