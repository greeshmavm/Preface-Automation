#!/bin/bash
# Build script for Linux/Mac - Desktop Automation App
# Updated to use correct project structure with desktop_app/ folder

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo "=================================="
echo "Desktop App Build Script"
echo "=================================="

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}ERROR: Python3 is not installed. Please install Python 3.8+${NC}"
    exit 1
fi

echo -e "${GREEN}Python3 found: $(python3 --version)${NC}"

# Determine OS
OS="$(uname -s)"
case "${OS}" in
    Linux*)     PLATFORM="Linux";;
    Darwin*)    PLATFORM="macOS";;
    *)          PLATFORM="Unknown";;
esac

echo -e "${BLUE}Platform: ${PLATFORM}${NC}"
echo ""

# =============================================================================
# Check and Install Tesseract OCR
# =============================================================================
echo ""
echo "=================================="
echo "Checking Tesseract OCR..."
echo "=================================="

if command -v tesseract &> /dev/null; then
    echo -e "${GREEN}✅ Tesseract OCR found: $(tesseract --version 2>&1 | head -n1)${NC}"
else
    echo -e "${YELLOW}⚠️  WARNING: Tesseract OCR not found!${NC}"
    echo ""
    echo "Tesseract is required for OCR functionality in your app."
    echo ""
    
    read -p "Would you like to install Tesseract now? (y/n): " auto_install
    
    if [ "$auto_install" = "y" ] || [ "$auto_install" = "Y" ]; then
        echo ""
        echo "=================================="
        echo "Installing Tesseract OCR"
        echo "=================================="
        echo ""
        
        if [ "$PLATFORM" = "macOS" ]; then
            # =========================================================
            # macOS Installation
            # =========================================================
            echo "📥 Installing Tesseract for macOS..."
            
            # Check if Homebrew is installed
            if command -v brew &> /dev/null; then
                echo -e "${GREEN}✅ Homebrew found${NC}"
                echo ""
                echo "Installing Tesseract via Homebrew..."
                brew install tesseract
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                    tesseract --version 2>&1 | head -n1
                else
                    echo ""
                    echo -e "${RED}❌ Installation failed${NC}"
                    echo "Please try manually: brew install tesseract"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
            else
                echo -e "${YELLOW}Homebrew not found. Installing Homebrew first...${NC}"
                echo "This may take a few minutes..."
                echo ""
                
                /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Homebrew installed${NC}"
                    echo ""
                    echo "Now installing Tesseract..."
                    brew install tesseract
                    
                    if [ $? -eq 0 ]; then
                        echo ""
                        echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                        tesseract --version 2>&1 | head -n1
                    else
                        echo ""
                        echo -e "${RED}❌ Tesseract installation failed${NC}"
                        read -p "Continue anyway? (y/n): " continue_build
                        if [ "$continue_build" != "y" ]; then
                            exit 1
                        fi
                    fi
                else
                    echo ""
                    echo -e "${RED}❌ Failed to install Homebrew${NC}"
                    echo ""
                    echo "Please install manually:"
                    echo "  1. Install Homebrew: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
                    echo "  2. Install Tesseract: brew install tesseract"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
            fi
            
        elif [ "$PLATFORM" = "Linux" ]; then
            # =========================================================
            # Linux Installation
            # =========================================================
            echo "📥 Installing Tesseract for Linux..."
            echo "Detecting package manager..."
            echo ""
            
            # Detect and use appropriate package manager
            if command -v apt-get &> /dev/null; then
                echo -e "${CYAN}Using apt-get (Debian/Ubuntu)${NC}"
                echo ""
                sudo apt-get update
                sudo apt-get install -y tesseract-ocr
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                    tesseract --version 2>&1 | head -n1
                else
                    echo ""
                    echo -e "${RED}❌ Installation failed${NC}"
                    echo "Please try manually: sudo apt-get install tesseract-ocr"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
                
            elif command -v yum &> /dev/null; then
                echo -e "${CYAN}Using yum (RHEL/CentOS)${NC}"
                echo ""
                sudo yum install -y tesseract
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                    tesseract --version 2>&1 | head -n1
                else
                    echo ""
                    echo -e "${RED}❌ Installation failed${NC}"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
                
            elif command -v dnf &> /dev/null; then
                echo -e "${CYAN}Using dnf (Fedora)${NC}"
                echo ""
                sudo dnf install -y tesseract
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                    tesseract --version 2>&1 | head -n1
                else
                    echo ""
                    echo -e "${RED}❌ Installation failed${NC}"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
                
            elif command -v pacman &> /dev/null; then
                echo -e "${CYAN}Using pacman (Arch Linux)${NC}"
                echo ""
                sudo pacman -S --noconfirm tesseract
                
                if [ $? -eq 0 ]; then
                    echo ""
                    echo -e "${GREEN}✅ Tesseract installed successfully!${NC}"
                    tesseract --version 2>&1 | head -n1
                else
                    echo ""
                    echo -e "${RED}❌ Installation failed${NC}"
                    read -p "Continue anyway? (y/n): " continue_build
                    if [ "$continue_build" != "y" ]; then
                        exit 1
                    fi
                fi
            else
                echo -e "${RED}❌ Could not detect package manager${NC}"
                echo ""
                echo "Please install Tesseract manually:"
                echo "  Ubuntu/Debian: sudo apt-get install tesseract-ocr"
                echo "  Fedora/RHEL:   sudo yum install tesseract"
                echo "  Arch Linux:    sudo pacman -S tesseract"
                echo ""
                read -p "Continue anyway? (y/n): " continue_build
                if [ "$continue_build" != "y" ]; then
                    exit 1
                fi
            fi
        fi
        
        # Verify installation
        echo ""
        echo "Verifying Tesseract installation..."
        if command -v tesseract &> /dev/null; then
            echo -e "${GREEN}✅ Verification successful!${NC}"
            echo "   $(tesseract --version 2>&1 | head -n1)"
        else
            echo -e "${YELLOW}⚠️  Tesseract not found. You may need to restart terminal.${NC}"
        fi
        
    else
        echo ""
        echo "To install Tesseract manually:"
        if [ "$PLATFORM" = "macOS" ]; then
            echo "  brew install tesseract"
        else
            echo "  sudo apt-get install tesseract-ocr     # Ubuntu/Debian"
            echo "  sudo yum install tesseract             # RHEL/CentOS"
            echo "  sudo dnf install tesseract             # Fedora"
            echo "  sudo pacman -S tesseract               # Arch"
        fi
        echo ""
        read -p "Continue anyway? (y/n): " continue_build
        if [ "$continue_build" != "y" ]; then
            exit 1
        fi
    fi
fi


# end tessarat installation


# Step 1: Create virtual environment
echo -e "${YELLOW}Step 1: Creating virtual environment...${NC}"
if [ -d "build_env" ]; then
    echo "Virtual environment already exists, using it..."
else
    python3 -m venv build_env
fi
source build_env/bin/activate

# Step 2: Install dependencies
echo ""
echo -e "${YELLOW}Step 2: Installing dependencies...${NC}"
pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller

# Step 3: Clean previous builds
echo ""
echo -e "${YELLOW}Step 3: Cleaning previous builds...${NC}"
rm -rf build dist *.spec

# Step 4: Verify project structure
echo ""
echo -e "${YELLOW}Step 4: Verifying project structure...${NC}"
STRUCTURE_OK=1

if [ ! -f "desktop_app/__init__.py" ]; then
    echo -e "${RED}❌ ERROR: desktop_app/__init__.py not found!${NC}"
    STRUCTURE_OK=0
fi

if [ ! -f "desktop_app/main.py" ]; then
    echo -e "${RED}❌ ERROR: desktop_app/main.py not found!${NC}"
    STRUCTURE_OK=0
fi

if [ ! -f "Auto_folder/__init__.py" ]; then
    echo -e "${RED}❌ ERROR: Auto_folder/__init__.py not found!${NC}"
    STRUCTURE_OK=0
fi

if [ ! -f "run.py" ]; then
    echo -e "${RED}❌ ERROR: run.py not found!${NC}"
    STRUCTURE_OK=0
fi

if [ $STRUCTURE_OK -eq 0 ]; then
    echo ""
    echo -e "${YELLOW}⚠️  Project structure is incorrect!${NC}"
    echo ""
    echo "Please fix it by running:"
    echo "   python fix_structure.py"
    echo ""
    echo "Or manually create:"
    echo "   desktop_app/__init__.py"
    echo "   Auto_folder/__init__.py"
    echo "   run.py"
    echo ""
    deactivate
    exit 1
fi

echo -e "${GREEN}✅ Project structure verified!${NC}"

# Step 5: Build executable
echo ""
echo -e "${YELLOW}Step 5: Building executable...${NC}"
echo ""
echo "Choose build type:"
echo "  1. One-file executable (slower startup, single file)"
echo "  2. One-folder executable (faster startup, multiple files) [RECOMMENDED]"
echo ""
read -p "Enter choice (1 or 2) [default: 2]: " choice
choice=${choice:-2}

echo ""
if [ "$choice" = "1" ]; then
    echo -e "${BLUE}Building one-file executable...${NC}"
    pyinstaller --onefile \
                --windowed \
                --name AutomationDesktopApp \
                --add-data "desktop_app:desktop_app" \
                --add-data "Auto_folder:Auto_folder" \
                --hidden-import websockets \
                --hidden-import selenium \
                --hidden-import webdriver_manager \
                --hidden-import desktop_app.auth_manager \
                --hidden-import desktop_app.websocket_client \
                --hidden-import desktop_app.ui_manager \
                --hidden-import desktop_app.config \
                --hidden-import desktop_app.main \
                --hidden-import Auto_folder.first_icegate \
                --hidden-import Auto_folder.second_icegate \
                --hidden-import Auto_folder.Third_ebrc \
                run.py
else
    echo -e "${BLUE}Building one-folder executable...${NC}"
    pyinstaller --onedir \
                --windowed \
                --name AutomationDesktopApp \
                --add-data "desktop_app:desktop_app" \
                --add-data "Auto_folder:Auto_folder" \
                --hidden-import websockets \
                --hidden-import selenium \
                --hidden-import webdriver_manager \
                --hidden-import desktop_app.auth_manager \
                --hidden-import desktop_app.websocket_client \
                --hidden-import desktop_app.ui_manager \
                --hidden-import desktop_app.config \
                --hidden-import desktop_app.main \
                --hidden-import Auto_folder.first_icegate \
                --hidden-import Auto_folder.second_icegate \
                --hidden-import Auto_folder.Third_ebrc \
                run.py
fi

# Check if build was successful
if [ $? -ne 0 ]; then
    echo ""
    echo -e "${RED}❌ Build failed! Check errors above.${NC}"
    echo ""
    echo "Common issues:"
    echo "  - Missing dependencies: pip install -r requirements.txt"
    echo "  - Missing modules: Check hidden-import flags"
    echo "  - Project structure: Run python fix_structure.py"
    echo ""
    deactivate
    exit 1
fi

echo ""
echo "=================================="
echo -e "${GREEN}✅ Build completed successfully!${NC}"
echo "=================================="
echo ""
echo -e "${BLUE}📁 Build output location: ./dist/${NC}"
ls -lh dist/
echo ""

# Step 6: Package for distribution
echo -e "${YELLOW}Step 6: Creating distribution package...${NC}"
cd dist

if [ "$PLATFORM" = "macOS" ]; then
    if [ "$choice" = "1" ]; then
        echo "Creating ZIP with single executable..."
        zip -r ../AutomationApp-macOS.zip AutomationDesktopApp
    else
        echo "Creating ZIP with application bundle..."
        if [ -d "AutomationDesktopApp.app" ]; then
            zip -r ../AutomationApp-macOS.zip AutomationDesktopApp.app
        else
            zip -r ../AutomationApp-macOS.zip AutomationDesktopApp
        fi
    fi
    PACKAGE_NAME="AutomationApp-macOS.zip"
else
    if [ "$choice" = "1" ]; then
        echo "Creating tar.gz with single executable..."
        tar -czf ../AutomationApp-Linux.tar.gz AutomationDesktopApp
    else
        echo "Creating tar.gz with application folder..."
        tar -czf ../AutomationApp-Linux.tar.gz AutomationDesktopApp
    fi
    PACKAGE_NAME="AutomationApp-Linux.tar.gz"
fi

cd ..

if [ -f "$PACKAGE_NAME" ]; then
    echo -e "${GREEN}✅ Distribution package created: $PACKAGE_NAME${NC}"
    SIZE=$(du -h "$PACKAGE_NAME" | cut -f1)
    echo "   Size: $SIZE"
else
    echo -e "${YELLOW}⚠️  Failed to create distribution package${NC}"
fi

# macOS specific: Remove quarantine attribute
if [ "$PLATFORM" = "macOS" ]; then
    echo ""
    echo -e "${YELLOW}macOS: Removing quarantine attribute...${NC}"
    if [ -d "dist/AutomationDesktopApp.app" ]; then
        xattr -cr dist/AutomationDesktopApp.app 2>/dev/null && echo -e "${GREEN}✅ Quarantine removed${NC}"
    fi
fi

# Deactivate virtual environment
deactivate

echo ""
echo "=================================="
echo -e "${GREEN}🎉 Build process completed!${NC}"
echo "=================================="
echo ""
echo -e "${BLUE}📦 What you got:${NC}"
if [ "$choice" = "1" ]; then
    if [ "$PLATFORM" = "macOS" ]; then
        echo "   dist/AutomationDesktopApp        - Single executable"
    else
        echo "   dist/AutomationDesktopApp        - Single executable"
    fi
else
    if [ "$PLATFORM" = "macOS" ]; then
        echo "   dist/AutomationDesktopApp.app/   - Application bundle"
        echo "      └── (all files bundled inside)"
    else
        echo "   dist/AutomationDesktopApp/       - Application folder"
        echo "      ├── AutomationDesktopApp      - Main executable"
        echo "      ├── desktop_app/              - Your app code"
        echo "      ├── Auto_folder/              - Automation scripts"
        echo "      └── _internal/                - Dependencies"
    fi
fi
echo "   $PACKAGE_NAME                    - Distribution package"
echo ""
echo -e "${BLUE}📋 Next steps:${NC}"

if [ "$PLATFORM" = "macOS" ]; then
    echo "   1. Test: open dist/AutomationDesktopApp.app"
    echo "   2. Or run: ./dist/AutomationDesktopApp.app/Contents/MacOS/AutomationDesktopApp"
    echo "   3. Share: $PACKAGE_NAME with clients"
    echo "   4. Clients: Extract and run"
    echo ""
    echo -e "${YELLOW}💡 macOS Tips:${NC}"
    echo "   - First run: Right-click → Open (bypass Gatekeeper)"
    echo "   - Remove quarantine: xattr -cr AutomationDesktopApp.app"
    echo "   - Consider code signing for production"
else
    echo "   1. Test: ./dist/AutomationDesktopApp/AutomationDesktopApp"
    echo "   2. Share: $PACKAGE_NAME with clients"
    echo "   3. Clients: Extract and run"
    echo ""
    echo -e "${YELLOW}💡 Linux Tips:${NC}"
    echo "   - Make executable: chmod +x AutomationDesktopApp"
    echo "   - Test on target Linux distribution"
fi
echo ""