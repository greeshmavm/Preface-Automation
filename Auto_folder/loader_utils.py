"""
Loader Utility Functions for Selenium Automation

Provides consistent loader overlays across all automation scripts.
Two types of loaders available:
1. Standard loaders (with spinner animation) - for Files 1 & 2
2. Message-only loader (no spinner, dynamic updates) - for File 3

All loaders use the same ID (customLoader) for consistency.
"""


def show_loader_safe(driver, message="Automation running... please wait."):
    """
    Show a non-blocking loader overlay with light styling and spinner.
    
    Args:
        driver: Selenium WebDriver instance
        message: Message to display on loader
    
    Features:
        - Light background (rgba 0.3)
        - Lower z-index (10)
        - Spinner: 50px, 6px border
        - Font size: 22px
        - Only creates once (checks if already exists)
    
    Use Case:
        - Background operations that don't need user attention
        - General loading states
    """
    script = f"""
    if (!document.getElementById('customLoader')) {{
        var loader = document.createElement('div');
        loader.id = 'customLoader';
        loader.style.position = 'fixed';
        loader.style.top = '0';
        loader.style.left = '0';
        loader.style.width = '100%';
        loader.style.height = '100%';
        loader.style.backgroundColor = 'rgba(0, 0, 0, 0.3)';
        loader.style.zIndex = '10';
        loader.style.pointerEvents = 'none';
        loader.style.display = 'flex';
        loader.style.flexDirection = 'column';
        loader.style.alignItems = 'center';
        loader.style.justifyContent = 'center';
        loader.style.color = 'white';
        loader.style.fontSize = '22px';
        loader.style.fontFamily = 'Arial, sans-serif';
        loader.innerHTML = `
            <div style="border: 6px solid #f3f3f3;
                        border-top: 6px solid #3498db;
                        border-radius: 50%;
                        width: 50px;
                        height: 50px;
                        animation: spin 1s linear infinite;">
            </div>
            <p style="margin-top: 15px;">{message}</p>
        `;
        var style = document.createElement('style');
        style.innerHTML = `
        @keyframes spin {{
            0% {{ transform: rotate(0deg); }}
            100% {{ transform: rotate(360deg); }}
        }}
        `;
        document.head.appendChild(style);
        document.body.appendChild(loader);
    }}
    """
    try:
        driver.execute_script(script)
    except Exception as e:
        print(f"⚠️ Could not show loader: {e}")


def show_loader_blocking(driver, message="Processing... Please do not click."):
    """
    Show a blocking loader overlay with darker styling and larger spinner.
    
    Args:
        driver: Selenium WebDriver instance
        message: Message to display on loader
    
    Features:
        - Darker background (rgba 0.6)
        - Higher z-index (999999) - appears over modals
        - Spinner: 60px, 8px border
        - Font size: 24px
        - Only creates once (checks if already exists)
    
    Use Case:
        - Critical operations where user shouldn't interact
        - Important processing that needs attention
        - Operations that appear over modals/popups
    """
    script = f"""
    if (!document.getElementById('customLoader')) {{
        var loader = document.createElement('div');
        loader.id = 'customLoader';
        loader.style.position = 'fixed';
        loader.style.top = '0';
        loader.style.left = '0';
        loader.style.width = '100%';
        loader.style.height = '100%';
        loader.style.backgroundColor = 'rgba(0, 0, 0, 0.6)';
        loader.style.zIndex = '999999';
        loader.style.pointerEvents = 'none';
        loader.style.display = 'flex';
        loader.style.flexDirection = 'column';
        loader.style.alignItems = 'center';
        loader.style.justifyContent = 'center';
        loader.style.color = 'white';
        loader.style.fontSize = '24px';
        loader.style.fontFamily = 'Arial, sans-serif';
        loader.innerHTML = `
            <div style="border: 8px solid #f3f3f3;
                        border-top: 8px solid #3498db;
                        border-radius: 50%;
                        width: 60px;
                        height: 60px;
                        animation: spin 1s linear infinite;">
            </div>
            <p style="margin-top: 20px;">{message}</p>
        `;
        var style = document.createElement('style');
        style.innerHTML = `
        @keyframes spin {{
            0% {{ transform: rotate(0deg); }}
            100% {{ transform: rotate(360deg); }}
        }}
        `;
        document.head.appendChild(style);
        document.body.appendChild(loader);
    }}
    """
    try:
        driver.execute_script(script)
    except Exception as e:
        print(f"⚠️ Could not show blocking loader: {e}")


def show_loader_nonblocking(driver, message):
    """
    Show a message-only loader (NO spinner) with highest z-index.
    Can update message dynamically by calling again.
    
    Args:
        driver: Selenium WebDriver instance
        message: Message to display on loader
    
    Features:
        - Darkest background (rgba 0.7)
        - HIGHEST z-index (2147483647) - MAX JavaScript value, appears over EVERYTHING
        - NO spinner animation (message only)
        - Text centered
        - Can update message by calling again (doesn't prevent re-creation)
    
    Use Case:
        - Simple status messages
        - Dynamic message updates (call multiple times to update text)
        - Must appear over absolutely everything (popups, modals, overlays)
    
    Example:
        show_loader_nonblocking(driver, "Step 1: Loading...")
        # ... do some work ...
        show_loader_nonblocking(driver, "Step 2: Processing...")  # Updates message
    """
    js = f"""
    var loader = document.getElementById('customLoader');
    if (!loader) {{
        loader = document.createElement('div');
        loader.id = 'customLoader';
        loader.style.position = 'fixed';
        loader.style.top = '0';
        loader.style.left = '0';
        loader.style.width = '100%';
        loader.style.height = '100%';
        loader.style.backgroundColor = 'rgba(0, 0, 0, 0.7)';
        loader.style.zIndex = '2147483647';
        loader.style.display = 'flex';
        loader.style.flexDirection = 'column';
        loader.style.alignItems = 'center';
        loader.style.justifyContent = 'center';
        loader.style.color = 'white';
        loader.style.fontSize = '22px';
        loader.style.fontFamily = 'Arial, sans-serif';
        loader.style.textAlign = 'center';
        loader.style.pointerEvents = 'none';
        document.body.appendChild(loader);
    }}
    loader.innerHTML = '<div>' + arguments[0] + '</div>';
    loader.style.display = 'flex';
    """
    try:
        driver.execute_script(js, message)
    except Exception as e:
        print(f"⚠️ Could not show non-blocking loader: {e}")


def hide_loader(driver):
    """
    Remove loader overlay from page.
    Works for all loader types (all use customLoader ID).
    
    Args:
        driver: Selenium WebDriver instance
    
    Features:
        - Removes customLoader element
        - Safe to call even if loader doesn't exist
        - Silent on errors (won't crash if page closed)
    
    Use Case:
        - Call after any loader to clean up
        - Safe to call multiple times
    """
    script = """
    var loader = document.getElementById('customLoader');
    if (loader) loader.remove();
    """
    try:
        driver.execute_script(script)
    except Exception:
        pass  # Silent failure - driver may be closed

