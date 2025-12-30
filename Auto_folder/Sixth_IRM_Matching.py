import time
import json
import platform
from datetime import datetime
from collections import defaultdict
import requests
from selenium import webdriver
from selenium.webdriver import ActionChains
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager
# import chromedriver_autoinstaller
from Auto_folder.api_client import get_api_client
from Auto_folder.loader_utils import show_loader_safe, show_loader_nonblocking, hide_loader
from Auto_folder.exceptions import (
    ElementNotFoundException,
    LoginException,
    NetworkException
)
import threading
import sys
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
import tkinter as tk

API_SESSION_DATA = "api/v1/ebrc/automation/session/data"

def fetch_credentials(session_data,api_client):
    payload = {"session_id": session_data["session_id"], "process_type": session_data["process_type"]}
    try:
        response = api_client.post(
            API_SESSION_DATA,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        data = response.json()
        print("📥 SESSION API FULL RESPONSE:", data)
        
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        raise NetworkException(
            section="Credentials-Fetch from API",
            user_message="Unable to reach the server right now. Please try again in a moment.",
            technical_details=f"ConnectionError: {str(e)}"
        )

        return None


def dgft_login(driver, wait, creds):
    MAX_LOGIN_RETRY = 3
    login_loaded = False
    for attempt in range(1, MAX_LOGIN_RETRY + 1):
        try:
            # show a non-blocking loader for user feedback
            show_loader_nonblocking(driver, f"The page is taking longer than usual to load.Retrying... (Attempt {attempt}/{MAX_LOGIN_RETRY})")

            # wait and click the skip/login link
            login_link = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "#skip")))
            driver.execute_script("arguments[0].click();", login_link)

            # give the page a short moment to render (avoid full refresh)
            time.sleep(2)

            # quick check: is username visible now?
            try:
                WebDriverWait(driver, 5).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "#username")))
                # success: hide loader and mark as loaded
                hide_loader(driver)
                login_loaded = True
                print("✅ Login form loaded (username visible).")
                break
            except Exception:
                # username not visible yet — hide current loader and retry if attempts remain
                hide_loader(driver)
                print("⚠️ Username not visible after clicking skip/login link.")

                if attempt < MAX_LOGIN_RETRY:
                    # brief pause before retrying
                    time.sleep(1)
                    continue
                # else fall through to final failure handling below

        except Exception as click_err:
            # hide loader and log the click error
            hide_loader(driver)
            print(f"❌ Failed to click login link on attempt {attempt}: {click_err}")

            if attempt < MAX_LOGIN_RETRY:
                time.sleep(1)
                continue
            # else fall through to final failure handling below

    # FINAL FAILURE (after all retries)
    if not login_loaded:
        # show a final, user-friendly loader message before giving up
        show_loader_nonblocking(
            driver,
            "⚠️ Login page is not responding due to heavy load. Please try again later."
        )
        time.sleep(2)
        hide_loader(driver)

        raise ElementNotFoundException(
            section="DGFT Login - Login Page Load",
            user_message="The page failed to load fully. Please try again.",
            technical_details="Username field not found after clicking skip/login link after multiple attempts."
        )

#   Captcha handling
    
    captcha_selectors = [
        "//img[@id='captcha']",
      
       "//img[@alt='Captcha']",
       "//img[contains(@class, 'img-chptcha')]",
       "//img[contains(@src, 'SimpleCaptcha')]",
       "//div[@class='col-md-12']//img[@id='captcha']"
    ]
    
    print("⏳ Waiting for page and captcha to load...")
    show_loader_nonblocking(driver, "Page is loading slowly. Please wait...")
    
    MAX_WAIT = 60
    start_time = time.time()
    page_ready = False
    captcha_found = False
    
    while (time.time() - start_time) < MAX_WAIT:
        try:
            # Check document.readyState
            ready_state = driver.execute_script("return document.readyState")
            
            if ready_state == "complete" and not page_ready:
                page_ready = True
                print("✅ Page readyState: complete")
            
            # Once page is ready, look for captcha
            if page_ready:
                for selector in captcha_selectors:
                    try:
                        element = driver.find_element(By.XPATH, selector)
                        if element.is_displayed():
                            captcha_found = True
                            print(f"✅ Captcha found: {selector}")
                            break
                    except:
                        continue
                
                if captcha_found:
                    break
            
            time.sleep(0.5)
            
        except Exception as e:
            print(f"⚠️ Check error: {e}")
            time.sleep(0.5)
    
    hide_loader(driver)
    
    if not captcha_found:
        elapsed = int(time.time() - start_time)
        show_loader_nonblocking(
            driver,
            "⚠️ Captcha failed to load. The page may be experiencing issues."
        )
        time.sleep(3)
        hide_loader(driver)
        
        raise ElementNotFoundException(
            section="DGFT Login - Captcha Load",
            user_message="Captcha failed to load. Please try again later.",
            technical_details=f"Captcha not found after {elapsed}s (readyState: {ready_state})"
        )
    
    try:  
        username_field = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#username")))
        username_field.send_keys(creds["credentials"]["username"])
    except TimeoutException as e:  
        raise ElementNotFoundException(  
            section="DGFT Login - Username Field",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=f"Timeout waiting for #username field, "
        )
    except Exception as e:  #
        raise ElementNotFoundException( 
            section="DGFT Login - Username Entry",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=f"Failed to enter username in #username field,"
        )
    
    try: 
        password_field = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#password")))
        password_field.send_keys(creds["credentials"]["password"])
    except TimeoutException as e:  
        raise ElementNotFoundException(
            section="DGFT Login - Password Field",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=f"Timeout waiting for #password field "
        )
    except Exception as e:
        raise ElementNotFoundException(
            section="DGFT Login - Password Entry",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=f"Failed to enter password in #password field"
        )
    
    print("✅ Page fully loaded with captcha")
    # ================
    #  Login Alert modal 
    # ===================
    try:  
        
        driver.execute_script("alert('Please enter the captcha and click the Login button.');")
    except Exception as e:
        print(f"⚠️ Could not show captcha alert:")

    while True:
        try:
            alert = driver.switch_to.alert
            time.sleep(0.5)
        except:
            break

    try: 
        current_url = driver.current_url
    except Exception as e: 
        raise NetworkException(
            section="DGFT Login - URL Capture",
            user_message="Cannot access page URL. Please check your internet connection and try again.",
            technical_details=f"Failed to get current_url, Error:"
        )
    try:
        WebDriverWait(driver, 300).until(
            lambda d: d.current_url != current_url
        )
    except TimeoutException as e:
        print("❌ Login button not clicked within 300 seconds. Exiting.")
        raise LoginException( 
            section="DGFT Login - User Action Timeout",
            user_message="Login button was not clicked within 5 minutes. Please try again and click the login button after entering captcha.",
            technical_details=f"Timeout (300s) waiting for URL change after captcha alert, Original URL: {current_url}"
        )
    except Exception as e: 
        raise LoginException(
            section="DGFT Login - URL Change Detection",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=f"Unexpected error waiting for URL change, Error: "
        )

    logged_in = False
    login_check_errors = []  
    
    for attempt in range(120): 
        try:
            driver.find_element(By.XPATH, "//a[normalize-space()='Services']")
            logged_in = True
            break
        except NoSuchElementException:
            time.sleep(1)
        except Exception as e:  
            login_check_errors.append(str(e)) 
            time.sleep(1)

    if not logged_in:
        print("❌ Login not detected after 120 seconds. Exiting.")
        
        error_details = f"Timeout (120s) waiting for Services link. Checked 120 times at 1s intervals."
        if login_check_errors: 
            error_details += f" Errors encountered: {', '.join(set(login_check_errors[:5]))}"  
        
        raise LoginException(  
            section="DGFT Login - Verification",
            user_message="The page failed to load fully. Please try again later.",
            technical_details=error_details
        )

    return logged_in


def main(data=None,api_client=None,ui_callback=None):
    driver = None
    def update_ui(message, level="info"):
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    # all_extracted_records = []
    try:
        if data:
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            
            govt_website_url = data.get("govt_website_url", "https://dgft.gov.in/")
        else:
            raise ElementNotFoundException(
                section="Session Data",
                user_message="Session Data missing",
                technical_details="Session data is not getting in to the main function"
            )
        creds = fetch_credentials(session_data,api_client)
        if not creds:
            raise Exception("Failed to fetch credentials")
        # try:
        #     creds = fetch_credentials(session_data, api_client)
        # except Exception as e:
        #     update_ui(f"❌ {str(e)}", "error")
        #     raise
        update_ui("⚙️ Preparing browser settings...", "info")
        chrome_opts = Options()
        chrome_opts.add_argument("--incognito") 
        
        
        # Use separate user data directory to avoid conflicts
        import tempfile
        import os
        user_data_dir = os.path.join(
            tempfile.gettempdir(), 
            f"selenium_chrome_{session_data['session_id']}"
        )

        os.makedirs(user_data_dir, exist_ok=True)

        chrome_opts.add_argument(f"--user-data-dir={user_data_dir}")
        chrome_opts.add_argument("--no-sandbox")
        chrome_opts.add_argument("--disable-dev-shm-usage")
        chrome_opts.add_argument("--disable-gpu")
        
        # ✅ FIX: Suppress GCM errors
        chrome_opts.add_argument("--disable-extensions")
        chrome_opts.add_argument("--disable-background-networking")
        chrome_opts.add_argument("--disable-sync")
        chrome_opts.add_argument("--disable-default-apps")
        
        chrome_opts.add_argument("--disable-blink-features=AutomationControlled")
        chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        chrome_opts.add_experimental_option('useAutomationExtension', False)
        
        # ✅ FIX: Use 'normal' strategy instead of 'eager'
        chrome_opts.page_load_strategy = 'normal'

        # Suppress console logs
        chrome_opts.add_experimental_option('excludeSwitches', ['enable-logging'])
        print(f"🔧 Chrome profile directory: {user_data_dir}")
        try:
            update_ui("🚀 Chrome is trying to open... Please wait", "warning")
            # driver = webdriver.Chrome(options=chrome_opts)
            service = Service(
                ChromeDriverManager().install()
            )

            driver = webdriver.Chrome(
                service=service,
                options=chrome_opts
            )

            update_ui("✅ Chrome has opened successfully!", "success")
        except Exception as e:
            print(f"❌ Failed to initialize Chrome browser: {e}")
            raise NetworkException(
                section="WebDriver Initialization",
                user_message="Failed to start the browser. Please ensure Chrome is installed and try again.",
                technical_details=f"Chrome initialization error: {str(e)}"
            )
        update_ui("🌐Loading DGFT website...", "warning")
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)
        MAX_NAV_RETRIES = 3
        page_loaded = False
        loader_shown=False
        show_loader_nonblocking(driver, "⏳ Establishing connection with the DGFT portal…" )
        loader_shown=True
        for attempt in range(MAX_NAV_RETRIES):
            try:
                print(f"📍 Navigation attempt {attempt + 1}/{MAX_NAV_RETRIES}")
                driver.get(govt_website_url)
                if attempt == 0:
                    show_loader_nonblocking(driver, "⏳ Loading DGFT page, please wait...")
                    loader_shown = True
                # Simple wait for page load
                print("⏳ Waiting for page to load (10 seconds)...")
                time.sleep(2)
                print("✅ Page loaded successfully")
                page_loaded = True
                if loader_shown:
                    hide_loader(driver)
                break  # Exit loop if successful
            except Exception as nav_error:
                if attempt >= 0 and not loader_shown and attempt + 1 < MAX_NAV_RETRIES:  
                    show_loader_nonblocking(
                        driver,
                        f"⏳  Network seems slow. Retrying the page, Please wait..."
                    )
                    loader_shown = True

                print(f"⚠️ Navigation error on attempt {attempt + 1}: {nav_error}")
                if attempt < MAX_NAV_RETRIES - 1:
                    print(f"🔄 Retrying in 2 seconds...")
                    time.sleep(2)
                else:
                    if loader_shown:
                        show_loader_nonblocking(driver, "❌ Network seems slow. Please try again later.")
                        print("❌ Failed to load page after all retries")
        if loader_shown:
            hide_loader(driver)

        if not page_loaded:
            raise ElementNotFoundException(
                section=" website site loading",
                user_message="Network seems slow. Please try again later",
                technical_details="failed to load website home page"
            )
        update_ui("✅ DGFT website loaded successfully!", "success") 
        if dgft_login(driver, wait, creds):
            hide_loader(driver)
            print("✅ Successfully logged into DGFT")
            
            
            update_ui("✅ Successfully logged into DGFT!", "success") 
        else:
            print("❌ DGFT login failed or captcha not completed.")
            update_ui("✅ DGFT login failed!", "success") 
            raise Exception("DGFT login failed")

    except Exception as e:
        import traceback
        print(f"\n❌ [CRITICAL] Fatal Error: {e}")
        traceback.print_exc()
        raise

    finally:
        if driver:
            try:
                hide_loader(driver)
            except Exception:
                pass
            try:
                driver.quit()
                print("✅ Browser closed successfully.")
            except:
                print("⚠️ Browser may have already closed")
        try:
            import shutil
            if 'user_data_dir' in locals() and os.path.exists(user_data_dir):
                shutil.rmtree(user_data_dir, ignore_errors=True)
                print("✅ Cleaned up temporary Chrome profile")
        except:
            pass



def run_Sixth_ebrc_automation(data=None,ui_callback=None):
    print("  🚀 Sixth EBRC AUTOMATION - STARTING")
    api_client = get_api_client()
    main(data, api_client, ui_callback)
    print("  ✅ Sixth EBRC AUTOMATION - COMPLETED")


if __name__ == "__main__":
    run_Sixth_ebrc_automation()