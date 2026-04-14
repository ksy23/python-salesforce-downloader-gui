"""
Progress tracking UI for file downloads.
"""

import customtkinter as ctk
from typing import Optional, Callable, List
from datetime import datetime

from services.download_manager import DownloadManager, DownloadProgress, DownloadTask, DownloadStatus
from services.salesforce_client import FileMetadata
from utils.helpers import format_file_size, truncate_string


class FileListItem(ctk.CTkFrame):
    """Individual file item in the download list."""
    
    def __init__(self, parent, task: DownloadTask, **kwargs):
        super().__init__(parent, height=40, **kwargs)
        
        self.task = task
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the file item UI."""
        self.grid_columnconfigure(1, weight=1)
        
        # Status indicator
        self._status_indicator = ctk.CTkLabel(
            self,
            text="●",
            font=ctk.CTkFont(size=12),
            text_color="gray",
            width=20,
        )
        self._status_indicator.grid(row=0, column=0, padx=(10, 5), pady=5)
        
        # Filename
        filename = truncate_string(self.task.file_metadata.full_filename, 50)
        self._filename_label = ctk.CTkLabel(
            self,
            text=filename,
            font=ctk.CTkFont(size=12),
            anchor="w",
        )
        self._filename_label.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        # Size
        size_str = format_file_size(self.task.file_metadata.content_size)
        self._size_label = ctk.CTkLabel(
            self,
            text=size_str,
            font=ctk.CTkFont(size=11),
            text_color="gray",
            width=80,
        )
        self._size_label.grid(row=0, column=2, padx=5, pady=5)
        
        # Progress
        self._progress = ctk.CTkProgressBar(self, width=100, height=10)
        self._progress.grid(row=0, column=3, padx=5, pady=5)
        self._progress.set(0)
        
        # Status text
        self._status_label = ctk.CTkLabel(
            self,
            text="Pending",
            font=ctk.CTkFont(size=11),
            width=80,
        )
        self._status_label.grid(row=0, column=4, padx=(5, 10), pady=5)
    
    def update_status(self, task: DownloadTask):
        """Update the display based on task status."""
        self.task = task
        
        # Update progress
        self._progress.set(task.progress)
        
        # Update status indicator and text
        if task.status == DownloadStatus.PENDING:
            self._status_indicator.configure(text_color="gray")
            self._status_label.configure(text="Pending", text_color="gray")
        elif task.status == DownloadStatus.IN_PROGRESS:
            self._status_indicator.configure(text_color="blue")
            self._status_label.configure(text="Downloading...", text_color="blue")
        elif task.status == DownloadStatus.COMPLETED:
            self._status_indicator.configure(text_color="green")
            self._status_label.configure(text="Complete", text_color="green")
        elif task.status == DownloadStatus.FAILED:
            self._status_indicator.configure(text_color="red")
            self._status_label.configure(text="Failed", text_color="red")
        elif task.status == DownloadStatus.CANCELLED:
            self._status_indicator.configure(text_color="orange")
            self._status_label.configure(text="Cancelled", text_color="orange")


class ProgressFrame(ctk.CTkFrame):
    """
    Progress tracking frame for downloads.
    
    Features:
    - Overall progress bar
    - File list with individual progress (virtualized for large lists)
    - Cancel/Pause/Resume buttons
    - Statistics display
    """
    
    # Max items to render in file list for performance
    MAX_VISIBLE_ITEMS = 100
    # Throttle UI updates (milliseconds)
    UPDATE_THROTTLE_MS = 250
    
    def __init__(
        self,
        parent,
        download_manager: DownloadManager,
        on_complete: Optional[Callable[[], None]] = None,
        on_back: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        """
        Initialize the progress frame.
        
        Args:
            parent: Parent widget
            download_manager: DownloadManager instance
            on_complete: Callback when downloads complete
            on_back: Callback to go back to main view
        """
        super().__init__(parent, **kwargs)
        
        self.download_manager = download_manager
        self._on_complete = on_complete
        self._on_back = on_back
        
        self._file_items: dict = {}
        self._files: List[FileMetadata] = []
        self._pending_update = False
        self._last_update_time = 0
        self._update_scheduled = False
        
        # Set up callbacks
        self.download_manager.set_callbacks(
            on_progress=self._on_progress_update,
            on_file_complete=self._on_file_complete,
            on_file_error=self._on_file_error,
            on_complete=self._on_download_complete,
        )
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the progress UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        
        # Header
        self._header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self._header_frame.grid_columnconfigure(1, weight=1)
        
        self._title_label = ctk.CTkLabel(
            self._header_frame,
            text="Download Progress",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self._title_label.grid(row=0, column=0, sticky="w")
        
        # Overall progress section
        self._progress_section = ctk.CTkFrame(self, fg_color="transparent")
        self._progress_section.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self._progress_section.grid_columnconfigure(0, weight=1)
        
        # Progress bar
        self._overall_progress = ctk.CTkProgressBar(self._progress_section, height=20)
        self._overall_progress.grid(row=0, column=0, sticky="ew", pady=5)
        self._overall_progress.set(0)
        
        # Stats row
        self._stats_frame = ctk.CTkFrame(self._progress_section, fg_color="transparent")
        self._stats_frame.grid(row=1, column=0, sticky="ew", pady=5)
        self._stats_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)
        
        self._files_label = ctk.CTkLabel(
            self._stats_frame,
            text="Files: 0/0",
            font=ctk.CTkFont(size=12),
        )
        self._files_label.grid(row=0, column=0, sticky="w")
        
        self._size_label = ctk.CTkLabel(
            self._stats_frame,
            text="Size: 0 B / 0 B",
            font=ctk.CTkFont(size=12),
        )
        self._size_label.grid(row=0, column=1, sticky="w")
        
        self._failed_label = ctk.CTkLabel(
            self._stats_frame,
            text="Failed: 0",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._failed_label.grid(row=0, column=2, sticky="w")
        
        self._current_label = ctk.CTkLabel(
            self._stats_frame,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._current_label.grid(row=0, column=3, sticky="e")
        
        # Control buttons
        self._control_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._control_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        self._pause_btn = ctk.CTkButton(
            self._control_frame,
            text="Pause",
            command=self._toggle_pause,
            width=100,
        )
        self._pause_btn.grid(row=0, column=0, padx=(0, 10))
        
        self._cancel_btn = ctk.CTkButton(
            self._control_frame,
            text="Cancel",
            command=self._cancel_downloads,
            width=100,
            fg_color="red",
            hover_color="darkred",
        )
        self._cancel_btn.grid(row=0, column=1, padx=10)
        
        self._retry_btn = ctk.CTkButton(
            self._control_frame,
            text="Retry Failed",
            command=self._retry_failed,
            width=100,
            state="disabled",
        )
        self._retry_btn.grid(row=0, column=2, padx=10)
        
        # File list
        self._list_label = ctk.CTkLabel(
            self,
            text="Files:",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._list_label.grid(row=3, column=0, padx=20, pady=(10, 5), sticky="nw")
        
        self._file_list_frame = ctk.CTkScrollableFrame(self, height=300)
        self._file_list_frame.grid(row=4, column=0, padx=20, pady=(0, 10), sticky="nsew")
        self._file_list_frame.grid_columnconfigure(0, weight=1)
        
        # Back button (shown when complete)
        self._back_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._back_frame.grid(row=5, column=0, padx=20, pady=10, sticky="ew")
        
        self._back_btn = ctk.CTkButton(
            self._back_frame,
            text="Back to Main",
            command=self._on_back_click,
            width=120,
            state="disabled",
        )
        self._back_btn.grid(row=0, column=0)
        
        self._status_label = ctk.CTkLabel(
            self._back_frame,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=1, padx=20, sticky="w")
    
    def set_files(self, files: List[FileMetadata]):
        """Set the files to download and populate the list."""
        self._files = files
        
        # Clear existing items
        for widget in self._file_list_frame.winfo_children():
            widget.destroy()
        self._file_items.clear()
        
        # Update header
        self._list_label.configure(text=f"Files ({len(files)}):")
        
        # For large file lists, only show a subset to avoid UI freeze
        # We'll create items lazily or show a summary
        display_count = min(len(files), self.MAX_VISIBLE_ITEMS)
        
        if len(files) > self.MAX_VISIBLE_ITEMS:
            # Show info message about large list
            info_label = ctk.CTkLabel(
                self._file_list_frame,
                text=f"Showing first {display_count} of {len(files)} files. Progress tracked for all.",
                font=ctk.CTkFont(size=11),
                text_color="gray",
            )
            info_label.grid(row=0, column=0, sticky="w", pady=(0, 10))
            row_offset = 1
        else:
            row_offset = 0
        
        # Only create widgets for visible items
        for i, file in enumerate(files[:display_count]):
            task = DownloadTask(file_metadata=file)
            item = FileListItem(self._file_list_frame, task)
            item.grid(row=i + row_offset, column=0, sticky="ew", pady=2)
            self._file_items[file.file_id] = item
        
        # Reset progress
        self._overall_progress.set(0)
        total_size = sum(f.content_size for f in files)
        self._files_label.configure(text=f"Files: 0/{len(files)}")
        self._size_label.configure(text=f"Size: 0 B / {format_file_size(total_size)}")
        self._failed_label.configure(text="Failed: 0", text_color="gray")
        
        # Reset buttons
        self._pause_btn.configure(state="normal", text="Pause")
        self._cancel_btn.configure(state="normal")
        self._retry_btn.configure(state="disabled")
        self._back_btn.configure(state="disabled")
        self._status_label.configure(text="")
    
    def start_downloads(self):
        """Start the download process."""
        self.download_manager.start_downloads(self._files)
    
    def _on_progress_update(self, progress: DownloadProgress):
        """Handle progress update callback with throttling."""
        import time
        current_time = int(time.time() * 1000)
        
        # Throttle updates to avoid overwhelming the UI
        if current_time - self._last_update_time < self.UPDATE_THROTTLE_MS:
            # Schedule a delayed update if not already scheduled
            if not self._update_scheduled:
                self._update_scheduled = True
                self.after(self.UPDATE_THROTTLE_MS, lambda: self._delayed_progress_update())
            return
        
        self._last_update_time = current_time
        self._update_scheduled = False
        
        # Update UI from main thread
        self.after(0, lambda p=progress: self._update_progress_ui(p))
    
    def _delayed_progress_update(self):
        """Handle delayed progress update after throttle period."""
        self._update_scheduled = False
        progress = self.download_manager.get_progress()
        self._update_progress_ui(progress)
    
    def _update_progress_ui(self, progress: DownloadProgress):
        """Update progress UI elements."""
        # Overall progress
        self._overall_progress.set(progress.overall_progress)
        
        # Stats
        completed = progress.completed_files
        total = progress.total_files
        self._files_label.configure(text=f"Files: {completed}/{total}")
        
        downloaded = format_file_size(progress.bytes_downloaded)
        total_size = format_file_size(progress.total_bytes)
        self._size_label.configure(text=f"Size: {downloaded} / {total_size}")
        
        if progress.failed_files > 0:
            self._failed_label.configure(
                text=f"Failed: {progress.failed_files}",
                text_color="red"
            )
        
        if progress.current_file:
            self._current_label.configure(
                text=f"Current: {truncate_string(progress.current_file, 40)}"
            )
        else:
            self._current_label.configure(text="")
        
        # Update pause button text
        if progress.is_paused:
            self._pause_btn.configure(text="Resume")
        else:
            self._pause_btn.configure(text="Pause")
        
        # Only update file items that are in our visible set (for performance)
        # Get tasks dict directly to avoid iterating all tasks
        tasks_dict = self.download_manager._tasks
        for file_id, item in self._file_items.items():
            if file_id in tasks_dict:
                item.update_status(tasks_dict[file_id])
    
    def _on_file_complete(self, task: DownloadTask):
        """Handle file completion callback."""
        self.after(0, lambda: self._update_file_item(task))
    
    def _on_file_error(self, task: DownloadTask):
        """Handle file error callback."""
        self.after(0, lambda: self._update_file_item(task))
    
    def _update_file_item(self, task: DownloadTask):
        """Update a single file item."""
        if task.file_metadata.file_id in self._file_items:
            self._file_items[task.file_metadata.file_id].update_status(task)
    
    def _on_download_complete(self, progress: DownloadProgress):
        """Handle download completion callback."""
        self.after(0, lambda: self._handle_complete(progress))
    
    def _handle_complete(self, progress: DownloadProgress):
        """Handle completion in main thread."""
        self._pause_btn.configure(state="disabled")
        self._cancel_btn.configure(state="disabled")
        self._back_btn.configure(state="normal")
        
        # Show retry button if there are failures
        if progress.failed_files > 0:
            self._retry_btn.configure(state="normal")
            self._status_label.configure(
                text=f"Completed with {progress.failed_files} failure(s)",
                text_color="orange"
            )
        elif progress.is_cancelled:
            self._status_label.configure(
                text="Download cancelled",
                text_color="orange"
            )
        else:
            self._status_label.configure(
                text=f"All {progress.completed_files} file(s) downloaded successfully!",
                text_color="green"
            )
        
        if self._on_complete:
            self._on_complete()
    
    def _toggle_pause(self):
        """Toggle pause/resume."""
        progress = self.download_manager.get_progress()
        
        if progress.is_paused:
            self.download_manager.resume()
            self._pause_btn.configure(text="Pause")
        else:
            self.download_manager.pause()
            self._pause_btn.configure(text="Resume")
    
    def _cancel_downloads(self):
        """Cancel all downloads."""
        self.download_manager.cancel()
        self._pause_btn.configure(state="disabled")
        self._cancel_btn.configure(state="disabled")
    
    def _retry_failed(self):
        """Retry failed downloads."""
        count = self.download_manager.retry_failed()
        
        if count > 0:
            self._retry_btn.configure(state="disabled")
            self._pause_btn.configure(state="normal")
            self._cancel_btn.configure(state="normal")
            self._status_label.configure(text=f"Retrying {count} file(s)...", text_color="blue")
    
    def _on_back_click(self):
        """Handle back button click."""
        if self._on_back:
            self._on_back()

