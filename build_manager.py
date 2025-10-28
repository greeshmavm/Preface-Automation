#!/usr/bin/env python3
"""
Cross-Platform Build Manager
Automatically detects platform and builds appropriate executable
Updated to use desktop_app/ folder structure
"""
import os
import sys
import platform
import subprocess
from pathlib import Path


class BuildManager:
    def __init__(self):
        self.platform = platform.system().lower()
        self.project_root = Path(__file__).parent
        
    def check_project_structure(self):
        """Verify project structure is correct"""
        print("🔍 Checking project structure...")
        
        required_files = [
            "desktop_app/__init__.py",
            "desktop_app/main.py",
            "Auto_folder/__init__.py",
            "run.py",
            "requirements.txt"
        ]
        
        missing_files = []
        for file_path in required_files:
            full_path = self.project_root / file_path
            if not full_path.exists():
                missing_files.append(file_path)
        
        if missing_files:
            print("❌ Project structure is incorrect!")
            print("\nMissing files:")
            for f in missing_files:
                print(f"  - {f}")
            print("\n⚠️  Please fix your project structure:")
            print("   python fix_structure.py")
            print("\nOr manually create the missing files.")
            return False
        
        print("✅ Project structure verified!\n")
        return True
        
    def install_dependencies(self):
        """Install required dependencies"""
        print("📦 Installing dependencies...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], 
                      capture_output=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                      capture_output=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"],
                      capture_output=True)
        print("✅ Dependencies installed\n")
    
    def clean_build(self):
        """Clean previous build artifacts"""
        print("🧹 Cleaning previous builds...")
        dirs_to_clean = ['build', 'dist', '__pycache__']
        for dir_name in dirs_to_clean:
            dir_path = self.project_root / dir_name
            if dir_path.exists():
                import shutil
                shutil.rmtree(dir_path)
        
        # Clean spec files
        for spec_file in self.project_root.glob("*.spec"):
            spec_file.unlink()
        
        print("✅ Build directories cleaned\n")
    
    def build_executable(self, onefile=False):
        """Build executable using PyInstaller"""
        print(f"🔨 Building for {self.platform}...")
        
        # Common PyInstaller arguments
        args = [
            sys.executable, "-m", "PyInstaller",
            "--name=AutomationDesktopApp",
            "--windowed",
        ]
        
        # Add onefile or onedir
        if onefile:
            args.append("--onefile")
            print("📦 Build type: One-file (single executable)")
        else:
            args.append("--onedir")
            print("📦 Build type: One-folder (faster startup)")
        
        # Platform-specific data separator
        separator = ";" if self.platform == "windows" else ":"
        
        # Add data directories
        args.extend([
            f"--add-data=desktop_app{separator}desktop_app",
            f"--add-data=Auto_folder{separator}Auto_folder",
        ])
        
        # Hidden imports
        hidden_imports = [
            "websockets",
            "selenium",
            "webdriver_manager",
            "desktop_app.auth_manager",
            "desktop_app.websocket_client",
            "desktop_app.ui_manager",
            "desktop_app.config",
            "desktop_app.main",
            "Auto_folder.first_icegate",
            "Auto_folder.second_icegate",
            "Auto_folder.Third_ebrc",
        ]
        
        for module in hidden_imports:
            args.append(f"--hidden-import={module}")
        
        # Add main file (run.py)
        args.append("run.py")
        
        print("\n🔧 Running PyInstaller...")
        print("   This may take a few minutes...\n")
        
        # Run PyInstaller
        result = subprocess.run(args, capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Build completed successfully!\n")
            self.show_output(onefile)
            return True
        else:
            print("❌ Build failed!")
            print("\n--- Error Output ---")
            print(result.stderr)
            print("\n--- Stdout ---")
            print(result.stdout)
            return False
    
    def show_output(self, onefile):
        """Show build output location"""
        dist_path = self.project_root / "dist"
        if not dist_path.exists():
            print("⚠️  dist/ folder not found")
            return
        
        print("📁 Build output:")
        print(f"   Location: {dist_path}")
        print(f"   Contents:")
        
        for item in dist_path.iterdir():
            size = self.get_size(item)
            print(f"   - {item.name} ({size})")
    
    def get_size(self, path):
        """Get human-readable size"""
        if path.is_file():
            size = path.stat().st_size
        else:
            size = sum(f.stat().st_size for f in path.rglob('*') if f.is_file())
        
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} TB"
    
    def create_distribution_package(self, onefile):
        """Create distribution package"""
        print("\n📦 Creating distribution package...")
        
        dist_path = self.project_root / "dist"
        
        if self.platform == "windows":
            package_name = "AutomationApp-Windows.zip"
            if onefile:
                source = "AutomationDesktopApp.exe"
            else:
                source = "AutomationDesktopApp"
        elif self.platform == "darwin":
            package_name = "AutomationApp-macOS.zip"
            if (dist_path / "AutomationDesktopApp.app").exists():
                source = "AutomationDesktopApp.app"
            else:
                source = "AutomationDesktopApp"
        else:  # Linux
            package_name = "AutomationApp-Linux.tar.gz"
            source = "AutomationDesktopApp"
        
        package_path = self.project_root / package_name
        source_path = dist_path / source
        
        if not source_path.exists():
            print(f"⚠️  Source not found: {source_path}")
            return False
        
        try:
            if self.platform == "windows" or self.platform == "darwin":
                # Create ZIP
                import zipfile
                with zipfile.ZipFile(package_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    if source_path.is_file():
                        zipf.write(source_path, source_path.name)
                    else:
                        for file_path in source_path.rglob('*'):
                            if file_path.is_file():
                                arcname = file_path.relative_to(source_path.parent)
                                zipf.write(file_path, arcname)
            else:
                # Create tar.gz
                import tarfile
                with tarfile.open(package_path, 'w:gz') as tar:
                    tar.add(source_path, arcname=source_path.name)
            
            if package_path.exists():
                size = self.get_size(package_path)
                print(f"✅ Created: {package_name} ({size})")
                return True
        except Exception as e:
            print(f"❌ Failed to create package: {e}")
        
        return False
    
    def post_build_macos(self):
        """macOS-specific post-build steps"""
        if self.platform != "darwin":
            return
        
        print("\n🍎 macOS: Removing quarantine attribute...")
        dist_path = self.project_root / "dist"
        
        app_bundle = dist_path / "AutomationDesktopApp.app"
        if app_bundle.exists():
            try:
                subprocess.run(["xattr", "-cr", str(app_bundle)], 
                             capture_output=True, check=False)
                print("✅ Quarantine attribute removed")
            except Exception as e:
                print(f"⚠️  Could not remove quarantine: {e}")
    
    def run(self):
        """Main build process"""
        print("=" * 60)
        print("🚀 Desktop Automation App Builder")
        print("=" * 60)
        print(f"Platform: {self.platform}")
        print(f"Python: {sys.version.split()[0]}\n")
        
        # Check project structure
        if not self.check_project_structure():
            return 1
        
        # Ask user for build type
        print("Choose build type:")
        print("1. One-file (single executable, slower startup)")
        print("2. One-folder (multiple files, faster startup) [RECOMMENDED]")
        
        choice = input("\nEnter choice (1 or 2) [default: 2]: ").strip() or "2"
        onefile = choice == "1"
        
        print()
        
        # Run build steps
        try:
            self.install_dependencies()
            self.clean_build()
            
            success = self.build_executable(onefile)
            
            if not success:
                print("\n❌ Build failed. Check errors above.")
                return 1
            
            # Create distribution package
            self.create_distribution_package(onefile)
            
            # macOS specific steps
            self.post_build_macos()
            
            print("\n" + "=" * 60)
            print("✨ Build Process Completed Successfully!")
            print("=" * 60)
            
            print("\n📋 Next Steps:")
            if self.platform == "darwin":
                print("1. Test: open dist/AutomationDesktopApp.app")
                print("2. Or run: ./dist/AutomationDesktopApp.app/Contents/MacOS/AutomationDesktopApp")
                print("3. Distribute: AutomationApp-macOS.zip")
                print("\n💡 First run: Right-click → Open (to bypass Gatekeeper)")
            elif self.platform == "windows":
                print("1. Test: dist\\AutomationDesktopApp\\AutomationDesktopApp.exe")
                print("2. Distribute: AutomationApp-Windows.zip")
            else:
                print("1. Test: ./dist/AutomationDesktopApp/AutomationDesktopApp")
                print("2. Distribute: AutomationApp-Linux.tar.gz")
            
            print()
            return 0
            
        except KeyboardInterrupt:
            print("\n\n⚠️  Build cancelled by user")
            return 1
        except Exception as e:
            print(f"\n❌ Error during build: {e}")
            import traceback
            traceback.print_exc()
            return 1


def main():
    """Main function"""
    builder = BuildManager()
    sys.exit(builder.run())


if __name__ == "__main__":
    main()