"""
ui_snapshot.py
─────────────────────────────────────────────────────────────────────────────
Proves that a refactoring changed neither the interface nor a result: saves
screenshots of every tab and result, the exported figures and a digest of every
result array, and compares two such folders.  Runs headless.

USAGE
-----
    git worktree add --detach ../ref HEAD                  # the state before the change
    python tests/ui_snapshot.py save before --repo ../ref
    python tests/ui_snapshot.py save after
    python tests/ui_snapshot.py compare before after       # exit code 1 on any difference
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def digest(value: object) -> object:
    """JSON form of a result state; arrays become their shape and SHA-256."""
    if isinstance(value, dict):
        return {str(k): digest(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [digest(v) for v in value]
    if isinstance(value, np.ndarray):
        return [list(value.shape), hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()]
    return repr(value)


def save(out: str, repo: str) -> list[str]:
    """Write all images and states.json of the program in `repo` to `out`; returns the errors it reported."""
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    os.environ["QT_FONT_DPI"] = "96"
    sys.path.insert(0, os.path.abspath(repo))
    import tests.gui_validation as gv

    os.chdir(tempfile.mkdtemp())  # keeps the file path shown in the window equal between runs
    gui = gv.GuiSession(".")
    w = gui.window
    w.resize(1800, 1000)
    states: dict[str, object] = {}

    def shot(name: str) -> None:
        gui.wait()
        for _ in range(5):
            gv.QTest.qWait(20)  # delayed redraws of the waterfall
        w.grab().save(os.path.join(out, f"{name}.png"))
        states[name] = digest(w._plot_states)

    def export(name: str) -> None:
        shutil.move(gui.export(".png"), os.path.join(out, f"export_{name}.png"))

    def show(kind: str) -> None:
        w._show_inline_detail(gui.state(kind)["key"])

    w.open_file()
    gui.wait()
    w.fs_spin.setValue(gv.FS_HZ)
    for i in range(w.tabs.count()):
        w.tabs.setCurrentIndex(i)
        shot(f"tab_{i}")

    for signal in ("Velocity", "Acceleration"):
        w.cmb_signal_type.setCurrentText(signal)
        w.list_channels.clearSelection()
        for row in (1, 2):
            w.list_channels.item(row).setSelected(True)
        w.plot()
        shot(f"spectrum_{signal}")
        for kind in ("time", "avg", "stft"):
            show(kind)
            (x0, x1), (y0, y1) = w._active_canvas.get_view_box().viewRange()
            w._active_canvas._add_click_annotation(0.4 * x0 + 0.6 * x1, 0.5 * (y0 + y1))
            shot(f"{kind}_{signal}")
            export(f"{kind}_{signal}")

    w._open_waterfall_source("acc")
    w._open_waterfall_source("rpm")
    w.cmb_wf_acc_channel.setCurrentText("Acc_runup")
    w.cmb_wf_rpm_channel.setCurrentText("RPM")
    w.wf_fs_spin.setValue(gv.FS_HZ)
    w.wf_rpm_fs_spin.setValue(gv.FS_HZ)
    w.wf_nfft.setCurrentText("4096")
    for name, order_filter in (("waterfall", False), ("waterfall_order_filter", True)):
        w.chk_wf_otf.setChecked(order_filter)
        w.plot_waterfall()
        gui.wait()
        canvas = w._waterfall_view_widget.canvas
        canvas._add_upper_click_annotation(40.0, 2400.0)
        canvas._add_lower_click_annotation(2400.0, 0.5, 1.0, (200, 40, 40))
        shot(name)
        export(name)

    w.env_fs_spin.setValue(gv.FS_HZ)
    w.wav_fs_spin.setValue(gv.FS_HZ)
    w.cmb_env_channel.setCurrentText("Acc_bearing")
    w.cmb_wav_channel.setCurrentText("Acc_bearing")
    w.vmd_fs_spin.setValue(gv.FS_HZ)
    w.cmb_vmd_channel.setCurrentText("Acc_runup")
    w.cmb_vmd_speed.setCurrentIndex(w.cmb_vmd_speed.findData("channel"))
    w.diag_fs_spin.setValue(gv.FS_HZ)
    w.cmb_diag_channel.setCurrentText("Acc_tone")
    w.diag_rpm_spin.setValue(60.0 * gv.TONE_HZ)
    for name, button in (("envelope", w.btn_env_compute), ("kurtogram", w.btn_env_kurtogram),
                         ("wavelet", w.btn_wav_compute), ("vmd", w.btn_vmd_compute),
                         ("diagnosis", w.btn_diag_compute)):
        button.click()
        shot(name)
        export(name)

    with open(os.path.join(out, "states.json"), "w", encoding="utf-8") as fh:
        json.dump(states, fh, indent=1, sort_keys=True)
    errors = gui.take_errors()
    w.close()
    return errors


def compare(before: str, after: str) -> list[str]:
    """Names of the files that differ (images by pixel, states.json by content)."""
    from matplotlib.image import imread

    names = sorted(set(os.listdir(before)) | set(os.listdir(after)))
    different = []
    for name in names:
        a, b = os.path.join(before, name), os.path.join(after, name)
        if not (os.path.isfile(a) and os.path.isfile(b)):
            different.append(f"{name} (only in one folder)")
        elif name.endswith(".png"):
            image_a, image_b = imread(a), imread(b)
            if image_a.shape != image_b.shape:
                different.append(f"{name} (size {image_a.shape} -> {image_b.shape})")
            elif not np.array_equal(image_a, image_b):
                share = 100.0 * np.mean(np.any(image_a != image_b, axis=-1))
                different.append(f"{name} ({share:.3f} % of the pixels)")
        else:
            with open(a, encoding="utf-8") as fa, open(b, encoding="utf-8") as fb:
                if fa.read() != fb.read():
                    different.append(name)
    print(f"{len(names)} files compared, {len(different)} different")
    return different


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    commands = parser.add_subparsers(dest="command", required=True)
    save_args = commands.add_parser("save")
    save_args.add_argument("out")
    save_args.add_argument("--repo", default=REPO_ROOT, help="checkout to run (default: this one)")
    compare_args = commands.add_parser("compare")
    compare_args.add_argument("before")
    compare_args.add_argument("after")
    args = parser.parse_args()

    problems = save(args.out, args.repo) if args.command == "save" else compare(args.before, args.after)
    for problem in problems:
        print("  " + problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
