# Changelog

## 2027-01-01

- Diagnosis tab, phase 3 of the roadmap (version 0.3.0):
  - New tab "Diagnosis" after VMD: one acceleration channel, the shaft speed (typed in or the RPM channel of the Waterfall tab), optional
    bearing data and healthy recordings. The result is a table (fault, result, evidence) in the Plot View, exported as PNG or PDF.
    `gui_widgets/diagnosis_widget.py`; the other tabs look as before, except for the tab bar.
  - New row "Overall level": the r.m.s. value of the record against the healthy recordings, with the limit of the orders. It says "Check"
    without naming a fault. The table could stay silent at twice the healthy vibration (187 of 285 faulty signals of Zenodo 14388093).
  - The race rows show the range of the scores that the healthy recordings reach; the verdict is unchanged.
  - A note when the found 1× line lies more than 0.5 % and one frequency step from the given speed; with a measured speed the title
    shows both (`60900 rpm (found, measured 60000)`).
  - One raised order of 3×-6× alone gives "No verdict" and is named; it read "No sign".
  - A record whose samples stay equal for longer than one shaft revolution is refused with the place of the stretch; only the first 10 s
    were looked at before.
  - Input checks moved to `dsp_core/diagnostic_records.py`, the scoring of a bearing to `bearing_score.race_scores`.
- Tests:
  - `tests/diagnosis_validation.py`: two checks of a lone raised order now expect "No verdict"; three checks of warnings expect the new
    speed note; the messages of a constant record name the stretch (`constant from 0 s to 6.67 s`).
  - `tests/diagnosis_real_data_validation.py`: marks 21-24 (overall level on Zenodo, the pump set and Brito), all met.
  - `tests/diagnosis_fourth_exam.py` (new, not in `run_all.sh`): marks 25-26 on two recordings with an encoder. Met on the wind turbine,
    missed on the aircraft engine (0 of 78 windows): the encoder sits on another shaft than the one the accelerometer shows. The rule
    was not changed after the exam; `docs/specs/diagnosis.md` has the spectra and the open decision.
  - `tests/gui_validation.py`: the tab, its table and its errors; `tests/ui_snapshot.py` takes the tab and its export.
- `.claude/skills/trdsp-verify/SKILL.md`: the suites to run after a change of the diagnosis rules, and how to compare screenshots when a
  tab is added. `AGENTS.md` ("This repo"): the tab, the exam suites and the known misses.
- Coverage floor 76 → 78 % (measured 78.29 %).
- After an independent review of the phase (no critical finding, four important ones, all fixed test-first):
  - The healthy bearing scores are taken on the scored length of the tested record, as the score grows with the
    length; a shorter healthy recording is left out with a note.
  - "Overall level" says "No verdict" instead of "No sign" when the tested or a healthy record has no clear 1× line,
    as the specification asks of every row.
  - The message on a constant stretch says that its times count from the start of the analysed part, and writes
    them in plain seconds beyond 1000 s. The stretch must be longer than one revolution (one sample more than
    before) and longer than 4 equal samples.
  - Speeds from 100 000 rpm are written in full in the notes (`121800 rpm`, not `1.218e+05 rpm`).
  - An RPM channel whose mean is not positive is refused with a message of its own.
  - Warnings on the speed moved to `dsp_core/diagnostic_records.py`; `diagnostic_rules.py` is back under 400 lines.
  - Tests: pass mark 22 takes the level of each signal from a computation of its own, not from the row it judges
    (0 of 234 as before; the row agrees with it to 0.005); the fourth exam counts a refused window against both
    marks (none was refused).
  - `tests/gui_validation.py`, uncaught errors: the test raised an error in the window and one in a thread at the
    same moment and failed now and then on a busy machine. Cause: PyQt 6.12 hands an error of a slot to no one
    while the error hook still runs for another thread (shown with a 30-line probe). The test raises them one
    after the other and waits for the boxes instead of 1.5 s. The program itself can lose one of two errors that
    happen within the same millisecond in two threads; its own worker threads catch theirs.

## 2026-12-31

- Waterfall, phase 2b of the roadmap (findings of two outside reviews), speed chain:
  - R1: a gap in the speed record longer than one FFT frame is no longer bridged. Every frame that reaches into it is left out (a frame is shown only if the speed was measured over all of it) and the title names the gap. Order
    tracking over shaft angle is skipped when the record has such a gap.
  - R2: "Trim only (same fs)" cleans the speed like the other two modes; standstill and negative speeds carry no frame.
  - R5: the time-domain order filter refuses an order that passes half the sampling frequency at any speed of the record, and names the speed
    up to which it can be followed. It used to refuse only when the order was too high at every speed.
- Files, phase 2b:
  - R6: CSV and Excel. An empty line between the rows of a CSV file and a text after the last number of a column are errors: both vanished
    before, and the samples below moved up. A table with the same channel in g and in m/s² keeps two names ("Acc [g]" and "Acc [g] (from
    m/s2)") instead of failing. `tests/csv_import_validation.py`: the Turkish-encoding test read every column of a file whose time column ends
    with a text; it now reads the acceleration column and expects the new error for the time column.
  - R3: TDMS. Channels whose `wf_start_time` differs are still lined up at their first sample, and the note under the file now says so. The
    date is not used to shift or refuse channels: files converted from UNV date the channels of one measurement a second apart.
  - R7: a cropped TDMS export writes its own `wf_samples` and crop window instead of those of a file that was cropped before.
  - R12: a record cropped out of a UNV, CSV or Excel file keeps its units in the TDMS file (`read_source_properties`, `column_units`).
- Numbers and labels, phase 2b:
  - R4: order traces in "RMS band power" of a PSD or ASD map are labelled with the unit of the sum, (g)² and g RMS, not with the density.
  - R8: with the amplitude convention RMS the lines at 0 Hz and at half the sampling frequency are no longer divided by √2 (a constant of 2
    read 1.414). One function, `amplitude_factors`, now serves the three spectrum kernels.
  - R9: an envelope band that ends above half the sampling frequency is reported as far as it was used.
  - R11: in mm/s the line under the settings and the help say that the 10 Hz high-pass halves a line at 10 Hz and removes 1× of a shaft
    below 600 rpm. The cut-off itself is unchanged.
  - R14: the frequency of a line whose neighbours are exactly 0, or as high as the line, is a number again (it was NaN).
- Export and busy bar, phase 2b:
  - R10: the exported envelope spectrum and kurtogram show the part of the axes that is on the screen, and the kurtogram its colours
    (reversed map, limits). The figure is now built by `build_envelope_figure` in `gui_widgets/envelope_widget.py`.
  - R13: while a file is opened the progress bar and its text stay until the sheet has been read, not only the list of sheets.
- Version 0.2.1: phase 2b of the roadmap is finished. `docs/specs/roadmap.md` ticks R1 to R14, `docs/specs/external-review.md` records the
  decisions and the sources that arrived on 31 December.
- Changed tests: `test_turkish_windows_encoding` now reads the column without the closing text and expects the new error for the one with it;
  `test_speed_gaps` expects only frames whose speed was measured from end to end (stricter than "no frame inside the gap").

## 2026-12-30

- Diagnosis: the third exam (UORED-VAFCLS, 20 bearings) was run once. 8 of 20 healthy bearings passed the limit, at most 1 was allowed, so the
  bearing rows write Check instead of "Found", as decided beforehand, and say "Healthy bearings can show it too". The damaged race came out in 8 of
  10, but five of these lines lie on 5x the shaft speed because the speeds in the files are wrong. New: `tests/diagnosis_third_exam.py`, source
  `Sehri2023`. The older exams count the same condition with `names_race`; no pass mark was changed.
- Two reviews by third parties (versions 6a2b001 and 69cb0fa) and a package of sources: findings checked in `docs/specs/external-review.md`, the
  confirmed ones listed as phase 2b of the roadmap (R1-R14). No code was changed for them yet.

- Diagnosis: the missed Torino criterion (10 of 24, 12 required) was traced and stays a known miss; the rule and its limit are unchanged. Ten of the
  14 missed signals ran without load and show no fault line, two are smeared by a 0.2 % speed drift, two lie 1.9 % off the calculated frequency.
  Three corrections were tried against marks written beforehand and each missed one of them; the last one reached 12 of 24 but lost 1 of the 291
  Paderborn hits. Files: `docs/specs/diagnosis.md`, `docs/specs/roadmap.md`.

## 2026-12-29

- Stability and daily use, phase 2 of the roadmap:
  - Fix: every Waterfall left about 1 GB in memory; the replaced canvas is freed after each job. 20 Waterfalls of 30 s at 51.2 kHz end at 1.21 times
    the memory of the first one (before: 4.65 times after 6). A new plot started at once can hold one old canvas until it is drawn (1.7 times).
    Test: `test_repeated_waterfalls_free_their_memory`.
  - Fix: a plot asked for just after the last one could close the program, because the clean-up of the old job deleted the new thread. Qt objects are
    also freed in the interface thread only. Test: `test_plot_before_the_last_one_is_cleaned_up`.
  - New: a log file, `%LOCALAPPDATA%\TRDSP\trdsp.log` (1 MB, one older file kept), and `trdsp_crash.log` beside it for hard crashes. An error that
    no code catches opens a box once, with its place in the code; it was only printed, and the Windows program has no console. About 100 places that
    pass over an error write it to the log. Module: `gui_widgets/error_log.py`; test: `test_internal_errors_are_seen_and_logged`.
  - Removed: "Num Spectra" and "Show extracted trace vs RPM" of the Waterfall tab; neither had an effect.
  - Fix: with no channel selected, Plot asks for one; it drew the first channel. Test: `test_no_channel_selected`.
  - Fix: a new Waterfall keeps the typed orders and the colour map, and the export uses the colours of the screen. Test: `test_waterfall_choices_stay`.
  - Fix: a CSV file in the Turkish Windows encoding (cp1254) is read, and so is an old `.xls` workbook; it was offered but could not be opened.
    Tests: `test_turkish_windows_encoding`, `test_old_excel_file`.
  - Fix: bearing frequencies at 0 rpm give a message instead of 0 Hz, and an envelope band without an upper limit runs to fs/2. Test:
    `test_envelope_inputs`.
  - Fix: a signal shorter than NFFT is named in the status line; it was filled with zeros without a word.
  - Change: axes show plain numbers, without a multiplier such as "(x0.001)" beside the name. Test: `test_axes_show_plain_numbers`.
  - Change: the envelope and kurtogram plots have one title, and the names of the bearing lines no longer overlap. Test: `test_envelope_labels`.
  - Fix: 20 wrong or outdated statements of the help texts, such as "horizontal lines" for constant frequencies, and "&amp;" in the headings. The
    help on "COT" and "Order Waterfall" is gone, because their controls are never shown. Test: `test_help_statements`.
  - New: version number, 0.2.0, in the title bar and the log (`__version__` of the main file; `pyproject.toml` reads it). Test: `test_version_is_shown`.
  - Change: `pyproject.toml` pins the versions the suites passed with; they need Python 3.12 or newer. The coverage floor rises from 75 to 76 %.
  - New: `tests/run_all.sh` runs every suite; GitHub runs it on each push (`.github/workflows/tests.yml`). `AGENTS.md`: new ratio, floor and check.
  - Fix: the downloads of the test recordings wait when Zenodo answers "too many requests" and read the archives in 4 MB instead of 1 MB pieces. The first run on GitHub failed there.
- Reading files, phase 1 of `docs/specs/roadmap.md` ("no wrong number without a warning"):
  - Fix: TDMS files are drawn with the sampling rate they carry (`wf_increment`), no longer with the 10 000 Hz of the field. A file without a rate
    says so. Channels of one group with different rates or start times are listed as separate groups ("G, 51200 Hz").
  - Fix: acceleration in m/s² is read in g, from TDMS (`unit_string`) and from tables (line of units, or "Acc [m/s2]"). A unit that is neither, and
    a missing one, is named in the status line. This was the rule for UNV only; the line "Birimler" of `AGENTS.md` changed with it.
  - Fix: a `.tdms_index` file beside the TDMS file is no longer used. An old one hid samples without a word.
  - Fix: numbers such as `1.234,50` in a CSV file or sheet became zeros or gaps; now the column and the number are named in an error.
  - Fix: a line of units below the names was the first sample of the table. An Excel sheet without names lost its first row, and a column named
    with a number could not be read.
  - Fix: missing samples were drawn as zeros in the spectrum, STFT, Waterfall and Envelope; now they are an error that gives the time of the first
    one, as in the Wavelet and VMD tabs. The end of a shorter table column is no gap. Gaps of the speed record are still filled.
  - Fix: the cropped TDMS export applied the scaling of a scaled integer channel twice, and wrote gaps as zeros.
  - Fix: a file name typed without its extension replaced an existing image or TDMS file without a question, and a plot saved as PDF or SVG that
    way became a PNG. Test: `test_names_of_saved_files`.
  - Change: the order trace shows the "RMS band power" within ±0.4 orders, no longer one interpolated bin. One bin read up to 15 % low at a steady
    speed and 42 % low at 500 rpm/s (2x). On the measured run-up of doi:10.5281/zenodo.23187169 the 1x peak is now 4.5 % low (before: 22 %) against
    the keyphasor. The band is never narrower than the line itself, the RPM axis says below which speed neighbouring orders overlap, and the
    exported figure has the same labels as the screen. Test: `test_order_trace_of_a_run_up`.
  - Fix: settings that did nothing, or only half of what they say, are named as "WARNING" in the title of the plot and so in the exported figure: a
    Butterworth filter without a target or with the data source "Unfiltered", a time window beyond the end of a channel, an RPM record of another
    length than the vibration, a speed that turns (now also in the order domain). A filter that cannot be applied is an error, no longer the
    unfiltered plot. Test: `test_settings_without_effect`.
  - Fix: the long title of an exported figure and of the separate 2D and 3D windows was cut at both sides; it is wrapped now.
  - Fix: the amplitude axis of the order traces could show 600 for 0.6 g, with the factor cut off. The way of reading the band moved from the
    amplitude label to the RPM label.
  - Fix: "Export Figure" of the Envelope, Wavelet and VMD tabs and the export of the Waterfall View saved the plot that was selected last,
    wherever it was. Each saves its own result now. Test: `test_export_button_of_a_tab`.
  - Fix: the bearing lines of the Envelope tab stayed at the old speed when the speed or the geometry was changed. Now they are dropped, with a
    note to calculate again. Test: `test_bearing_lines_follow_the_speed`.
  - Fix: the read-out of the order traces died after a speed zoom on a long record. Test: `test_order_trace_after_a_speed_zoom`.
  - Coverage floor raised from 73 % to 75 % (`pyproject.toml`, `AGENTS.md`).
  - The CSV and Excel functions of the main file moved to `file_io/table_reader.py`; new `file_io/tdms_reader.py` and `file_io/units.py`.
- Fix: after zooming into a waterfall map, a strip at its edge could stay white until the next zoom. The map asked pyqtgraph for the visible range
  and got the one from before the zoom, because `setImage` and `setRect` do not clear that cached value. Came with the higher map resolution of
  2026-12-28. Test: `test_waterfall_without_gaps` in `tests/plot_resolution_validation.py` (fails on the old code).
- Diagnosis rules (not in the interface yet), changed after the exam and decided by Burak (`docs/specs/diagnosis.md`, "İkinci kural"):
  - The rows Unbalance and Misalignment are now "1× vibration" and "2×-6× vibration": they name the sign and list its possible causes, because
    the exam showed that one sensor cannot tell the faults apart. 2×-6× is `Check` if 2× rose or at least two of 3×-6×.
  - Looseness, Rub and Crack are always `No verdict`. A ½× line is still shown with its height, but no longer decides anything.
  - The bearing score comes from the squared envelope spectrum of the whitened signal (`whitened_envelope_spectrum`), no longer from the kurtogram
    band; its limit is 0.75, was 0.80. The Kurtogram tab is unchanged. The 4096 samples the kurtogram needed are no longer required.
  - `diagnose(..., rpm_measured=True)`: a speed from a sensor counts as confirmed for the bearing rows and is used there as it is.
  - Tests that expected the old rows, limit or sample count now expect the new ones. Test signals of a bearing defect that were strictly periodic
    use modulated noise, because whitening removes strictly periodic lines. `kurtogram_band_spectrum` moved to `tests/real_data_validation.py`.
    The new limit also moves the "not judged" border of the kurtogram and full-band scores printed there: one printed value changed.
  - A periodic signal without noise (computed, not measured) gives no bearing score. Whitened, its rounding errors looked like a bearing defect.
- New: `tests/diagnosis_second_exam.py`, the acceptance checks of these rules (criteria 14-19) on recordings that were not used before: Paderborn
  bearings and the unseen part of MaFaulDa. Written before their signals were analysed. Source `Lessmeier2016`.
  Run once: 14 and 16-19 passed, 15 failed (the damaged race was found in 4 of 22 bearings, 11 were required). See `docs/specs/diagnosis.md`.
  An archive that `bsdtar` cannot unpack stops the exam and is not counted as lost records; all archives are tried before the first is judged.
- Third diagnosis rule (not in the interface yet), decided by Burak after the second exam (`docs/specs/diagnosis.md`, "Üçüncü kural"):
  - The bearing score comes from the spectrum of the logarithm of the squared envelope, no longer from the squared envelope itself; its limit is
    0.70, was 0.75. Hard impacts of another source hide a defect less easily. They still can: five knocks in 4 s that ring like the bearing, 100
    times as strong as its own impacts, or five one-sample impacts 10 000 times as strong.
  - A race below the limit gives `No verdict`, was `No sign`, and says that this does not clear the bearing. `No sign` remains only for the two
    order rows.
  - The rows of the bearing, Looseness, Rub and Crack say what to check, instead of "needs phase or orbit".
  - `tests/diagnosis_second_exam.py` is now only a regression check, because the rule was chosen by looking at its recordings. Pass marks are
    unchanged there and in `tests/diagnosis_real_data_validation.py`.
  - Criterion 2 of the first exam misses with this rule: the damaged race is found in 10 of 24 Torino signals, 12 are required, the second rule
    found 12. The check fails and the script ends with exit code 1.
  - Tests that expected the old limit, the squared envelope or `No sign` for a race now expect the new rule. Sources `Borghesani2016`,
    `Borghesani2017`, `Antoni2019`.
- In both diagnosis suites a failed self-check now ends the run (exit code 1) before a recording is opened.
- `tests/diagnosis_real_data_validation.py` is now only a regression check, because the new rules were chosen with its recordings. Pass marks are
  unchanged. Changed or removed there:
  - Criteria 3 (damaged race), 5, 11 and 12, which the first exam missed too, are printed as `KNOWN MISS` with their count and no longer fail the
    run. The reasons stand at the top of the file. 3 is also counted, only for information, as if a sensor had measured the speed.
  - Looseness in 4 and 10 is no longer counted, because that row always gives `No verdict`; the counts of the first exam are printed as text.
  - Brito uses all 420 files of each test instead of 30, and expects the counts of the specification exactly. This replaces the checks of 9 and 10
    (orders called raised; unbalance and misalignment tests with `Check`) and the check that every signal gives a result.
  - The joining of the 1 s files (`join_errors`, `is_continuous`) and its five self-checks are gone: only 3 of 20 tests joined. So are the
    self-checks of what the row Looseness gives as its cause (`causes`).
  - 6 and 8 report the rows "1× vibration" and "2×-6× vibration"; the counts of the closed rows are gone.

## 2026-12-28

- Diagnosis rules (not in the interface yet), decided by Burak before the exam on held-out recordings:
  - An order counts as raised from 2.0 times the healthy mean, was 1.3 (`RAISED_RATIO`). A pump that was taken apart and rebuilt changed
    its 1x by up to 2.9 times without a fault; false 1x alarms against healthy records of one other day fall from 19 % to 7 %. Rises below
    twice the healthy value are no longer reported.
  - Healthy records should come from at least two separate days.
  - An order that is not raised counts as undecided when its limit is above 3 times the healthy mean (in the code since 348d3af).
  - The expected values in `tests/diagnosis_validation.py` that follow from the ratio were changed with it; no check was removed or loosened.
- Faster, with unchanged numbers. **Excel files now need `python-calamine`: run `python -m pip install .` once.**
  - An Excel sheet or CSV file is read once and kept until two others have been read, instead of again for every channel
    and every plot; a file changed on the disk is read again (`_read_table`).
  - Excel data is read by calamine instead of openpyxl, CSV data by the C reader of pandas instead of the Python one.
  - The wavelet map uses up to four processor cores (`dsp_core/wavelet_core.py`).
  - A long envelope spectrum is drawn with about ten points per pixel, highest and lowest value of each group, instead
    of every point. Peak heights stay, a line moves sideways by less than one pixel; zoomed in, every point is drawn.
  - Tests for Excel files, for reading once and for the drawn curve in `tests/csv_import_validation.py` and
    `tests/plot_resolution_validation.py`.
- New: `.unv` and `.uff` files (Universal File Format, dataset 58 and 58b) open with the same buttons as TDMS, Excel and
  CSV files, in the main window and in the Waterfall tab (`file_io/unv_reader.py`, design and results in
  `docs/specs/unv-reading.md`). The sampling rate comes from the file, channels with different rates are separate groups,
  the unit stands in the channel name and m/s^2 is converted to g. Functions that are not evenly sampled time signals
  are not listed but counted on the screen; a damaged or shortened file is an error (exceptions are listed in the
  document). A file without a rate that is opened afterwards gets the rates back that the user had typed. The Waterfall and the VMD with a speed channel refuse two
  records whose files give different start times. The reader is the one of UNV2TDMS on `main`, corrected: that one left
  out channels of some binary files without a message.
- Fixed: a channel name with `/`, `:` or another character that file names cannot hold no longer splits the file name
  proposed for a plot; the character becomes `_`.
- Fixed: "Resample Acc -> RPM timebase" of the Waterfall showed vibration above half of the RPM rate at a wrong, lower
  frequency (a 700 Hz line at 324 Hz with fs_rpm = 1024 Hz). It is now filtered out first
  (`dsp_core/waterfall_signals.py`); amplitudes are valid up to 0.42 fs_rpm. On a measured car record the largest
  difference to the spectrum on the acceleration time base falls from 175 % to 0.1 %. The interpolation setting no longer
  applies to the acceleration in this case. The default mode did not have the fault and is unchanged.
- Fixed: closing the window during a calculation ended the program with an error (SIGABRT). The window now closes at once
  and the program ends when the running calculation does.
- Fixed: order traces of a Waterfall in dB were too low between frames, because dB values were averaged and interpolated:
  0.16 dB in a smooth run-up, 2.1 dB where the amplitude at one speed varies between 1 and 6. This is now done with the
  linear values. Plots with a linear scale are unchanged.
- Fixed: the speed cleaning of the Waterfall took a whole coast-down after a long hold for a spike and removed it. A
  sample is now removed only when it leaves the curve and comes back (Hampel filter, `_speed_outliers`). At a sharp
  corner of the speed one sample of a 10 Hz tacho can still change by up to 47 rpm (7 rpm at 100 Hz).
- Fixed: "RMS band power" of the order trace was 22.5 % too high for "Amplitude" and 50 % too high for "Power", because
  a Hann window spreads each line over its neighbours and the sum counted that spread. The trace now equals the summed
  density spectrum of SciPy (measured car record). "PSD", "ASD" and the other two extraction modes were correct.
- Changed: plots keep every peak (`gui_widgets/peak_image.py`). Where several spectral lines or frames share one pixel,
  the pixel shows the largest of them; before it showed an arbitrary one, so narrow lines vanished. This holds for
  Waterfall, STFT, wavelet and kurtogram maps, their exports, the 2D and 3D windows and the time and spectrum previews.
  The Waterfall uses the real pixels of scaled displays and every spectral line, and the value under the mouse is exact.
  Exports have 300 dpi (before 150). The noise floor of a map with a high NFFT looks a little brighter for this reason.
- `tests/plot_resolution_validation.py` (new), in `trdsp-verify` too; speed and band power checks in
  `tests/waterfall_validation.py`.
- Checked against SciPy and known lines on measured records: averaged spectrum, STFT, waterfall frames, energy, filters
  and time statistics agree.
- Fixed: velocity was wrong, so **velocity plots and values made before must be made again**. The high-pass came before
  the integration, which then left a ramp in the result: the RMS of the measured records was 1.05 to 118 times too high.
  The trapezoidal rule also read 3 % low at 0.1 fs, 22 % at 0.25 fs and 59 % at 0.4 fs. Now every spectral line is
  divided by 2 pi i f and the 10 Hz high-pass comes last; the settings `velocity_integration_method` and
  `velocity_detrend`, which no control reached, are gone. The labels of the plots name the new order.
- Fixed: the "Time-domain adaptive order filter" of the Waterfall lost most of the wanted order at low speed with a
  narrow band (median 8 % left at 600 rpm and +-0.1 order), because it worked in blocks of 0.5 s. It now follows the
  shaft angle sample by sample (`dsp_core/order_filter.py`, after Fyfe and Munck 1997) and keeps the order within
  0.1 %. A speed that is zero, missing or too high for the order is an error. On 64 measured rotor signals its median
  error falls from 5.6 % to 1.7 %.
- Fixed: the angle-domain order spectrum, which no plot shows, folded orders above half the samples per revolution onto
  lower ones. It now uses the resampling of the VMD tab and needs at least 4 revolutions.
- Fixed: the angle grid of `rotating_machinery_core.py` had 511.995 instead of 512 samples per revolution on a 5 s
  record, because it was stretched to the end of the record. The order lines of a run-up changed by up to 1.8 %; the
  modes of the VMD tab with a speed change far less.
- New `tests/matlab_comparison.py` and `tests/matlab_reference.m`: the calculations against pwelch, spectrogram, butter,
  filtfilt, hilbert, resample, interp1 and fft on three measured records, in MATLAB or GNU Octave. Checked with Octave
  8.4, not yet with MATLAB. `tests/basic_calculations_validation.py` (new) checks the four faults above. Both are in
  `trdsp-verify`.
- The Waterfall mixes run-up and coast-down when a record holds both. The status lines now say so, with the time at which
  the speed turns; the time window selects one of them. The plot itself is unchanged.
- `tests/waterfall_validation.py` (new) and the closing check in `tests/gui_validation.py`; `trdsp-verify` runs the new
  suite.
- `tests/unv_import_validation.py` (new) and five UNV cases in `tests/gui_validation.py`; `trdsp-verify` runs the new
  suite and the diagnosis suite, and checks `file_io/`, which also counts for the coverage. `AGENTS.md` ("This repo")
  names the new folder and the one unit that is converted on reading.
- Coverage floor raised from 68 % to 73 % (measured 74.04 %; `pyproject.toml`, `AGENTS.md`).
- Fixed (tests): the healthy CWRU records 97-100 are sampled at 48 kHz (Smith and Randall 2015), not at 12 kHz as the
  tests assumed. `tests/real_data_validation.py` reduces them to 12 kHz and checks the sampling rate of each: the
  running-speed harmonics must match the nominal speed and there must be no line at half of it. All four failed that
  check before. This fix alone changed no detection of the two suites.
- New `dsp_core/bearing_score.py`: the kurtogram band spectrum (moved from the tests) and the bearing score. The three
  harmonics are now searched at one common slip (before: a slip of their own each) and lines beside shaft harmonics are
  not counted. A spectrum that is zero or missing around a multiple gives no score. The common slip raises the Torino
  radial y floor from 3 to 4 of 5 detections (old score at 10 s: 3; new score at 4 s: 4); radial z stays at 3.
  `tests/diagnosis_validation.py` (new).
- The real-data tests score 10 s (Torino before: 4 s). With the new score at 4 s the radial z comparison fails
  (kurtogram band 3, full band 4); at 10 s it is 3 and 3.
- `docs/references.bib` has `SmithRandall2015` and `Daga2019`.

## 2026-12-24

- Fixed: CSV files could lose or shift values without a message (`_read_csv_df`). A file without a header lost its first
  sample, or most of its samples when a digit was taken for the separator; a separator at the end of each row moved
  every channel by one. Channels of a file without a header are now named `Column 1`, `Column 2`, ...
  Rows with more values than the first line has columns are an error, so a table below title or settings lines is
  refused until those lines are deleted; before, some of its columns were dropped. Checked on 116 measured records
  without a header (doi:10.1038/s41597-026-07767-2): every sample is read exactly.
- `tests/csv_import_validation.py` (new) and a CSV case in `tests/gui_validation.py`; `trdsp-verify` runs the new suite.
- Coverage floor raised from 67 % to 68 % (measured 68.26 %; `pyproject.toml`, `AGENTS.md`).

## 2026-12-23

- New skill `.claude/skills/rotor-simulation`: when and how to use ROSS (ross-rotordynamics 3.2.0) for a simulated
  reference, and which of its fault models were measured to be wrong. It points to the recipes that ship with the ROSS
  package instead of copying them. ROSS is not a dependency of the program.
- `trdsp-verify` has a section on changed tests (idea from the pull request skills of petrobras/ross, commit 94f7a1e):
  a bug-fix test must fail on the old code, and every changed tolerance or expected value is reported.
- `AGENTS.md` ("This repo") names the new skill and the limit on the ROSS fault models.
- New tab "VMD": variational mode decomposition in time, or in shaft angle with modes that start at 1X, 2X, 3X when a
  constant speed or the RPM channel of the Waterfall tab is given (`dsp_core/vmd_decomposition.py`,
  `gui_widgets/vmd_widget.py`, design and results in `docs/specs/vmd-tab.md`). The other tabs are unchanged.
- `tests/vmd_validation.py` (general check, agreement with `vmdpy` 0.2) and `tests/vmd_real_data_validation.py`
  (160 measured rotor signals, Zenodo 14388093). One criterion written before the results is missed and still printed:
  94.7 % of the mode centres lie within 0.02 order on the held-out files, 95 % were wanted.
- Coverage floor raised from 65 % to 67 % (measured 67.59 %).
- `pyproject.toml` has the extra `test`; the skill `trdsp-verify` runs the two new suites.
- `AGENTS.md` ("This repo") names VMD and its data set; `docs/references.bib` starts the bibliography.

## 2026-12-22

- **Breaking:** the program (`Son_wth_logo_alphav1.py`, `gui_widgets/`) runs on PyQt6 instead of PyQt5.
  Install the dependencies with `python -m pip install .`. The other `*.py` versions in the root still use PyQt5.
  The look is kept: on Windows the program selects the same style and font as PyQt5 did and does not let Qt 6
  scale the layout. Set `QT_ENABLE_HIGHDPI_SCALING=1` before starting to turn that scaling on.
- `pyproject.toml` lists the dependencies.
- `tests/gui_validation.py` also opens every dialog, the 2D and 3D waterfall windows, and uses the mouse.
- `Son_wth_logo_alphav1.py` is 1,134 lines shorter (10,911 -> 9,777); the interface and all results are unchanged
  (checked with `tests/ui_snapshot.py`: every screenshot and exported figure is identical to the pixel).
  Removed: code nothing could reach (`WaterfallSetupDialog`, `TimeDomainZoomFFTWidget`, `WaterfallMiniWidget`, the
  hidden mode selectors, unused helpers such as `window_enbw_hz`) and repeated copies of the point-annotation,
  hover-label, export-annotation and equal-RPM averaging code.
- Fixed: `--self-test` stopped with "No module named 'trdsp_regression_tests'"; it now runs the embedded checks.
- `tests/ui_snapshot.py` compares the interface and the results of two versions.
- Rules: the "This repo" section of `AGENTS.md` describes this branch (current program, PyQt6, layout, interface
  must not change unless asked, checks, known gaps), because it still described the state before the diagnostic suite.
- New skill `.claude/skills/trdsp-verify`: runs all suites with branch coverage and the interface comparison.
- `pyproject.toml` holds the coverage settings and the measured floor (65 %).
