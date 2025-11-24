"""
Main Entry Point for Desktop App
"""
import asyncio
import threading
import chromedriver_autoinstaller
from desktop_app.auth_manager import AuthManager
from desktop_app.websocket_client import WebSocketClient
from desktop_app.ui_manager import UIManager


class DesktopApp:
    def __init__(self):
        self.auth_manager = AuthManager()
        self.ui_manager = None
        self.ws_client = None
        self.loop = None
        self._ensure_chromedriver()
        
    def _ensure_chromedriver(self):
        """Ensure ChromeDriver is installed once on app startup"""
        try:
            print("🔧 Verifying ChromeDriver installation...")
            chromedriver_autoinstaller.install()
            print("✅ ChromeDriver ready")
        except Exception as e:
            print(f"⚠️ ChromeDriver installation warning: {e}")
    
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
    
    def disconnect_websocket(self):
        """✅ NEW: Disconnect WebSocket when logout is triggered"""
        if self.ws_client and self.ws_client.is_connected:
            try:
                # Stop the listening loop first
                self.ws_client.is_running = False
                
                if self.loop and self.loop.is_running():
                    # Schedule disconnect in the running loop
                    future = asyncio.run_coroutine_threadsafe(
                        self.ws_client.disconnect(), 
                        self.loop
                    )
                    # Wait for disconnect to complete (max 2 seconds)
                    future.result(timeout=2)
                else:
                    # Create new loop for disconnect
                    temp_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(temp_loop)
                    temp_loop.run_until_complete(self.ws_client.disconnect())
                    temp_loop.close()
                    
                print("✅ WebSocket disconnected successfully")
            except Exception as e:
                print(f"Error disconnecting WebSocket: {e}")
    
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
        
        self.ui_manager.ws_disconnect_callback = self.disconnect_websocket
        # Start UI (blocking call)
        self.ui_manager.run()


if __name__ == "__main__":
    app = DesktopApp()
    app.run()