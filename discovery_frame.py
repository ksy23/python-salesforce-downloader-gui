"""
Discovery frame for file discovery progress and review before download.
"""

import customtkinter as ctk
from typing import Optional, Callable, List, Dict, Any
import threading
from datetime import datetime

from services.salesforce_client import SalesforceClient, FileMetadata, DiscoveryProgress, DiscoveryStage
from services.query_builder import QueryBuilder, QueryConfig, DownloadMode
from utils.helpers import format_file_size, truncate_string
from utils.logger import get_logger

logger = get_logger(__name__)


class DiscoveryFrame(ctk.CTkFrame):
    """
    Frame for discovering files with progress indication.
    
    Shows:
    - Progress bar during discovery
    - Status messages for each phase
    - File list preview after discovery
    - Start download / Cancel buttons
    """
    
    def __init__(
        self,
        parent,
        sf_client: SalesforceClient,
        query_builder: QueryBuilder,
        config: QueryConfig,
        parsed_records: Optional[Dict[str, List[str]]] = None,
        on_start_download: Optional[Callable[[List[FileMetadata]], None]] = None,
        on_cancel: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        
        self.sf_client = sf_client
        self.query_builder = query_builder
        self.config = config
        self.parsed_records = parsed_records or {}
        self._on_start_download = on_start_download
        self._on_cancel = on_cancel
        
        self._discovered_files: List[FileMetadata] = []
        self._discovery_thread: Optional[threading.Thread] = None
        self._cancel_requested = False
        self._discovery_complete = False
        self._total_files_found = 0
        self._cv_files_found = 0
        self._att_files_found = 0
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the discovery UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        
        # Header
        self._header = ctk.CTkLabel(
            self,
            text="Discovering Files",
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        self._header.grid(row=0, column=0, padx=20, pady=(30, 10))
        
        # Progress section
        self._progress_frame = ctk.CTkFrame(self)
        self._progress_frame.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self._progress_frame.grid_columnconfigure(0, weight=1)
        
        # Current stage label
        self._stage_label = ctk.CTkLabel(
            self._progress_frame,
            text="Initializing...",
            font=ctk.CTkFont(size=16, weight="bold"),
        )
        self._stage_label.grid(row=0, column=0, padx=15, pady=(15, 5), sticky="w")
        
        # Stage description
        self._stage_desc_label = ctk.CTkLabel(
            self._progress_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._stage_desc_label.grid(row=1, column=0, padx=15, pady=(0, 10), sticky="w")
        
        # Overall progress bar
        self._progress_bar = ctk.CTkProgressBar(self._progress_frame, height=20)
        self._progress_bar.grid(row=2, column=0, padx=15, sticky="ew")
        self._progress_bar.set(0)
        
        # Progress details frame
        self._progress_details = ctk.CTkFrame(self._progress_frame, fg_color="transparent")
        self._progress_details.grid(row=3, column=0, padx=15, pady=10, sticky="ew")
        self._progress_details.grid_columnconfigure((0, 1, 2), weight=1)
        
        # Batch progress label
        self._batch_label = ctk.CTkLabel(
            self._progress_details,
            text="Batch: -/-",
            font=ctk.CTkFont(size=12),
        )
        self._batch_label.grid(row=0, column=0, sticky="w")
        
        # Items found label
        self._items_label = ctk.CTkLabel(
            self._progress_details,
            text="Items found: 0",
            font=ctk.CTkFont(size=12),
        )
        self._items_label.grid(row=0, column=1, sticky="w")
        
        # Total files label
        self._total_label = ctk.CTkLabel(
            self._progress_details,
            text="Total files: 0",
            font=ctk.CTkFont(size=12),
            text_color="green",
        )
        self._total_label.grid(row=0, column=2, sticky="e")
        
        # Stage progress indicators
        self._stages_frame = ctk.CTkFrame(self._progress_frame, fg_color="transparent")
        self._stages_frame.grid(row=4, column=0, padx=15, pady=(5, 15), sticky="ew")
        
        # Create stage indicators
        self._stage_indicators = {}
        stages = [
            ("cv_links", "📎 ContentDocumentLinks"),
            ("cv_versions", "📄 ContentVersions"),
            ("attachments", "📁 Attachments"),
            ("names", "🏷️ Record Names"),
        ]
        
        for i, (key, label) in enumerate(stages):
            frame = ctk.CTkFrame(self._stages_frame, fg_color="transparent")
            frame.grid(row=0, column=i, padx=10, sticky="w")
            
            indicator = ctk.CTkLabel(frame, text="○", font=ctk.CTkFont(size=14), text_color="gray")
            indicator.grid(row=0, column=0, padx=(0, 5))
            
            text = ctk.CTkLabel(frame, text=label, font=ctk.CTkFont(size=11), text_color="gray")
            text.grid(row=0, column=1)
            
            self._stage_indicators[key] = {"indicator": indicator, "text": text, "status": "pending"}
        
        # File list section (hidden initially)
        self._list_frame = ctk.CTkFrame(self)
        self._list_frame.grid(row=2, column=0, padx=20, pady=10, sticky="nsew")
        self._list_frame.grid_columnconfigure(0, weight=1)
        self._list_frame.grid_rowconfigure(1, weight=1)
        self._list_frame.grid_remove()  # Hidden initially
        
        # Summary label
        self._summary_label = ctk.CTkLabel(
            self._list_frame,
            text="",
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._summary_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        
        # Scrollable file list
        self._file_list = ctk.CTkScrollableFrame(self._list_frame, height=300)
        self._file_list.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        self._file_list.grid_columnconfigure(0, weight=1)
        
        # Button frame
        self._button_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._button_frame.grid(row=3, column=0, padx=20, pady=20, sticky="ew")
        self._button_frame.grid_columnconfigure(0, weight=1)
        
        # Cancel button (shown during discovery)
        self._cancel_btn = ctk.CTkButton(
            self._button_frame,
            text="Cancel",
            command=self._on_cancel_click,
            width=120,
            fg_color="transparent",
            border_width=1,
        )
        self._cancel_btn.grid(row=0, column=1, padx=10)
        
        # Start download button (hidden initially)
        self._start_btn = ctk.CTkButton(
            self._button_frame,
            text="Start Download",
            command=self._on_start_click,
            width=150,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._start_btn.grid(row=0, column=2, padx=10)
        self._start_btn.grid_remove()  # Hidden initially
        
        # Back button (hidden initially)
        self._back_btn = ctk.CTkButton(
            self._button_frame,
            text="← Back",
            command=self._on_cancel_click,
            width=100,
            fg_color="transparent",
            border_width=1,
        )
        self._back_btn.grid(row=0, column=0, sticky="w")
        self._back_btn.grid_remove()  # Hidden initially
    
    def start_discovery(self):
        """Start the file discovery process in a background thread."""
        logger.info("Starting file discovery")
        self._cancel_requested = False
        self._discovery_complete = False
        
        # Start progress animation
        self._animate_progress()
        
        # Start discovery in background thread
        self._discovery_thread = threading.Thread(target=self._discover_files, daemon=True)
        self._discovery_thread.start()
    
    def _animate_progress(self):
        """Animate the progress bar during discovery."""
        if self._discovery_complete or self._cancel_requested:
            return
        
        # Simple animation - increment and wrap
        current = self._progress_bar.get()
        new_val = (current + 0.02) % 1.0
        self._progress_bar.set(new_val)
        
        # Schedule next animation frame
        self.after(50, self._animate_progress)
    
    def _discover_files(self):
        """Discover files based on configuration (runs in background thread)."""
        try:
            files = []
            
            if self.config.mode == DownloadMode.CSV_IMPORT:
                files = self._discover_csv_files()
            else:
                files = self._discover_query_files()
            
            if self._cancel_requested:
                self.after(0, lambda: self._on_discovery_cancelled())
                return
            
            self._discovered_files = files
            self.after(0, lambda: self._on_discovery_complete(files))
            
        except Exception as e:
            logger.error(f"Discovery failed: {e}")
            self.after(0, lambda: self._on_discovery_error(str(e)))
    
    def _discover_csv_files(self) -> List[FileMetadata]:
        """Discover files for CSV import mode."""
        all_files = []
        total_objects = len(self.parsed_records)
        
        for idx, (obj_name, ids) in enumerate(self.parsed_records.items(), 1):
            if self._cancel_requested:
                return []
            
            self.after(0, lambda o=obj_name, i=idx, t=total_objects: 
                self._update_status(f"Processing {o}...", f"Object {i} of {t} ({len(ids)} records)"))
            
            if self.config.include_content_versions:
                cv_files = self.sf_client.get_content_versions_for_records(
                    ids, obj_name, progress_callback=self._on_discovery_progress
                )
                all_files.extend(cv_files)
                self._cv_files_found += len(cv_files)
                self._total_files_found = len(all_files)
                self.after(0, lambda n=len(cv_files): self._mark_stage_complete("cv_versions"))
                logger.info(f"Found {len(cv_files)} ContentVersion files for {obj_name}")
            
            if self._cancel_requested:
                return []
            
            if self.config.include_attachments:
                att_files = self.sf_client.get_attachments_for_records(
                    ids, obj_name, progress_callback=self._on_discovery_progress
                )
                all_files.extend(att_files)
                self._att_files_found += len(att_files)
                self._total_files_found = len(all_files)
                self.after(0, lambda n=len(att_files): self._mark_stage_complete("attachments"))
                logger.info(f"Found {len(att_files)} Attachment files for {obj_name}")
        
        return all_files
    
    def _discover_query_files(self) -> List[FileMetadata]:
        """Discover files for query-based modes."""
        all_files = []
        
        # Step 1: Execute query to get record IDs
        self.after(0, lambda: self._update_status("Querying records...", "Building and executing SOQL query"))
        
        # Report initial progress
        self._on_discovery_progress(DiscoveryProgress(
            stage=DiscoveryStage.QUERYING_RECORDS,
            stage_name="Querying records",
            message="Executing SOQL query to find records...",
        ))
        
        query = self.query_builder.build_record_query(self.config)
        records = self.sf_client.query(query)
        record_ids = self.query_builder.extract_ids_from_soql_result(records)
        
        if not record_ids:
            return []
        
        self.after(0, lambda n=len(record_ids): 
            self._update_status(f"Found {n} records", f"Processing {n} records for files..."))
        
        if self._cancel_requested:
            return []
        
        parent_object = self.config.object_name
        
        # Step 2: Get ContentVersion files
        if self.config.include_content_versions:
            cv_files = self.sf_client.get_content_versions_for_records(
                record_ids, parent_object, progress_callback=self._on_discovery_progress
            )
            all_files.extend(cv_files)
            self._cv_files_found = len(cv_files)
            self._total_files_found = len(all_files)
            
            # Mark ContentVersion stages complete
            self.after(0, lambda: self._mark_stage_complete("cv_links"))
            self.after(0, lambda: self._mark_stage_complete("cv_versions"))
            
            logger.info(f"Found {len(cv_files)} ContentVersion files")
            self.after(0, lambda n=len(cv_files), t=len(all_files): 
                self._update_totals(n, self._att_files_found, t))
        
        if self._cancel_requested:
            return []
        
        # Step 3: Get Attachment files
        if self.config.include_attachments:
            att_files = self.sf_client.get_attachments_for_records(
                record_ids, parent_object, progress_callback=self._on_discovery_progress
            )
            all_files.extend(att_files)
            self._att_files_found = len(att_files)
            self._total_files_found = len(all_files)
            
            # Mark Attachment stage complete
            self.after(0, lambda: self._mark_stage_complete("attachments"))
            
            logger.info(f"Found {len(att_files)} Attachment files")
            self.after(0, lambda n=self._cv_files_found, a=len(att_files), t=len(all_files): 
                self._update_totals(n, a, t))
        
        # Mark names complete
        self.after(0, lambda: self._mark_stage_complete("names"))
        
        return all_files
    
    def _update_totals(self, cv_count: int, att_count: int, total: int):
        """Update the total counts display."""
        self._total_label.configure(text=f"Total files: {total}")
        self._stage_desc_label.configure(
            text=f"{cv_count} ContentVersion, {att_count} Attachments"
        )
    
    def _update_status(self, message: str, detail: str = ""):
        """Update status message (must be called from main thread)."""
        self._stage_label.configure(text=message)
        if detail:
            self._stage_desc_label.configure(text=detail)
    
    def _update_detail(self, detail: str):
        """Update detail message (must be called from main thread)."""
        self._stage_desc_label.configure(text=detail)
    
    def _on_discovery_progress(self, progress: DiscoveryProgress):
        """Handle discovery progress callback (called from worker thread)."""
        # Schedule UI update on main thread
        self.after(0, lambda p=progress: self._update_discovery_progress_ui(p))
    
    def _update_discovery_progress_ui(self, progress: DiscoveryProgress):
        """Update discovery progress UI (must be called from main thread)."""
        # Update stage label
        self._stage_label.configure(text=progress.stage_name)
        self._stage_desc_label.configure(text=progress.message)
        
        # Update batch progress
        if progress.total_batches > 0:
            self._batch_label.configure(text=f"Batch: {progress.current_batch}/{progress.total_batches}")
            # Set progress bar to actual batch progress
            self._progress_bar.set(progress.batch_progress)
        
        # Update items found
        self._items_label.configure(text=f"Items found: {progress.items_found}")
        
        # Update total count
        total = progress.total_items_so_far if progress.total_items_so_far > 0 else self._total_files_found
        self._total_label.configure(text=f"Total files: {total}")
        
        # Update stage indicators
        self._update_stage_indicator(progress.stage)
    
    def _update_stage_indicator(self, stage: DiscoveryStage):
        """Update the stage indicator UI."""
        # Map stages to indicator keys
        stage_map = {
            DiscoveryStage.CONTENT_DOCUMENT_LINKS: "cv_links",
            DiscoveryStage.CONTENT_VERSIONS: "cv_versions",
            DiscoveryStage.ATTACHMENTS: "attachments",
            DiscoveryStage.RECORD_NAMES: "names",
        }
        
        current_key = stage_map.get(stage)
        
        # Update all indicators
        for key, widgets in self._stage_indicators.items():
            if key == current_key:
                # Current stage - show as active
                widgets["indicator"].configure(text="●", text_color="#3B8ED0")
                widgets["text"].configure(text_color="#3B8ED0")
                widgets["status"] = "active"
            elif widgets["status"] == "active":
                # Previously active - mark as complete
                widgets["indicator"].configure(text="✓", text_color="green")
                widgets["text"].configure(text_color="green")
                widgets["status"] = "complete"
    
    def _mark_stage_complete(self, stage_key: str):
        """Mark a stage as complete."""
        if stage_key in self._stage_indicators:
            widgets = self._stage_indicators[stage_key]
            widgets["indicator"].configure(text="✓", text_color="green")
            widgets["text"].configure(text_color="green")
            widgets["status"] = "complete"
    
    def _on_discovery_complete(self, files: List[FileMetadata]):
        """Handle discovery completion."""
        logger.info(f"Discovery complete: found {len(files)} files")
        self._discovery_complete = True
        
        # Update progress bar to full
        self._progress_bar.set(1.0)
        
        # Mark all stages complete
        for key in self._stage_indicators:
            self._mark_stage_complete(key)
        
        if not files:
            self._stage_label.configure(text="No files found")
            self._stage_desc_label.configure(text="No files match the selected criteria")
            self._batch_label.configure(text="")
            self._items_label.configure(text="")
            self._total_label.configure(text="")
            self._cancel_btn.configure(text="Back")
            self._back_btn.grid()
            return
        
        # Calculate totals
        total_size = sum(f.content_size for f in files)
        cv_count = sum(1 for f in files if f.file_type == 'ContentVersion')
        att_count = sum(1 for f in files if f.file_type == 'Attachment')
        
        # Update status header
        self._header.configure(text="Discovery Complete ✓")
        self._stage_label.configure(text="Ready to Download", text_color="green")
        self._stage_desc_label.configure(
            text=f"Found {len(files)} files ({format_file_size(total_size)})"
        )
        
        # Update totals
        self._batch_label.configure(text=f"📄 {cv_count} ContentVersions")
        self._items_label.configure(text=f"📁 {att_count} Attachments")
        self._total_label.configure(text=f"Total: {format_file_size(total_size)}")
        
        # Show file list
        self._populate_file_list(files)
        self._list_frame.grid()
        
        # Update buttons
        self._cancel_btn.grid_remove()
        self._back_btn.grid()
        self._start_btn.grid()
        self._start_btn.configure(text=f"Download {len(files)} Files")
    
    def _on_discovery_error(self, error: str):
        """Handle discovery error."""
        logger.error(f"Discovery error: {error}")
        self._discovery_complete = True
        
        self._progress_bar.set(0)
        self._header.configure(text="Discovery Failed", text_color="red")
        self._stage_label.configure(text="Error", text_color="red")
        self._stage_desc_label.configure(text=error[:150])
        self._batch_label.configure(text="")
        self._items_label.configure(text="")
        self._total_label.configure(text="")
        
        self._cancel_btn.configure(text="Back")
    
    def _on_discovery_cancelled(self):
        """Handle discovery cancellation."""
        logger.info("Discovery cancelled by user")
        self._discovery_complete = True
        
        self._header.configure(text="Discovery Cancelled")
        self._stage_label.configure(text="Cancelled by user")
        self._stage_desc_label.configure(text="")
        
        if self._on_cancel:
            self._on_cancel()
    
    def _populate_file_list(self, files: List[FileMetadata]):
        """Populate the file list with discovered files."""
        # Clear existing items
        for widget in self._file_list.winfo_children():
            widget.destroy()
        
        # Group by parent object
        by_parent: Dict[str, List[FileMetadata]] = {}
        for f in files:
            key = f.parent_object or "Unknown"
            if key not in by_parent:
                by_parent[key] = []
            by_parent[key].append(f)
        
        # Summary
        self._summary_label.configure(
            text=f"Files to download ({len(files)} total):"
        )
        
        row = 0
        for parent_obj, parent_files in sorted(by_parent.items()):
            # Parent header
            parent_size = sum(f.content_size for f in parent_files)
            header = ctk.CTkLabel(
                self._file_list,
                text=f"📁 {parent_obj} ({len(parent_files)} files, {format_file_size(parent_size)})",
                font=ctk.CTkFont(size=13, weight="bold"),
                anchor="w",
            )
            header.grid(row=row, column=0, padx=5, pady=(10, 5), sticky="w")
            row += 1
            
            # Show first 10 files per parent
            display_files = parent_files[:10]
            for f in display_files:
                file_item = self._create_file_item(f)
                file_item.grid(row=row, column=0, padx=20, pady=2, sticky="ew")
                row += 1
            
            # Show "and X more" if truncated
            if len(parent_files) > 10:
                more_label = ctk.CTkLabel(
                    self._file_list,
                    text=f"    ... and {len(parent_files) - 10} more files",
                    font=ctk.CTkFont(size=11),
                    text_color="gray",
                    anchor="w",
                )
                more_label.grid(row=row, column=0, padx=20, pady=2, sticky="w")
                row += 1
    
    def _create_file_item(self, file: FileMetadata) -> ctk.CTkFrame:
        """Create a file item widget."""
        frame = ctk.CTkFrame(self._file_list, fg_color="transparent", height=30)
        frame.grid_columnconfigure(1, weight=1)
        
        # File type icon
        icon = "📄" if file.file_type == 'ContentVersion' else "📎"
        icon_label = ctk.CTkLabel(frame, text=icon, font=ctk.CTkFont(size=12), width=25)
        icon_label.grid(row=0, column=0, padx=(0, 5))
        
        # Filename
        filename = truncate_string(file.full_filename, 45)
        name_label = ctk.CTkLabel(
            frame, 
            text=filename, 
            font=ctk.CTkFont(size=12),
            anchor="w",
        )
        name_label.grid(row=0, column=1, sticky="w")
        
        # Size
        size_label = ctk.CTkLabel(
            frame,
            text=format_file_size(file.content_size),
            font=ctk.CTkFont(size=11),
            text_color="gray",
            width=80,
        )
        size_label.grid(row=0, column=2, padx=10)
        
        return frame
    
    def _on_cancel_click(self):
        """Handle cancel/back button click."""
        if not self._discovery_complete:
            self._cancel_requested = True
            self._cancel_btn.configure(state="disabled", text="Cancelling...")
        else:
            if self._on_cancel:
                self._on_cancel()
    
    def _on_start_click(self):
        """Handle start download button click."""
        if self._discovered_files and self._on_start_download:
            self._on_start_download(self._discovered_files)

