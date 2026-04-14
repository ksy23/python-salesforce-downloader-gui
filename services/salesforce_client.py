"""
Salesforce API client wrapper for queries and file downloads.
"""

from typing import Optional, List, Dict, Any, Generator, Iterator, Callable
from dataclasses import dataclass
from enum import Enum
import requests
from simple_salesforce import Salesforce

from config.settings import SF_API_VERSION, QUERY_BATCH_SIZE
from auth.oauth_handler import OAuthCredentials
from utils.logger import get_logger

logger = get_logger(__name__)

# Use batch size from settings
BATCH_SIZE = QUERY_BATCH_SIZE


def chunked(lst: List, size: int) -> Iterator[List]:
    """Split a list into chunks of specified size."""
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


class DiscoveryStage(Enum):
    """Stages of the file discovery process."""
    QUERYING_RECORDS = "querying_records"
    CONTENT_DOCUMENT_LINKS = "content_document_links"
    CONTENT_VERSIONS = "content_versions"
    ATTACHMENTS = "attachments"
    RECORD_NAMES = "record_names"
    COMPLETE = "complete"


@dataclass
class DiscoveryProgress:
    """Progress information for file discovery."""
    stage: DiscoveryStage
    stage_name: str
    current_batch: int = 0
    total_batches: int = 0
    items_found: int = 0
    total_items_so_far: int = 0
    message: str = ""
    
    @property
    def batch_progress(self) -> float:
        """Get progress within current stage (0.0 to 1.0)."""
        if self.total_batches == 0:
            return 0.0
        return self.current_batch / self.total_batches


# Type alias for progress callback
ProgressCallback = Callable[[DiscoveryProgress], None]


@dataclass
class FileMetadata:
    """Metadata for a file to be downloaded."""
    file_id: str
    filename: str
    file_extension: str
    content_size: int
    parent_id: Optional[str]
    parent_object: Optional[str]
    parent_name: Optional[str]
    file_type: str  # 'ContentVersion' or 'Attachment'
    download_url: str
    
    @property
    def full_filename(self) -> str:
        """Get the full filename with extension."""
        if self.file_extension and not self.filename.lower().endswith(f".{self.file_extension.lower()}"):
            return f"{self.filename}.{self.file_extension}"
        return self.filename


class SalesforceClient:
    """
    Wrapper around simple_salesforce for Salesforce API operations.
    
    Provides methods for:
    - Executing SOQL queries
    - Retrieving object metadata
    - Downloading files (ContentVersion and Attachments)
    """
    
    def __init__(self, credentials: OAuthCredentials, api_version: str = SF_API_VERSION, batch_size: int = BATCH_SIZE):
        """
        Initialize the Salesforce client with OAuth credentials.
        
        Args:
            credentials: OAuthCredentials from successful authentication
            api_version: Salesforce API version (e.g., "59.0")
            batch_size: Number of IDs per batch in queries
        """
        self.credentials = credentials
        self._api_version = api_version
        self._batch_size = batch_size
        self._sf: Optional[Salesforce] = None
        self._session = requests.Session()
        self._connect()
    
    @property
    def api_version(self) -> str:
        """Get the current API version."""
        return self._api_version
    
    @api_version.setter
    def api_version(self, version: str):
        """Set the API version and reconnect."""
        if version != self._api_version:
            logger.info(f"Changing API version from {self._api_version} to {version}")
            self._api_version = version
            self._connect()
    
    @property
    def batch_size(self) -> int:
        """Get the current batch size."""
        return self._batch_size
    
    @batch_size.setter
    def batch_size(self, size: int):
        """Set the batch size for queries."""
        if size != self._batch_size:
            logger.info(f"Changing batch size from {self._batch_size} to {size}")
            self._batch_size = size
    
    def _connect(self):
        """Establish connection to Salesforce using OAuth credentials."""
        logger.info(f"Connecting to Salesforce at {self.credentials.instance_url} with API v{self._api_version}")
        
        try:
            self._sf = Salesforce(
                instance_url=self.credentials.instance_url,
                session_id=self.credentials.access_token,
                version=self._api_version,
            )
            
            # Configure session with auth headers
            self._session.headers.update({
                "Authorization": f"Bearer {self.credentials.access_token}",
            })
            
            logger.info("Successfully connected to Salesforce")
        except Exception as e:
            logger.error(f"Failed to connect to Salesforce: {e}")
            raise
    
    def query(self, soql: str) -> List[Dict[str, Any]]:
        """
        Execute a SOQL query and return all results.
        
        Args:
            soql: SOQL query string
            
        Returns:
            List of records as dictionaries
        """
        # Only log query at debug level if it's reasonably short (avoid flooding logs)
        if len(soql) < 500:
            logger.debug(f"Executing SOQL query: {soql[:200]}...")
        
        try:
            result = self._sf.query_all(soql)
            records = result.get("records", [])
            
            # Remove attributes key from each record
            for record in records:
                if "attributes" in record:
                    del record["attributes"]
            
            return records
        except Exception as e:
            logger.error(f"Query failed: {e}")
            raise
    
    def query_generator(self, soql: str) -> Generator[Dict[str, Any], None, None]:
        """
        Execute a SOQL query and yield results one at a time.
        
        Args:
            soql: SOQL query string
            
        Yields:
            Individual records as dictionaries
        """
        logger.debug(f"Executing streaming SOQL query: {soql[:200]}...")
        
        result = self._sf.query(soql)
        
        while True:
            for record in result.get("records", []):
                if "attributes" in record:
                    del record["attributes"]
                yield record
            
            if result.get("done"):
                break
            
            # Get next batch
            logger.debug("Fetching next batch of records...")
            result = self._sf.query_more(result["nextRecordsUrl"], identifier_is_url=True)
    
    def get_object_list(self) -> List[str]:
        """
        Get list of all accessible objects in the org.
        
        Returns:
            List of object API names
        """
        logger.debug("Fetching object list from org")
        
        try:
            describe = self._sf.describe()
            objects = [obj["name"] for obj in describe.get("sobjects", [])]
            logger.debug(f"Found {len(objects)} objects")
            return sorted(objects)
        except Exception as e:
            logger.error(f"Failed to get object list: {e}")
            raise
    
    def get_object_fields(self, object_name: str) -> List[Dict[str, str]]:
        """
        Get field information for a specific object.
        
        Args:
            object_name: API name of the object
            
        Returns:
            List of field info dictionaries with 'name', 'label', 'type'
        """
        logger.debug(f"Fetching fields for object: {object_name}")
        
        try:
            obj_describe = getattr(self._sf, object_name).describe()
            fields = []
            
            for field in obj_describe.get("fields", []):
                fields.append({
                    "name": field["name"],
                    "label": field["label"],
                    "type": field["type"],
                })
            
            logger.debug(f"Found {len(fields)} fields for {object_name}")
            return fields
        except Exception as e:
            logger.error(f"Failed to get fields for {object_name}: {e}")
            raise
    
    def get_content_versions_for_records(
        self,
        record_ids: List[str],
        parent_object: Optional[str] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[FileMetadata]:
        """
        Get ContentVersion files linked to the given record IDs.
        
        Args:
            record_ids: List of Salesforce record IDs
            parent_object: Optional parent object API name for metadata
            progress_callback: Optional callback for progress updates
            
        Returns:
            List of FileMetadata objects for each file
        """
        if not record_ids:
            logger.debug("No record IDs provided for ContentVersion query")
            return []
        
        logger.info(f"Fetching ContentVersions for {len(record_ids)} records")
        
        # Process in batches to avoid "URI Too Large" errors
        all_links = []
        total_batches = (len(record_ids) + self._batch_size - 1) // self._batch_size
        
        for batch_num, batch_ids in enumerate(chunked(record_ids, self._batch_size), 1):
            # Log only first batch and every 10th batch to reduce terminal flooding
            if batch_num == 1 or batch_num % 10 == 0 or batch_num == total_batches:
                logger.debug(f"Querying ContentDocumentLinks batch {batch_num}/{total_batches}")
            
            # Report progress
            if progress_callback:
                progress_callback(DiscoveryProgress(
                    stage=DiscoveryStage.CONTENT_DOCUMENT_LINKS,
                    stage_name="Finding linked documents",
                    current_batch=batch_num,
                    total_batches=total_batches,
                    items_found=len(all_links),
                    message=f"Querying ContentDocumentLinks batch {batch_num}/{total_batches}",
                ))
            
            id_list = "','".join(batch_ids)
            link_query = f"""
                SELECT ContentDocumentId, LinkedEntityId 
                FROM ContentDocumentLink 
                WHERE LinkedEntityId IN ('{id_list}')
            """
            
            batch_links = self.query(link_query)
            all_links.extend(batch_links)
        
        if not all_links:
            logger.debug("No ContentDocumentLinks found")
            if progress_callback:
                progress_callback(DiscoveryProgress(
                    stage=DiscoveryStage.CONTENT_DOCUMENT_LINKS,
                    stage_name="Finding linked documents",
                    current_batch=total_batches,
                    total_batches=total_batches,
                    items_found=0,
                    message="No linked documents found",
                ))
            return []
        
        logger.debug(f"Found {len(all_links)} ContentDocumentLinks total")
        
        # Build mapping of ContentDocumentId to LinkedEntityId
        doc_to_parent = {link["ContentDocumentId"]: link["LinkedEntityId"] for link in all_links}
        
        # Query ContentVersion for the latest versions (also in batches)
        doc_ids_list = list(doc_to_parent.keys())
        all_versions = []
        total_doc_batches = (len(doc_ids_list) + self._batch_size - 1) // self._batch_size
        
        for batch_num, batch_doc_ids in enumerate(chunked(doc_ids_list, self._batch_size), 1):
            # Log only first batch and every 10th batch to reduce terminal flooding
            if batch_num == 1 or batch_num % 10 == 0 or batch_num == total_doc_batches:
                logger.debug(f"Querying ContentVersions batch {batch_num}/{total_doc_batches}")
            
            # Report progress
            if progress_callback:
                progress_callback(DiscoveryProgress(
                    stage=DiscoveryStage.CONTENT_VERSIONS,
                    stage_name="Fetching file details",
                    current_batch=batch_num,
                    total_batches=total_doc_batches,
                    items_found=len(all_versions),
                    total_items_so_far=len(all_links),
                    message=f"Fetching ContentVersion details batch {batch_num}/{total_doc_batches}",
                ))
            
            doc_ids = "','".join(batch_doc_ids)
            version_query = f"""
                SELECT Id, Title, FileExtension, ContentSize, ContentDocumentId,
                       FileType
                FROM ContentVersion
                WHERE ContentDocumentId IN ('{doc_ids}')
                AND IsLatest = true
            """
            
            batch_versions = self.query(version_query)
            all_versions.extend(batch_versions)
        
        # Get parent record names if possible (in batches)
        parent_names = self._get_record_names_batched(record_ids, progress_callback) if record_ids else {}
        
        files = []
        for version in all_versions:
            parent_id = doc_to_parent.get(version["ContentDocumentId"])
            
            files.append(FileMetadata(
                file_id=version["Id"],
                filename=version["Title"],
                file_extension=version.get("FileExtension", ""),
                content_size=version.get("ContentSize", 0),
                parent_id=parent_id,
                parent_object=parent_object,
                parent_name=parent_names.get(parent_id),
                file_type="ContentVersion",
                download_url=f"{self.credentials.instance_url}/services/data/v{self._api_version}/sobjects/ContentVersion/{version['Id']}/VersionData",
            ))
        
        logger.info(f"Found {len(files)} ContentVersion files")
        return files
    
    def get_attachments_for_records(
        self,
        record_ids: List[str],
        parent_object: Optional[str] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[FileMetadata]:
        """
        Get Attachment files linked to the given record IDs.
        
        Args:
            record_ids: List of Salesforce record IDs
            parent_object: Optional parent object API name for metadata
            progress_callback: Optional callback for progress updates
            
        Returns:
            List of FileMetadata objects for each attachment
        """
        if not record_ids:
            logger.debug("No record IDs provided for Attachment query")
            return []
        
        logger.info(f"Fetching Attachments for {len(record_ids)} records")
        
        # Process in batches to avoid "URI Too Large" errors
        all_attachments = []
        total_batches = (len(record_ids) + self._batch_size - 1) // self._batch_size
        
        for batch_num, batch_ids in enumerate(chunked(record_ids, self._batch_size), 1):
            # Log only first batch and every 10th batch to reduce terminal flooding
            if batch_num == 1 or batch_num % 10 == 0 or batch_num == total_batches:
                logger.debug(f"Querying Attachments batch {batch_num}/{total_batches}")
            
            # Report progress
            if progress_callback:
                progress_callback(DiscoveryProgress(
                    stage=DiscoveryStage.ATTACHMENTS,
                    stage_name="Fetching attachments",
                    current_batch=batch_num,
                    total_batches=total_batches,
                    items_found=len(all_attachments),
                    message=f"Querying Attachments batch {batch_num}/{total_batches}",
                ))
            
            id_list = "','".join(batch_ids)
            attachment_query = f"""
                SELECT Id, Name, ContentType, BodyLength, ParentId
                FROM Attachment
                WHERE ParentId IN ('{id_list}')
            """
            
            batch_attachments = self.query(attachment_query)
            all_attachments.extend(batch_attachments)
        
        if not all_attachments:
            logger.debug("No Attachments found")
            if progress_callback:
                progress_callback(DiscoveryProgress(
                    stage=DiscoveryStage.ATTACHMENTS,
                    stage_name="Fetching attachments",
                    current_batch=total_batches,
                    total_batches=total_batches,
                    items_found=0,
                    message="No attachments found",
                ))
            return []
        
        # Get parent record names (in batches)
        parent_names = self._get_record_names_batched(record_ids, progress_callback)
        
        files = []
        for attachment in all_attachments:
            # Extract extension from filename
            name = attachment["Name"]
            ext = name.rsplit(".", 1)[-1] if "." in name else ""
            
            files.append(FileMetadata(
                file_id=attachment["Id"],
                filename=name,
                file_extension=ext,
                content_size=attachment.get("BodyLength", 0),
                parent_id=attachment["ParentId"],
                parent_object=parent_object,
                parent_name=parent_names.get(attachment["ParentId"]),
                file_type="Attachment",
                download_url=f"{self.credentials.instance_url}/services/data/v{self._api_version}/sobjects/Attachment/{attachment['Id']}/Body",
            ))
        
        logger.info(f"Found {len(files)} Attachment files")
        return files
    
    def get_all_files_for_records(
        self,
        record_ids: List[str],
        parent_object: Optional[str] = None,
    ) -> List[FileMetadata]:
        """
        Get both ContentVersion and Attachment files for the given records.
        
        Args:
            record_ids: List of Salesforce record IDs
            parent_object: Optional parent object API name for metadata
            
        Returns:
            List of FileMetadata objects for all files
        """
        content_versions = self.get_content_versions_for_records(record_ids, parent_object)
        attachments = self.get_attachments_for_records(record_ids, parent_object)
        return content_versions + attachments
    
    def _get_record_names(self, record_ids: List[str]) -> Dict[str, str]:
        """
        Get the Name field value for a list of record IDs.
        
        Args:
            record_ids: List of Salesforce record IDs
            
        Returns:
            Dictionary mapping record ID to Name
        """
        # Delegate to batched version
        return self._get_record_names_batched(record_ids)
    
    def _get_record_names_batched(
        self, 
        record_ids: List[str],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> Dict[str, str]:
        """
        Get the Name field value for a list of record IDs using batched queries.
        
        Groups records by object type and queries in batches to avoid
        "URI Too Large" errors and improve performance.
        
        Args:
            record_ids: List of Salesforce record IDs
            progress_callback: Optional callback for progress updates
            
        Returns:
            Dictionary mapping record ID to Name
        """
        if not record_ids:
            return {}
        
        # Remove duplicates while preserving order
        unique_ids = list(dict.fromkeys(record_ids))
        
        # Group IDs by object prefix
        ids_by_object: Dict[str, List[str]] = {}
        for record_id in unique_ids:
            obj_prefix = record_id[:3]
            obj_name = self._get_object_from_prefix(obj_prefix)
            
            if obj_name:  # Skip if we can't determine the object
                if obj_name not in ids_by_object:
                    ids_by_object[obj_name] = []
                ids_by_object[obj_name].append(record_id)
        
        names = {}
        
        # Calculate total batches across all objects
        total_all_batches = sum(
            (len(ids) + self._batch_size - 1) // self._batch_size 
            for ids in ids_by_object.values()
        )
        current_batch_overall = 0
        
        # Query each object type in batches
        for obj_name, obj_ids in ids_by_object.items():
            total_batches = (len(obj_ids) + self._batch_size - 1) // self._batch_size
            
            for batch_num, batch_ids in enumerate(chunked(obj_ids, self._batch_size), 1):
                current_batch_overall += 1
                
                # Report progress (but don't spam - record names is minor)
                if progress_callback and batch_num == 1:
                    progress_callback(DiscoveryProgress(
                        stage=DiscoveryStage.RECORD_NAMES,
                        stage_name="Fetching record names",
                        current_batch=current_batch_overall,
                        total_batches=total_all_batches,
                        items_found=len(names),
                        message=f"Fetching {obj_name} record names...",
                    ))
                
                try:
                    id_list = "','".join(batch_ids)
                    query = f"SELECT Id, Name FROM {obj_name} WHERE Id IN ('{id_list}')"
                    results = self.query(query)
                    
                    for record in results:
                        names[record["Id"]] = record.get("Name", record["Id"])
                    
                except Exception as e:
                    logger.debug(f"Could not get names for {obj_name} batch {batch_num}: {e}")
                    # Fall back to using IDs as names for this batch
                    for record_id in batch_ids:
                        if record_id not in names:
                            names[record_id] = record_id
        
        # Fill in any missing IDs with the ID itself
        for record_id in unique_ids:
            if record_id not in names:
                names[record_id] = record_id
        
        return names
    
    def _get_object_from_prefix(self, prefix: str) -> str:
        """
        Get object API name from ID prefix (simplified mapping).
        
        Args:
            prefix: 3-character ID prefix
            
        Returns:
            Object API name or generic fallback
        """
        # Common prefix mappings
        prefix_map = {
            "001": "Account",
            "003": "Contact",
            "006": "Opportunity",
            "00Q": "Lead",
            "500": "Case",
            "00T": "Task",
            "00U": "Event",
            "005": "User",
            "00k": "Campaign",
            "00e": "CampaignMember",
            "a0": None,  # Custom objects - would need describe
        }
        
        return prefix_map.get(prefix, "Account")
    
    def download_file(self, file_metadata: FileMetadata) -> bytes:
        """
        Download a file's binary content.
        
        Args:
            file_metadata: FileMetadata object with download URL
            
        Returns:
            File content as bytes
        """
        logger.debug(f"Downloading file: {file_metadata.filename}")
        
        try:
            response = self._session.get(file_metadata.download_url)
            response.raise_for_status()
            logger.debug(f"Successfully downloaded {len(response.content)} bytes")
            return response.content
        except Exception as e:
            logger.error(f"Failed to download {file_metadata.filename}: {e}")
            raise
    
    def download_file_streaming(
        self,
        file_metadata: FileMetadata,
        chunk_size: int = 8192,
    ) -> Generator[bytes, None, None]:
        """
        Download a file's content in chunks (streaming).
        
        Args:
            file_metadata: FileMetadata object with download URL
            chunk_size: Size of each chunk in bytes
            
        Yields:
            Chunks of file content as bytes
        """
        logger.debug(f"Starting streaming download: {file_metadata.filename}")
        
        try:
            response = self._session.get(file_metadata.download_url, stream=True)
            response.raise_for_status()
            
            for chunk in response.iter_content(chunk_size=chunk_size):
                if chunk:
                    yield chunk
        except Exception as e:
            logger.error(f"Streaming download failed for {file_metadata.filename}: {e}")
            raise
    
    def test_connection(self) -> bool:
        """
        Test the connection to Salesforce.
        
        Returns:
            True if connection is valid, False otherwise
        """
        logger.debug("Testing Salesforce connection...")
        
        try:
            # Simple query to test connection
            self._sf.query("SELECT Id FROM User LIMIT 1")
            logger.debug("Connection test successful")
            return True
        except Exception as e:
            logger.warning(f"Connection test failed: {e}")
            return False
    
    def get_user_info(self) -> Dict[str, Any]:
        """
        Get information about the authenticated user.
        
        Returns:
            Dictionary with user information
        """
        user_id = self.credentials.user_id
        
        if not user_id:
            logger.debug("No user ID available")
            return {}
        
        try:
            result = self.query(
                f"SELECT Id, Name, Email, Username FROM User WHERE Id = '{user_id}'"
            )
            return result[0] if result else {}
        except Exception as e:
            logger.warning(f"Failed to get user info: {e}")
            return {}
