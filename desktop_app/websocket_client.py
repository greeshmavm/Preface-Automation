"""
WebSocket Client - Handles WebSocket connection and automation triggers
"""
import asyncio
import json
import uuid
import websockets
from datetime import datetime
from desktop_app.config import BACKEND_WS_URL, WS_AUTOMATION_ENDPOINT


class WebSocketClient:
    def __init__(self, auth_manager, ui_manager):
        self.auth_manager = auth_manager
        self.ui_manager = ui_manager
        self.device_id = self.generate_device_id()
        self.ws = None
        self.is_connected = False
        self.is_running = False
        self.connection_rejected = False
    
    def generate_device_id(self):
        """Generate unique device ID"""
        # You can use MAC address or just UUID
        return f"desktop_{uuid.uuid4().hex[:12]}"
    
    async def connect(self):
        """Connect to WebSocket server"""
        if self.connection_rejected:
            print("⚠️ Connection previously rejected, not retrying")
            return False
        # Ensure we have valid token
        success, message = self.auth_manager.ensure_valid_token()
        if not success:
            self.ui_manager.update_status(f"❌ {message}", "error")
            return False
        
        # Build WebSocket URL
        ws_url = f"{BACKEND_WS_URL}{WS_AUTOMATION_ENDPOINT.format(device_id=self.device_id, token=self.auth_manager.access_token)}"
        
        # self.ui_manager.update_status(f"🔌 Connecting to server...", "info")
        
        try:
            self.ws = await websockets.connect(ws_url)
            try:
                initial_message = await asyncio.wait_for(self.ws.recv(), timeout=5.0)
                data = json.loads(initial_message)
                
                if data.get('type') == 'connection_rejected':
                    # Connection rejected - user already logged in elsewhere
                    self.is_connected = False
                    self.connection_rejected = True
                    self.is_running = False
                    error_msg = data.get('message', 'User already logged in from another device')
                    self.ui_manager.handle_connection_rejected(error_msg)
                    await self.ws.close()
                    return False
                elif data.get('type') == 'connection_established':
                    # Connection successful
                    self.is_connected = True
                    self.ui_manager.update_status(f"✅ Connected as: {self.auth_manager.username}", "success")
                    return True
            except asyncio.TimeoutError:
                # No initial message received, proceed normally
                self.is_connected = False
                self.ui_manager.update_status(f"✅ Connected as: {self.auth_manager.username}", "success")
                return True
            
        except Exception as e:
            self.is_connected = False
            self.ui_manager.update_status(f"❌ Connection failed: {str(e)}", "error")
            return False
    
    async def listen(self):
        """Listen for messages from server"""
        self.is_running = True
        
        while self.is_running:
            try:
                if self.connection_rejected:
                    print("🛑 Connection was rejected, stopping listen loop")
                    break
                if not self.is_connected:
                    # Try to reconnect
                    await self.connect()
                    if not self.is_connected:
                        await asyncio.sleep(5)
                        continue
                
                # Listen for messages
                message = await self.ws.recv()
                data = json.loads(message)
                
                await self.handle_message(data)
                
            except websockets.exceptions.ConnectionClosed:
                self.is_connected = False
                if not self.connection_rejected:
                    self.ui_manager.update_status("⚠️ Connection lost. Reconnecting...", "warning")
                    await asyncio.sleep(3)
                else:
                    break
                
            except Exception as e:
                print(f"Error in listen loop: {e}")
                if self.connection_rejected:
                    break
                await asyncio.sleep(1)
    
    async def handle_message(self, data):
        """Handle incoming WebSocket messages"""
        message_type = data.get('type')
        
        if message_type == 'connection_established':
            print(f"✅ Connection established: {data}")
            self.ui_manager.update_status(f"✅ Ready - Waiting for automation triggers", "success")
        
        elif message_type == 'automation_trigger':
            print(f"🚀 Automation trigger received!")
            automation_data = data.get('data', {})
            await self.handle_automation_trigger(automation_data)
        
        elif message_type == 'ping':
            # Respond to heartbeat
            await self.send_pong()
    
    async def handle_automation_trigger(self, data):
        """Handle automation trigger from backend"""
        session_id = data.get('session_id')
        process_type = data.get('process_type')
        
        self.ui_manager.update_status(
            f"🚀 Starting automation\nSession: {session_id}\nType: {process_type}",
            "info"
        )
        
        # Send processing status
        await self.send_status_update(session_id, 'processing')
        
        # Run automation in a separate thread to avoid blocking
        asyncio.create_task(self.run_automation(data))
    
    async def run_automation(self, data):
        """Run the automation based on process type"""
        session_id = data.get('session_id')
        process_type = data.get('process_type', '')
        try:
            # Import automation functions
            from Auto_folder.first_icegate import run_first_icegate_automation
            from Auto_folder.second_icegate import run_second_icegate_automation
            from Auto_folder.Third_ebrc import run_third_ebrc_automation
            from Auto_folder.api_client import get_api_client
            api_client = get_api_client(self.auth_manager)
            
            # Create UI update callback (synchronous, thread-safe)
            def ui_update_callback(message, level="info"):
                """Thread-safe UI update callback for automation scripts"""
                # Directly call UI manager - it handles thread safety internally
                self.ui_manager.update_status(message, level)
            main_loop = asyncio.get_event_loop()
            def status_update_callback(status, error_message=None):
                try:
                    # Schedule coroutine in the MAIN event loop (not executor thread's loop)
                    future = asyncio.run_coroutine_threadsafe(
                        self.send_status_update(session_id, status, error_message),
                        main_loop  # ✅ Use saved reference to main loop
                    )
                    future.result(timeout=5.0)
                    print(f"📤 Status callback triggered: {status}")
                except Exception as e:
                    print(f"⚠️ Failed to send status callback: {e}")
            
            # Run automation in executor (blocking operations)
            loop = asyncio.get_event_loop()
            if process_type == 'session_generation':
                self.ui_manager.update_status("▶ Running ICEGATE Step 1", "info")
                await loop.run_in_executor(None, run_first_icegate_automation, data, ui_update_callback)
                
            elif process_type == 'SCRIP_GENERATION':
                self.ui_manager.update_status("▶ Running ICEGATE Step 2", "info")
                await loop.run_in_executor(None, run_second_icegate_automation, data, ui_update_callback,status_update_callback)
                
            elif process_type == 'PROCESS_BRC':
                self.ui_manager.update_status("▶ Running DGFT Automation", "info")
                await loop.run_in_executor(None, run_third_ebrc_automation, data, ui_update_callback)
            
            else:
                raise Exception(f"Unknown process type: {process_type}")
            
            # Send completion status
            await self.send_status_update(session_id, 'completed')
            self.ui_manager.update_status(f"✅ Automation completed!", "success")
            
        except Exception as e:
            error_msg = str(e)
            # ✅ Check if it's a user cancellation (more robust check)
            is_user_cancellation = (
                "UserCancelledAutomationException" in str(type(e).__name__) or
                "Scrip Generation Cancelled" in error_msg or
                "cancelled by user" in error_msg.lower() or
                type(e).__name__ == "UserCancelledAutomationException"
            )
            if is_user_cancellation:
                # User cancellation - status already sent, just update UI
                self.ui_manager.update_status(f"⚠️ Automation cancelled by user", "warning")
                print("ℹ️ Automation cancelled by user - 'scrip_canceled' status already sent")
                print("✅ Exception handling completed for user cancellation")
            else:
                # Real failure - send failed status
                await self.send_status_update(session_id, 'failed', error_msg)
                self.ui_manager.update_status(f"❌ Automation failed: Please try again", "error")
    
    async def send_status_update(self, session_id, status, error_message=None):
        """Send status update to backend via WebSocket"""
        try:
            if self.is_connected:
                message = {
                    'type': 'automation_status_update',
                    'session_id': session_id,
                    'status': status,
                    'timestamp': datetime.now().isoformat()
                }
                
                if error_message:
                    message['error_message'] = error_message
                
                await self.ws.send(json.dumps(message))
                print(f"📤 Status update sent: {status}")
        except Exception as e:
            print(f"Failed to send status update: {e}")
    
    async def send_pong(self):
        """Respond to ping message"""
        try:
            if self.is_connected:
                await self.ws.send(json.dumps({
                    'type': 'pong',
                    'timestamp': datetime.now().isoformat()
                }))
        except Exception as e:
            print(f"Failed to send pong: {e}")
    
    async def disconnect(self):
        """Disconnect from WebSocket"""
        self.is_running = False
        self.is_connected = False
        
        if self.ws:
            try:
                # ✅ NEW: Send logout message before closing
                await self.ws.send(json.dumps({
                    'type': 'logout',
                    'device_id': self.device_id,
                    'timestamp': datetime.now().isoformat()
                }))
                await asyncio.sleep(0.5)  # Give server time to process
            except Exception as e:
                print(f"Error sending logout message: {e}")
            finally:
                await self.ws.close()