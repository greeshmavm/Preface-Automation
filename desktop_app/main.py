"""
Main Entry Point for Desktop App
"""
import asyncio
import threading
from desktop_app.auth_manager import AuthManager
from desktop_app.websocket_client import WebSocketClient
from desktop_app.ui_manager import UIManager


class DesktopApp:
    def __init__(self):
        self.auth_manager = AuthManager()
        self.ui_manager = None
        self.ws_client = None
        self.loop = None
    
    def start_websocket(self):
        """Start WebSocket client in asyncio event loop"""
        # Create new event loop for this thread
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        # Create WebSocket client
        self.ws_client = WebSocketClient(self.auth_manager, self.ui_manager)
        
        # Run WebSocket listener
        self.loop.run_until_complete(self.ws_client.connect())
        self.loop.run_until_complete(self.ws_client.listen())
    
    def run(self):
        """Run the desktop app"""
        # Create UI Manager
        self.ui_manager = UIManager(
            self.auth_manager,
            on_login_success=lambda: threading.Thread(
                target=self.start_websocket, 
                daemon=True
            ).start()
        )
        
        # Start UI (blocking call)
        self.ui_manager.run()


if __name__ == "__main__":
    app = DesktopApp()
    app.run()