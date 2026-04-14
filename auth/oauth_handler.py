"""
OAuth Web Server Flow handler for Salesforce authentication.
Also supports username/password authentication via simple_salesforce.
"""

import threading
import webbrowser
import urllib.parse
from typing import Optional, Callable
from dataclasses import dataclass
from enum import Enum
from flask import Flask, request
import requests
from simple_salesforce import Salesforce, SalesforceLogin

from config.settings import (
    OAUTH_CALLBACK_PORT,
    OAUTH_CALLBACK_PATH,
    OAUTH_REDIRECT_URI,
    SF_API_VERSION,
)
from utils.logger import get_logger

logger = get_logger(__name__)


class AuthMethod(Enum):
    """Authentication method."""
    OAUTH = "oauth"
    CREDENTIALS = "credentials"


@dataclass
class OAuthCredentials:
    """Dataclass to hold OAuth credentials from Salesforce."""
    access_token: str
    refresh_token: Optional[str]
    instance_url: str
    token_type: str
    issued_at: str
    user_id: Optional[str] = None
    org_id: Optional[str] = None


class OAuthHandler:
    """
    Handles OAuth Web Server Flow for Salesforce authentication.
    
    This class manages the OAuth flow by:
    1. Opening a browser to the Salesforce authorization endpoint
    2. Running a local Flask server to catch the redirect with auth code
    3. Exchanging the auth code for access/refresh tokens
    """
    
    def __init__(self):
        self.credentials: Optional[OAuthCredentials] = None
        self._auth_code: Optional[str] = None
        self._auth_error: Optional[str] = None
        self._server_thread: Optional[threading.Thread] = None
        self._flask_app: Optional[Flask] = None
        self._shutdown_event = threading.Event()
        self._callback_received = threading.Event()
        
    def authenticate(
        self,
        login_url: str,
        client_id: str,
        client_secret: str,
        on_success: Optional[Callable[[OAuthCredentials], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """
        Start the OAuth authentication flow.
        
        Args:
            login_url: Salesforce login URL (e.g., https://login.salesforce.com)
            client_id: Connected App Consumer Key
            client_secret: Connected App Consumer Secret
            on_success: Callback function called on successful authentication
            on_error: Callback function called on authentication error
            
        Returns:
            True if authentication started successfully, False otherwise
        """
        logger.info(f"Starting OAuth authentication with {login_url}")
        
        self._auth_code = None
        self._auth_error = None
        self._callback_received.clear()
        self._shutdown_event.clear()
        
        # Start the local callback server
        self._start_callback_server()
        
        # Build and open the authorization URL
        auth_url = self._build_auth_url(login_url, client_id)
        logger.debug(f"Opening authorization URL in browser")
        webbrowser.open(auth_url)
        
        # Wait for callback in a separate thread to not block
        def wait_for_callback():
            # Wait for callback with timeout (5 minutes)
            logger.debug("Waiting for OAuth callback...")
            if self._callback_received.wait(timeout=300):
                if self._auth_code:
                    # Exchange code for tokens
                    try:
                        logger.debug("Received authorization code, exchanging for tokens")
                        self.credentials = self._exchange_code_for_tokens(
                            login_url, client_id, client_secret, self._auth_code
                        )
                        logger.info("OAuth authentication successful")
                        if on_success:
                            on_success(self.credentials)
                    except Exception as e:
                        self._auth_error = str(e)
                        logger.error(f"Token exchange failed: {e}")
                        if on_error:
                            on_error(self._auth_error)
                elif self._auth_error:
                    logger.error(f"OAuth error: {self._auth_error}")
                    if on_error:
                        on_error(self._auth_error)
            else:
                # Timeout
                logger.warning("OAuth authentication timed out")
                if on_error:
                    on_error("Authentication timed out. Please try again.")
            
            # Shutdown the callback server
            self._shutdown_callback_server()
        
        callback_thread = threading.Thread(target=wait_for_callback, daemon=True)
        callback_thread.start()
        
        return True
    
    def _build_auth_url(self, login_url: str, client_id: str) -> str:
        """Build the Salesforce OAuth authorization URL."""
        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": OAUTH_REDIRECT_URI,
            "scope": "api refresh_token id",
        }
        
        auth_endpoint = f"{login_url.rstrip('/')}/services/oauth2/authorize"
        return f"{auth_endpoint}?{urllib.parse.urlencode(params)}"
    
    def _start_callback_server(self):
        """Start the Flask server to handle OAuth callback."""
        self._flask_app = Flask(__name__)
        
        # Suppress Flask logging
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        
        @self._flask_app.route(OAUTH_CALLBACK_PATH)
        def oauth_callback():
            """Handle the OAuth callback from Salesforce."""
            code = request.args.get("code")
            error = request.args.get("error")
            error_description = request.args.get("error_description")
            
            if error:
                self._auth_error = error_description or error
                self._callback_received.set()
                return f"""
                <html>
                <head><title>Authentication Failed</title></head>
                <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                    <h1 style="color: #dc3545;">Authentication Failed</h1>
                    <p>{self._auth_error}</p>
                    <p>You can close this window and try again.</p>
                </body>
                </html>
                """
            
            if code:
                self._auth_code = code
                self._callback_received.set()
                return """
                <html>
                <head><title>Authentication Successful</title></head>
                <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                    <h1 style="color: #28a745;">Authentication Successful!</h1>
                    <p>You can close this window and return to the application.</p>
                    <script>setTimeout(function() { window.close(); }, 3000);</script>
                </body>
                </html>
                """
            
            self._auth_error = "No authorization code received"
            self._callback_received.set()
            return """
            <html>
            <head><title>Authentication Error</title></head>
            <body style="font-family: Arial, sans-serif; text-align: center; padding: 50px;">
                <h1 style="color: #dc3545;">Authentication Error</h1>
                <p>No authorization code was received.</p>
            </body>
            </html>
            """
        
        def run_server():
            """Run the Flask server."""
            self._flask_app.run(
                host="127.0.0.1",
                port=OAUTH_CALLBACK_PORT,
                debug=False,
                use_reloader=False,
                threaded=True,
            )
        
        self._server_thread = threading.Thread(target=run_server, daemon=True)
        self._server_thread.start()
    
    def _shutdown_callback_server(self):
        """Shutdown the Flask callback server."""
        self._shutdown_event.set()
        # The Flask server will be garbage collected as daemon thread
    
    def _exchange_code_for_tokens(
        self,
        login_url: str,
        client_id: str,
        client_secret: str,
        auth_code: str,
    ) -> OAuthCredentials:
        """
        Exchange the authorization code for access and refresh tokens.
        
        Args:
            login_url: Salesforce login URL
            client_id: Connected App Consumer Key
            client_secret: Connected App Consumer Secret
            auth_code: Authorization code from callback
            
        Returns:
            OAuthCredentials containing access token and other info
        """
        token_url = f"{login_url.rstrip('/')}/services/oauth2/token"
        
        data = {
            "grant_type": "authorization_code",
            "code": auth_code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": OAUTH_REDIRECT_URI,
        }
        
        response = requests.post(token_url, data=data)
        
        if response.status_code != 200:
            error_data = response.json()
            error_msg = error_data.get("error_description", error_data.get("error", "Unknown error"))
            raise Exception(f"Token exchange failed: {error_msg}")
        
        token_data = response.json()
        
        return OAuthCredentials(
            access_token=token_data["access_token"],
            refresh_token=token_data.get("refresh_token"),
            instance_url=token_data["instance_url"],
            token_type=token_data.get("token_type", "Bearer"),
            issued_at=token_data.get("issued_at", ""),
            user_id=token_data.get("id", "").split("/")[-1] if token_data.get("id") else None,
            org_id=token_data.get("id", "").split("/")[-2] if token_data.get("id") else None,
        )
    
    def refresh_access_token(
        self,
        login_url: str,
        client_id: str,
        client_secret: str,
    ) -> bool:
        """
        Refresh the access token using the refresh token.
        
        Args:
            login_url: Salesforce login URL
            client_id: Connected App Consumer Key
            client_secret: Connected App Consumer Secret
            
        Returns:
            True if refresh was successful, False otherwise
        """
        if not self.credentials or not self.credentials.refresh_token:
            return False
        
        token_url = f"{login_url.rstrip('/')}/services/oauth2/token"
        
        data = {
            "grant_type": "refresh_token",
            "refresh_token": self.credentials.refresh_token,
            "client_id": client_id,
            "client_secret": client_secret,
        }
        
        try:
            response = requests.post(token_url, data=data)
            
            if response.status_code != 200:
                return False
            
            token_data = response.json()
            
            # Update credentials with new access token
            self.credentials = OAuthCredentials(
                access_token=token_data["access_token"],
                refresh_token=self.credentials.refresh_token,  # Keep existing refresh token
                instance_url=token_data.get("instance_url", self.credentials.instance_url),
                token_type=token_data.get("token_type", "Bearer"),
                issued_at=token_data.get("issued_at", ""),
                user_id=self.credentials.user_id,
                org_id=self.credentials.org_id,
            )
            
            return True
        except Exception:
            return False
    
    def authenticate_with_credentials(
        self,
        username: str,
        password: str,
        security_token: str = "",
        domain: str = "login",
        is_sandbox: bool = False,
        on_success: Optional[Callable[[OAuthCredentials], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """
        Authenticate using username and password via simple_salesforce.
        
        Args:
            username: Salesforce username
            password: Salesforce password
            security_token: Security token (required if IP not whitelisted)
            domain: Salesforce domain:
                    - 'login' for production (login.salesforce.com)
                    - 'test' for sandbox (test.salesforce.com)
                    - subdomain for My Domain (e.g., 'mycompany' -> mycompany.my.salesforce.com)
            is_sandbox: Whether this is a sandbox org (affects My Domain URL construction)
            on_success: Callback function called on successful authentication
            on_error: Callback function called on authentication error
            
        Returns:
            True if authentication started successfully, False otherwise
        """
        logger.info(f"Starting credential authentication with domain: {domain}, is_sandbox: {is_sandbox}")
        
        def do_auth():
            try:
                # Determine the correct domain parameter for simple_salesforce
                # simple_salesforce will construct the URL as: https://{domain}.my.salesforce.com
                # For standard login/test, it uses login.salesforce.com or test.salesforce.com
                
                sf_domain = domain
                
                # For My Domain (not 'login' or 'test'), simple_salesforce expects just the subdomain
                # and will append .my.salesforce.com automatically
                if domain not in ('login', 'test'):
                    # For sandbox My Domain like "mycompany--uat", if it doesn't already have
                    # .sandbox suffix and is_sandbox is True, we need to handle it
                    if is_sandbox and '.sandbox' not in domain and '--' in domain:
                        # For sandbox My Domain: mycompany--uat should become mycompany--uat.sandbox
                        # so the URL becomes: mycompany--uat.sandbox.my.salesforce.com
                        sf_domain = f"{domain}.sandbox.my"
                    else:
                        sf_domain = f"{domain}.my"
                
                logger.info(f"Authenticating with sf_domain: {sf_domain}")

                sf_args = {
                    "username": username,
                    "password": password,
                    "domain": sf_domain
                }  

                if security_token:
                    sf_args.update({"security_token": security_token})

                session_id, instance = SalesforceLogin(**sf_args)

             #   sf = Salesforce(
             #       username=username,
             #       password=password,
             #        security_token=security_token,
             #       domain=sf_domain,
             #       version=SF_API_VERSION,
             #   )
                
                # Extract credentials from the authenticated session
                #instance = sf.sf_instance
                if not instance.startswith('https://'):
                    instance = f"https://{instance}"
                
                logger.info(f"Connected to Salesforce: {instance}")

                self.credentials = OAuthCredentials(
                    access_token=session_id,
                    refresh_token=None,  # Username/password auth doesn't provide refresh token
                    instance_url=instance,
                    token_type="Bearer",
                    issued_at="",
                    user_id=None,
                    org_id=None,
                )
                
                logger.info(f"Credential authentication successful, instance: {instance}")
                if on_success:
                    on_success(self.credentials)
                    
            except Exception as e:
                error_msg = str(e)
                logger.error(f"Credential authentication failed: {error_msg}")
                if on_error:
                    on_error(error_msg)
        
        # Run authentication in background thread
        auth_thread = threading.Thread(target=do_auth, daemon=True)
        auth_thread.start()
        
        return True
    
    def is_authenticated(self) -> bool:
        """Check if we have valid credentials."""
        return self.credentials is not None and self.credentials.access_token is not None
    
    def logout(self):
        """Clear the current credentials."""
        self.credentials = None
        self._auth_code = None
        self._auth_error = None

