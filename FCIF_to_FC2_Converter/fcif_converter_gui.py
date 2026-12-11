import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext, messagebox
import sys
from pathlib import Path

if not __package__:  # Direct invocation from a source checkout.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.converter_gui_base import LogMixin
from FCIF_to_FC2_Converter.fcif_to_fc2 import process_campaign, SUCCESS_LEVEL, logger as fcif_logger


def _is_success(record, msg):
    """Success-detection strategy for the FCIF converter log handler."""
    return record.levelno == SUCCESS_LEVEL


class ConverterGUI(LogMixin):
    def __init__(self, root):
        self.root = root
        self.root.title("FCIF to FC2 Converter")
        self.root.geometry("1000x700")
        try:
            self.root.state('zoomed')
        except Exception:
            pass
        
        # Variables
        self.input_path_var = tk.StringVar()
        self.output_path_var = tk.StringVar()
        self.validate_only_var = tk.BooleanVar(value=False)

        self.is_converting = False
        self.copy_feedback_after_id = None

        self.create_widgets()
        self.setup_conversion_events()

    def create_widgets(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill="both", expand=True)

        paned_window = ttk.PanedWindow(main_frame, orient=tk.HORIZONTAL)
        paned_window.pack(fill="both", expand=True)

        left_frame = ttk.Frame(paned_window)
        right_frame = ttk.Frame(paned_window)

        paned_window.add(left_frame, weight=1)
        paned_window.add(right_frame, weight=1)

        # Input Selection
        input_frame = ttk.LabelFrame(left_frame, text="Input Selection", padding="5")
        input_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(input_frame, text="Select .fcif campaign file:").pack(anchor="w")

        input_row = ttk.Frame(input_frame)
        input_row.pack(fill="x")

        ttk.Entry(input_row, textvariable=self.input_path_var).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(input_row, text="Browse...", command=self.browse_input).pack(side="left")

        # Output Selection
        self.output_row_frame = ttk.LabelFrame(left_frame, text="Output", padding="5")
        self.output_row_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(self.output_row_frame, text="Output File (Optional):").pack(anchor="w")

        output_inner = ttk.Frame(self.output_row_frame)
        output_inner.pack(fill="x")

        ttk.Entry(output_inner, textvariable=self.output_path_var).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(output_inner, text="Save As...", command=self.browse_output).pack(side="left")

        # Output Options (validate-only mode)
        output_options_frame = ttk.LabelFrame(left_frame, text="Output Options", padding="5")
        output_options_frame.pack(fill="x", pady=(0, 10))

        ttk.Checkbutton(
            output_options_frame,
            text="Validate only (no FC2 file output)",
            variable=self.validate_only_var,
            command=self.toggle_validate_only
        ).pack(anchor="w")

        # Converter Actions
        actions_frame = ttk.Frame(left_frame)
        actions_frame.pack(fill="x", pady=10)

        self.convert_btn = ttk.Button(actions_frame, text="Convert", command=self.start_conversion)
        self.convert_btn.pack(side="left")

        self.copy_log_btn = ttk.Button(actions_frame, text="Copy log", command=self.copy_log_to_clipboard)
        self.copy_log_btn.pack(side="left", padx=(8, 0))

        self.copy_feedback_label = tk.Label(actions_frame, text="", fg="green")
        self.copy_feedback_label.pack(side="left", padx=(8, 0))

        # Log Area
        log_frame = ttk.LabelFrame(right_frame, text="Log Output", padding="5")
        log_frame.pack(fill="both", expand=True)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, state='disabled')
        self.log_text.pack(fill="both", expand=True)

        self.log_text.tag_config('error', foreground='red')
        self.log_text.tag_config('warning', foreground='#ff8c00')  # Dark Orange
        self.log_text.tag_config('success', foreground='green')
        self.log_text.tag_config('info', foreground='blue')

    def _set_state_recursive(self, widget, state):
        """Recursively set state for a widget and all its children."""
        try:
            widget.configure(state=state)
        except tk.TclError:
            # Not all widgets support the 'state' option (e.g., ttk.Frame, ttk.LabelFrame)
            pass

        for child in widget.winfo_children():
            self._set_state_recursive(child, state)

    def toggle_validate_only(self):
        """Gray out the output file row when validate-only mode is active."""
        if self.validate_only_var.get():
            self._set_state_recursive(self.output_row_frame, 'disabled')
        else:
            self._set_state_recursive(self.output_row_frame, 'normal')

    def browse_input(self):
        path = filedialog.askopenfilename(filetypes=[("FCIF files", "*.fcif"), ("All files", "*.*")])
        if path:
            self.input_path_var.set(str(Path(path)))

    def browse_output(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".fc2",
            filetypes=[("FC2 Campaign", "*.fc2"), ("All files", "*.*")]
        )
        if path:
            self.output_path_var.set(str(Path(path)))

    def start_conversion(self):
        if self.is_converting:
            return

        input_path = self.input_path_var.get()
        if not input_path or not Path(input_path).is_file():
            messagebox.showerror("Input", "Select an existing FCIF file.", parent=self.root)
            return

        output_path = self.output_path_var.get().strip() or None
        validate_only = self.validate_only_var.get()
        self.start_worker(self.run_conversion_task, Path(input_path), output_path, validate_only)

    def run_conversion_task(self, input_path, output_path, validate_only):
        with self.conversion_runner(fcif_logger, _is_success):
            fcif_logger.info("Processing campaign. %s", input_path)
            if not process_campaign(input_path, output_file=output_path, validate_only=validate_only):
                fcif_logger.error("Conversion failed.")


if __name__ == "__main__":
    root = tk.Tk()
    app = ConverterGUI(root)
    root.mainloop()
