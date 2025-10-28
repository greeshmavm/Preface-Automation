""" Configuration for Desktop App """
import os
from pathlib import Path

# Backend URLs
# BACKEND_URL = "http://192.168.1.33:8000" 
# BACKEND_WS_URL = "ws://192.168.1.33:8000"
# FRONTEND_URL = "http://192.168.1.14:3000"
BACKEND_URL = "https://apistaging.prefaceventure.technology/" 
BACKEND_WS_URL = "wss://apistaging.prefaceventure.technology/"
FRONTEND_URL = "https://adminstaging.prefaceventure.technology/"

# App Configuration
APP_NAME = "Preface Automation Desktop"
APP_VERSION = "1.0.0"

# File paths
APP_DIR = Path.home() / ".preface_automation"
CREDENTIALS_FILE = APP_DIR / "credentials.json"
LOG_FILE = APP_DIR / "automation.log"

# Create app directory if it doesn't exist
APP_DIR.mkdir(exist_ok=True)

#Captcha length for DGFT login
EXPECTED_CAPTCHA_LENGTH = 6

# WebSocket endpoints
WS_AUTOMATION_ENDPOINT = "/ws/automation/desktop/{device_id}/?token={token}"

# API endpoints
API_LOGIN = "/api/v1/login"
API_TOKEN_REFRESH = "/api/v1/refresh"
API_SESSION_DATA = "/api/v1/reconciliation/automation/session-data"
