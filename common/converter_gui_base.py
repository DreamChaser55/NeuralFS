"""Shared conversion worker and log controls for the Tkinter converters."""

import logging
import sys
import tkinter as tk
from contextlib import contextmanager
from queue import Empty, Queue
from threading import Thread
from tkinter import messagebox, scrolledtext
from typing import Optional


class RedirectText:
    def __init__(self, events, tag=None):
        self.events = events
        self.tag = tag

    def write(self, text):
        if text:
            self.events.put((text, self.tag))
        return len(text)

    def flush(self):
        pass


class TkLogHandler(logging.Handler):
    """Format log records for the GUI queue without accessing Tk."""

    def __init__(self, events, is_success):
        super().__init__()
        self.events = events
        self.is_success = is_success

    def emit(self, record):
        message = self.format(record)
        if record.levelno >= logging.ERROR:
            tag = "error"
        elif record.levelno >= logging.WARNING:
            tag = "warning"
        else:
            tag = "success" if self.is_success(record, message) else "info"
        self.events.put((message + "\n", tag))


class LogMixin:
    """
    Mixin that provides clipboard and log-area helpers to a ConverterGUI class.

    The host class must define the following instance attributes before any of
    these methods are called:
      self.root                  — tk.Tk root window
      self.log_text              — scrolledtext.ScrolledText widget
      self.copy_feedback_label   — tk.Label for transient "Copied!" feedback
      self.copy_feedback_after_id — set to None on __init__; managed here
    """

    # Type annotations for attributes supplied by the host class.
    # These are declarations only (no runtime effect) and let type checkers
    # understand the mixin contract without requiring abstract properties.
    root: tk.Tk
    log_text: scrolledtext.ScrolledText
    copy_feedback_label: tk.Label
    copy_feedback_after_id: Optional[str]

    def setup_conversion_events(self):
        self._conversion_events = Queue()
        self._poll_id = None
        self._closed = False
        self.root.protocol("WM_DELETE_WINDOW", self._close_window)

    def start_worker(self, task, *args):
        """Start conversion after the caller has collected all Tk input."""
        self._conversion_events = Queue()
        self.clear_log()
        self.is_converting = True
        self.convert_btn.config(state="disabled")
        try:
            Thread(target=task, args=args, daemon=True).start()
        except RuntimeError as exc:
            self.reset_ui()
            messagebox.showerror("Conversion", f"Could not start conversion. {exc}", parent=self.root)
            return
        self._poll_id = self.root.after(25, self._drain_conversion_events)

    def _drain_conversion_events(self):
        self._poll_id = None
        if self._closed:
            return

        messages = []
        completed = False
        for _ in range(250):
            try:
                entry = self._conversion_events.get_nowait()
            except Empty:
                break
            if entry is None:
                completed = True
                break
            messages.append(entry)

        if messages:
            self.log_text.config(state="normal")
            for text, tag in messages:
                self.log_text.insert(tk.END, text, tag or ())
            self.log_text.see(tk.END)
            self.log_text.config(state="disabled")

        if completed:
            self.reset_ui()
        else:
            self._poll_id = self.root.after(25, self._drain_conversion_events)

    def reset_ui(self):
        self.is_converting = False
        self.convert_btn.config(state="normal")

    def _close_window(self):
        self._closed = True
        for pending in (self._poll_id, self.copy_feedback_after_id):
            if pending is not None:
                self.root.after_cancel(pending)
        self.root.destroy()

    def clear_log(self):
        self.log_text.config(state='normal')
        self.log_text.delete('1.0', tk.END)
        self.log_text.config(state='disabled')

    def copy_log_to_clipboard(self):
        log_content = self.log_text.get('1.0', tk.END).strip()

        if not log_content:
            messagebox.showinfo("Copy log", "Log is empty, nothing to copy.")
            return

        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(log_content)
            self.root.update_idletasks()
            self._show_copy_feedback()
        except tk.TclError as e:
            messagebox.showerror("Copy log", f"Failed to copy log to clipboard.\n{e}")

    def _show_copy_feedback(self):
        if self.copy_feedback_after_id is not None:
            self.root.after_cancel(self.copy_feedback_after_id)
            self.copy_feedback_after_id = None

        self.copy_feedback_label.config(text="Copied!")
        self.copy_feedback_after_id = self.root.after(1000, self._hide_copy_feedback)

    def _hide_copy_feedback(self):
        self.copy_feedback_label.config(text="")
        self.copy_feedback_after_id = None

    @contextmanager
    def conversion_runner(self, target_logger, is_success_cb):
        """
        Context manager to set up logging and stdout/stderr redirection
        for a single conversion run.
        """
        events = self._conversion_events
        log_handler = TkLogHandler(events, is_success_cb)
        log_handler.setFormatter(logging.Formatter("%(message)s"))
        log_handler.setLevel(logging.INFO)

        old_level = target_logger.level
        target_logger.setLevel(logging.INFO)
        target_logger.addHandler(log_handler)
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = RedirectText(events)
        sys.stderr = RedirectText(events, tag="error")

        try:
            yield
        except Exception as exc:
            target_logger.exception("Critical conversion error. %s", exc)
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr
            target_logger.removeHandler(log_handler)
            target_logger.setLevel(old_level)
            events.put(None)
