"""
Configurable file organization system for downloaded files.
"""

import os
import re
from typing import Optional, Dict
from datetime import datetime

from config.settings import (
    DEFAULT_DOWNLOAD_FOLDER,
    DEFAULT_FOLDER_PATTERN,
    FOLDER_TOKENS,
    FOLDER_PRESETS,
)
from utils.helpers import sanitize_filename, sanitize_folder_name, get_unique_filepath


class FileOrganizer:
    """
    Organizes downloaded files into configurable folder structures.
    
    Supports token-based path patterns:
    - {Object} - Parent object API name
    - {RecordId} - Salesforce record ID
    - {RecordName} - Record Name field value
    - {Date} - Download date (YYYY-MM-DD)
    - {ParentName} - Parent record name
    - {FileType} - File extension type
    """
    
    def __init__(
        self,
        base_folder: str = DEFAULT_DOWNLOAD_FOLDER,
        folder_pattern: str = DEFAULT_FOLDER_PATTERN,
    ):
        """
        Initialize the file organizer.
        
        Args:
            base_folder: Base folder for all downloads
            folder_pattern: Token-based pattern for folder structure
        """
        self._base_folder = os.path.abspath(base_folder)
        self._folder_pattern = folder_pattern
    
    @property
    def base_folder(self) -> str:
        return self._base_folder
    
    @base_folder.setter
    def base_folder(self, value: str):
        self._base_folder = os.path.abspath(value)
    
    @property
    def folder_pattern(self) -> str:
        return self._folder_pattern
    
    @folder_pattern.setter
    def folder_pattern(self, value: str):
        self._folder_pattern = value
    
    def get_output_path(self, file_metadata) -> str:
        """
        Get the full output path for a file based on the folder pattern.
        
        Args:
            file_metadata: FileMetadata object with file information
            
        Returns:
            Full path where the file should be saved
        """
        # Build token values
        tokens = self._build_token_values(file_metadata)
        
        # Apply tokens to pattern
        folder_path = self._apply_tokens(self._folder_pattern, tokens)
        
        # Sanitize folder path components
        folder_path = self._sanitize_path(folder_path)
        
        # Get filename
        filename = sanitize_filename(file_metadata.full_filename)
        
        # Build full path
        full_path = os.path.join(self._base_folder, folder_path, filename)
        
        # Ensure uniqueness
        return get_unique_filepath(full_path)
    
    def _build_token_values(self, file_metadata) -> Dict[str, str]:
        """
        Build token values from file metadata.
        
        Args:
            file_metadata: FileMetadata object
            
        Returns:
            Dictionary of token names to values
        """
        return {
            "{Object}": file_metadata.parent_object or "Unknown",
            "{RecordId}": file_metadata.parent_id or "Unknown",
            "{RecordName}": file_metadata.parent_name or file_metadata.parent_id or "Unknown",
            "{Date}": datetime.now().strftime("%Y-%m-%d"),
            "{ParentName}": file_metadata.parent_name or "Unknown",
            "{FileType}": file_metadata.file_extension or "unknown",
        }
    
    def _apply_tokens(self, pattern: str, tokens: Dict[str, str]) -> str:
        """
        Apply token values to a pattern string.
        
        Args:
            pattern: Pattern string with tokens
            tokens: Dictionary of token names to values
            
        Returns:
            Pattern with tokens replaced
        """
        result = pattern
        
        for token, value in tokens.items():
            result = result.replace(token, value)
        
        return result
    
    def _sanitize_path(self, path: str) -> str:
        """
        Sanitize a path by sanitizing each component.
        
        Args:
            path: Path string to sanitize
            
        Returns:
            Sanitized path
        """
        # Split by both forward and backward slashes
        components = re.split(r'[/\\]', path)
        
        # Sanitize each component
        sanitized = [sanitize_folder_name(c) for c in components if c]
        
        # Join back together
        return os.path.join(*sanitized) if sanitized else ""
    
    def preview_path(self, file_metadata, pattern: Optional[str] = None) -> str:
        """
        Preview the output path for a file without creating it.
        
        Args:
            file_metadata: FileMetadata object
            pattern: Optional pattern to use instead of current pattern
            
        Returns:
            Preview of the full output path
        """
        original_pattern = self._folder_pattern
        
        if pattern:
            self._folder_pattern = pattern
        
        try:
            # Build token values
            tokens = self._build_token_values(file_metadata)
            
            # Apply tokens to pattern
            folder_path = self._apply_tokens(self._folder_pattern, tokens)
            
            # Sanitize folder path components
            folder_path = self._sanitize_path(folder_path)
            
            # Get filename
            filename = sanitize_filename(file_metadata.full_filename)
            
            # Build full path (without uniqueness check)
            return os.path.join(self._base_folder, folder_path, filename)
        finally:
            self._folder_pattern = original_pattern
    
    def ensure_base_folder(self) -> bool:
        """
        Ensure the base folder exists.
        
        Returns:
            True if folder exists or was created
        """
        try:
            os.makedirs(self._base_folder, exist_ok=True)
            return True
        except Exception:
            return False
    
    def get_available_tokens(self) -> Dict[str, str]:
        """
        Get available tokens and their descriptions.
        
        Returns:
            Dictionary of token names to descriptions
        """
        return FOLDER_TOKENS.copy()
    
    def get_presets(self) -> list:
        """
        Get preset folder patterns.
        
        Returns:
            List of tuples (pattern, description)
        """
        return FOLDER_PRESETS.copy()
    
    def validate_pattern(self, pattern: str) -> tuple:
        """
        Validate a folder pattern.
        
        Args:
            pattern: Pattern string to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if not pattern or not pattern.strip():
            return False, "Pattern cannot be empty"
        
        # Check for invalid characters that aren't part of tokens
        # Remove known tokens first
        test_pattern = pattern
        for token in FOLDER_TOKENS.keys():
            test_pattern = test_pattern.replace(token, "")
        
        # Check remaining string for invalid characters
        invalid_chars = r'[<>:"|?*]'
        if re.search(invalid_chars, test_pattern):
            return False, "Pattern contains invalid characters"
        
        # Check for unknown tokens
        unknown_tokens = re.findall(r'\{[^}]+\}', test_pattern)
        if unknown_tokens:
            return False, f"Unknown tokens: {', '.join(unknown_tokens)}"
        
        return True, ""
    
    def get_folder_stats(self) -> Dict[str, int]:
        """
        Get statistics about the download folder.
        
        Returns:
            Dictionary with folder statistics
        """
        stats = {
            "total_files": 0,
            "total_folders": 0,
            "total_size": 0,
        }
        
        if not os.path.exists(self._base_folder):
            return stats
        
        for root, dirs, files in os.walk(self._base_folder):
            stats["total_folders"] += len(dirs)
            stats["total_files"] += len(files)
            
            for file in files:
                filepath = os.path.join(root, file)
                try:
                    stats["total_size"] += os.path.getsize(filepath)
                except Exception:
                    pass
        
        return stats

