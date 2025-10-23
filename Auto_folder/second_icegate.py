"""
Second ICEGATE Automation - Refactored for WebSocket Desktop App

CHANGES FROM ORIGINAL:
1. ✅ Removed localStorage-based session fetch
2. ✅ Updated function signature: run_second_icegate_automation(data=None)
3. ✅ Made backend URL configurable
4. ✅ All automation logic remains UNCHANGED
"""

import time
import json
import random
import requests
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException, TimeoutException, NoSuchElementException, \
    StaleElementReferenceException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
import chromedriver_autoinstaller

chromedriver_autoinstaller.install()


# ============================================================================
# CONFIGURATION - Update these URLs to match your environment
# ============================================================================
BACKEND_URL = "http://192.168.1.33:8000"  # Your Django backend URL
FRONTEND_URL = "http://192.168.1.14:3000"  # Your React frontend URL

API_SESSION_DATA = f"{BACKEND_URL}/api/v1/reconciliation/automation/session-data"
API_SB_LIST = f"{BACKEND_URL}/api/v1/reconciliation/shipping/bill/list"
API_UPDATE_SCRIP = f"{BACKEND_URL}/api/v1/reconciliation/scrip-number/update"


# ============================================================================
# REMOVED: wait_for_session_details() function
# REASON: Session data now comes from WebSocket trigger via function parameter
# ============================================================================


def fetch_credentials(session_data):
    """
    Fetch login credentials from backend API.
    
    NO CHANGES - Works exactly as before
    """
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"]
    }

    try:
        response = requests.post(API_SESSION_DATA, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            print(f" Start Date: {data['data']['start_date']}")
            print(f" End Date: {data['data']['end_date']}")
            print(f" Username : {creds['username']}")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API: {e}")
        return None


def login_to_icegate(driver, wait, username, password):
    """
    Force auto-login into ICEGATE.
    
    NO CHANGES - Works exactly as before
    """
    print("\n🌐 Switching to IceGate tab for login...")
    driver.switch_to.window(driver.window_handles[-1])
    print("Current URL:", driver.current_url)
    driver.refresh()

    # Remove popup if present
    try:
        popup = WebDriverWait(driver, 5).until(
            EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
        )
        driver.execute_script("arguments[0].remove();", popup)
        print("Popup removed.")
    except TimeoutException:
        pass

    try:
        print("⏳ Waiting for login form...")
        icegate_input = WebDriverWait(driver, 20).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
        )

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", icegate_input)
        time.sleep(1)

        icegate_input.clear()
        icegate_input.send_keys(username)

        pwd_input = driver.find_element(By.ID, "password")
        pwd_input.clear()
        pwd_input.send_keys(password)

        login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
        login_btn.click()
        print("🔑 Login button clicked, waiting for dashboard...")
        time.sleep(6)
        print("✅ Login successful (assumed after wait).")
    except Exception as e:
        print(f"❌ [LOGIN ERROR] Could not login: {e}")
        raise


def process_scheme_data(driver, wait, sb_data, scheme_name):
    """
    Handles navigation to Scrip tab, pagination, matching SBs, and API update
    for a single scheme.
    
    NO CHANGES - Works exactly as before
    """
    port_code = sb_data.get("port_code", "")
    port_code_id = sb_data.get("port_code_id", "")
    sb_numbers = set(sb_data["sb_no"])
    api_start = datetime.strptime(sb_data["start_date"], "%Y-%m-%d")
    api_end = datetime.strptime(sb_data["end_date"], "%Y-%m-%d")

    # Navigate to Scrip tab
    try:
        scrip_gen_tab = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
        )
        scrip_gen_tab.click()
        time.sleep(3)
    except Exception as e:
        print(f"❌ Failed to click 'Scrip Generation' tab for {scheme_name}. Error: {e}")
        return 0

    try:
        dropdown = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']")))
        dropdown.click()
        time.sleep(1)

        option_50 = wait.until(EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='10']")))
        option_50.click()
        time.sleep(3)

        print(f"📄 Pagination set to 50 per page for {scheme_name}.")
    except Exception as e:
        print(f"❌ Failed to set pagination for {scheme_name}. Error: {e}")
        try:
            driver.back()
        except:
            pass
        return 0

    # Pagination Loop and SB Matching
    print(f"\n🔍 Matching rows for {scheme_name}...")

    total_matched_rows = 0
    page_counter = 1

    while True:
        print(f"  [Page {page_counter}] Checking records...")

        try:
            table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            rows = table.find_elements(By.XPATH, ".//tbody/tr")
            rows_on_page = len(rows)
            print(f"  Found {rows_on_page} rows on page {page_counter}.")

            if rows_on_page == 0:
                print("  No more records found.")
                break

        except TimeoutException:
            print(f"  Timeout waiting for table data on page {page_counter}. Ending scan.")
            break
        except StaleElementReferenceException:
            print(f"  Stale elements detected on page {page_counter}. Retrying scan...")
            time.sleep(1)
            continue

        for index, row in enumerate(rows, start=1):
            try:
                cells = row.find_elements(By.TAG_NAME, "td")
                if len(cells) < 7:
                    continue

                sb_no = cells[1].text.strip()
                sb_date_str = cells[2].text.strip()
                row_port_code = cells[6].text.strip()

                # Parse date
                sb_date = None
                for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
                    try:
                        sb_date = datetime.strptime(sb_date_str, fmt)
                        break
                    except ValueError:
                        continue

                is_match = (
                    sb_no in sb_numbers and
                    row_port_code == port_code and
                    sb_date and api_start <= sb_date <= api_end
                )

                if is_match:
                    checkbox = cells[0].find_element(By.XPATH, ".//mat-checkbox")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                    
                    for _ in range(3):
                        driver.execute_script("arguments[0].click();", checkbox)
                        time.sleep(0.1)

                    total_matched_rows += 1

            except Exception as e:
                print(f"  ⚠️ Error in row {index} on page {page_counter}: {e}")
                time.sleep(1)

        # Check for Next Button
        try:
            next_button_xpath = "//button[contains(@class,'mat-paginator-navigation-next')]"
            next_button = wait.until(EC.presence_of_element_located((By.XPATH, next_button_xpath)))

            if next_button.is_enabled():
                driver.execute_script("arguments[0].click();", next_button)
                page_counter += 1
                time.sleep(4)
            else:
                break
        except Exception:
            break

    print(f"\n✅ Total matched rows for {scheme_name}: {total_matched_rows}")

    # Generate scrip code & send update
    if total_matched_rows > 0:
        scrip_code = f"SCR{random.randint(100000, 999999)}"
        payload = {"port_code_id": port_code_id, "scrip_code": scrip_code}
        print(f"📤 Sending Scrip Code: {scrip_code} → API ...")
        try:
            resp = requests.post(API_UPDATE_SCRIP, json=payload, timeout=10)
            print("API Update Response:", resp.json())
        except Exception as e:
            print("❌ Failed to send update:", e)

    return total_matched_rows


def handle_scrip_generation(driver, wait, session_data):
    """
    Iterate through schemes, call processing, and navigate back.
    
    NO CHANGES - Works exactly as before
    """
    print("\n--- Fetching Shipping Bill List from API ---")
    payload = {"session_id": session_data["session_id"], "process_type": "SCRIP_GENERATION"}

    try:
        response = requests.post(API_SB_LIST, json=payload, timeout=10)
        response.raise_for_status()
        sb_data = response.json().get("data")
    except Exception as e:
        print(f"❌ Error fetching SB list: {e}")
        return

    if not sb_data or not sb_data.get("sb_no"):
        print("⚠️ No SB numbers received from API. Exiting early.")
        return

    sb_numbers = set(sb_data["sb_no"])
    port_code = sb_data.get("port_code", "N/A")
    print(f"✅ Received {len(sb_numbers)} SB numbers for Port Code: {port_code}")

    # Navigate to Schemes List
    print("\n🌐 Navigating to Scrip Generation page...")
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        print("⏳ Waiting for page overlay/loading screen to disappear...")
        wait.until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        print("✅ Overlay is gone.")
    except TimeoutException:
        print("⚠️ Timeout: Overlay did not disappear, attempting click anyway.")

    ledger_card = wait.until(
        EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
    )
    ledger_card.click()
    time.sleep(1)
    
    option = wait.until(EC.element_to_be_clickable((By.XPATH, "//h2[@id='schemeCount']")))
    option.click()
    time.sleep(1)

    if len(driver.window_handles) > 1:
        driver.switch_to.window(driver.window_handles[-1])

    # Iterate through schemes
    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_CARD_XPATH = SCHEME_CONTAINER_XPATH + "/div"

    try:
        scheme_cards = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
        num_schemes = len(scheme_cards)
        print(f"Found {num_schemes} scheme(s) to process.")
    except Exception:
        print("❌ Could not find scheme list container. Exiting scheme processing.")
        return

    total_schemes_processed = 0
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"

    for i in range(num_schemes):
        try:
            scheme_cards_refreshed = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
            if i >= len(scheme_cards_refreshed):
                print(f"⚠️ Index {i} is out of bounds after refresh. Terminating loop.")
                break

            scheme_index = i + 1
            scheme_title_element = driver.find_element(
                By.XPATH, f"{SCHEME_CARD_XPATH}[{scheme_index}]//div[contains(@class, 'scheme-title')]"
            )
            scheme_name = scheme_title_element.text.strip()
        except Exception:
            scheme_name = f"Scheme {i + 1} (Name Unknown)"

        print(f"\n--- PROCESSING SCHEME {scheme_index}: {scheme_name} ---")

        BUTTON_XPATH = f"{SCHEME_CARD_XPATH}[{scheme_index}]//button[normalize-space()='View Complete Details']"

        try:
            complete_detail_btn = driver.find_element(By.XPATH, BUTTON_XPATH)
            wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
            complete_detail_btn.click()
            print(f"✅ Clicked 'View Complete Details' for {scheme_name}.")
            time.sleep(3)
            driver.switch_to.window(driver.window_handles[-1])

            matched_count = process_scheme_data(driver, wait, sb_data, scheme_name)

            if matched_count > 0:
                total_schemes_processed += 1

            # Navigate back twice
            print("Navigating back once (to Scheme Detail Overview)...")
            driver.back()
            time.sleep(2)
            wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
            print("✅ Returned to Scheme Detail Overview.")

            print("Navigating back a second time (to Scheme List)...")
            driver.back()
            time.sleep(2)

            wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            print(f"✅ Successfully returned to Scheme List for next iteration.")

        except Exception as e:
            print(f"❌ Failed to process or navigate back for {scheme_name}. Terminating loop. Error: {e}")
            try:
                driver.back()
                time.sleep(1)
                wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            except:
                pass
            break

    print(f"\n--- SCHEME PROCESSING COMPLETE ---")
    print(f"Total schemes processed and updated: {total_schemes_processed}")


# ============================================================================
# CHANGED: main() - Now accepts data parameter
# ============================================================================
def main(data=None):
    """
    Main automation logic.
    """
    print("🚀 Starting ICEGATE Scrip Automation...\n")
    driver = None
        
    try:
        if data:
            print("✅ Received data from WebSocket trigger:")
            print(json.dumps(data, indent=2))
            
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            
            # Get government website URL from data
            govt_website_url = data.get("govt_website_url", "https://foservices.icegate.gov.in/#/login")
            
        else:
            print("⚠️ No data provided. Running in manual test mode.")
            session_id = input("Enter session ID: ")
            process_type = input("Enter process type: ")
            govt_website_url = "https://foservices.icegate.gov.in/#/login"
            session_data = {
                "session_id": session_id,
                "process_type": process_type
            }
        
        # ========================================
        # STEP 1: Fetch credentials from API FIRST
        # ========================================
        print("📡 Fetching credentials from backend...")
        creds = fetch_credentials(session_data)
        if not creds:
            print("❌ Cannot continue without credentials.")
            raise Exception("Failed to fetch credentials")

        username = creds["credentials"]["username"]
        password = creds["credentials"]["password"]
        
        print(f"✅ Credentials fetched for user: {username}")
        
        # ========================================
        # STEP 2: Configure Chrome with separate profile
        # ========================================
        print("🔧 Configuring Chrome options...")
        
        chrome_opts = Options()
        chrome_opts.add_argument("--incognito")
        
        # Use separate user data directory to avoid conflicts
        import tempfile
        import os
        user_data_dir = os.path.join(tempfile.gettempdir(), f"selenium_chrome_{session_data['session_id']}")
        chrome_opts.add_argument(f"--user-data-dir={user_data_dir}")
        
        # Additional stability options
        chrome_opts.add_argument("--no-sandbox")
        chrome_opts.add_argument("--disable-dev-shm-usage")
        chrome_opts.add_argument("--disable-gpu")
        chrome_opts.add_argument("--disable-extensions")
        chrome_opts.add_argument("--disable-blink-features=AutomationControlled")
        chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_opts.add_experimental_option('useAutomationExtension', False)
        
        # Set page load strategy
        chrome_opts.page_load_strategy = 'eager'
        
        print("✅ Chrome options configured")
        
        # ========================================
        # STEP 3: Initialize Chrome Driver
        # ========================================
        print("🚀 Initializing Chrome driver...")
        
        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=chrome_opts)
            print("✅ Chrome driver initialized")
        except Exception as e:
            print(f"⚠️ webdriver_manager failed: {e}")
            print("🔄 Trying chromedriver_autoinstaller...")
            chromedriver_autoinstaller.install()
            driver = webdriver.Chrome(options=chrome_opts)
            print("✅ Chrome driver initialized via chromedriver_autoinstaller")
        
        driver.implicitly_wait(10)
        driver.maximize_window()
        wait = WebDriverWait(driver, 50)
        
        print(f"✅ Chrome instance started successfully")
        
        # ========================================
        # STEP 4: Navigate to government website DIRECTLY
        # ========================================
        print(f"🌐 Navigating to: {govt_website_url}")
        
        try:
            driver.get(govt_website_url)
            print(f"✅ Navigation initiated")
            
            # Simple wait instead of JS checks
            print("⏳ Waiting for page to load (10 seconds)...")
            time.sleep(10)
            print("✅ Page should be loaded now")
            
        except Exception as nav_error:
            print(f"⚠️ Navigation error: {nav_error}")
            print("⚠️ Continuing anyway...")
            time.sleep(5)
        
        # ========================================
        # STEP 5: Login to IceGate
        # ========================================
        print("🔐 Starting login process...")
        
        # Wait for overlay to disappear
        print("⏳ Checking for overlay...")
        OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
        try:
            WebDriverWait(driver, 10).until(
                EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH))
            )
            print("✅ No overlay blocking")
        except TimeoutException:
            print("ℹ️ No overlay detected")
        except Exception as e:
            print(f"⚠️ Overlay check failed: {e}, continuing...")
        
        # Remove popup
        print("⏳ Checking for popup...")
        try:
            popup = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
            )
            try:
                close_btn = popup.find_element(By.CSS_SELECTOR, ".close")
                close_btn.click()
                print("✅ Popup closed via button")
            except:
                try:
                    driver.execute_script("arguments[0].remove();", popup)
                    print("✅ Popup removed via JS")
                except:
                    print("⚠️ Could not remove popup, continuing...")
        except TimeoutException:
            print("ℹ️ No popup to remove")
        except Exception as e:
            print(f"⚠️ Popup removal failed: {e}, continuing...")

        # Wait for login form
        print("⏳ Waiting for login form...")
        try:
            icegate_element = WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
            )
            print("✅ Login form is visible")
        except TimeoutException:
            print("❌ Login form not found after 30 seconds")
            raise Exception("Login form not found")

        # Scroll login box into view
        print("⏳ Ensuring login form is in view...")
        try:
            login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
            time.sleep(1)
            print("✅ Login form scrolled into view")
        except Exception as e:
            print(f"⚠️ Could not scroll: {e}, continuing...")

        # Enter credentials
        print("⏳ Entering credentials...")
        try:
            icegate_element.clear()
            icegate_element.send_keys(username)
            print(f"✅ Entered username: {username}")

            password_field = driver.find_element(By.ID, "password")
            password_field.clear()
            password_field.send_keys(password)
            print("✅ Entered password")

            # Click login button
            login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
            login_btn.click()
            print("🔑 Login button clicked")
            
        except Exception as e:
            print(f"❌ Error entering credentials: {e}")
            raise

        # Wait for dashboard
        print("⏳ Waiting for dashboard to load...")
        time.sleep(8)
        
        try:
            WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
            )
            print("✅ Dashboard loaded successfully!")
        except TimeoutException:
            print("⚠️ Dashboard element not found, but continuing...")
            time.sleep(5)
        
        # ========================================
        # STEP 6: Handle scrip generation
        # ========================================
        print("\n🚀 Starting scrip generation process...")
        handle_scrip_generation(driver, wait, session_data)
        
        print("\n✅ Automation completed successfully!")

    except WebDriverException as e:
        print("❌ WebDriver Error:", e)
        raise
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        if driver:
            print("\n🧹 Closing browser...")
            try:
                driver.quit()
                print("✅ Browser closed successfully.")
            except:
                print("⚠️ Browser may have already closed")
                
        # Clean up temporary user data directory
        try:
            import shutil
            if 'user_data_dir' in locals() and os.path.exists(user_data_dir):
                shutil.rmtree(user_data_dir, ignore_errors=True)
                print("✅ Cleaned up temporary Chrome profile")
        except:
            pass


# ============================================================================
# CHANGED: run_second_icegate_automation() - Now accepts data parameter
# ============================================================================
def run_second_icegate_automation(data=None):
    """
    Callable function for desktop app.
    
    Args:
        data (dict): Automation data from WebSocket trigger
        
    CHANGES:
    - ✅ Now accepts 'data' parameter
    - ✅ Passes data to main()
    """
    print("=" * 60)
    print("  🚀 SECOND ICEGATE AUTOMATION - STARTING")
    print("=" * 60)
    
    main(data)
    
    print("=" * 60)
    print("  ✅ SECOND ICEGATE AUTOMATION - COMPLETED")
    print("=" * 60)


if __name__ == "__main__":
    run_second_icegate_automation()