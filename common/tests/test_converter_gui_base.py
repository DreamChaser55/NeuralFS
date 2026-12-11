import logging
from contextlib import nullcontext
from threading import Event, Thread, current_thread
from unittest.mock import Mock, patch

import pytest

tk = pytest.importorskip("tkinter")

from common import converter_gui_base
from common.converter_gui_base import LogMixin
from FCIF_to_FC2_Converter import fcif_converter_gui
from FSIF_to_FS2_Converter import fsif_converter_gui


@pytest.mark.parametrize("delay", [tk.TclError("expected floating-point number"), float("inf"), -1.0])
def test_bad_gui_delay_does_not_start_or_disable_conversion(tmp_path, delay):
    source = tmp_path / "mission.fsif"
    source.touch()
    gui = Mock(is_converting=False, api_keys={})
    gui.input_path_var.get.return_value = str(source)
    gui.output_path_var.get.return_value = ""
    gui.mode_var.get.return_value = "file"
    gui.tts_enabled_var.get.return_value = True
    gui.validate_only_var.get.return_value = False
    gui._build_tts_settings.side_effect = lambda **kwargs: fsif_converter_gui.ConverterGUI._build_tts_settings(gui, **kwargs)
    if isinstance(delay, Exception):
        gui.tts_rate_limit_var.get.side_effect = delay
    else:
        gui.tts_rate_limit_var.get.return_value = delay

    with patch.object(fsif_converter_gui.messagebox, "showerror") as error:
        fsif_converter_gui.ConverterGUI.start_conversion(gui)
    error.assert_called_once()
    gui.start_worker.assert_not_called()
    gui.convert_btn.config.assert_not_called()


def test_fcif_worker_uses_the_settings_captured_at_start(tmp_path):
    source = tmp_path / "campaign.fcif"
    source.touch()
    gui = Mock(is_converting=False)
    gui.input_path_var.get.return_value = str(source)
    gui.output_path_var.get.return_value = "output.fc2"
    gui.validate_only_var.get.return_value = True
    gui.conversion_runner.return_value = nullcontext()
    fcif_converter_gui.ConverterGUI.start_conversion(gui)
    _, *settings = gui.start_worker.call_args.args
    gui.output_path_var.get.side_effect = AssertionError("worker called Tk")
    gui.validate_only_var.get.side_effect = AssertionError("worker called Tk")
    with patch.object(fcif_converter_gui, "process_campaign", return_value=True) as process:
        fcif_converter_gui.ConverterGUI.run_conversion_task(gui, *settings)
    process.assert_called_once_with(source, output_file="output.fc2", validate_only=True)


@pytest.mark.parametrize("close_while_running", [False, True])
def test_gui_worker_queues_logs_until_main_thread_or_window_close(monkeypatch, close_while_running):
    gui = LogMixin()
    gui.root = Mock()
    gui.log_text = Mock()
    gui.convert_btn = Mock()
    gui.copy_feedback_after_id = None
    gui.setup_conversion_events()
    main_thread = current_thread()

    def schedule(delay, callback):
        assert current_thread() is main_thread
        return "poll"

    gui.root.after.side_effect = schedule
    threads = []

    def record_thread(**kwargs):
        worker = Thread(**kwargs)
        threads.append(worker)
        return worker

    monkeypatch.setattr(converter_gui_base, "Thread", record_thread)
    ready = Event()
    finish = Event()
    logger = logging.Logger("mock-converter")

    def work():
        with gui.conversion_runner(logger, lambda *_: False):
            logger.info("converted")
            print("output")
            ready.set()
            finish.wait(5)

    gui.start_worker(work)
    try:
        assert ready.wait(5)
        gui.log_text.insert.assert_not_called()
        if close_while_running:
            gui._close_window()
    finally:
        finish.set()
        threads[0].join(5)
    assert not threads[0].is_alive()
    gui._drain_conversion_events()
    if close_while_running:
        gui.root.after_cancel.assert_called_once_with("poll")
        gui.root.destroy.assert_called_once()
        gui.log_text.insert.assert_not_called()
    else:
        gui.log_text.insert.assert_any_call(tk.END, "converted\n", "info")
        gui.log_text.insert.assert_any_call(tk.END, "output", ())
        gui.convert_btn.config.assert_called_with(state="normal")
        assert not gui.is_converting
