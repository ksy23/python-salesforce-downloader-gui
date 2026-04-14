"""
Utility helper functions for the application.
"""

import os
import re
from datetime import datetime
from typing import Optional


def sanitize_filename(filename: str) -> str:
    """
    Sanitize a filename by removing or replacing invalid characters.
    
    Args:
        filename: The original filename
        
    Returns:
        A sanitized filename safe for the filesystem
    """
    # Remove or replace characters that are invalid in filenames
    invalid_chars = r'[<>:"/\\|?*]'
    sanitized = re.sub(invalid_chars, '_', filename)
    
    # Remove leading/trailing spaces and dots
    sanitized = sanitized.strip(' .')
    
    # Ensure filename is not empty
    if not sanitized:
        sanitized = "unnamed_file"
    
    return sanitized


def sanitize_folder_name(folder_name: str) -> str:
    """
    Sanitize a folder name by removing or replacing invalid characters.
    
    Args:
        folder_name: The original folder name
        
    Returns:
        A sanitized folder name safe for the filesystem
    """
    # Remove or replace characters that are invalid in folder names
    invalid_chars = r'[<>:"/\\|?*]'
    sanitized = re.sub(invalid_chars, '_', folder_name)
    
    # Remove leading/trailing spaces and dots
    sanitized = sanitized.strip(' .')
    
    # Ensure folder name is not empty
    if not sanitized:
        sanitized = "unnamed_folder"
    
    return sanitized


def get_unique_filepath(filepath: str) -> str:
    """
    Get a unique filepath by appending a counter if the file already exists.
    
    Args:
        filepath: The desired filepath
        
    Returns:
        A unique filepath (original or with counter appended)
    """
    if not os.path.exists(filepath):
        return filepath
    
    base, ext = os.path.splitext(filepath)
    counter = 1
    
    while os.path.exists(f"{base}({counter}){ext}"):
        counter += 1
    
    return f"{base}({counter}){ext}"


def format_file_size(size_bytes: int) -> str:
    """
    Format a file size in bytes to a human-readable string.
    
    Args:
        size_bytes: File size in bytes
        
    Returns:
        Human-readable file size string
    """
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


def get_current_date_string() -> str:
    """
    Get the current date as a string in YYYY-MM-DD format.
    
    Returns:
        Current date string
    """
    return datetime.now().strftime("%Y-%m-%d")


def parse_salesforce_id(sf_id: str) -> Optional[str]:
    """
    Validate and normalize a Salesforce ID (15 or 18 character).
    
    Args:
        sf_id: The Salesforce ID to validate
        
    Returns:
        The normalized ID or None if invalid
    """
    if not sf_id:
        return None
    
    sf_id = sf_id.strip()
    
    # Salesforce IDs are either 15 or 18 characters
    if len(sf_id) not in (15, 18):
        return None
    
    # Check if it contains only valid characters (alphanumeric)
    if not re.match(r'^[a-zA-Z0-9]+$', sf_id):
        return None
    
    return sf_id


def extract_object_prefix(sf_id: str) -> Optional[str]:
    """
    Extract the 3-character object prefix from a Salesforce ID.
    
    Args:
        sf_id: The Salesforce ID
        
    Returns:
        The 3-character object prefix or None if invalid
    """
    normalized_id = parse_salesforce_id(sf_id)
    if normalized_id:
        return normalized_id[:3]
    return None


def is_content_version_id(sf_id: str) -> bool:
    """
    Check if a Salesforce ID is a ContentVersion ID.
    
    Args:
        sf_id: The Salesforce ID to check
        
    Returns:
        True if it's a ContentVersion ID, False otherwise
    """
    prefix = extract_object_prefix(sf_id)
    return prefix == "068" if prefix else False


def is_attachment_id(sf_id: str) -> bool:
    """
    Check if a Salesforce ID is an Attachment ID.
    
    Args:
        sf_id: The Salesforce ID to check
        
    Returns:
        True if it's an Attachment ID, False otherwise
    """
    prefix = extract_object_prefix(sf_id)
    return prefix == "00P" if prefix else False


def truncate_string(text: str, max_length: int = 50, suffix: str = "...") -> str:
    """
    Truncate a string to a maximum length with a suffix.
    
    Args:
        text: The text to truncate
        max_length: Maximum length including suffix
        suffix: Suffix to add when truncated
        
    Returns:
        Truncated string
    """
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix

