"""
Authentication Manager - Handles login, token storage, and refresh
"""
import json
import requests
import jwt
from pathlib import Path
from datetime import datetime, timedelta
from desktop_app.config import BACKEND_URL, CREDENTIALS_FILE, API_LOGIN, API_TOKEN_REFRESH


class AuthManager:
    def __init__(self):
        self.access_token = None
        self.refresh_token = None
        self.token_expiry = None
        self.user_id = None
        self.username = None
        
        # Try to load saved credentials
        self.load_saved_credentials()
        
        
    def _parse_token_expiry(self, token):
        try:
            # verify_signature=False because we trust tokens from our backend
            decoded = jwt.decode(token, options={"verify_signature": False})
            # JWT 'exp' claim is in Unix timestamp (seconds since epoch)
            exp_timestamp = decoded.get('exp')
            
            if exp_timestamp:
                expiry = datetime.fromtimestamp(exp_timestamp)
                print(f"✓ Token expires at: {expiry.strftime('%Y-%m-%d %H:%M:%S')}")
                return expiry
            else:
                print("⚠ Token does not contain 'exp' claim")
                return None
                
        except jwt.DecodeError as e:
            print(f"⚠ Failed to decode JWT token: {e}")
            return None
        except Exception as e:
            print(f"⚠ Error parsing token expiry: {e}")
            return None
        
        
    def login(self, username, password):
        try:
            response = requests.post(
                f"{BACKEND_URL}{API_LOGIN}",
                json={"username": username, "password": password},
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                self.access_token = data['token']
                self.refresh_token = data['refresh']
                self.username = username
                
                self.token_expiry = self._parse_token_expiry(self.access_token)
                if self.token_expiry is None:
                    print("⚠ Using fallback expiry: 2 hours")
                    self.token_expiry = datetime.now() + timedelta(hours=2)
                self.save_credentials()
                
                return True, "Login successful"
            
            elif response.status_code == 401:
                return False, "Invalid username or password"
            else:
                return False, f"Login failed: {response.status_code}"
                
        except requests.exceptions.ConnectionError:
            return False, "Cannot connect to server. Check backend URL."
        except requests.exceptions.Timeout:
            return False, "Connection timeout. Server not responding."
        except Exception as e:
            return False, f"Unexpected error: {str(e)}"
    
    def is_token_valid(self, buffer_seconds=60):
        """
        Check if current access token is still valid
        Args:
            buffer_seconds: Refresh token X seconds before expiry (default 60)
                        This prevents using a token that expires mid-request
        """
        if not self.access_token or not self.token_expiry:
            return False
        
        # Add buffer: refresh 60 seconds before actual expiry
        buffer = timedelta(seconds=buffer_seconds)
        return datetime.now() < (self.token_expiry - buffer)
    
    def refresh_access_token(self):
        if self.is_token_valid():
            return True, "Token is still valid, no refresh needed"
        
        if not self.refresh_token:
            return False, "No refresh token available"
        
        try:
            response = requests.post(
                f"{BACKEND_URL}{API_TOKEN_REFRESH}",
                json={"refresh": self.refresh_token},
                timeout=10
            )
            
            if response.status_code == 200:
                data = response.json()
                self.access_token = data['token']
                self.token_expiry = self._parse_token_expiry(self.access_token)
                if self.token_expiry is None:
                    print("⚠ Using fallback expiry: 2 hours")
                    self.token_expiry = datetime.now() + timedelta(hours=2)
                self.save_credentials()
                return True, "Token refreshed"
            elif response.status_code == 401:
                self.logout()  
                return False, "Refresh token expired. Please login again."
            else:
                return False, "Token refresh failed. Please login again."
                
        except Exception as e:
            return False, f"Token refresh error: {str(e)}"
    
    def ensure_valid_token(self):
        if self.is_token_valid():
            return True, "Token is valid"
        
        return self.refresh_access_token()
    
    def save_credentials(self):
        try:
            data = {
                'access_token': self.access_token,
                'refresh_token': self.refresh_token,
                'username': self.username,
                'token_expiry': self.token_expiry.isoformat() if self.token_expiry else None
            }
            
            with open(CREDENTIALS_FILE, 'w') as f:
                json.dump(data, f)
                
        except Exception as e:
            print(f"Failed to save credentials: {e}")
    
    def load_saved_credentials(self):
        try:
            if CREDENTIALS_FILE.exists():
                with open(CREDENTIALS_FILE, 'r') as f:
                    data = json.load(f)
                
                self.access_token = data.get('access_token')
                self.refresh_token = data.get('refresh_token')
                self.username = data.get('username')
                
                expiry_str = data.get('token_expiry')
                if expiry_str:
                    self.token_expiry = datetime.fromisoformat(expiry_str)
                
        except Exception as e:
            print(f"Failed to load credentials: {e}")
    
    def logout(self):
        self.access_token = None
        self.refresh_token = None
        self.token_expiry = None
        self.username = None
        
        # Delete credentials file
        try:
            if CREDENTIALS_FILE.exists():
                CREDENTIALS_FILE.unlink()
        except Exception as e:
            print(f"Failed to delete credentials: {e}")