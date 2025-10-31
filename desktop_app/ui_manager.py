"""
UI Manager - Simple Tkinter UI for login and status display
"""
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import asyncio
from PIL import Image, ImageTk


class UIManager:
    def __init__(self, auth_manager, on_login_success):
        self.auth_manager = auth_manager
        self.on_login_success = on_login_success
        self.rejection_shown = False
        
        self.root = tk.Tk()
        self.root.title("Preface Automation Desktop")
        self.root.geometry("500x400")
        self.root.resizable(True, True)
        self.root.configure(bg="#032D46")  # Custom background color (light bluish-gray)
        
        # Try to auto-login
        if self.auth_manager.access_token:
            success, message = self.auth_manager.ensure_valid_token()
            if success:
                self.show_status_screen()
                # Trigger connection
                threading.Thread(target=self.on_login_success, daemon=True).start()
            else:
                self.show_login_screen()
        else:
            self.show_login_screen()
    
    def show_login_screen(self):
        """Show login screen"""
        self.rejection_shown = False
        # Clear window
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # Login Frame
        login_frame = ttk.Frame(self.root, padding="40")
        login_frame.pack(expand=True)
        try:
            logo_img = Image.open("assets/logo.png")  # Path to your logo
            logo_img = logo_img.resize((100, 120))  # Resize for display
            self.logo_photo = ImageTk.PhotoImage(logo_img)
            logo_label = tk.Label(login_frame, image=self.logo_photo, )
            logo_label.grid(row=0, column=0, columnspan=2, pady=(0, 20))
        except Exception as e:
            print(f"⚠️ Could not load logo: {e}")
        # Title
        # title = ttk.Label(login_frame, text="Preface Automation Desktop", 
        #                  font=("Arial", 16, "bold"))
        # title.grid(row=0, column=0, columnspan=2, pady=(0, 30))
        # title.grid(row=1, column=0, columnspan=2, pady=(0, 30))
        
        # Username
        ttk.Label(login_frame, text="Username:").grid(row=1, column=0, sticky="w", pady=5)
        self.username_entry = ttk.Entry(login_frame, width=30)
        self.username_entry.grid(row=1, column=1, pady=5, padx=(10, 0))
        
        # Pre-fill if saved
        if self.auth_manager.username:
            self.username_entry.insert(0, self.auth_manager.username)
        
        # Password
        ttk.Label(login_frame, text="Password:").grid(row=2, column=0, sticky="w", pady=5)
        self.password_entry = ttk.Entry(login_frame, width=30, show="*")
        self.password_entry.grid(row=2, column=1, pady=5, padx=(10, 0))
        
        # Login button
        self.login_button = ttk.Button(login_frame, text="Login", 
                                       command=self.handle_login)
        self.login_button.grid(row=3, column=0, columnspan=2, pady=20)
        
        # Status label
        self.login_status_label = ttk.Label(login_frame, text="", foreground="red")
        self.login_status_label.grid(row=4, column=0, columnspan=2)
        
        # Bind Enter key
        self.password_entry.bind('<Return>', lambda e: self.handle_login())
    
    def handle_login(self):
        """Handle login button click"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not username or not password:
            self.login_status_label.config(text="Please enter username and password")
            return
        
        # Disable button
        self.login_button.config(state="disabled")
        self.login_status_label.config(text="Logging in...", foreground="blue")
        
        # Login in separate thread
        threading.Thread(target=self._do_login, args=(username, password), daemon=True).start()
    
    def _do_login(self, username, password):
        """Perform login (runs in separate thread)"""
        success, message = self.auth_manager.login(username, password)
        
        # Update UI in main thread
        self.root.after(0, self._login_complete, success, message)
    
    def _login_complete(self, success, message):
        """Login completed callback"""
        if success:
            self.show_status_screen()
            # Start WebSocket connection
            threading.Thread(target=self.on_login_success, daemon=True).start()
        else:
            self.login_button.config(state="normal")
            self.login_status_label.config(text=message, foreground="red")
    
    def show_status_screen(self):
        """Show status/dashboard screen"""
        # Clear window
        for widget in self.root.winfo_children():
            widget.destroy()
        
        # Main frame
        main_frame = tk.Frame(self.root, bg="#032D46", padx=20, pady=20)
        main_frame.pack(fill="both", expand=True)
        
        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill="x", pady=(0, 20))
        
        ttk.Label(header_frame, text="Preface Automation Desktop", 
                 font=("Arial", 14, "bold")).pack(side="left")
        
        ttk.Button(header_frame, text="Logout", 
                  command=self.handle_logout).pack(side="right")
        
        # User info
        user_label = ttk.Label(main_frame, 
                              text=f"Logged in as: {self.auth_manager.username}",
                              font=("Arial", 10))
        user_label.pack(anchor="w", pady=(0, 10))
        
        # Status frame
        status_frame = ttk.LabelFrame(main_frame, text="Status", padding="15")
        status_frame.pack(fill="both", expand=True)
        
        # Status text
        self.status_text = tk.Text(status_frame, height=15, width=55, 
                                   wrap="word", state="disabled",
                                   font=("Courier", 10))
        self.status_text.pack(fill="both", expand=True)
        
        # Scrollbar
        scrollbar = ttk.Scrollbar(self.status_text, command=self.status_text.yview)
        scrollbar.pack(side="right", fill="y")
        self.status_text.config(yscrollcommand=scrollbar.set)
        
        # Initial status
        self.update_status("🔌 Connecting to server...", "info")
    
    def update_status(self, message, level="info"):
        """Update status display"""
        timestamp = f"[{threading.current_thread().name}] "
        
        # Color based on level
        color_map = {
            "info": "blue",
            "success": "green",
            "warning": "orange",
            "error": "red"
        }
        color = color_map.get(level, "black")
        
        def _update():
            self.status_text.config(state="normal")
            self.status_text.insert("end", f"{message}\n\n", color)
            self.status_text.see("end")
            self.status_text.config(state="disabled")
            
            # Configure tag colors
            self.status_text.tag_config("blue", foreground="blue")
            self.status_text.tag_config("green", foreground="green")
            self.status_text.tag_config("orange", foreground="orange")
            self.status_text.tag_config("red", foreground="red")
        
        # Update in main thread
        self.root.after(0, _update)
    
    def handle_connection_rejected(self, message):
        """✅ NEW: Handle connection rejection (called from WebSocket thread)"""
        # Only show modal once
        if self.rejection_shown:
            print("⚠️ Rejection already shown, skipping duplicate modal")
            return
        
        self.rejection_shown = True
        
        def _show_and_return():
            messagebox.showerror(
                "Already Logged In",
                f"{message}\n\nPlease logout from the other device first.",
                icon='error'
            )
            # Return to login screen
            self.show_login_screen()
        
        # Show in main thread
        self.root.after(0, _show_and_return)
    
    def show_already_logged_in_error(self, message):
        """✅ DEPRECATED: Use handle_connection_rejected instead"""
        # Keep for backward compatibility, but route to new method
        self.handle_connection_rejected(message)
    
    def handle_logout(self):
        """Handle logout"""
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            print("🚪 Logout confirmed by user")
            
            # ✅ Trigger WebSocket disconnect before logout
            if hasattr(self, 'ws_disconnect_callback') and self.ws_disconnect_callback:
                try:
                    print("📤 Calling disconnect callback...")
                    self.ws_disconnect_callback()
                    print("✅ Disconnect callback completed")
                except Exception as e:
                    print(f"❌ Error calling disconnect callback: {e}")
            else:
                print("⚠️ No disconnect callback found")
            
            # Now logout from auth manager
            self.auth_manager.logout()
            print("✅ Auth manager logout completed")
            
            # Show login screen
            self.show_login_screen()
    
    def run(self):
        """Start the UI main loop"""
        self.root.mainloop()