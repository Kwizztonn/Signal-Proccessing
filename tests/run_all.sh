#!/usr/bin/env bash
# Run every test suite with branch coverage, four groups at a time (about 2 minutes), then the coverage floor and ruff.
# Usage, from any folder: bash tests/run_all.sh [folder for the logs]
# Exits with 1 when a suite, the floor or ruff fails; the end of the log of a failed suite is printed.
cd "$(dirname "$0")/.." || exit 1
export QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1
logs=${1:-$(mktemp -d)}
mkdir -p "$logs" && rm -f "$logs"/*.log "$logs/failed"

suite() {
  local log="$logs/$(basename "$1" .py).log"
  if python -m coverage run "$@" > "$log" 2>&1; then echo "ok   $1"
  else echo "$1" >> "$logs/failed"; echo "FAIL $1"; tail -n 25 "$log"; fi
}

python -m coverage erase
{ suite tests/gui_validation.py --no-show; suite tests/envelope_validation.py --no-show
  suite tests/waterfall_validation.py --no-show; } &
{ suite tests/vmd_real_data_validation.py --no-show; suite tests/diagnosis_validation.py --no-show; } &
{ suite tests/real_data_validation.py; suite tests/wavelet_real_data_validation.py
  suite tests/plot_resolution_validation.py --no-show; } &
{ suite tests/wavelet_validation.py --no-show; suite wavelet_validation_v2.py
  suite tests/vmd_validation.py --no-show; suite tests/csv_import_validation.py --no-show
  suite tests/unv_import_validation.py --no-show; suite tests/tdms_import_validation.py --no-show
  suite tests/basic_calculations_validation.py --no-show; suite tests/matlab_comparison.py --no-show
  suite rotating_machinery_validation.py; suite Son_wth_logo_alphav1.py --self-test; } &
wait

python -m coverage combine -q && python -m coverage report > "$logs/coverage.txt" || echo coverage >> "$logs/failed"
cut -c1-72 "$logs/coverage.txt"
ruff check --select F Son_wth_logo_alphav1.py gui_widgets dsp_core file_io tests || echo ruff >> "$logs/failed"
[ ! -e "$logs/failed" ] || { echo "Failed: $(tr '\n' ' ' < "$logs/failed")"; exit 1; }
