"""
SOQL Query Builder for Salesforce file downloads.
"""

from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum
import re


class DownloadMode(Enum):
    """Enum for different download modes."""
    ALL_FROM_OBJECT = "all_from_object"
    FILTERED = "filtered"
    CUSTOM_SOQL = "custom_soql"
    CSV_IMPORT = "csv_import"


@dataclass
class QueryConfig:
    """Configuration for building a query."""
    mode: DownloadMode
    object_name: Optional[str] = None
    filter_criteria: Optional[str] = None
    custom_soql: Optional[str] = None
    record_ids: Optional[List[str]] = None
    include_content_versions: bool = True
    include_attachments: bool = True
    limit: Optional[int] = None


class QueryBuilder:
    """
    Builds SOQL queries for retrieving file information from Salesforce.
    
    Supports multiple query modes:
    - All files from an object
    - Files with filter criteria
    - Custom SOQL queries
    - Records from CSV input
    """
    
    def __init__(self):
        pass
    
    def build_record_query(self, config: QueryConfig) -> str:
        """
        Build a SOQL query to get record IDs based on configuration.
        
        Args:
            config: QueryConfig object with query parameters
            
        Returns:
            SOQL query string for retrieving records
        """
        if config.mode == DownloadMode.CUSTOM_SOQL:
            return self._validate_and_clean_soql(config.custom_soql or "")
        
        if config.mode == DownloadMode.CSV_IMPORT:
            # For CSV import, we already have record IDs
            return ""
        
        if not config.object_name:
            raise ValueError("Object name is required for this query mode")
        
        # Build base query
        query = f"SELECT Id, Name FROM {config.object_name}"
        
        # Add filter criteria if provided
        if config.mode == DownloadMode.FILTERED and config.filter_criteria:
            where_clause = self._sanitize_where_clause(config.filter_criteria)
            query += f" WHERE {where_clause}"
        
        # Add limit if specified
        if config.limit:
            query += f" LIMIT {config.limit}"
        
        return query
    
    def build_content_document_link_query(self, record_ids: List[str]) -> str:
        """
        Build query to get ContentDocumentLinks for given record IDs.
        
        Args:
            record_ids: List of parent record IDs
            
        Returns:
            SOQL query string
        """
        if not record_ids:
            raise ValueError("Record IDs are required")
        
        id_list = "','".join(record_ids)
        return f"""
            SELECT ContentDocumentId, LinkedEntityId
            FROM ContentDocumentLink
            WHERE LinkedEntityId IN ('{id_list}')
        """.strip()
    
    def build_content_version_query(self, content_document_ids: List[str]) -> str:
        """
        Build query to get ContentVersions for given ContentDocument IDs.
        
        Args:
            content_document_ids: List of ContentDocument IDs
            
        Returns:
            SOQL query string
        """
        if not content_document_ids:
            raise ValueError("ContentDocument IDs are required")
        
        id_list = "','".join(content_document_ids)
        return f"""
            SELECT Id, Title, FileExtension, ContentSize, ContentDocumentId,
                   FileType, PathOnClient
            FROM ContentVersion
            WHERE ContentDocumentId IN ('{id_list}')
            AND IsLatest = true
        """.strip()
    
    def build_attachment_query(self, parent_ids: List[str]) -> str:
        """
        Build query to get Attachments for given parent record IDs.
        
        Args:
            parent_ids: List of parent record IDs
            
        Returns:
            SOQL query string
        """
        if not parent_ids:
            raise ValueError("Parent IDs are required")
        
        id_list = "','".join(parent_ids)
        return f"""
            SELECT Id, Name, ContentType, BodyLength, ParentId
            FROM Attachment
            WHERE ParentId IN ('{id_list}')
        """.strip()
    
    def _validate_and_clean_soql(self, soql: str) -> str:
        """
        Validate and clean a custom SOQL query.
        
        Args:
            soql: Raw SOQL query string
            
        Returns:
            Cleaned SOQL query string
            
        Raises:
            ValueError: If query is invalid
        """
        if not soql or not soql.strip():
            raise ValueError("SOQL query cannot be empty")
        
        soql = soql.strip()
        
        # Basic validation - must start with SELECT
        if not soql.upper().startswith("SELECT"):
            raise ValueError("SOQL query must start with SELECT")
        
        # Check for dangerous operations (basic protection)
        dangerous_keywords = ["INSERT", "UPDATE", "DELETE", "UPSERT", "MERGE"]
        upper_soql = soql.upper()
        
        for keyword in dangerous_keywords:
            if keyword in upper_soql:
                raise ValueError(f"SOQL query cannot contain {keyword} operations")
        
        return soql
    
    def _sanitize_where_clause(self, where_clause: str) -> str:
        """
        Sanitize a WHERE clause for use in SOQL.
        
        Args:
            where_clause: Raw WHERE clause (without WHERE keyword)
            
        Returns:
            Sanitized WHERE clause
        """
        if not where_clause:
            return ""
        
        # Remove leading WHERE if user included it
        clause = where_clause.strip()
        if clause.upper().startswith("WHERE "):
            clause = clause[6:]
        
        return clause.strip()
    
    def parse_csv_records(
        self,
        csv_data: List[Dict[str, str]],
    ) -> Dict[str, List[str]]:
        """
        Parse CSV data to extract object names and record IDs.
        
        Expected CSV format:
        Object,RecordId
        Account,001xxx
        Case,500xxx
        
        Args:
            csv_data: List of dictionaries from CSV parsing
            
        Returns:
            Dictionary mapping object names to lists of record IDs
        """
        result: Dict[str, List[str]] = {}
        
        for row in csv_data:
            # Try different column name variations
            obj_name = (
                row.get("Object") or 
                row.get("object") or 
                row.get("ObjectName") or 
                row.get("object_name") or
                row.get("SObject") or
                row.get("sobject")
            )
            
            record_id = (
                row.get("RecordId") or 
                row.get("record_id") or 
                row.get("Id") or 
                row.get("id") or
                row.get("ID")
            )
            
            if obj_name and record_id:
                obj_name = obj_name.strip()
                record_id = record_id.strip()
                
                if obj_name not in result:
                    result[obj_name] = []
                
                # Validate ID format (15 or 18 characters, alphanumeric)
                if self._is_valid_salesforce_id(record_id):
                    result[obj_name].append(record_id)
        
        return result
    
    def _is_valid_salesforce_id(self, sf_id: str) -> bool:
        """
        Validate a Salesforce ID format.
        
        Args:
            sf_id: Salesforce ID to validate
            
        Returns:
            True if valid, False otherwise
        """
        if not sf_id:
            return False
        
        sf_id = sf_id.strip()
        
        # Must be 15 or 18 characters
        if len(sf_id) not in (15, 18):
            return False
        
        # Must be alphanumeric
        if not re.match(r'^[a-zA-Z0-9]+$', sf_id):
            return False
        
        return True
    
    def extract_ids_from_soql_result(
        self,
        records: List[Dict[str, Any]],
        id_field: str = "Id",
    ) -> List[str]:
        """
        Extract ID values from SOQL query results.
        
        Args:
            records: List of record dictionaries from SOQL query
            id_field: Name of the ID field to extract
            
        Returns:
            List of ID values
        """
        ids = []
        
        for record in records:
            if id_field in record and record[id_field]:
                ids.append(record[id_field])
        
        return ids
    
    def get_sample_queries(self, object_name: str) -> List[Dict[str, str]]:
        """
        Get sample SOQL queries for an object.
        
        Args:
            object_name: API name of the object
            
        Returns:
            List of dictionaries with 'name' and 'query' keys
        """
        return [
            {
                "name": f"All {object_name} records",
                "query": f"SELECT Id, Name FROM {object_name}",
            },
            {
                "name": f"Recent {object_name} (last 30 days)",
                "query": f"SELECT Id, Name FROM {object_name} WHERE CreatedDate = LAST_N_DAYS:30",
            },
            {
                "name": f"My {object_name} records",
                "query": f"SELECT Id, Name FROM {object_name} WHERE OwnerId = 'YOUR_USER_ID'",
            },
            {
                "name": f"{object_name} with Attachments",
                "query": f"SELECT Id, Name, (SELECT Id FROM Attachments) FROM {object_name}",
            },
        ]

