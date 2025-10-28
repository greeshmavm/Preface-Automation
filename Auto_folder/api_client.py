"""
Authenticated API Client for Selenium Automation
Uses the desktop app's AuthManager for token management
"""

import requests
from desktop_app.auth_manager import AuthManager
from desktop_app.config import BACKEND_URL


class AuthenticatedAPIClient:
    """
    API Client that uses AuthManager for authentication
    All requests automatically include the JWT token
    """
    
    def __init__(self, auth_manager=None):
        """
        Initialize with existing AuthManager instance
        
        Args:
            auth_manager: AuthManager instance (if None, creates new one)
        """
        self.auth_manager = auth_manager or AuthManager()
        self.session = requests.Session()
        
        # Set default headers
        self.session.headers.update({
            'Content-Type': 'application/json',
        })
    
    def _get_headers(self):
        """
        Get headers with current access token
        
        Returns:
            dict: Headers with Authorization token
        """
        # Ensure token is valid (will refresh if needed)
        success, message = self.auth_manager.ensure_valid_token()
        
        if not success:
            raise Exception(f"Authentication failed: {message}")
        
        return {
            'Authorization': f'Bearer {self.auth_manager.access_token}',
            'Content-Type': 'application/json',
        }
    
    def post(self, endpoint, json=None, data=None, timeout=10, **kwargs):
        """
        Make an authenticated POST request
        
        Args:
            endpoint: API endpoint (e.g., "/api/v1/reconciliation/session/data")
            json: JSON data to send
            data: Form data to send
            timeout: Request timeout in seconds
            **kwargs: Additional arguments to pass to requests.post
        
        Returns:
            requests.Response object
        """
        url = f"{BACKEND_URL}{endpoint}"
        headers = self._get_headers()
        
        try:
            response = self.session.post(
                url,
                json=json,
                data=data,
                headers=headers,
                timeout=timeout,
                **kwargs
            )
            
            # If we get 401, try refreshing token once and retry
            if response.status_code == 401:
                print("⚠️ Received 401 Unauthorized, refreshing token...")
                success, message = self.auth_manager.refresh_access_token()
                
                if success:
                    # Retry with new token
                    headers = self._get_headers()
                    response = self.session.post(
                        url,
                        json=json,
                        data=data,
                        headers=headers,
                        timeout=timeout,
                        **kwargs
                    )
                else:
                    print(f"❌ Token refresh failed: {message}")
            
            return response
            
        except requests.exceptions.RequestException as e:
            print(f"❌ POST request failed: {e}")
            raise
    
    def get(self, endpoint, params=None, timeout=10, **kwargs):
        """
        Make an authenticated GET request
        
        Args:
            endpoint: API endpoint
            params: URL parameters
            timeout: Request timeout in seconds
            **kwargs: Additional arguments to pass to requests.get
        
        Returns:
            requests.Response object
        """
        url = f"{BACKEND_URL}{endpoint}"
        headers = self._get_headers()
        
        try:
            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=timeout,
                **kwargs
            )
            
            # If we get 401, try refreshing token once and retry
            if response.status_code == 401:
                print("⚠️ Received 401 Unauthorized, refreshing token...")
                success, message = self.auth_manager.refresh_access_token()
                
                if success:
                    # Retry with new token
                    headers = self._get_headers()
                    response = self.session.get(
                        url,
                        params=params,
                        headers=headers,
                        timeout=timeout,
                        **kwargs
                    )
                else:
                    print(f"❌ Token refresh failed: {message}")
            
            return response
            
        except requests.exceptions.RequestException as e:
            print(f"❌ GET request failed: {e}")
            raise
    
    def put(self, endpoint, json=None, data=None, timeout=10, **kwargs):
        """Make an authenticated PUT request"""
        url = f"{BACKEND_URL}{endpoint}"
        headers = self._get_headers()
        
        try:
            response = self.session.put(
                url,
                json=json,
                data=data,
                headers=headers,
                timeout=timeout,
                **kwargs
            )
            
            if response.status_code == 401:
                success, _ = self.auth_manager.refresh_access_token()
                if success:
                    headers = self._get_headers()
                    response = self.session.put(
                        url, json=json, data=data, headers=headers, timeout=timeout, **kwargs
                    )
            
            return response
            
        except requests.exceptions.RequestException as e:
            print(f"❌ PUT request failed: {e}")
            raise
    
    def delete(self, endpoint, timeout=10, **kwargs):
        """Make an authenticated DELETE request"""
        url = f"{BACKEND_URL}{endpoint}"
        headers = self._get_headers()
        
        try:
            response = self.session.delete(url, headers=headers, timeout=timeout, **kwargs)
            
            if response.status_code == 401:
                success, _ = self.auth_manager.refresh_access_token()
                if success:
                    headers = self._get_headers()
                    response = self.session.delete(url, headers=headers, timeout=timeout, **kwargs)
            
            return response
            
        except requests.exceptions.RequestException as e:
            print(f"❌ DELETE request failed: {e}")
            raise


# Singleton instance - reuse across automation
_api_client_instance = None

def get_api_client(auth_manager=None):
    """
    Get or create the API client singleton instance
    Uses the desktop app's AuthManager
    
    Args:
        auth_manager: AuthManager instance (optional)
    
    Returns:
        AuthenticatedAPIClient instance
    """
    print("Sarath S Nair111111111111111111111111111111111111111111111 2222222222222222222222222222222")
    global _api_client_instance
    
    if _api_client_instance is None:
        _api_client_instance = AuthenticatedAPIClient(auth_manager)
    
    return _api_client_instance