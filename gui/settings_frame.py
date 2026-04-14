"""
Settings panel for folder structure, threading, API version, and logging configuration.
"""

import customtkinter as ctk
from tkinter import filedialog
from typing import Optional, Callable, Dict, Any
import os

from config.settings import (
    DEFAULT_DOWNLOAD_FOLDER,
    DEFAULT_FOLDER_PATTERN,
    DEFAULT_THREAD_COUNT,
    MIN_THREAD_COUNT,
    MAX_THREAD_COUNT,
    FOLDER_PRESETS,
    FOLDER_TOKENS,
    SF_API_VERSION,
    SF_API_VERSIONS,
    LOG_LEVELS,
    DEFAULT_LOG_LEVEL,
    QUERY_BATCH_SIZE,
    LOG_FILE,
)
from services.file_organizer import FileOrganizer
from utils.logger import AppLogger


class SettingsFrame(ctk.CTkToplevel):
    """
    Settings window for configuring download options.
    
    Features:
    - Download folder selection
    - Folder structure pattern configuration
    - Thread count adjustment
    - Query batch size adjustment
    - API version selection
    - Logging configuration
    """
    
    def __init__(
        self,
        parent,
        file_organizer: FileOrganizer,
        current_thread_count: int = DEFAULT_THREAD_COUNT,
        current_api_version: str = SF_API_VERSION,
        current_batch_size: int = QUERY_BATCH_SIZE,
        on_save: Optional[Callable[[Dict[str, Any]], None]] = None,
        **kwargs
    ):
        """
        Initialize the settings frame.
        
        Args:
            parent: Parent widget
            file_organizer: FileOrganizer instance to configure
            current_thread_count: Current thread count setting
            current_api_version: Current Salesforce API version
            current_batch_size: Current query batch size
            on_save: Callback when settings are saved (dict with all settings)
        """
        super().__init__(parent, **kwargs)
        
        self.file_organizer = file_organizer
        self._current_thread_count = current_thread_count
        self._current_api_version = current_api_version
        self._current_batch_size = current_batch_size
        self._on_save = on_save
        self._app_logger = AppLogger()
        
        self.title("Settings")
        self.geometry("650x850")
        self.resizable(False, False)
        
        # Make modal
        self.transient(parent)
        self.grab_set()
        
        self._setup_ui()
        
        # Center on parent
        self.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_y() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{x}+{y}")
    
    def _setup_ui(self):
        """Set up the settings UI."""
        # Create scrollable frame for settings
        self._scrollable = ctk.CTkScrollableFrame(self)
        self._scrollable.pack(fill="both", expand=True, padx=10, pady=10)
        self._scrollable.grid_columnconfigure(0, weight=1)
        
        row = 0
        
        # ===== Download Folder Section =====
        self._folder_section = ctk.CTkFrame(self._scrollable)
        self._folder_section.grid(row=row, column=0, padx=10, pady=(10, 5), sticky="ew")
        self._folder_section.grid_columnconfigure(1, weight=1)
        row += 1
        
        self._folder_title = ctk.CTkLabel(
            self._folder_section,
            text="Download Location",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._folder_title.grid(row=0, column=0, columnspan=3, padx=15, pady=(15, 10), sticky="w")
        
        self._folder_label = ctk.CTkLabel(
            self._folder_section,
            text="Folder:",
            font=ctk.CTkFont(size=13),
        )
        self._folder_label.grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        
        self._folder_entry = ctk.CTkEntry(self._folder_section, width=350)
        self._folder_entry.grid(row=1, column=1, padx=5, pady=10, sticky="ew")
        self._folder_entry.insert(0, self.file_organizer.base_folder)
        
        self._browse_btn = ctk.CTkButton(
            self._folder_section,
            text="Browse",
            command=self._browse_folder,
            width=80,
        )
        self._browse_btn.grid(row=1, column=2, padx=(5, 15), pady=10)
        
        # ===== Folder Structure Section =====
        self._structure_section = ctk.CTkFrame(self._scrollable)
        self._structure_section.grid(row=row, column=0, padx=10, pady=5, sticky="ew")
        self._structure_section.grid_columnconfigure(0, weight=1)
        row += 1
        
        self._structure_title = ctk.CTkLabel(
            self._structure_section,
            text="Folder Structure",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._structure_title.grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        
        # Preset dropdown
        self._preset_frame = ctk.CTkFrame(self._structure_section, fg_color="transparent")
        self._preset_frame.grid(row=1, column=0, padx=15, pady=5, sticky="ew")
        
        self._preset_label = ctk.CTkLabel(
            self._preset_frame,
            text="Preset:",
            font=ctk.CTkFont(size=13),
        )
        self._preset_label.grid(row=0, column=0, padx=(0, 10), sticky="w")
        
        preset_names = [f"{desc}" for _, desc in FOLDER_PRESETS]
        self._preset_var = ctk.StringVar(value="Custom")
        self._preset_dropdown = ctk.CTkOptionMenu(
            self._preset_frame,
            values=["Custom"] + preset_names,
            variable=self._preset_var,
            command=self._on_preset_change,
            width=250,
        )
        self._preset_dropdown.grid(row=0, column=1, sticky="w")
        
        # Custom pattern
        self._pattern_frame = ctk.CTkFrame(self._structure_section, fg_color="transparent")
        self._pattern_frame.grid(row=2, column=0, padx=15, pady=5, sticky="ew")
        self._pattern_frame.grid_columnconfigure(1, weight=1)
        
        self._pattern_label = ctk.CTkLabel(
            self._pattern_frame,
            text="Pattern:",
            font=ctk.CTkFont(size=13),
        )
        self._pattern_label.grid(row=0, column=0, padx=(0, 10), sticky="w")
        
        self._pattern_entry = ctk.CTkEntry(self._pattern_frame, width=350)
        self._pattern_entry.grid(row=0, column=1, sticky="ew")
        self._pattern_entry.insert(0, self.file_organizer.folder_pattern)
        self._pattern_entry.bind("<KeyRelease>", self._on_pattern_change)
        
        # Available tokens
        self._tokens_label = ctk.CTkLabel(
            self._structure_section,
            text="Available tokens:",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._tokens_label.grid(row=3, column=0, padx=15, pady=(10, 5), sticky="w")
        
        tokens_text = "  ".join(FOLDER_TOKENS.keys())
        self._tokens_list = ctk.CTkLabel(
            self._structure_section,
            text=tokens_text,
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._tokens_list.grid(row=4, column=0, padx=15, pady=(0, 5), sticky="w")
        
        # Preview
        self._preview_label = ctk.CTkLabel(
            self._structure_section,
            text="Preview: downloads/{Object}/{RecordName}/filename.pdf",
            font=ctk.CTkFont(size=11),
            text_color="lightblue",
        )
        self._preview_label.grid(row=5, column=0, padx=15, pady=(5, 15), sticky="w")
        
        # ===== Performance Section =====
        self._perf_section = ctk.CTkFrame(self._scrollable)
        self._perf_section.grid(row=row, column=0, padx=10, pady=5, sticky="ew")
        self._perf_section.grid_columnconfigure(1, weight=1)
        row += 1
        
        self._perf_title = ctk.CTkLabel(
            self._perf_section,
            text="Performance",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._perf_title.grid(row=0, column=0, columnspan=3, padx=15, pady=(15, 10), sticky="w")
        
        # Thread count
        self._thread_label = ctk.CTkLabel(
            self._perf_section,
            text="Concurrent Downloads:",
            font=ctk.CTkFont(size=13),
        )
        self._thread_label.grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        
        self._thread_slider = ctk.CTkSlider(
            self._perf_section,
            from_=MIN_THREAD_COUNT,
            to=MAX_THREAD_COUNT,
            number_of_steps=MAX_THREAD_COUNT - MIN_THREAD_COUNT,
            command=self._on_thread_change,
            width=200,
        )
        self._thread_slider.grid(row=1, column=1, padx=10, pady=10, sticky="w")
        self._thread_slider.set(self._current_thread_count)
        
        self._thread_value = ctk.CTkLabel(
            self._perf_section,
            text=str(self._current_thread_count),
            font=ctk.CTkFont(size=14, weight="bold"),
            width=30,
        )
        self._thread_value.grid(row=1, column=2, padx=(5, 15), pady=10)
        
        # Query batch size
        self._batch_label = ctk.CTkLabel(
            self._perf_section,
            text="Query Batch Size:",
            font=ctk.CTkFont(size=13),
        )
        self._batch_label.grid(row=2, column=0, padx=(15, 10), pady=10, sticky="w")
        
        self._batch_entry = ctk.CTkEntry(self._perf_section, width=100)
        self._batch_entry.grid(row=2, column=1, padx=10, pady=10, sticky="w")
        self._batch_entry.insert(0, str(self._current_batch_size))
        
        self._batch_hint = ctk.CTkLabel(
            self._perf_section,
            text="IDs per query (50-500, default 200). Lower if getting URI errors.",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._batch_hint.grid(row=3, column=0, columnspan=3, padx=15, pady=(0, 15), sticky="w")
        
        # ===== Salesforce API Section =====
        self._api_section = ctk.CTkFrame(self._scrollable)
        self._api_section.grid(row=row, column=0, padx=10, pady=5, sticky="ew")
        self._api_section.grid_columnconfigure(1, weight=1)
        row += 1
        
        self._api_title = ctk.CTkLabel(
            self._api_section,
            text="Salesforce API",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._api_title.grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")
        
        self._api_version_label = ctk.CTkLabel(
            self._api_section,
            text="API Version:",
            font=ctk.CTkFont(size=13),
        )
        self._api_version_label.grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        
        self._api_version_var = ctk.StringVar(value=self._current_api_version)
        self._api_version_dropdown = ctk.CTkOptionMenu(
            self._api_section,
            values=SF_API_VERSIONS,
            variable=self._api_version_var,
            width=150,
        )
        self._api_version_dropdown.grid(row=1, column=1, padx=5, pady=10, sticky="w")
        
        self._api_hint = ctk.CTkLabel(
            self._api_section,
            text="Use a version supported by your Salesforce org",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._api_hint.grid(row=2, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="w")
        
        # ===== Logging Section =====
        self._log_section = ctk.CTkFrame(self._scrollable)
        self._log_section.grid(row=row, column=0, padx=10, pady=5, sticky="ew")
        self._log_section.grid_columnconfigure(1, weight=1)
        row += 1
        
        self._log_title = ctk.CTkLabel(
            self._log_section,
            text="Debugging & Logging",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._log_title.grid(row=0, column=0, columnspan=3, padx=15, pady=(15, 10), sticky="w")
        
        # Log level
        self._log_level_label = ctk.CTkLabel(
            self._log_section,
            text="Log Level:",
            font=ctk.CTkFont(size=13),
        )
        self._log_level_label.grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        
        log_level_names = list(LOG_LEVELS.keys())
        self._log_level_var = ctk.StringVar(value=self._app_logger.get_log_level())
        self._log_level_dropdown = ctk.CTkOptionMenu(
            self._log_section,
            values=log_level_names,
            variable=self._log_level_var,
            command=self._on_log_level_change,
            width=150,
        )
        self._log_level_dropdown.grid(row=1, column=1, padx=5, pady=10, sticky="w")
        
        # Log level descriptions
        self._log_desc_frame = ctk.CTkFrame(self._log_section, fg_color="transparent")
        self._log_desc_frame.grid(row=2, column=0, columnspan=3, padx=15, pady=5, sticky="w")
        
        log_descriptions = [
            ("DEBUG", "Most verbose - shows all internal operations"),
            ("INFO", "Standard - shows progress and key events"),
            ("WARNING", "Shows warnings and errors only"),
            ("ERROR", "Shows errors only"),
            ("CRITICAL", "Shows critical failures only"),
        ]
        
        for i, (level, desc) in enumerate(log_descriptions):
            ctk.CTkLabel(
                self._log_desc_frame,
                text=f"• {level}: {desc}",
                font=ctk.CTkFont(size=10),
                text_color="gray",
            ).grid(row=i, column=0, sticky="w", pady=1)
        
        # File logging toggle
        self._file_log_var = ctk.BooleanVar(value=self._app_logger.is_file_logging_enabled())
        self._file_log_cb = ctk.CTkCheckBox(
            self._log_section,
            text="Enable file logging",
            variable=self._file_log_var,
            command=self._on_file_log_change,
        )
        self._file_log_cb.grid(row=3, column=0, padx=15, pady=(10, 5), sticky="w")
        
        # Log filename entry
        self._log_file_label = ctk.CTkLabel(
            self._log_section,
            text="Log File:",
            font=ctk.CTkFont(size=13),
        )
        self._log_file_label.grid(row=4, column=0, padx=(15, 10), pady=5, sticky="w")
        
        self._log_file_entry = ctk.CTkEntry(self._log_section, width=200)
        self._log_file_entry.grid(row=4, column=1, padx=5, pady=5, sticky="w")
        self._log_file_entry.insert(0, self._app_logger.get_log_file())
        
        self._log_file_hint = ctk.CTkLabel(
            self._log_section,
            text="Log file will be created in the download folder",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._log_file_hint.grid(row=5, column=0, columnspan=2, padx=15, pady=(0, 15), sticky="w")
        
        # ===== Buttons =====
        self._button_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._button_frame.pack(side="bottom", fill="x", padx=20, pady=15)
        
        self._cancel_btn = ctk.CTkButton(
            self._button_frame,
            text="Cancel",
            command=self.destroy,
            width=100,
            fg_color="transparent",
            border_width=1,
        )
        self._cancel_btn.pack(side="right", padx=10)
        
        self._save_btn = ctk.CTkButton(
            self._button_frame,
            text="Save Settings",
            command=self._save_settings,
            width=120,
        )
        self._save_btn.pack(side="right")
        
        # Initialize preview
        self._update_preview()
    
    def _browse_folder(self):
        """Open folder browser."""
        folder = filedialog.askdirectory(
            title="Select Download Folder",
            initialdir=self._folder_entry.get(),
        )
        
        if folder:
            self._folder_entry.delete(0, "end")
            self._folder_entry.insert(0, folder)
            self._update_preview()
    
    def _on_preset_change(self, selection: str):
        """Handle preset dropdown change."""
        if selection == "Custom":
            return
        
        # Find the pattern for this preset
        for pattern, desc in FOLDER_PRESETS:
            if desc == selection:
                self._pattern_entry.delete(0, "end")
                self._pattern_entry.insert(0, pattern)
                self._update_preview()
                break
    
    def _on_pattern_change(self, event=None):
        """Handle pattern entry change."""
        self._preset_var.set("Custom")
        self._update_preview()
    
    def _on_thread_change(self, value: float):
        """Handle thread slider change."""
        int_value = int(value)
        self._thread_value.configure(text=str(int_value))
        self._current_thread_count = int_value
    
    def _on_log_level_change(self, selection: str):
        """Handle log level change - apply immediately."""
        self._app_logger.set_log_level(selection)
    
    def _on_file_log_change(self):
        """Handle file logging toggle - apply immediately."""
        enabled = self._file_log_var.get()
        log_dir = self._folder_entry.get().strip() or "."
        log_file = self._log_file_entry.get().strip() or LOG_FILE
        self._app_logger.enable_file_logging(enabled, log_dir, log_file)
    
    def _update_preview(self):
        """Update the folder structure preview."""
        base = self._folder_entry.get()
        pattern = self._pattern_entry.get()
        
        # Replace tokens with example values
        preview = pattern
        preview = preview.replace("{Object}", "Account")
        preview = preview.replace("{RecordId}", "001xxx")
        preview = preview.replace("{RecordName}", "Acme Corp")
        preview = preview.replace("{Date}", "2026-02-03")
        preview = preview.replace("{ParentName}", "Parent Name")
        preview = preview.replace("{FileType}", "pdf")
        
        full_preview = os.path.join(os.path.basename(base), preview, "document.pdf")
        self._preview_label.configure(text=f"Preview: {full_preview}")
    
    def _save_settings(self):
        """Save settings and close."""
        base_folder = self._folder_entry.get().strip()
        pattern = self._pattern_entry.get().strip()
        threads = self._current_thread_count
        api_version = self._api_version_var.get()
        log_level = self._log_level_var.get()
        file_logging = self._file_log_var.get()
        log_file = self._log_file_entry.get().strip() or LOG_FILE
        
        # Parse and validate batch size
        try:
            batch_size = int(self._batch_entry.get().strip())
            batch_size = max(50, min(500, batch_size))  # Clamp between 50-500
        except ValueError:
            batch_size = QUERY_BATCH_SIZE
        
        # Validate
        if not base_folder:
            return
        
        if not pattern:
            pattern = DEFAULT_FOLDER_PATTERN
        
        # Validate pattern
        is_valid, error = self.file_organizer.validate_pattern(pattern)
        if not is_valid:
            return
        
        # Apply log file change
        if log_file != self._app_logger.get_log_file():
            self._app_logger.set_log_file(log_file)
        
        if self._on_save:
            self._on_save({
                "base_folder": base_folder,
                "folder_pattern": pattern,
                "thread_count": threads,
                "api_version": api_version,
                "log_level": log_level,
                "file_logging": file_logging,
                "log_file": log_file,
                "batch_size": batch_size,
            })
        
        self.destroy()
