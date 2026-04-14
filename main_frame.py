"""
Main interface frame with tabs for different download modes.
"""

import customtkinter as ctk
from tkinter import filedialog
from typing import Optional, Callable, List, Dict
import pandas as pd
import os

from auth.oauth_handler import OAuthCredentials
from services.salesforce_client import SalesforceClient, FileMetadata
from services.query_builder import QueryBuilder, QueryConfig, DownloadMode


class ObjectBrowserTab(ctk.CTkFrame):
    """Tab for browsing objects and downloading all/filtered files."""
    
    def __init__(self, parent, sf_client: SalesforceClient, **kwargs):
        super().__init__(parent, **kwargs)
        
        self.sf_client = sf_client
        self._selected_object: Optional[str] = None
        
        self._setup_ui()
        self._load_objects()
    
    def _setup_ui(self):
        """Set up the object browser UI."""
        self.grid_columnconfigure(0, weight=1)
        
        # Object selection
        self._obj_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._obj_frame.grid(row=0, column=0, padx=20, pady=20, sticky="ew")
        self._obj_frame.grid_columnconfigure(1, weight=1)
        
        self._obj_label = ctk.CTkLabel(
            self._obj_frame,
            text="Select Object:",
            font=ctk.CTkFont(size=14),
        )
        self._obj_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._obj_var = ctk.StringVar(value="")
        self._obj_dropdown = ctk.CTkComboBox(
            self._obj_frame,
            values=[],
            variable=self._obj_var,
            command=self._on_object_select,
            width=300,
        )
        self._obj_dropdown.grid(row=0, column=1, sticky="w")
        
        self._refresh_btn = ctk.CTkButton(
            self._obj_frame,
            text="Refresh",
            command=self._load_objects,
            width=80,
        )
        self._refresh_btn.grid(row=0, column=2, padx=(15, 0))
        
        # Filter section
        self._filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._filter_frame.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self._filter_frame.grid_columnconfigure(1, weight=1)
        
        self._filter_label = ctk.CTkLabel(
            self._filter_frame,
            text="Filter (WHERE):",
            font=ctk.CTkFont(size=14),
        )
        self._filter_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._filter_entry = ctk.CTkEntry(
            self._filter_frame,
            placeholder_text="Optional: CreatedDate = LAST_N_DAYS:30",
            width=500,
        )
        self._filter_entry.grid(row=0, column=1, sticky="ew")
        
        # Limit section
        self._limit_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._limit_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        self._limit_label = ctk.CTkLabel(
            self._limit_frame,
            text="Limit Records:",
            font=ctk.CTkFont(size=14),
        )
        self._limit_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._limit_entry = ctk.CTkEntry(
            self._limit_frame,
            placeholder_text="Optional: e.g., 100",
            width=100,
        )
        self._limit_entry.grid(row=0, column=1, sticky="w")
        
        # File type checkboxes
        self._filetype_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._filetype_frame.grid(row=3, column=0, padx=20, pady=10, sticky="ew")
        
        self._filetype_label = ctk.CTkLabel(
            self._filetype_frame,
            text="Include:",
            font=ctk.CTkFont(size=14),
        )
        self._filetype_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._include_cv_var = ctk.BooleanVar(value=True)
        self._include_cv_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="ContentVersion (Files)",
            variable=self._include_cv_var,
        )
        self._include_cv_cb.grid(row=0, column=1, padx=(0, 20))
        
        self._include_att_var = ctk.BooleanVar(value=True)
        self._include_att_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="Attachments",
            variable=self._include_att_var,
        )
        self._include_att_cb.grid(row=0, column=2)
        
        # Preview text
        self._preview_label = ctk.CTkLabel(
            self,
            text="Generated Query:",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._preview_label.grid(row=4, column=0, padx=20, pady=(20, 5), sticky="w")
        
        self._preview_text = ctk.CTkTextbox(self, height=60, state="disabled")
        self._preview_text.grid(row=5, column=0, padx=20, pady=(0, 10), sticky="ew")
    
    def _load_objects(self):
        """Load available objects from Salesforce."""
        try:
            objects = self.sf_client.get_object_list()
            # Filter to common objects for better UX
            common_objects = [
                "Account", "Contact", "Case", "Opportunity", "Lead",
                "Task", "Event", "Campaign", "Contract", "Order",
            ]
            # Put common objects first, then the rest
            sorted_objects = [o for o in common_objects if o in objects]
            sorted_objects.extend([o for o in objects if o not in common_objects])
            
            self._obj_dropdown.configure(values=sorted_objects)
        except Exception as e:
            pass  # Silent fail, user can retry
    
    def _on_object_select(self, selection: str):
        """Handle object selection."""
        self._selected_object = selection
        self._update_preview()
    
    def _update_preview(self):
        """Update the query preview."""
        if not self._selected_object:
            return
        
        query = f"SELECT Id, Name FROM {self._selected_object}"
        
        filter_val = self._filter_entry.get().strip()
        if filter_val:
            if filter_val.upper().startswith("WHERE "):
                filter_val = filter_val[6:]
            query += f" WHERE {filter_val}"
        
        limit_val = self._limit_entry.get().strip()
        if limit_val and limit_val.isdigit():
            query += f" LIMIT {limit_val}"
        
        self._preview_text.configure(state="normal")
        self._preview_text.delete("1.0", "end")
        self._preview_text.insert("1.0", query)
        self._preview_text.configure(state="disabled")
    
    def get_config(self) -> Optional[QueryConfig]:
        """Get the current query configuration."""
        if not self._selected_object:
            return None
        
        filter_val = self._filter_entry.get().strip()
        limit_val = self._limit_entry.get().strip()
        
        return QueryConfig(
            mode=DownloadMode.FILTERED if filter_val else DownloadMode.ALL_FROM_OBJECT,
            object_name=self._selected_object,
            filter_criteria=filter_val if filter_val else None,
            include_content_versions=self._include_cv_var.get(),
            include_attachments=self._include_att_var.get(),
            limit=int(limit_val) if limit_val and limit_val.isdigit() else None,
        )


class SOQLQueryTab(ctk.CTkFrame):
    """Tab for entering custom SOQL queries."""
    
    def __init__(self, parent, sf_client: SalesforceClient, **kwargs):
        super().__init__(parent, **kwargs)
        
        self.sf_client = sf_client
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the SOQL query UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # Instructions
        self._instr_label = ctk.CTkLabel(
            self,
            text="Enter a SOQL query to select records. The query must return Id field.",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._instr_label.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")
        
        # Query text area
        self._query_text = ctk.CTkTextbox(self, height=150)
        self._query_text.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        self._query_text.insert(
            "1.0",
            "SELECT Id, Name FROM Account WHERE CreatedDate = LAST_N_DAYS:30"
        )
        
        # File type checkboxes
        self._filetype_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._filetype_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        self._filetype_label = ctk.CTkLabel(
            self._filetype_frame,
            text="Include:",
            font=ctk.CTkFont(size=14),
        )
        self._filetype_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._include_cv_var = ctk.BooleanVar(value=True)
        self._include_cv_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="ContentVersion (Files)",
            variable=self._include_cv_var,
        )
        self._include_cv_cb.grid(row=0, column=1, padx=(0, 20))
        
        self._include_att_var = ctk.BooleanVar(value=True)
        self._include_att_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="Attachments",
            variable=self._include_att_var,
        )
        self._include_att_cb.grid(row=0, column=2)
        
        # Test query button
        self._test_btn = ctk.CTkButton(
            self,
            text="Test Query",
            command=self._test_query,
            width=120,
        )
        self._test_btn.grid(row=3, column=0, padx=20, pady=10, sticky="w")
        
        # Result label
        self._result_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._result_label.grid(row=4, column=0, padx=20, pady=5, sticky="w")
    
    def _test_query(self):
        """Test the SOQL query."""
        query = self._query_text.get("1.0", "end").strip()
        
        if not query:
            self._result_label.configure(text="Please enter a query", text_color="red")
            return
        
        try:
            # Add LIMIT 1 for testing
            test_query = query
            if "LIMIT" not in query.upper():
                test_query += " LIMIT 1"
            
            records = self.sf_client.query(test_query)
            self._result_label.configure(
                text=f"Query valid! Found {len(records)} record(s) in test.",
                text_color="green"
            )
        except Exception as e:
            self._result_label.configure(
                text=f"Error: {str(e)[:100]}",
                text_color="red"
            )
    
    def get_config(self) -> Optional[QueryConfig]:
        """Get the current query configuration."""
        query = self._query_text.get("1.0", "end").strip()
        
        if not query:
            return None
        
        return QueryConfig(
            mode=DownloadMode.CUSTOM_SOQL,
            custom_soql=query,
            include_content_versions=self._include_cv_var.get(),
            include_attachments=self._include_att_var.get(),
        )


class CSVImportTab(ctk.CTkFrame):
    """Tab for importing records from CSV file."""
    
    def __init__(self, parent, sf_client: SalesforceClient, **kwargs):
        super().__init__(parent, **kwargs)
        
        self.sf_client = sf_client
        self._csv_data: Optional[pd.DataFrame] = None
        self._parsed_records: dict = {}
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the CSV import UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)
        
        # Instructions
        self._instr_label = ctk.CTkLabel(
            self,
            text="Import a CSV file with columns: Object, RecordId",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._instr_label.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="w")
        
        # File selection
        self._file_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._file_frame.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self._file_frame.grid_columnconfigure(1, weight=1)
        
        self._browse_btn = ctk.CTkButton(
            self._file_frame,
            text="Browse...",
            command=self._browse_file,
            width=100,
        )
        self._browse_btn.grid(row=0, column=0, padx=(0, 15))
        
        self._file_label = ctk.CTkLabel(
            self._file_frame,
            text="No file selected",
            font=ctk.CTkFont(size=12),
        )
        self._file_label.grid(row=0, column=1, sticky="w")
        
        # File type checkboxes
        self._filetype_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._filetype_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        
        self._filetype_label = ctk.CTkLabel(
            self._filetype_frame,
            text="Include:",
            font=ctk.CTkFont(size=14),
        )
        self._filetype_label.grid(row=0, column=0, padx=(0, 15), sticky="w")
        
        self._include_cv_var = ctk.BooleanVar(value=True)
        self._include_cv_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="ContentVersion (Files)",
            variable=self._include_cv_var,
        )
        self._include_cv_cb.grid(row=0, column=1, padx=(0, 20))
        
        self._include_att_var = ctk.BooleanVar(value=True)
        self._include_att_cb = ctk.CTkCheckBox(
            self._filetype_frame,
            text="Attachments",
            variable=self._include_att_var,
        )
        self._include_att_cb.grid(row=0, column=2)
        
        # Preview table
        self._preview_label = ctk.CTkLabel(
            self,
            text="Preview:",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._preview_label.grid(row=3, column=0, padx=20, pady=(20, 5), sticky="nw")
        
        self._preview_text = ctk.CTkTextbox(self, height=150, state="disabled")
        self._preview_text.grid(row=4, column=0, padx=20, pady=(0, 10), sticky="nsew")
        
        # Stats label
        self._stats_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._stats_label.grid(row=5, column=0, padx=20, pady=5, sticky="w")
    
    def _browse_file(self):
        """Open file browser to select CSV."""
        filepath = filedialog.askopenfilename(
            title="Select CSV File",
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        
        if filepath:
            self._load_csv(filepath)
    
    def _load_csv(self, filepath: str):
        """Load and parse CSV file."""
        try:
            self._csv_data = pd.read_csv(filepath)
            self._file_label.configure(text=os.path.basename(filepath))
            
            # Parse records
            query_builder = QueryBuilder()
            self._parsed_records = query_builder.parse_csv_records(
                self._csv_data.to_dict("records")
            )
            
            # Update preview
            self._update_preview()
            
            # Update stats
            total_records = sum(len(ids) for ids in self._parsed_records.values())
            objects = list(self._parsed_records.keys())
            self._stats_label.configure(
                text=f"Found {total_records} records across {len(objects)} object(s): {', '.join(objects)}",
                text_color="green"
            )
            
        except Exception as e:
            self._file_label.configure(text="Error loading file")
            self._stats_label.configure(text=f"Error: {str(e)}", text_color="red")
    
    def _update_preview(self):
        """Update the preview text."""
        if self._csv_data is None:
            return
        
        self._preview_text.configure(state="normal")
        self._preview_text.delete("1.0", "end")
        
        # Show first 10 rows
        preview = self._csv_data.head(10).to_string(index=False)
        self._preview_text.insert("1.0", preview)
        
        if len(self._csv_data) > 10:
            self._preview_text.insert("end", f"\n\n... and {len(self._csv_data) - 10} more rows")
        
        self._preview_text.configure(state="disabled")
    
    def get_config(self) -> Optional[QueryConfig]:
        """Get the current query configuration."""
        if not self._parsed_records:
            return None
        
        # Flatten all record IDs
        all_ids = []
        for ids in self._parsed_records.values():
            all_ids.extend(ids)
        
        return QueryConfig(
            mode=DownloadMode.CSV_IMPORT,
            record_ids=all_ids,
            include_content_versions=self._include_cv_var.get(),
            include_attachments=self._include_att_var.get(),
        )
    
    def get_parsed_records(self) -> dict:
        """Get parsed records by object."""
        return self._parsed_records


class MainFrame(ctk.CTkFrame):
    """
    Main frame with tabbed interface for download modes.
    """
    
    def __init__(
        self,
        parent,
        credentials: OAuthCredentials,
        sf_client: SalesforceClient,
        on_fetch_files: Optional[Callable[[QueryConfig, Optional[dict]], None]] = None,
        on_logout: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        super().__init__(parent, **kwargs)
        
        self.credentials = credentials
        self.sf_client = sf_client  # Use shared client from App
        self._on_fetch_files = on_fetch_files
        self._on_logout = on_logout
        
        # Initialize query builder
        self.query_builder = QueryBuilder()
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the main UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # Header
        self._header_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._header_frame.grid(row=0, column=0, padx=20, pady=10, sticky="ew")
        self._header_frame.grid_columnconfigure(1, weight=1)
        
        # User info
        user_info = self.sf_client.get_user_info()
        user_display = user_info.get("Name", "Connected")
        
        self._user_label = ctk.CTkLabel(
            self._header_frame,
            text=f"Logged in as: {user_display}",
            font=ctk.CTkFont(size=12),
        )
        self._user_label.grid(row=0, column=0, sticky="w")
        
        self._instance_label = ctk.CTkLabel(
            self._header_frame,
            text=f"Instance: {self.credentials.instance_url}",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._instance_label.grid(row=1, column=0, sticky="w")
        
        # Logout button
        self._logout_btn = ctk.CTkButton(
            self._header_frame,
            text="Logout",
            command=self._on_logout_click,
            width=80,
            fg_color="transparent",
            border_width=1,
        )
        self._logout_btn.grid(row=0, column=2, rowspan=2, padx=10)
        
        # Tabview
        self._tabview = ctk.CTkTabview(self)
        self._tabview.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        
        # Add tabs
        self._tabview.add("Object Browser")
        self._tabview.add("SOQL Query")
        self._tabview.add("CSV Import")
        
        # Configure tab content
        for tab_name in ["Object Browser", "SOQL Query", "CSV Import"]:
            self._tabview.tab(tab_name).grid_columnconfigure(0, weight=1)
            self._tabview.tab(tab_name).grid_rowconfigure(0, weight=1)
        
        # Object Browser Tab
        self._object_tab = ObjectBrowserTab(
            self._tabview.tab("Object Browser"),
            self.sf_client,
        )
        self._object_tab.grid(row=0, column=0, sticky="nsew")
        
        # SOQL Query Tab
        self._soql_tab = SOQLQueryTab(
            self._tabview.tab("SOQL Query"),
            self.sf_client,
        )
        self._soql_tab.grid(row=0, column=0, sticky="nsew")
        
        # CSV Import Tab
        self._csv_tab = CSVImportTab(
            self._tabview.tab("CSV Import"),
            self.sf_client,
        )
        self._csv_tab.grid(row=0, column=0, sticky="nsew")
        
        # Bottom action bar
        self._action_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._action_frame.grid(row=2, column=0, padx=20, pady=20, sticky="ew")
        self._action_frame.grid_columnconfigure(0, weight=1)
        
        # Fetch files button
        self._fetch_btn = ctk.CTkButton(
            self._action_frame,
            text="Fetch File List",
            command=self._fetch_files,
            width=150,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._fetch_btn.grid(row=0, column=1, padx=10)
        
        # Status
        self._status_label = ctk.CTkLabel(
            self._action_frame,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=0, sticky="w")
    
    def _on_logout_click(self):
        """Handle logout button click."""
        if self._on_logout:
            self._on_logout()
    
    def _fetch_files(self):
        """Fetch files based on current tab configuration."""
        current_tab = self._tabview.get()
        
        # Get config from active tab
        config = None
        parsed_records = None
        
        if current_tab == "Object Browser":
            config = self._object_tab.get_config()
        elif current_tab == "SOQL Query":
            config = self._soql_tab.get_config()
        elif current_tab == "CSV Import":
            config = self._csv_tab.get_config()
            parsed_records = self._csv_tab.get_parsed_records()
        
        if not config:
            self._show_status("Please configure your selection first", "red")
            return
        
        # Pass config to App for discovery flow
        if self._on_fetch_files:
            self._on_fetch_files(config, parsed_records)
    
    def _show_status(self, message: str, color: str = "white"):
        """Show status message."""
        self._status_label.configure(text=message, text_color=color)

