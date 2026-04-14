# Salesforce Document Downloader GUI

A Python-based GUI application for downloading documents and attachments from Salesforce.

## Features

- **OAuth Authentication**: Secure Web Server OAuth flow for Salesforce login
- **Multiple Download Modes**:
  - Download all files from an object
  - Download files with filter criteria
  - Custom SOQL query input
  - CSV file import with Object + Record IDs
- **Configurable File Organization**: Token-based folder structure patterns
- **Multi-threaded Downloads**: Configurable thread pool for parallel downloads
- **Progress Tracking**: Real-time progress with cancel/pause support

## Requirements

- Python 3.8+
- A Salesforce Connected App with OAuth enabled

## Installation & Running

### Quick Start (Recommended)

Use the provided startup scripts which handle virtual environment creation automatically:

**macOS/Linux:**
```bash
./start.sh
```

**Windows:**
```cmd
start.bat
```

### Manual Installation

1. Clone or download this repository
2. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Run the application:
   ```bash
   python main.py
   ```

## Salesforce Connected App Setup

Before using this application, you need to create a Connected App in Salesforce:

1. Go to Setup > App Manager > New Connected App
2. Fill in the basic information:
   - Connected App Name: "Document Downloader"
   - API Name: "Document_Downloader"
   - Contact Email: Your email
3. Enable OAuth Settings:
   - Check "Enable OAuth Settings"
   - Callback URL: `http://localhost:8400/oauth/callback`
   - Selected OAuth Scopes:
     - Access and manage your data (api)
     - Perform requests on your behalf at any time (refresh_token, offline_access)
     - Access your basic information (id, profile, email, address, phone)
4. Save and note down the Consumer Key and Consumer Secret

## Usage

1. Run the application:
   ```bash
   python main.py
   ```

2. Enter your Salesforce URL and Connected App credentials
3. Click "Connect to Salesforce" to authenticate
4. Choose your download mode:
   - **Object Browser**: Select an object and optionally add filters
   - **SOQL Query**: Enter a custom SOQL query
   - **CSV Import**: Upload a CSV file with Object and Record IDs
5. Configure folder structure and threading options in Settings
6. Click "Download" to start the download process

## Folder Structure Tokens

You can customize the download folder structure using these tokens:

- `{Object}` - Parent object API name (e.g., "Account")
- `{RecordId}` - Salesforce record ID
- `{RecordName}` - Record Name field value
- `{Date}` - Download date (YYYY-MM-DD)
- `{ParentName}` - Parent record name
- `{FileType}` - File extension type

Example patterns:
- `{Object}/{RecordName}` → `Account/Acme Corp/contract.pdf`
- `{Date}/{Object}/{RecordId}` → `2026-02-03/Case/500xxx/attachment.docx`

## CSV File Format

For CSV import, use the following format:

```csv
Object,RecordId
Account,001XXXXXXXXXXXX
Account,001XXXXXXXXXXXX
Case,500XXXXXXXXXXXX
```

## Configuration

Settings can be adjusted in `config/settings.py`:

- `OAUTH_CALLBACK_PORT`: Port for OAuth callback server (default: 8400)
- `DEFAULT_THREAD_COUNT`: Default number of download threads (default: 5)
- `DEFAULT_FOLDER_PATTERN`: Default folder organization pattern

## License

MIT License

