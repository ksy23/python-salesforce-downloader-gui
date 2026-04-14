"""
Multi-threaded download manager for Salesforce files.
"""

import os
import threading
from concurrent.futures import ThreadPoolExecutor, Future, as_completed
from typing import Optional, List, Callable, Dict, Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime

from config.settings import DEFAULT_THREAD_COUNT, CHUNK_SIZE
from services.salesforce_client import SalesforceClient, FileMetadata
from services.file_organizer import FileOrganizer
from utils.logger import get_logger

logger = get_logger(__name__)


class DownloadStatus(Enum):
    """Status of a download task."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DownloadTask:
    """Represents a single file download task."""
    file_metadata: FileMetadata
    status: DownloadStatus = DownloadStatus.PENDING
    progress: float = 0.0
    bytes_downloaded: int = 0
    error_message: Optional[str] = None
    output_path: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass
class DownloadProgress:
    """Overall download progress information."""
    total_files: int = 0
    completed_files: int = 0
    failed_files: int = 0
    cancelled_files: int = 0
    total_bytes: int = 0
    bytes_downloaded: int = 0
    current_file: Optional[str] = None
    is_running: bool = False
    is_cancelled: bool = False
    is_paused: bool = False
    
    @property
    def pending_files(self) -> int:
        return self.total_files - self.completed_files - self.failed_files - self.cancelled_files
    
    @property
    def overall_progress(self) -> float:
        if self.total_files == 0:
            return 0.0
        return (self.completed_files + self.failed_files + self.cancelled_files) / self.total_files


class DownloadManager:
    """
    Manages multi-threaded file downloads from Salesforce.
    
    Features:
    - Configurable thread pool size
    - Progress tracking per file and overall
    - Cancel/pause support
    - Error handling and retry logic
    """
    
    def __init__(
        self,
        sf_client: SalesforceClient,
        file_organizer: FileOrganizer,
        thread_count: int = DEFAULT_THREAD_COUNT,
    ):
        """
        Initialize the download manager.
        
        Args:
            sf_client: SalesforceClient for downloading files
            file_organizer: FileOrganizer for determining output paths
            thread_count: Number of concurrent download threads
        """
        self.sf_client = sf_client
        self.file_organizer = file_organizer
        self._thread_count = thread_count
        
        self._executor: Optional[ThreadPoolExecutor] = None
        self._tasks: Dict[str, DownloadTask] = {}
        self._futures: Dict[Future, str] = {}
        self._progress = DownloadProgress()
        
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._pause_event = threading.Event()
        self._pause_event.set()  # Not paused by default
        
        # Progress notification throttling
        self._last_notify_time = 0
        self._notify_interval = 0.2  # seconds between notifications
        
        # Callbacks
        self._on_progress: Optional[Callable[[DownloadProgress], None]] = None
        self._on_file_complete: Optional[Callable[[DownloadTask], None]] = None
        self._on_file_error: Optional[Callable[[DownloadTask], None]] = None
        self._on_complete: Optional[Callable[[DownloadProgress], None]] = None
    
    @property
    def thread_count(self) -> int:
        return self._thread_count
    
    @thread_count.setter
    def thread_count(self, value: int):
        from config.settings import MIN_THREAD_COUNT, MAX_THREAD_COUNT
        self._thread_count = max(MIN_THREAD_COUNT, min(MAX_THREAD_COUNT, value))
    
    def set_callbacks(
        self,
        on_progress: Optional[Callable[[DownloadProgress], None]] = None,
        on_file_complete: Optional[Callable[[DownloadTask], None]] = None,
        on_file_error: Optional[Callable[[DownloadTask], None]] = None,
        on_complete: Optional[Callable[[DownloadProgress], None]] = None,
    ):
        """
        Set callback functions for download events.
        
        Args:
            on_progress: Called when overall progress updates
            on_file_complete: Called when a single file completes
            on_file_error: Called when a file download fails
            on_complete: Called when all downloads complete
        """
        self._on_progress = on_progress
        self._on_file_complete = on_file_complete
        self._on_file_error = on_file_error
        self._on_complete = on_complete
    
    def start_downloads(self, files: List[FileMetadata]) -> bool:
        """
        Start downloading a list of files.
        
        Args:
            files: List of FileMetadata objects to download
            
        Returns:
            True if downloads started successfully
        """
        if self._progress.is_running:
            logger.warning("Download already in progress")
            return False
        
        logger.info(f"Starting download of {len(files)} files with {self._thread_count} threads")
        
        # Reset state
        self._tasks.clear()
        self._futures.clear()
        self._cancel_event.clear()
        self._pause_event.set()
        
        # Initialize progress
        self._progress = DownloadProgress(
            total_files=len(files),
            total_bytes=sum(f.content_size for f in files),
            is_running=True,
        )
        
        # Create tasks
        for file in files:
            task = DownloadTask(file_metadata=file)
            self._tasks[file.file_id] = task
        
        # Start thread pool
        self._executor = ThreadPoolExecutor(max_workers=self._thread_count)
        
        # Submit all tasks
        for file_id, task in self._tasks.items():
            future = self._executor.submit(self._download_file, task)
            self._futures[future] = file_id
        
        # Start monitoring thread
        monitor_thread = threading.Thread(target=self._monitor_downloads, daemon=True)
        monitor_thread.start()
        
        logger.debug("Download threads started")
        return True
    
    def _download_file(self, task: DownloadTask) -> bool:
        """
        Download a single file.
        
        Args:
            task: DownloadTask to process
            
        Returns:
            True if download succeeded
        """
        # Check for cancellation
        if self._cancel_event.is_set():
            task.status = DownloadStatus.CANCELLED
            return False
        
        # Wait if paused
        self._pause_event.wait()
        
        try:
            task.status = DownloadStatus.IN_PROGRESS
            task.started_at = datetime.now()
            
            with self._lock:
                self._progress.current_file = task.file_metadata.filename
            
            self._notify_progress(force=True)  # Force notify on file start
            
            # Determine output path
            output_path = self.file_organizer.get_output_path(task.file_metadata)
            task.output_path = output_path
            
            # Create directory if needed
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            # Download file in chunks
            with open(output_path, "wb") as f:
                for chunk in self.sf_client.download_file_streaming(
                    task.file_metadata, chunk_size=CHUNK_SIZE
                ):
                    # Check for cancellation
                    if self._cancel_event.is_set():
                        task.status = DownloadStatus.CANCELLED
                        # Clean up partial file
                        try:
                            os.remove(output_path)
                        except Exception:
                            pass
                        return False
                    
                    # Wait if paused
                    self._pause_event.wait()
                    
                    f.write(chunk)
                    task.bytes_downloaded += len(chunk)
                    
                    # Update progress
                    if task.file_metadata.content_size > 0:
                        task.progress = task.bytes_downloaded / task.file_metadata.content_size
                    
                    with self._lock:
                        self._progress.bytes_downloaded += len(chunk)
            
            task.status = DownloadStatus.COMPLETED
            task.progress = 1.0
            task.completed_at = datetime.now()
            
            with self._lock:
                self._progress.completed_files += 1
            
            logger.debug(f"Successfully downloaded: {task.file_metadata.filename}")
            
            if self._on_file_complete:
                self._on_file_complete(task)
            
            self._notify_progress(force=True)  # Force notify on file complete
            return True
            
        except Exception as e:
            task.status = DownloadStatus.FAILED
            task.error_message = str(e)
            task.completed_at = datetime.now()
            
            with self._lock:
                self._progress.failed_files += 1
            
            logger.error(f"Failed to download {task.file_metadata.filename}: {e}")
            
            if self._on_file_error:
                self._on_file_error(task)
            
            self._notify_progress(force=True)  # Force notify on file error
            return False
    
    def _monitor_downloads(self):
        """Monitor download completion and trigger final callback."""
        for future in as_completed(self._futures.keys()):
            file_id = self._futures[future]
            try:
                future.result()
            except Exception as e:
                logger.debug(f"Future exception for {file_id}: {e}")
        
        # All downloads complete
        with self._lock:
            self._progress.is_running = False
            self._progress.current_file = None
        
        logger.info(
            f"Download complete: {self._progress.completed_files} succeeded, "
            f"{self._progress.failed_files} failed, {self._progress.cancelled_files} cancelled"
        )
        
        if self._on_complete:
            self._on_complete(self._progress)
        
        # Shutdown executor
        if self._executor:
            self._executor.shutdown(wait=False)
            self._executor = None
    
    def _notify_progress(self, force: bool = False):
        """Notify progress callback with throttling.
        
        Args:
            force: If True, notify immediately regardless of throttle
        """
        import time
        
        if not self._on_progress:
            return
        
        current_time = time.time()
        
        # Throttle notifications unless forced
        if not force and (current_time - self._last_notify_time) < self._notify_interval:
            return
        
        self._last_notify_time = current_time
        self._on_progress(self._progress)
    
    def cancel(self):
        """Cancel all pending downloads."""
        logger.info("Cancelling downloads")
        
        self._cancel_event.set()
        self._pause_event.set()  # Unpause to allow cancellation check
        
        with self._lock:
            self._progress.is_cancelled = True
            
            # Mark pending tasks as cancelled
            for task in self._tasks.values():
                if task.status == DownloadStatus.PENDING:
                    task.status = DownloadStatus.CANCELLED
                    self._progress.cancelled_files += 1
    
    def pause(self):
        """Pause downloads."""
        self._pause_event.clear()
        with self._lock:
            self._progress.is_paused = True
        self._notify_progress(force=True)
    
    def resume(self):
        """Resume paused downloads."""
        self._pause_event.set()
        with self._lock:
            self._progress.is_paused = False
        self._notify_progress(force=True)
    
    def get_progress(self) -> DownloadProgress:
        """Get current download progress."""
        return self._progress
    
    def get_tasks(self) -> List[DownloadTask]:
        """Get all download tasks."""
        return list(self._tasks.values())
    
    def get_failed_tasks(self) -> List[DownloadTask]:
        """Get failed download tasks."""
        return [t for t in self._tasks.values() if t.status == DownloadStatus.FAILED]
    
    def retry_failed(self) -> int:
        """
        Retry all failed downloads.
        
        Returns:
            Number of tasks being retried
        """
        failed_tasks = self.get_failed_tasks()
        
        if not failed_tasks or self._progress.is_running:
            return 0
        
        # Reset failed tasks
        for task in failed_tasks:
            task.status = DownloadStatus.PENDING
            task.progress = 0.0
            task.bytes_downloaded = 0
            task.error_message = None
            task.started_at = None
            task.completed_at = None
        
        # Update progress
        with self._lock:
            self._progress.failed_files = 0
            self._progress.is_running = True
            self._progress.is_cancelled = False
        
        # Restart executor
        self._cancel_event.clear()
        self._executor = ThreadPoolExecutor(max_workers=self._thread_count)
        
        # Submit failed tasks
        self._futures.clear()
        for task in failed_tasks:
            future = self._executor.submit(self._download_file, task)
            self._futures[future] = task.file_metadata.file_id
        
        # Start monitoring
        monitor_thread = threading.Thread(target=self._monitor_downloads, daemon=True)
        monitor_thread.start()
        
        return len(failed_tasks)

