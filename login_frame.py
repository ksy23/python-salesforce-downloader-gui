"""
Login frame for Salesforce authentication (OAuth and Username/Password).
"""

import customtkinter as ctk
from typing import Optional, Callable
import threading

from config.settings import SF_PRODUCTION_URL, SF_SANDBOX_URL
from auth.oauth_handler import OAuthHandler, OAuthCredentials, AuthMethod


class LoginFrame(ctk.CTkFrame):
    """
    Login frame with Salesforce authentication.
    
    Features:
    - Two authentication methods: OAuth and Username/Password
    - URL input with environment presets
    - Consumer Key/Secret inputs (OAuth)
    - Username/Password/Security Token inputs (Credentials)
    - Connect button to initiate authentication
    - Status display
    """
    
    def __init__(
        self,
        parent,
        on_login_success: Optional[Callable[[OAuthCredentials], None]] = None,
        on_settings: Optional[Callable[[], None]] = None,
        **kwargs
    ):
        """
        Initialize the login frame.
        
        Args:
            parent: Parent widget
            on_login_success: Callback when login succeeds
            on_settings: Callback to open settings dialog
        """
        super().__init__(parent, **kwargs)
        
        self._on_login_success = on_login_success
        self._on_settings = on_settings
        self._oauth_handler = OAuthHandler()
        self._is_connecting = False
        self._auth_method = AuthMethod.OAUTH
        
        self._setup_ui()
    
    def _setup_ui(self):
        """Set up the login UI components."""
        # Configure grid
        self.grid_columnconfigure(0, weight=1)
        
        # Settings button in top-right corner
        self._settings_btn = ctk.CTkButton(
            self,
            text="⚙ Settings",
            command=self._on_settings_click,
            width=100,
            height=30,
            fg_color="transparent",
            border_width=1,
            font=ctk.CTkFont(size=12),
        )
        self._settings_btn.place(relx=1.0, x=-20, y=15, anchor="ne")
        
        # Title
        self._title_label = ctk.CTkLabel(
            self,
            text="Salesforce Document Downloader",
            font=ctk.CTkFont(size=28, weight="bold"),
        )
        self._title_label.grid(row=0, column=0, pady=(40, 10), padx=40)
        
        # Subtitle
        self._subtitle_label = ctk.CTkLabel(
            self,
            text="Connect to your Salesforce org to download documents and attachments",
            font=ctk.CTkFont(size=14),
            text_color="gray",
        )
        self._subtitle_label.grid(row=1, column=0, pady=(0, 20), padx=40)
        
        # Auth method selector (segmented button)
        self._auth_method_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._auth_method_frame.grid(row=2, column=0, pady=(0, 10))
        
        self._auth_method_var = ctk.StringVar(value="OAuth")
        self._auth_method_selector = ctk.CTkSegmentedButton(
            self._auth_method_frame,
            values=["OAuth", "Username/Password"],
            variable=self._auth_method_var,
            command=self._on_auth_method_change,
            font=ctk.CTkFont(size=13),
        )
        self._auth_method_selector.pack()
        
        # Create tabview for different auth forms
        self._tabview = ctk.CTkTabview(self, width=550, height=280)
        self._tabview.grid(row=3, column=0, padx=40, pady=10)
        self._tabview._segmented_button.grid_forget()  # Hide the tab buttons
        
        # OAuth Tab
        self._oauth_tab = self._tabview.add("OAuth")
        self._setup_oauth_form()
        
        # Credentials Tab
        self._creds_tab = self._tabview.add("Credentials")
        self._setup_credentials_form()
        
        # Set initial tab
        self._tabview.set("OAuth")
        
        # Connect button
        self._connect_btn = ctk.CTkButton(
            self,
            text="Connect to Salesforce",
            command=self._on_connect,
            width=200,
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
        )
        self._connect_btn.grid(row=4, column=0, pady=20)
        
        # Status label
        self._status_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=5, column=0, pady=5)
        
        # Progress indicator
        self._progress = ctk.CTkProgressBar(self, width=300)
        self._progress.grid(row=6, column=0, pady=5)
        self._progress.set(0)
        self._progress.grid_remove()  # Hidden by default
        
        # Help text
        self._help_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._help_frame.grid(row=7, column=0, pady=10, padx=40)
        
        self._help_label = ctk.CTkLabel(
            self._help_frame,
            text="Need a Connected App? Create one in Salesforce Setup > App Manager",
            font=ctk.CTkFont(size=12),
            text_color="gray",
        )
        self._help_label.pack()
        
        self._callback_label = ctk.CTkLabel(
            self._help_frame,
            text="Callback URL: http://localhost:8400/oauth/callback",
            font=ctk.CTkFont(size=11),
            text_color="gray",
        )
        self._callback_label.pack(pady=(5, 0))
    
    def _setup_oauth_form(self):
        """Set up the OAuth authentication form."""
        self._oauth_tab.grid_columnconfigure(1, weight=1)
        
        # Environment selection
        self._env_label = ctk.CTkLabel(
            self._oauth_tab,
            text="Environment:",
            font=ctk.CTkFont(size=14),
        )
        self._env_label.grid(row=0, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._env_var = ctk.StringVar(value="Production")
        self._env_dropdown = ctk.CTkOptionMenu(
            self._oauth_tab,
            values=["Production", "Sandbox", "Custom Domain"],
            variable=self._env_var,
            command=self._on_env_change,
            width=200,
        )
        self._env_dropdown.grid(row=0, column=1, pady=8, sticky="w")
        
        # Salesforce URL
        self._url_label = ctk.CTkLabel(
            self._oauth_tab,
            text="Salesforce URL:",
            font=ctk.CTkFont(size=14),
        )
        self._url_label.grid(row=1, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._url_entry = ctk.CTkEntry(
            self._oauth_tab,
            placeholder_text="https://login.salesforce.com",
            width=350,
        )
        self._url_entry.grid(row=1, column=1, pady=8, sticky="ew")
        self._url_entry.insert(0, SF_PRODUCTION_URL)
        
        # Consumer Key
        self._key_label = ctk.CTkLabel(
            self._oauth_tab,
            text="Consumer Key:",
            font=ctk.CTkFont(size=14),
        )
        self._key_label.grid(row=2, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._key_entry = ctk.CTkEntry(
            self._oauth_tab,
            placeholder_text="Connected App Consumer Key",
            width=350,
        )
        self._key_entry.grid(row=2, column=1, pady=8, sticky="ew")
        
        # Consumer Secret
        self._secret_label = ctk.CTkLabel(
            self._oauth_tab,
            text="Consumer Secret:",
            font=ctk.CTkFont(size=14),
        )
        self._secret_label.grid(row=3, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._oauth_secret_frame = ctk.CTkFrame(self._oauth_tab, fg_color="transparent")
        self._oauth_secret_frame.grid(row=3, column=1, pady=8, sticky="ew")
        self._oauth_secret_frame.grid_columnconfigure(0, weight=1)
        
        self._secret_entry = ctk.CTkEntry(
            self._oauth_secret_frame,
            placeholder_text="Connected App Consumer Secret",
            width=280,
            show="*",
        )
        self._secret_entry.grid(row=0, column=0, sticky="ew")
        
        # Show/hide secret toggle
        self._show_secret_var = ctk.BooleanVar(value=False)
        self._show_secret_cb = ctk.CTkCheckBox(
            self._oauth_secret_frame,
            text="Show",
            variable=self._show_secret_var,
            command=self._toggle_secret_visibility,
            width=60,
        )
        self._show_secret_cb.grid(row=0, column=1, padx=(10, 0))
    
    def _setup_credentials_form(self):
        """Set up the username/password authentication form."""
        self._creds_tab.grid_columnconfigure(1, weight=1)
        
        # Environment selection (credentials)
        self._creds_env_label = ctk.CTkLabel(
            self._creds_tab,
            text="Environment:",
            font=ctk.CTkFont(size=14),
        )
        self._creds_env_label.grid(row=0, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._creds_env_var = ctk.StringVar(value="Production")
        self._creds_env_dropdown = ctk.CTkOptionMenu(
            self._creds_tab,
            values=["Production", "Sandbox", "Custom Domain"],
            variable=self._creds_env_var,
            command=self._on_creds_env_change,
            width=200,
        )
        self._creds_env_dropdown.grid(row=0, column=1, pady=8, sticky="w")
        
        # Custom domain entry (hidden by default)
        self._custom_domain_label = ctk.CTkLabel(
            self._creds_tab,
            text="Custom Domain:",
            font=ctk.CTkFont(size=14),
        )
        self._custom_domain_entry = ctk.CTkEntry(
            self._creds_tab,
            placeholder_text="mycompany.my.salesforce.com",
            width=350,
        )
        # Initially hidden
        
        # Username
        self._username_label = ctk.CTkLabel(
            self._creds_tab,
            text="Username:",
            font=ctk.CTkFont(size=14),
        )
        self._username_label.grid(row=2, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._username_entry = ctk.CTkEntry(
            self._creds_tab,
            placeholder_text="your.email@company.com",
            width=350,
        )
        self._username_entry.grid(row=2, column=1, pady=8, sticky="ew")
        
        # Password
        self._password_label = ctk.CTkLabel(
            self._creds_tab,
            text="Password:",
            font=ctk.CTkFont(size=14),
        )
        self._password_label.grid(row=3, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._password_frame = ctk.CTkFrame(self._creds_tab, fg_color="transparent")
        self._password_frame.grid(row=3, column=1, pady=8, sticky="ew")
        self._password_frame.grid_columnconfigure(0, weight=1)
        
        self._password_entry = ctk.CTkEntry(
            self._password_frame,
            placeholder_text="Your Salesforce password",
            width=280,
            show="*",
        )
        self._password_entry.grid(row=0, column=0, sticky="ew")
        
        # Show/hide password toggle
        self._show_password_var = ctk.BooleanVar(value=False)
        self._show_password_cb = ctk.CTkCheckBox(
            self._password_frame,
            text="Show",
            variable=self._show_password_var,
            command=self._toggle_password_visibility,
            width=60,
        )
        self._show_password_cb.grid(row=0, column=1, padx=(10, 0))
        
        # Security Token
        self._token_label = ctk.CTkLabel(
            self._creds_tab,
            text="Security Token:",
            font=ctk.CTkFont(size=14),
        )
        self._token_label.grid(row=4, column=0, pady=8, padx=(0, 15), sticky="e")
        
        self._token_entry = ctk.CTkEntry(
            self._creds_tab,
            placeholder_text="Optional (required if IP not whitelisted)",
            width=350,
        )
        self._token_entry.grid(row=4, column=1, pady=8, sticky="ew")
    
    def _on_auth_method_change(self, value: str):
        """Handle auth method selector change."""
        if value == "OAuth":
            self._auth_method = AuthMethod.OAUTH
            self._tabview.set("OAuth")
            self._help_label.configure(
                text="Need a Connected App? Create one in Salesforce Setup > App Manager"
            )
            self._callback_label.configure(
                text="Callback URL: http://localhost:8400/oauth/callback"
            )
            self._callback_label.pack()
        else:
            self._auth_method = AuthMethod.CREDENTIALS
            self._tabview.set("Credentials")
            self._help_label.configure(
                text="Get your Security Token from: Setup > Personal Information > Reset Security Token"
            )
            self._callback_label.pack_forget()
    
    def _on_creds_env_change(self, choice: str):
        """Handle environment dropdown change for credentials form."""
        if choice == "Custom Domain":
            # Show custom domain entry
            self._custom_domain_label.grid(row=1, column=0, pady=8, padx=(0, 15), sticky="e")
            self._custom_domain_entry.grid(row=1, column=1, pady=8, sticky="ew")
        else:
            # Hide custom domain entry
            self._custom_domain_label.grid_forget()
            self._custom_domain_entry.grid_forget()
    
    def _toggle_password_visibility(self):
        """Toggle password visibility."""
        if self._show_password_var.get():
            self._password_entry.configure(show="")
        else:
            self._password_entry.configure(show="*")
    
    def _on_env_change(self, choice: str):
        """Handle environment dropdown change."""
        self._url_entry.delete(0, "end")
        
        if choice == "Production":
            self._url_entry.insert(0, SF_PRODUCTION_URL)
        elif choice == "Sandbox":
            self._url_entry.insert(0, SF_SANDBOX_URL)
        else:
            self._url_entry.configure(placeholder_text="Enter your custom domain URL")
    
    def _toggle_secret_visibility(self):
        """Toggle consumer secret visibility."""
        if self._show_secret_var.get():
            self._secret_entry.configure(show="")
        else:
            self._secret_entry.configure(show="*")
    
    def _on_connect(self):
        """Handle connect button click."""
        if self._is_connecting:
            return
        
        if self._auth_method == AuthMethod.OAUTH:
            self._connect_oauth()
        else:
            self._connect_credentials()
    
    def _connect_oauth(self):
        """Connect using OAuth flow."""
        # Validate inputs
        url = self._url_entry.get().strip()
        client_id = self._key_entry.get().strip()
        client_secret = self._secret_entry.get().strip()
        
        if not url:
            self._show_error("Please enter Salesforce URL")
            return
       
        if not client_id:
            self._show_error("Please enter Consumer Key")
            return
        
        if not client_secret:
            self._show_error("Please enter Consumer Secret")
            return
        
        # Start authentication
        self._is_connecting = True
        self._connect_btn.configure(state="disabled", text="Connecting...")
        self._progress.grid()
        self._progress.configure(mode="indeterminate")
        self._progress.start()
        self._show_status("Opening browser for authentication...", "blue")
        
        # Start OAuth flow
        self._oauth_handler.authenticate(
            login_url=url,
            client_id=client_id,
            client_secret=client_secret,
            on_success=self._on_auth_success,
            on_error=self._on_auth_error,
        )
    
    def _connect_credentials(self):
        """Connect using username/password via simple_salesforce."""
        # Validate inputs
        username = self._username_entry.get().strip()
        password = self._password_entry.get().strip()
        security_token = self._token_entry.get().strip()
        env_choice = self._creds_env_var.get()
        
        if not username:
            self._show_error("Please enter Username")
            return
        
        if not password:
            self._show_error("Please enter Password")
            return
        
        # Determine domain and sandbox flag based on environment
        domain = "login"
        is_sandbox = False
        
        if env_choice == "Production":
            domain = "login"
            is_sandbox = False
        elif env_choice == "Sandbox":
            domain = "test"
            is_sandbox = True
        else:
            # Custom domain - extract subdomain
            custom_domain = self._custom_domain_entry.get().strip()
            if not custom_domain:
                self._show_error("Please enter Custom Domain")
                return
            
            # Clean up the domain
            custom_domain = custom_domain.replace("https://", "").replace("http://", "").rstrip("/")
            
            # Detect if this is a sandbox My Domain
            # Sandbox My Domain patterns:
            # - mycompany--sandboxname.sandbox.my.salesforce.com
            # - Contains '--' (sandbox naming convention)
            # - Contains '.sandbox.'
            is_sandbox = ('--' in custom_domain or '.sandbox.' in custom_domain or 
                         custom_domain.endswith('.sandbox'))
            
            # Extract the subdomain part
            if ".my.salesforce.com" in custom_domain:
                domain = custom_domain.split(".my.salesforce.com")[0]
            elif ".sandbox.salesforce.com" in custom_domain:
                domain = custom_domain.split(".sandbox.salesforce.com")[0]
            elif ".salesforce.com" in custom_domain:
                domain = custom_domain.split(".salesforce.com")[0]
            else:
                # Assume it's already just the subdomain
                domain = custom_domain
        
        # Start authentication
        self._is_connecting = True
        self._connect_btn.configure(state="disabled", text="Connecting...")
        self._progress.grid()
        self._progress.configure(mode="indeterminate")
        self._progress.start()
        self._show_status("Authenticating with Salesforce...", "blue")
        
        # Start credential authentication
        self._oauth_handler.authenticate_with_credentials(
            username=username,
            password=password,
            security_token=security_token,
            domain=domain,
            is_sandbox=is_sandbox,
            on_success=self._on_auth_success,
            on_error=self._on_auth_error,
        )
    
    def _on_auth_success(self, credentials: OAuthCredentials):
        """Handle successful authentication."""
        # Update UI from main thread
        self.after(0, lambda: self._handle_auth_success(credentials))
    
    def _handle_auth_success(self, credentials: OAuthCredentials):
        """Handle auth success in main thread."""
        self._is_connecting = False
        self._progress.stop()
        self._progress.grid_remove()
        self._connect_btn.configure(state="normal", text="Connect to Salesforce")
        self._show_status("Connected successfully!", "green")
        
        if self._on_login_success:
            self._on_login_success(credentials)
    
    def _on_auth_error(self, error: str):
        """Handle authentication error."""
        # Update UI from main thread
        self.after(0, lambda: self._handle_auth_error(error))
    
    def _handle_auth_error(self, error: str):
        """Handle auth error in main thread."""
        self._is_connecting = False
        self._progress.stop()
        self._progress.grid_remove()
        self._connect_btn.configure(state="normal", text="Connect to Salesforce")
        self._show_error(f"Authentication failed: {error}")
    
    def _show_status(self, message: str, color: str = "white"):
        """Show status message."""
        self._status_label.configure(text=message, text_color=color)
    
    def _show_error(self, message: str):
        """Show error message."""
        self._status_label.configure(text=message, text_color="red")
    
    def get_oauth_handler(self) -> OAuthHandler:
        """Get the OAuth handler instance."""
        return self._oauth_handler
    
    def _on_settings_click(self):
        """Handle settings button click."""
        if self._on_settings:
            self._on_settings()

