"""The main window, offscreen. Heights per the design's table (as deltas,
since the offscreen platform draws a menu bar cocoa does not), the lock set,
and the footer's pre-batch wording against a small library."""
from __future__ import annotations

import re

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

from serum_render_gui import style, strings as S  # noqa: E402
from serum_render_gui.main import MainWindow  # noqa: E402
from serum_render_gui.profiles import ProfileStore  # noqa: E402


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(style.QSS)
    app.setFont(style.sans(11.5))
    return app


def _touch(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")


@pytest.fixture
def win(app, tmp_path):
    settings = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings.setValue("machine/serum1", str(tmp_path / "Serum.vst"))
    (tmp_path / "Serum.vst").mkdir()
    for name in ("Bass/a.fxp", "Lead/b.fxp", "c.SerumPreset"):
        _touch(tmp_path / "presets" / name)
    settings.setValue("run/presets", str(tmp_path / "presets"))
    settings.setValue("run/output", str(tmp_path / "out"))
    w = MainWindow(settings, ProfileStore(tmp_path / "p.json"))
    w.show()
    app.processEvents()
    yield w
    w.close()


def _height(app, win):
    app.processEvents()
    return win.height()


def test_section_heights_match_the_design_table(app, win):
    secs = win._sections()
    for s in secs.values():
        s.set_expanded(False)
    base = _height(app, win)
    assert win.width() == 640
    assert [s.height() for s in secs.values()] == [26, 26, 26, 26]
    assert win.profile_sec.height() == 77
    for name, delta in (("folders", 156), ("sound", 121), ("audio", 86), ("files", 86)):
        secs[name].set_expanded(True)
        assert _height(app, win) == base + delta, name
        secs[name].set_expanded(False)
        assert _height(app, win) == base, f"{name} collapse"
    for s in secs.values():
        s.set_expanded(True)
    assert _height(app, win) == base + 156 + 121 + 86 + 86
    assert win.maximumHeight() == win.height()  # not user-resizable


def test_footer_reads_the_plan(app, win):
    assert win.status.full_text() == "2 will render · 1 need Serum 2, skipped"
    assert win.primary.text() == "Render 2"
    win.template.setText("{preset}")
    assert win.primary.isEnabled()
    _touch(Path(win.presets.path()) / "Lead/a.fxp")
    win._presets_changed()
    assert win.status.full_text() == "1 filename collisions · nothing will render"
    assert not win.primary.isEnabled()
    assert win.list_btn.isVisible() and win.list_btn.text() == "Collisions"


def test_separate_folders_edits_the_template(app, win):
    win.separate.setChecked(True)
    assert win.template.text() == "{format}/{subdir}/{preset}"
    win.separate.setChecked(False)
    assert win.template.text() == "{subdir}/{preset}"
    win.template.setText("{format}/x")
    assert win.separate.isChecked()
    win.template.setText("{preset}-{format}")
    assert not win.separate.isChecked()


def test_midi_locks_note_and_velocity_but_keeps_values(app, win):
    win.spins["note"].setValue(60)
    win.midi.set_path(str(Path(win.presets.path()) / "riff.mid"))
    assert not win.spins["note"].isEnabled() and not win.spins["velocity"].isEnabled()
    assert win.spins["note"].value() == 60
    assert win.sound.summary.full_text() == "riff.mid · 1.0s + 0.5s"
    win.midi.set_path("")
    assert win.spins["note"].isEnabled()
    assert win.sound.summary.full_text() == "C4 · 127 · 1.0s + 0.5s"


def test_lock_keeps_reveal_and_collapse_alive(app, win):
    win._lock(True)
    assert not win.presets.isEnabled() and not win.template.isEnabled()
    assert not win.gear.isEnabled() and not win.combo.isEnabled()
    assert win.reveal_presets.isEnabled()
    win.sound.set_expanded(False)
    assert not win.sound.expanded()
    win._lock(False)
    assert win.presets.isEnabled() and win.template.isEnabled()


def test_modified_marker_and_revert(app, win):
    assert not win.combo.modified
    win.spins["duration"].setValue(2.0)
    assert win.combo.modified and win.sound.dot.isVisible()
    win._revert_all()
    assert not win.combo.modified and win.spins["duration"].value() == 1.0


def test_profile_manager_grows_when_a_row_is_added(app, tmp_path):
    """Layout-added rows are invisible until the event loop runs, so a naive
    fit() shrank the dialog under them and the rows overlapped."""
    from serum_render_gui.dialogs import ProfileManager, _ProfileRow

    dlg = ProfileManager(None, ProfileStore(tmp_path / "p.json"), lambda v: "summary")
    dlg.show()
    app.processEvents()
    before = dlg.height()
    dlg.findChildren(_ProfileRow)[0]._duplicate()
    app.processEvents()
    rows = dlg.findChildren(_ProfileRow)
    assert len(rows) == 2
    assert dlg.height() > before
    assert len({r.geometry().y() for r in rows}) == 2
    dlg.close()


def test_detected_presets_dir_covers_both_libraries(monkeypatch, tmp_path):
    from serum_render_gui import dialogs
    from serum_render.formats import PresetFormat

    s1, s2 = tmp_path / "Xfer" / "Serum Presets", tmp_path / "Xfer" / "Serum 2 Presets"
    monkeypatch.setattr(dialogs, "default_preset_dir",
                        lambda f: s1 if f == PresetFormat.SERUM1 else s2)
    assert dialogs.detected_presets_dir() == tmp_path / "Xfer"
    monkeypatch.setattr(dialogs, "default_preset_dir",
                        lambda f: s1 if f == PresetFormat.SERUM1 else None)
    assert dialogs.detected_presets_dir() == s1
    monkeypatch.setattr(dialogs, "default_preset_dir",
                        lambda f: s1 if f == PresetFormat.SERUM1 else tmp_path / "elsewhere")
    assert dialogs.detected_presets_dir() == s1


def test_output_path_that_is_a_file_blocks_render(app, win, tmp_path):
    f = tmp_path / "afile"
    f.write_bytes(b"")
    win.output.set_path(str(f))
    assert not win.primary.isEnabled()
    assert S.OUTPUT_NOT_A_FOLDER == win.status.full_text()


def test_tilde_in_a_typed_path_is_expanded(app, win):
    win.presets.setText("~/somewhere")
    assert win.presets.path() == str(Path.home() / "somewhere")


def test_locking_takes_focus_and_selection_off_the_fields(app, win):
    spin = win.spins["note"]
    spin.setFocus()
    spin.selectAll()
    win._lock(True)
    assert not spin.hasFocus()
    assert not spin.lineEdit().hasSelectedText()
    win._lock(False)


def test_formats_come_from_serum_render_and_gate_bit_depth(app, win):
    from serum_render.output import FORMATS

    assert [t.lower() for t in [win.fmt.itemText(i) for i in range(win.fmt.count())]] == list(FORMATS)
    win.bit_depth.setCurrentText("32f")
    win.fmt.setCurrentText("FLAC")
    assert win.bit_depth.isEnabled()
    assert win.bit_depth.currentText() == "16"  # 32f is not a FLAC subtype
    assert not win.bit_depth.model().item(2).isEnabled()
    assert win.audio.summary.full_text() == "44100 · 16-bit · FLAC"
    win.fmt.setCurrentText("OGG")
    assert not win.bit_depth.isEnabled()
    assert win.audio.summary.full_text() == "44100 · OGG"
    assert win.files.summary.full_text() == "{subdir}/{preset}"
    assert win._example().endswith(".ogg")


def test_done_with_aborted_reads_as_executor_broken(app, win):
    import time

    win._batch = {"params": win.params(), "total": 10, "ok": 3, "failed": 0, "no_plugin": 0, "silent": 0,
                  "failures": [], "silent_files": [], "t0": time.monotonic(), "first": None, "retry": False,
                  "strangers": 0, "skip_on": False, "output_for": {}, "ended": False}
    win._lock(True)
    win._on_done({"ok": 3, "failed": 0, "skipped": 0, "elapsed": 5.0,
                  "aborted": "TerminatedWorkerError: a worker died"})
    assert win.status.full_text() == "3 rendered · 7 abandoned · executor broken"
    assert win.list_btn.isVisible() and win.list_btn.text() == "Failures"
    assert win._last["broken"].startswith("TerminatedWorkerError")


def test_log_window_records_the_batch(app, win):
    import time

    win.log.batch_started(["serum-render", "a", "b"], 3)
    win._batch = {"params": win.params(), "total": 3, "ok": 0, "failed": 0, "no_plugin": 0, "silent": 0,
                  "failures": [], "silent_files": [], "t0": time.monotonic(), "first": None, "retry": False,
                  "strangers": 0, "skip_on": False, "output_for": {}, "ended": False}
    win.runner.job_started.emit({"path": "/x/Bass/one.fxp"})
    win._on_result({"status": "ok", "path": "/x/Bass/one.fxp", "peak": 0.4})
    win._on_result({"status": "ok", "path": "/x/Bass/quiet.fxp", "peak": 0.0})
    win._on_result({"status": "error", "path": "/x/two.fxp", "error": "boom"})
    win._on_result({"status": "skipped", "path": "/x/three.fxp", "reason": "exists"})
    win.runner.stderr_line.emit("some warning")
    win._on_done({"ok": 2, "failed": 1, "elapsed": 2.0})
    text = win.log.text()
    assert "silent   quiet.fxp" in text
    assert "serum-render a b" in text and "3 to render" in text
    assert "started  one.fxp" in text
    assert re.search(r"ok       one\.fxp  \d+\.\ds", text)  # paired with its start
    assert "error    two.fxp  boom" in text  # no start seen: no duration
    assert "skipped  three.fxp  exists" in text
    assert "stderr   some warning" in text
    assert text.rstrip().endswith("2 rendered · 1 failed · 2s · 1 silent")
    assert win.status.full_text().endswith("· 1 silent")
    assert 'color:' in win.status.text() and win.status.text().endswith("1 silent</span>")
    win._show_log()
    assert win.log.isVisible()
    win.log.close()


def test_field_revert_tooltip_names_the_saved_value(app, win):
    win.spins["note"].setValue(60)
    win.spins["duration"].setValue(2.0)
    app.processEvents()
    assert win.reverts["note"].toolTip() == "Revert to 48"
    assert win.reverts["duration"].toolTip() == "Revert to 1.0"
    assert win.reverts["tail"].toolTip() == ""
    assert win.revert_btn.toolTip() == 'Revert all to "Default"'


def test_bundled_fonts_register(app):
    families = style.load_fonts()
    assert "IBM Plex Sans" in families and "IBM Plex Mono" in families
    assert style.APP_ICON.is_file()


def test_silent_renders_get_their_own_button_and_targeted_retry(app, win):
    import time

    out = Path(win._plan.output_paths[win._plan.preset_paths.index(
        str((Path(win.presets.path()) / "Bass" / "a.fxp").resolve()))])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"RIFF....")  # stands in for a previously-rendered silent file
    preset = str((Path(win.presets.path()) / "Bass" / "a.fxp").resolve())

    win._batch = {"params": win.params(), "total": 1, "ok": 0, "failed": 0, "no_plugin": 0,
                  "silent": 0, "failures": [], "silent_files": [], "t0": time.monotonic(),
                  "first": None, "retry": False, "strangers": 0, "skip_on": False,
                  "output_for": {preset: str(out)}, "ended": False}
    win._on_result({"status": "ok", "path": preset, "peak": 0.0})
    win._on_done({"ok": 1, "failed": 0, "elapsed": 1.0})

    assert win.list_btn.isVisible() and win.list_btn.text() == "Silent"
    assert win.status.full_text().endswith("1 silent")

    launched = []
    win.runner.start = lambda p: launched.append(p)
    win._confirm_retry = lambda total, listed: True
    for other in win._plan.output_paths:  # the rest of the folder is rendered
        _touch(Path(other))
    win.spins["note"].setValue(60)  # the point of retrying: a different note
    win._retry_silent()

    assert not out.exists()  # the stale silent file is gone, or skip-existing would keep it
    assert len(launched) == 1
    assert launched[0].note == 60  # used the window's current params, not the batch's
    assert launched[0].skip_existing is True
    assert win._batch["total"] == 1


# ---- Retry: the count, the question, and what it deletes --------------------


def _finished(win, failures=(), silent=(), params=None):
    """A batch that ended, as _launch and _end_batch leave it."""
    plan = win._plan
    win._last = {"params": params or win.params(), "failures": [(p, "boom") for p in failures],
                 "silent_files": [(p, 0.0) for p in silent],
                 "output_for": dict(zip(plan.preset_paths, plan.output_paths))}


@pytest.fixture
def retry(win, monkeypatch):
    """Records what Retry asks and what it launches; the answer is yes."""
    seen = {"asked": [], "launched": [], "answer": True}
    monkeypatch.setattr(win, "_confirm_retry", lambda total, listed: (
        seen["asked"].append((total, listed)), seen["answer"])[1])
    monkeypatch.setattr(win.runner, "start", seen["launched"].append)
    return seen


def test_retry_after_stop_counts_the_presets_that_never_ran(win, retry):
    failed, unstarted = win._plan.preset_paths
    _finished(win, failures=[failed])
    win._retry()
    assert retry["asked"] == [(2, 1)]
    assert win._batch["total"] == 2
    assert len(retry["launched"]) == 1


def test_retry_counts_only_the_failure_when_the_rest_is_done(win, retry):
    failed, done = win._plan.preset_paths
    for out in win._plan.output_paths:
        _touch(Path(out))
    _finished(win, failures=[failed])
    win._retry()
    assert retry["asked"] == [(1, 1)]
    assert win._batch["total"] == 1
    assert not Path(win._last["output_for"][failed]).exists()
    assert Path(win._last["output_for"][done]).exists()


def test_silent_retry_counts_every_file_a_new_name_leaves_missing(win, retry):
    win.template.setText("{preset}_{note}")
    for out in win._plan.output_paths:
        _touch(Path(out))
    _finished(win, silent=[win._plan.preset_paths[0]])
    win.spins["note"].setValue(60)
    win._retry_silent()
    assert retry["asked"] == [(2, 1)]
    assert win._batch["total"] == 2
    # A retry of this batch must delete the files it wrote, not the old ones.
    assert all(out.endswith("_60.wav") for out in win._batch["output_for"].values())


def test_retry_declined_deletes_and_launches_nothing(win, retry):
    for out in win._plan.output_paths:
        _touch(Path(out))
    _finished(win, failures=[win._plan.preset_paths[0]], silent=[win._plan.preset_paths[1]])
    retry["answer"] = False
    win._retry()
    win._retry_silent()
    assert len(retry["asked"]) == 2
    assert retry["launched"] == [] and win._batch is None
    assert all(Path(out).exists() for out in win._plan.output_paths)


def test_retry_dialog_names_the_number_and_defaults_to_cancel(app, win):
    from serum_render_gui.dialogs import RetryDialog

    dlg = RetryDialog(win, 11, 1)
    buttons = {b.text(): b for b in dlg.findChildren(QPushButton)}
    assert set(buttons) == {"Cancel", "Render 11"}
    assert buttons["Cancel"].isDefault()
    text = " ".join(lab.text() for lab in dlg.findChildren(QLabel))
    assert "11 presets" in text and "10" in text
    alone = RetryDialog(win, 1, 1)
    assert "Retry will render 1 preset" in [lab.text() for lab in alone.findChildren(QLabel)]
