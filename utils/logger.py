"""
Logging configuration and utilities.
"""

import logging
import os
from typing import Optional

from config.settings import (
    LOG_LEVELS,
    DEFAULT_LOG_LEVEL,
    LOG_FORMAT,
    LOG_DATE_FORMAT,
    LOG_FILE,
)


class AppLogger:
    """
    Centralized logging configuration for the application.
    
    Provides methods to configure logging levels and handlers.
    """
    
    _instance: Optional['AppLogger'] = None
    _initialized: bool = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if AppLogger._initialized:
            return
        
        self._log_level = LOG_LEVELS.get(DEFAULT_LOG_LEVEL, logging.INFO)
        self._enable_file_logging = False
        self._log_file = LOG_FILE
        self._log_dir = "."
        self._file_handler: Optional[logging.FileHandler] = None
        self._console_handler: Optional[logging.StreamHandler] = None
        
        # Configure root logger
        self._root_logger = logging.getLogger()
        self._root_logger.setLevel(logging.DEBUG)  # Capture all, filter at handler
        
        # Set up console handler
        self._setup_console_handler()
        
        AppLogger._initialized = True
    
    def _setup_console_handler(self):
        """Set up console logging handler."""
        if self._console_handler is not None:
            return
        
        self._console_handler = logging.StreamHandler()
        self._console_handler.setLevel(self._log_level)
        
        formatter = logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT)
        self._console_handler.setFormatter(formatter)
        
        self._root_logger.addHandler(self._console_handler)
    
    def _setup_file_handler(self, log_dir: str = ".", log_file: Optional[str] = None):
        """Set up file logging handler."""
        # Remove existing handler if any
        if self._file_handler is not None:
            self._root_logger.removeHandler(self._file_handler)
            self._file_handler.close()
            self._file_handler = None
        
        # Update log file name if provided
        if log_file:
            self._log_file = log_file
        
        self._log_dir = log_dir
        log_path = os.path.join(log_dir, self._log_file)
        
        try:
            self._file_handler = logging.FileHandler(log_path, mode='a')
            self._file_handler.setLevel(self._log_level)
            
            formatter = logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT)
            self._file_handler.setFormatter(formatter)
            
            self._root_logger.addHandler(self._file_handler)
            return True
        except Exception as e:
            logging.error(f"Failed to set up file logging: {e}")
            return False
    
    def set_log_level(self, level_name: str):
        """
        Set the logging level.
        
        Args:
            level_name: One of DEBUG, INFO, WARNING, ERROR, CRITICAL
        """
        level = LOG_LEVELS.get(level_name.upper(), logging.INFO)
        self._log_level = level
        
        if self._console_handler:
            self._console_handler.setLevel(level)
        
        if self._file_handler:
            self._file_handler.setLevel(level)
        
        logging.info(f"Log level set to {level_name}")
    
    def set_log_file(self, log_file: str):
        """
        Set the log file name and reinitialize file handler if enabled.
        
        Args:
            log_file: Name of the log file
        """
        old_file = self._log_file
        self._log_file = log_file
        
        # If file logging is enabled, reinitialize with new filename
        if self._enable_file_logging:
            self._setup_file_handler(self._log_dir, log_file)
            logging.info(f"Log file changed from {old_file} to {log_file}")
    
    def enable_file_logging(self, enabled: bool, log_dir: str = ".", log_file: Optional[str] = None):
        """
        Enable or disable file logging.
        
        Args:
            enabled: Whether to enable file logging
            log_dir: Directory to store log file
            log_file: Optional log filename (uses current if not provided)
        """
        self._enable_file_logging = enabled
        
        if enabled:
            if self._setup_file_handler(log_dir, log_file):
                log_path = os.path.join(log_dir, self._log_file)
                logging.info(f"File logging enabled: {log_path}")
        else:
            if self._file_handler:
                self._root_logger.removeHandler(self._file_handler)
                self._file_handler.close()
                self._file_handler = None
                logging.info("File logging disabled")
    
    def get_log_level(self) -> str:
        """Get current log level name."""
        for name, level in LOG_LEVELS.items():
            if level == self._log_level:
                return name
        return DEFAULT_LOG_LEVEL
    
    def get_log_file(self) -> str:
        """Get current log file name."""
        return self._log_file
    
    def is_file_logging_enabled(self) -> bool:
        """Check if file logging is enabled."""
        return self._enable_file_logging


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a module.
    
    Args:
        name: Logger name (typically __name__)
        
    Returns:
        Logger instance
    """
    # Ensure AppLogger is initialized
    AppLogger()
    return logging.getLogger(name)
