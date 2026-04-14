"""
Main application window that orchestrates all GUI components.
"""

import customtkinter as ctk
from typing import Optional, List, Dict, Any

from config.settings import (
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_TITLE,
    DEFAULT_DOWNLOAD_FOLDER,
    DEFAULT_FOLDER_PATTERN,
    DEFAULT_THREAD_COUNT,
    SF_API_VERSION,
    QUERY_BATCH_SIZE,
)
from auth.oauth_handler import OAuthCredentials
from services.salesforce_client import SalesforceClient, FileMetadata
from services.file_organizer import FileOrganizer
from services.download_manager import DownloadManager
from services.query_builder import QueryBuilder, QueryConfig
from gui.login_frame import LoginFrame
from gui.main_frame import MainFrame
from gui.settings_frame import SettingsFrame
from gui.progress_frame import ProgressFrame
from gui.discovery_frame import DiscoveryFrame
from utils.logger import AppLogger, get_logger

# Initialize logging
logger = get_logger(__name__)


class App(ctk.CTk):
    """
    Main application window for Salesforce Document Downloader.
    
    Manages navigation between views:
    - Login view
    - Main view (with tabs for download modes)
    - Progress view (during downloads)
    """
    
    def __init__(self):
        super().__init__()
        
        logger.info("Initializing Salesforce Document Downloader")
        
        # Window configuration
        self.title(WINDOW_TITLE)
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(800, 600)
        
        # Center window on screen
        self.update_idletasks()
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width - WINDOW_WIDTH) // 2
        y = (screen_height - WINDOW_HEIGHT) // 2
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{x}+{y}")
        
        # Configure grid
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # State
        self._credentials: Optional[OAuthCredentials] = None
        self._sf_client: Optional[SalesforceClient] = None
        self._file_organizer = FileOrganizer(
            base_folder=DEFAULT_DOWNLOAD_FOLDER,
            folder_pattern=DEFAULT_FOLDER_PATTERN,
        )
        self._download_manager: Optional[DownloadManager] = None
        self._thread_count = DEFAULT_THREAD_COUNT
        self._api_version = SF_API_VERSION
        self._batch_size = QUERY_BATCH_SIZE
        self._app_logger = AppLogger()
        
        # Views
        self._login_frame: Optional[LoginFrame] = None
        self._main_frame: Optional[MainFrame] = None
        self._discovery_frame: Optional[DiscoveryFrame] = None
        self._progress_frame: Optional[ProgressFrame] = None
        
        # Query builder for discovery
        self._query_builder = QueryBuilder()
        
        # Current files to download
        self._pending_files: List[FileMetadata] = []
        
        # Create menu bar
        self._create_menu()
        
        # Show login view
        self._show_login_view()
        
        logger.info("Application initialized successfully")
    
    def _create_menu(self):
        """Create the application menu bar."""
        # On macOS, menus appear in the system menu bar
        # On Windows/Linux, they appear in the window
        pass  # Using buttons in frames instead for cross-platform consistency
    
    def _show_login_view(self):
        """Show the login view."""
        logger.debug("Showing login view")
        
        # Hide other frames
        self._hide_all_frames()
        
        # Create login frame if needed
        if self._login_frame is None:
            self._login_frame = LoginFrame(
                self,
                on_login_success=self._on_login_success,
                on_settings=self._show_settings,
            )
        
        self._login_frame.grid(row=0, column=0, sticky="nsew")
    
    def _show_main_view(self):
        """Show the main view."""
        logger.debug("Showing main view")
        
        # Hide other frames
        self._hide_all_frames()
        
        # Create main frame with shared SF client
        self._main_frame = MainFrame(
            self,
            credentials=self._credentials,
            sf_client=self._sf_client,
            on_fetch_files=self._on_fetch_files,
            on_logout=self._on_logout,
        )
        
        # Add settings button to header
        self._settings_btn = ctk.CTkButton(
            self._main_frame._header_frame,
            text="⚙ Settings",
            command=self._show_settings,
            width=100,
            fg_color="transparent",
            border_width=1,
        )
        self._settings_btn.grid(row=0, column=1, rowspan=2, sticky="e", padx=10)
        
        self._main_frame.grid(row=0, column=0, sticky="nsew")
    
    def _show_progress_view(self, files: List[FileMetadata]):
        """Show the progress view and start downloads."""
        logger.info(f"Starting download of {len(files)} files")
        
        # Hide other frames
        self._hide_all_frames()
        
        # Initialize download manager
        self._download_manager = DownloadManager(
            sf_client=self._sf_client,
            file_organizer=self._file_organizer,
            thread_count=self._thread_count,
        )
        
        # Create progress frame
        self._progress_frame = ProgressFrame(
            self,
            download_manager=self._download_manager,
            on_complete=self._on_download_complete,
            on_back=self._on_back_to_main,
        )
        
        self._progress_frame.grid(row=0, column=0, sticky="nsew")
        
        # Set files and start downloads
        self._progress_frame.set_files(files)
        
        # Ensure base folder exists
        self._file_organizer.ensure_base_folder()
        
        # Start downloads after a short delay to let UI render
        self.after(100, self._progress_frame.start_downloads)
    
    def _show_settings(self):
        """Show the settings dialog."""
        logger.debug("Opening settings dialog")
        
        SettingsFrame(
            self,
            file_organizer=self._file_organizer,
            current_thread_count=self._thread_count,
            current_api_version=self._api_version,
            current_batch_size=self._batch_size,
            on_save=self._on_settings_save,
        )
    
    def _show_discovery_view(self, config: QueryConfig, parsed_records: Optional[Dict[str, List[str]]] = None):
        """Show the discovery view to find files."""
        logger.info("Starting file discovery")
        
        # Hide other frames
        self._hide_all_frames()
        
        # Create discovery frame
        self._discovery_frame = DiscoveryFrame(
            self,
            sf_client=self._sf_client,
            query_builder=self._query_builder,
            config=config,
            parsed_records=parsed_records,
            on_start_download=self._on_start_download,
            on_cancel=self._on_back_to_main,
        )
        
        self._discovery_frame.grid(row=0, column=0, sticky="nsew")
        
        # Start discovery after UI renders
        self.after(100, self._discovery_frame.start_discovery)
    
    def _hide_all_frames(self):
        """Hide all view frames."""
        if self._login_frame is not None:
            self._login_frame.grid_remove()
        if self._main_frame is not None:
            self._main_frame.grid_remove()
            self._main_frame.destroy()
            self._main_frame = None
        if self._discovery_frame is not None:
            self._discovery_frame.grid_remove()
            self._discovery_frame.destroy()
            self._discovery_frame = None
        if self._progress_frame is not None:
            self._progress_frame.grid_remove()
            self._progress_frame.destroy()
            self._progress_frame = None
    
    def _on_login_success(self, credentials: OAuthCredentials):
        """Handle successful login."""
        logger.info(f"Login successful for user {credentials.user_id}")
        
        self._credentials = credentials
        self._sf_client = SalesforceClient(
            credentials, 
            api_version=self._api_version,
            batch_size=self._batch_size
        )
        self._show_main_view()
    
    def _on_logout(self):
        """Handle logout."""
        logger.info("User logged out")
        
        self._credentials = None
        self._sf_client = None
        self._show_login_view()
    
    def _on_fetch_files(self, config: QueryConfig, parsed_records: Optional[Dict[str, List[str]]] = None):
        """Handle fetch files request - show discovery view."""
        logger.info(f"Fetch files requested with config: {config.mode}")
        self._show_discovery_view(config, parsed_records)
    
    def _on_start_download(self, files: List[FileMetadata]):
        """Handle start download request."""
        if not files:
            logger.warning("No files to download")
            return
        
        logger.info(f"Received download request for {len(files)} files")
        self._pending_files = files
        self._show_progress_view(files)
    
    def _on_download_complete(self):
        """Handle download completion."""
        logger.info("Download process completed")
    
    def _on_back_to_main(self):
        """Handle back to main request."""
        logger.debug("Returning to main view")
        self._show_main_view()
    
    def _on_settings_save(self, settings: Dict[str, Any]):
        """Handle settings save."""
        logger.info(f"Saving settings: {settings}")
        
        # Apply folder settings
        self._file_organizer.base_folder = settings["base_folder"]
        self._file_organizer.folder_pattern = settings["folder_pattern"]
        self._thread_count = settings["thread_count"]
        
        # Apply API version
        new_api_version = settings["api_version"]
        if new_api_version != self._api_version:
            logger.info(f"API version changed from {self._api_version} to {new_api_version}")
            self._api_version = new_api_version
            
            # Update existing SF client if connected
            if self._sf_client:
                self._sf_client.api_version = new_api_version
        
        # Apply batch size
        new_batch_size = settings.get("batch_size", self._batch_size)
        if new_batch_size != self._batch_size:
            logger.info(f"Batch size changed from {self._batch_size} to {new_batch_size}")
            self._batch_size = new_batch_size
            
            # Update existing SF client if connected
            if self._sf_client:
                self._sf_client.batch_size = new_batch_size
        
        # Logging settings are applied immediately in the settings frame
        
        # Update download manager if it exists
        if self._download_manager:
            self._download_manager.thread_count = settings["thread_count"]
        
        logger.info("Settings saved successfully")
