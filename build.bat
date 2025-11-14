@echo off
REM Build script for Windows - Desktop Automation App
REM Updated to use correct project structure with desktop_app/ folder

echo ==================================
echo Desktop App Build Script (Windows)
echo ==================================

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed. Please install Python 3.8+
    pause
    exit /b 1
)

echo Python found: 
python --version

REM =============================================================================
REM Check and Install Tesseract OCR
REM =============================================================================
echo.
echo ==================================
echo Checking Tesseract OCR...
echo ==================================

where tesseract >nul 2>&1
if errorlevel 1 (
    echo.
    echo ⚠️  WARNING: Tesseract OCR not found!
    echo.
    echo Tesseract is required for OCR functionality in your app.
    echo.
    set /p auto_install="Would you like to download and install Tesseract now? (y/n): "
    
    if /i "%auto_install%"=="y" (
        echo.
        echo ==================================
        echo Installing Tesseract OCR
        echo ==================================
        echo.
        echo 📥 Downloading Tesseract installer...
        echo This may take a minute...
        echo.
        
        REM Download Tesseract installer using PowerShell
        powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Write-Host 'Downloading from official source...'; Invoke-WebRequest -Uri 'https://digi.bib.uni-mannheim.de/tesseract/tesseract-ocr-w64-setup-5.3.3.20231005.exe' -OutFile 'tesseract-installer.exe' -UseBasicParsing}"
        
        if exist tesseract-installer.exe (
            echo ✅ Download complete!
            echo.
            echo ==================================
            echo 🔧 Starting Tesseract Installer
            echo ==================================
            echo.
            echo IMPORTANT: Please complete the installation:
            echo   1. Click "Next" through the installer
            echo   2. ⚠️  CHECK the box "Add to PATH" during installation
            echo   3. Complete the installation
            echo   4. Wait for installer to finish
            echo.
            echo The script will wait for you to complete the installation...
            echo.
            pause
            
            REM Run installer and wait for completion
            start /wait tesseract-installer.exe
            
            echo.
            echo ==================================
            echo Verifying Installation...
            echo ==================================
            
            REM Wait a moment for PATH to update
            timeout /t 3 /nobreak >nul
            
            REM Check if tesseract is now available
            where tesseract >nul 2>&1
            if errorlevel 1 (
                echo.
                echo ⚠️  Tesseract not found in PATH
                echo.
                echo This usually means:
                echo   - You forgot to check "Add to PATH" box
                echo   - You need to restart Command Prompt
                echo.
                echo To fix manually:
                echo   1. Add to PATH: C:\Program Files\Tesseract-OCR
                echo   2. Or restart this script in a new Command Prompt
                echo.
                set /p continue2="Continue building anyway? (y/n): "
                if /i not "%continue2%"=="y" (
                    del tesseract-installer.exe 2>nul
                    exit /b 1
                )
            ) else (
                echo.
                echo ✅ Tesseract installed successfully!
                tesseract --version
                echo.
            )
            
            REM Clean up installer
            del tesseract-installer.exe 2>nul
            
        ) else (
            echo.
            echo ❌ Download failed!
            echo.
            echo Please download manually from:
            echo https://github.com/UB-Mannheim/tesseract/wiki
            echo.
            echo After installing:
            echo   1. Make sure to check "Add to PATH"
            echo   2. Restart this script
            echo.
            set /p continue2="Continue building anyway? (y/n): "
            if /i not "%continue2%"=="y" exit /b 1
        )
    ) else (
        echo.
        echo To install Tesseract manually:
        echo   1. Download from: https://github.com/UB-Mannheim/tesseract/wiki
        echo   2. Run the installer
        echo   3. Make sure to check "Add to PATH" during installation
        echo   4. Restart this script
        echo.
        set /p continue="Continue building anyway? (y/n): "
        if /i not "%continue%"=="y" exit /b 1
    )
) else (
    echo.
    echo ✅ Tesseract OCR found!
    tesseract --version
)



REM Step 1: Create virtual environment
echo.
echo Step 1: Creating virtual environment...
if exist build_env (
    echo Virtual environment already exists, using it...
) else (
    python -m venv build_env
)
call build_env\Scripts\activate.bat

REM Step 2: Install dependencies
echo.
echo Step 2: Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller

REM Step 3: Clean previous builds
echo.
echo Step 3: Cleaning previous builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del /q *.spec

REM Step 4: Verify project structure
echo.
echo Step 4: Verifying project structure...
set "STRUCTURE_OK=1"

if not exist desktop_app\__init__.py (
    echo ❌ ERROR: desktop_app\__init__.py not found!
    set "STRUCTURE_OK=0"
)

if not exist desktop_app\main.py (
    echo ❌ ERROR: desktop_app\main.py not found!
    set "STRUCTURE_OK=0"
)

if not exist Auto_folder\__init__.py (
    echo ❌ ERROR: Auto_folder\__init__.py not found!
    set "STRUCTURE_OK=0"
)

if not exist run.py (
    echo ❌ ERROR: run.py not found!
    set "STRUCTURE_OK=0"
)

if "%STRUCTURE_OK%"=="0" (
    echo.
    echo ⚠️  Project structure is incorrect!
    echo.
    echo Please fix it by running:
    echo    python fix_structure.py
    echo.
    echo Or manually create:
    echo    desktop_app\__init__.py
    echo    Auto_folder\__init__.py
    echo    run.py
    echo.
    pause
    exit /b 1
)

echo ✅ Project structure verified!

REM Step 5: Build executable
echo.
echo Step 5: Building executable...
echo.
echo Choose build type:
echo   1. One-file executable (slower startup, single file)
echo   2. One-folder executable (faster startup, multiple files) [RECOMMENDED]
echo.
set /p choice="Enter choice (1 or 2) [default: 2]: "

if "%choice%"=="" set choice=2

echo.
if "%choice%"=="1" (
    echo Building one-file executable...
    pyinstaller --onefile ^
                --windowed ^
                --name AutomationDesktopApp ^
                --add-data "desktop_app;desktop_app" ^
                --add-data "Auto_folder;Auto_folder" ^
                --hidden-import websockets ^
                --hidden-import selenium ^
                --hidden-import webdriver_manager ^
                --hidden-import desktop_app.auth_manager ^
                --hidden-import desktop_app.websocket_client ^
                --hidden-import desktop_app.ui_manager ^
                --hidden-import desktop_app.config ^
                --hidden-import desktop_app.main ^
                --hidden-import Auto_folder.first_icegate ^
                --hidden-import Auto_folder.second_icegate ^
                --hidden-import Auto_folder.Third_ebrc ^
                run.py
) else (
    echo Building one-folder executable...
    pyinstaller --onedir ^
                --windowed ^
                --name AutomationDesktopApp ^
                --add-data "desktop_app;desktop_app" ^
                --add-data "Auto_folder;Auto_folder" ^
                --hidden-import websockets ^
                --hidden-import selenium ^
                --hidden-import webdriver_manager ^
                --hidden-import desktop_app.auth_manager ^
                --hidden-import desktop_app.websocket_client ^
                --hidden-import desktop_app.ui_manager ^
                --hidden-import desktop_app.config ^
                --hidden-import desktop_app.main ^
                --hidden-import Auto_folder.first_icegate ^
                --hidden-import Auto_folder.second_icegate ^
                --hidden-import Auto_folder.Third_ebrc ^
                run.py
)

REM Check if build was successful
if errorlevel 1 (
    echo.
    echo ❌ Build failed! Check errors above.
    echo.
    echo Common issues:
    echo   - Missing dependencies: pip install -r requirements.txt
    echo   - Missing modules: Check hidden-import flags
    echo   - Project structure: Run python fix_structure.py
    echo.
    pause
    exit /b 1
)

echo.
echo ==================================
echo ✅ Build completed successfully!
echo ==================================
echo.
echo 📁 Build output location: .\dist\
dir dist
echo.

REM Step 6: Package for distribution
echo Step 6: Creating distribution package...
cd dist
if "%choice%"=="1" (
    echo Creating ZIP with single executable...
    powershell -Command "Compress-Archive -Path 'AutomationDesktopApp.exe' -DestinationPath '..\AutomationApp-Windows.zip' -Force"
) else (
    echo Creating ZIP with application folder...
    powershell -Command "Compress-Archive -Path 'AutomationDesktopApp' -DestinationPath '..\AutomationApp-Windows.zip' -Force"
)
cd ..

if exist AutomationApp-Windows.zip (
    echo ✅ Distribution package created: AutomationApp-Windows.zip
    for %%A in (AutomationApp-Windows.zip) do (
        set size=%%~zA
        set /a sizeMB=!size! / 1048576
        echo    Size: !sizeMB! MB ^(%%~zA bytes^)
    )
) else (
    echo ⚠️  Failed to create ZIP package
)

REM Deactivate virtual environment
call build_env\Scripts\deactivate.bat

echo.
echo ==================================
echo 🎉 Build process completed!
echo ==================================
echo.
echo 📦 What you got:
if "%choice%"=="1" (
    echo    dist\AutomationDesktopApp.exe     - Single executable file
) else (
    echo    dist\AutomationDesktopApp\         - Application folder
    echo       ├── AutomationDesktopApp.exe    - Main executable
    echo       ├── desktop_app\                - Your app code
    echo       ├── Auto_folder\                - Automation scripts
    echo       └── _internal\                  - Dependencies
)
echo    AutomationApp-Windows.zip          - Distribution package
echo.
echo 📋 Next steps:
echo    1. Test: dist\AutomationDesktopApp\AutomationDesktopApp.exe
echo    2. Share: AutomationApp-Windows.zip with clients
echo    3. Clients: Extract ZIP and run the .exe file
echo.
echo 💡 Tips:
echo    - Test on a machine without Python installed
echo    - Include a README.txt in the ZIP for clients
echo    - Consider code signing for production
echo.
pause