#!/usr/bin/env python3
"""
Automatic Project Structure Fixer
Fixes "No module named desktop_app" error
"""

import os
import sys
from pathlib import Path
import shutil

def create_project_structure():
    """Create proper project structure"""
    print("🔧 Fixing Project Structure...")
    print("=" * 60)
    
    # Get current directory
    project_root = Path.cwd()
    print(f"📁 Project root: {project_root}")
    
    # Create desktop_app directory
    desktop_app_dir = project_root / "desktop_app"
    auto_folder_dir = project_root / "Auto_folder"
    
    print("\n📦 Creating directories...")
    desktop_app_dir.mkdir(exist_ok=True)
    print(f"✅ Created: {desktop_app_dir}")
    
    auto_folder_dir.mkdir(exist_ok=True)
    print(f"✅ Created: {auto_folder_dir}")
    
    # Create __init__.py files
    print("\n📝 Creating __init__.py files...")
    
    desktop_init = desktop_app_dir / "__init__.py"
    if not desktop_init.exists():
        desktop_init.write_text('"""Desktop App Package"""\n__version__ = "1.0.0"\n')
        print(f"✅ Created: {desktop_init}")
    else:
        print(f"⚠️  Already exists: {desktop_init}")
    
    auto_init = auto_folder_dir / "__init__.py"
    if not auto_init.exists():
        auto_init.write_text('"""Automation Scripts Package"""\n')
        print(f"✅ Created: {auto_init}")
    else:
        print(f"⚠️  Already exists: {auto_init}")
    
    # Create missing module templates
    print("\n📄 Creating missing module templates...")
    
    # auth_manager.py
    auth_manager = desktop_app_dir / "auth_manager.py"
    if not auth_manager.exists():
        auth_manager.write_text('''"""Authentication Manager"""

class AuthManager:
    def __init__(self):
        self.access_token = None
        self.username = None
        self.refresh_token = None
    
    def ensure_valid_token(self):
        """Ensure we have a valid token"""
        if self.access_token:
            return True, "Token valid"
        return False, "No token available"
    
    def login(self, username, password):
        """Login user"""
        # TODO: Implement actual authentication
        self.username = username
        self.access_token = "dummy_token_" + username
        return True, "Login successful"
''')
        print(f"✅ Created: {auth_manager}")
    else:
        print(f"⚠️  Already exists: {auth_manager}")
    
    # ui_manager.py
    ui_manager = desktop_app_dir / "ui_manager.py"
    if not ui_manager.exists():
        ui_manager.write_text('''"""UI Manager"""
import tkinter as tk
from tkinter import ttk, messagebox

class UIManager:
    def __init__(self, auth_manager, on_login_success=None):
        self.auth_manager = auth_manager
        self.on_login_success = on_login_success
        self.root = None
        self.status_label = None
    
    def update_status(self, message, status_type="info"):
        """Update status message"""
        if self.status_label:
            self.status_label.config(text=message)
        print(f"[{status_type.upper()}] {message}")
    
    def run(self):
        """Run the UI"""
        self.root = tk.Tk()
        self.root.title("Automation Desktop App")
        self.root.geometry("500x400")
        
        # Title
        title = ttk.Label(
            self.root, 
            text="Automation Desktop App",
            font=("Arial", 16, "bold")
        )
        title.pack(pady=20)
        
        # Login frame
        login_frame = ttk.Frame(self.root)
        login_frame.pack(pady=20)
        
        ttk.Label(login_frame, text="Username:").grid(row=0, column=0, padx=5, pady=5)
        self.username_entry = ttk.Entry(login_frame, width=30)
        self.username_entry.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(login_frame, text="Password:").grid(row=1, column=0, padx=5, pady=5)
        self.password_entry = ttk.Entry(login_frame, width=30, show="*")
        self.password_entry.grid(row=1, column=1, padx=5, pady=5)
        
        # Login button
        login_btn = ttk.Button(
            self.root, 
            text="Login",
            command=self._handle_login
        )
        login_btn.pack(pady=10)
        
        # Status label
        self.status_label = ttk.Label(
            self.root, 
            text="Ready",
            font=("Arial", 10)
        )
        self.status_label.pack(pady=20)
        
        self.root.mainloop()
    
    def _handle_login(self):
        """Handle login"""
        username = self.username_entry.get()
        password = self.password_entry.get()
        
        if not username or not password:
            messagebox.showerror("Error", "Please enter username and password")
            return
        
        success, message = self.auth_manager.login(username, password)
        
        if success:
            self.update_status("✅ " + message, "success")
            if self.on_login_success:
                self.on_login_success()
        else:
            self.update_status("❌ " + message, "error")
            messagebox.showerror("Login Failed", message)
''')
        print(f"✅ Created: {ui_manager}")
    else:
        print(f"⚠️  Already exists: {ui_manager}")
    
    # config.py
    config = desktop_app_dir / "config.py"
    if not config.exists():
        config.write_text('''"""Configuration"""

# Backend WebSocket URL
BACKEND_WS_URL = "ws://localhost:8000"

# WebSocket endpoint template
WS_AUTOMATION_ENDPOINT = "/ws/automation/{device_id}?token={token}"

# Other configurations
DEBUG = True
LOG_LEVEL = "INFO"
''')
        print(f"✅ Created: {config}")
    else:
        print(f"⚠️  Already exists: {config}")
    
    # Check if main.py and websocket_client.py need to be moved
    print("\n📦 Checking for files to move...")
    
    files_to_move = []
    for filename in ["main.py", "websocket_client.py"]:
        source = project_root / filename
        dest = desktop_app_dir / filename
        
        if source.exists() and not dest.exists():
            files_to_move.append((source, dest))
    
    if files_to_move:
        print(f"\n⚠️  Found {len(files_to_move)} file(s) to move:")
        for source, dest in files_to_move:
            print(f"   {source.name} → desktop_app/")
        
        response = input("\nMove these files? (y/n): ").lower()
        if response == 'y':
            for source, dest in files_to_move:
                shutil.move(str(source), str(dest))
                print(f"✅ Moved: {source.name} → {dest}")
        else:
            print("⏭️  Skipped moving files")
    else:
        print("✅ No files need to be moved")
    
    # Create run.py entry point
    print("\n📄 Creating entry point...")
    run_py = project_root / "run.py"
    if not run_py.exists():
        run_py.write_text('''#!/usr/bin/env python3
"""
Entry point for the Desktop Automation App
"""
from desktop_app.main import DesktopApp

if __name__ == "__main__":
    app = DesktopApp()
    app.run()
''')
        run_py.chmod(0o755)  # Make executable
        print(f"✅ Created: {run_py}")
    else:
        print(f"⚠️  Already exists: {run_py}")
    
    # Summary
    print("\n" + "=" * 60)
    print("✨ Project Structure Fixed!")
    print("=" * 60)
    
    print("\n📁 Final Structure:")
    print(f"""
{project_root.name}/
├── desktop_app/
│   ├── __init__.py
│   ├── main.py
│   ├── websocket_client.py
│   ├── auth_manager.py
│   ├── ui_manager.py
│   └── config.py
├── Auto_folder/
│   ├── __init__.py
│   ├── first_icegate.py
│   ├── second_icegate.py
│   └── Third_ebrc.py
├── run.py              ← Entry point
├── build_manager.py
└── requirements.txt
    """)
    
    print("\n✅ Next Steps:")
    print("1. Test imports:")
    print("   python -c \"from desktop_app.main import DesktopApp; print('✅ Working!')\"")
    print("\n2. Run the app:")
    print("   python run.py")
    print("\n3. Build executable:")
    print("   python build_manager.py")
    
    return True

def main():
    """Main function"""
    print("""
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║       🔧 Project Structure Fixer                                 ║
║       Fix "No module named desktop_app" error                    ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
    """)
    
    try:
        create_project_structure()
        print("\n✅ All done! Your project structure is now correct.\n")
        return 0
    except Exception as e:
        print(f"\n❌ Error: {e}")
        print("\nPlease check the error and try again.")
        return 1

if __name__ == "__main__":
    sys.exit(main())