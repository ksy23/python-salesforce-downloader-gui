"""
Application configuration constants and settings.
"""

import logging

# OAuth Settings
OAUTH_CALLBACK_PORT = 8400
OAUTH_CALLBACK_PATH = "/oauth/callback"
OAUTH_REDIRECT_URI = f"http://localhost:{OAUTH_CALLBACK_PORT}{OAUTH_CALLBACK_PATH}"

# Salesforce API Version
SF_API_VERSION = "66.0"
SF_API_VERSIONS = [
    "66.0", "65.0", "64.0", "63.0", "62.0", "61.0", "60.0", "59.0", "58.0", "57.0", "56.0", "55.0",
]

# Query batch size to avoid "URI Too Large" errors
# Salesforce recommends keeping query URLs under 20KB
# 200 IDs per batch is a safe limit for IN clauses
QUERY_BATCH_SIZE = 500

# Logging Settings
LOG_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}
DEFAULT_LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
LOG_FILE = "sf_downloader2.log"
ENABLE_FILE_LOGGING = True

# Default Salesforce Login URLs
SF_PRODUCTION_URL = "https://login.salesforce.com"
SF_SANDBOX_URL = "https://test.salesforce.com"

# Threading Settings
DEFAULT_THREAD_COUNT = 5
MIN_THREAD_COUNT = 1
MAX_THREAD_COUNT = 20

# Download Settings
DEFAULT_DOWNLOAD_FOLDER = "downloads"
CHUNK_SIZE = 8192  # Bytes for streaming downloads

# Folder Structure Tokens
FOLDER_TOKENS = {
    "{Object}": "Parent object API name",
    "{RecordId}": "Salesforce record ID",
    "{RecordName}": "Record Name field value",
    "{Date}": "Download date (YYYY-MM-DD)",
    "{ParentName}": "Parent record name",
    "{FileType}": "File extension type",
}

# Default folder structure pattern
DEFAULT_FOLDER_PATTERN = "{Object}/{RecordName}"

# Preset folder patterns
FOLDER_PRESETS = [
    ("{Object}/{RecordName}", "Object / Record Name"),
    ("{Object}/{RecordId}", "Object / Record ID"),
    ("{Date}/{Object}/{RecordName}", "Date / Object / Record Name"),
    ("{Object}/{Date}/{RecordName}", "Object / Date / Record Name"),
    ("{ParentName}/{RecordName}", "Parent Name / Record Name"),
]

# GUI Settings
WINDOW_WIDTH = 900
WINDOW_HEIGHT = 700
WINDOW_TITLE = "Salesforce Document Downloader"

# GUI Colors (CustomTkinter theme)
APPEARANCE_MODE = "dark"  # "light", "dark", or "system"
COLOR_THEME = "blue"  # "blue", "green", or "dark-blue"

