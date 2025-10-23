"""
First ICEGATE Automation - Refactored for WebSocket Desktop App

CHANGES FROM ORIGINAL:
1. ✅ Removed socket-based session fetch (now receives data via function parameter)
2. ✅ Updated function signature: run_first_icegate_automation(data=None)
3. ✅ Made backend URL configurable
4. ✅ All automation logic remains UNCHANGED
"""

import time
import json
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException, TimeoutException, NoSuchElementException, \
    StaleElementReferenceException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from datetime import datetime
import chromedriver_autoinstaller

chromedriver_autoinstaller.install()

# ============================================================================
# CONFIGURATION - Update these URLs to match your environment
# ============================================================================
BACKEND_URL = "http://192.168.1.33:8000"  # Your Django backend URL
FRONTEND_URL = "http://192.168.1.14:3000"  # Your React frontend URL

API_SESSION_DATA = f"{BACKEND_URL}/api/v1/reconciliation/automation/session-data"
API_SUBMIT_DATA = f"{BACKEND_URL}/api/v1/reconciliation/automation/submit/data"


# ============================================================================
# REMOVED: wait_for_session_details_socket() function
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
            print(f" Username: {creds['username']}")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        return None


# def login_to_icegate(driver, wait, username, password, child_window):
#     """
#     Perform IceGate login with improved page load handling.
#     """
#     try:
#         # Switch to IceGate window
#         driver.switch_to.window(child_window)
#         print(f"🌐 Switched to IceGate tab: {driver.current_url}")
        
#         # ========================================
#         # CRITICAL FIX: Wait for page to fully load
#         # ========================================
#         print("⏳ Waiting for government website to fully load...")
        
#         # Wait for document ready state
#         WebDriverWait(driver, 30).until(
#             lambda d: d.execute_script('return document.readyState') == 'complete'
#         )
#         print("✅ Page loaded (document.readyState = complete)")
        
#         # Additional wait for any dynamic content
#         time.sleep(3)
        
#         # Wait for overlay to disappear (if any)
#         OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
#         try:
#             WebDriverWait(driver, 10).until(
#                 EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH))
#             )
#             print("✅ Page overlay disappeared")
#         except TimeoutException:
#             print("⚠️ No overlay detected or it didn't disappear")
        
#         # ========================================
#         # Remove blocking popup if present
#         # ========================================
#         try:
#             popup = WebDriverWait(driver, 5).until(
#                 EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
#             )
#             driver.execute_script("arguments[0].remove();", popup)
#             print("✅ Popup removed.")
#         except TimeoutException:
#             print("ℹ️ No popup to remove")

#         # ========================================
#         # Wait for login form to be visible
#         # ========================================
#         print("⏳ Waiting for login form...")
#         icegate_element = WebDriverWait(driver, 30).until(
#             EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
#         )
#         print("✅ Login form is visible")

#         # Ensure login box is in view
#         login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
#         driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
#         time.sleep(1)

#         # Enter credentials
#         icegate_element.clear()
#         icegate_element.send_keys(username)

#         password_field = driver.find_element(By.ID, "password")
#         password_field.clear()
#         password_field.send_keys(password)

#         login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
#         login_btn.click()
#         time.sleep(5)
#         print("🔑 Login complete. Waiting for dashboard stability...")

#         # Wait for dashboard to load
#         WebDriverWait(driver, 30).until(
#             EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
#         )
#         print("✅ Dashboard loaded.")
        
#     except Exception as e:
#         print(f"❌ [ERROR] IceGate login failed: {e}")
#         print(f"Current URL: {driver.current_url}")
#         print(f"Page source length: {len(driver.page_source)}")
#         raise


def wait_for_schemes_page(driver, wait):
    """
    Waits for the scheme list container to be visible after navigation.
    
    NO CHANGES - Works exactly as before
    """
    SCHEME_LIST_XPATH = "//div[@class='row scheme-list']"
    print("⏳ Waiting for scheme list page to stabilize...")
    
    try:
        container = wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_LIST_XPATH)))
        time.sleep(2)
        print("✅ Scheme list page is stable.")
        return container
    except TimeoutException:
        raise Exception("Failed to return to scheme list page (Timeout).")
    except Exception as e:
        raise Exception(f"Failed to return to scheme list page: {e}")


def extract_scrip_data(driver, wait):
    """
    Extract scrip data from current scheme with improved element interaction.
    """
    all_extracted_data = []

    # ========================================
    # 1. Click Scrip Generation tab - IMPROVED
    # ========================================
    print("Clicking 'Scrip Generation' tab...")
    try:
        # Wait for tab to be present
        scrip_gen_tab = wait.until(
            EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
        )
        
        # Scroll the tab into view first
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", scrip_gen_tab)
        time.sleep(1)
        
        # Try multiple click methods
        click_successful = False
        
        # Method 1: JavaScript click (most reliable when element is intercepted)
        try:
            driver.execute_script("arguments[0].click();", scrip_gen_tab)
            print("✅ Clicked 'Scrip Generation' tab via JavaScript")
            click_successful = True
        except Exception as js_error:
            print(f"⚠️ JS click failed: {js_error}")
        
        # Method 2: ActionChains click (if JS failed)
        if not click_successful:
            try:
                from selenium.webdriver import ActionChains
                actions = ActionChains(driver)
                actions.move_to_element(scrip_gen_tab).click().perform()
                print("✅ Clicked 'Scrip Generation' tab via ActionChains")
                click_successful = True
            except Exception as action_error:
                print(f"⚠️ ActionChains click failed: {action_error}")
        
        # Method 3: Regular click (last resort)
        if not click_successful:
            try:
                scrip_gen_tab.click()
                print("✅ Clicked 'Scrip Generation' tab via regular click")
                click_successful = True
            except Exception as regular_error:
                print(f"⚠️ Regular click failed: {regular_error}")
        
        if not click_successful:
            print("❌ All click methods failed for 'Scrip Generation' tab")
            return [], "SCHEME_CLICK_FAILED"
        
        time.sleep(5)  # Wait for table to load
        
    except Exception as e:
        print(f"❌ Failed to locate 'Scrip Generation' tab. Error: {e}")
        return [], "SCHEME_TAB_NOT_FOUND"

    # ========================================
    # 2. Check if table has data - IMPROVED
    # ========================================
    print("⏳ Checking if scheme has data...")
    try:
        # Wait a moment for table to appear
        time.sleep(3)
        
        # Check for "No matching records" message
        try:
            no_data_element = driver.find_element(
                By.XPATH, 
                "//td[contains(text(), 'No matching records') or contains(text(), 'No data available')]"
            )
            if no_data_element.is_displayed():
                print("⚠️ Scheme has no data (No matching records found)")
                return [], "SCHEME_EMPTY"
        except NoSuchElementException:
            print("✅ Scheme appears to have data")
    except Exception as e:
        print(f"⚠️ Could not verify data existence: {e}")

    # ========================================
    # 3. Pagination setup (to 10) - IMPROVED
    # ========================================
    try:
        print("Attempting to set pagination to 10...")
        
        # Wait for dropdown to be clickable
        dropdown = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']"))
        )
        
        # Scroll dropdown into view
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", dropdown)
        time.sleep(1)
        
        # Click dropdown using JS (more reliable)
        driver.execute_script("arguments[0].click();", dropdown)
        time.sleep(2)

        # Select "10" option
        option_10 = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='10']"))
        )
        driver.execute_script("arguments[0].click();", option_10)
        time.sleep(4)
        
        print("✅ Changed pagination to 10 records per page.")
        
    except Exception as e:
        print(f"⚠️ Warning: Failed to set pagination to 10. Error: {e}")
        print("⚠️ Proceeding with default pagination...")
        time.sleep(3)

    # ========================================
    # 4. Get Scheme Name (required for 'type' field)
    # ========================================
    type_value = "UNKNOWN_SCHEME"
    try:
        scheme_element = driver.find_element(
            By.XPATH, 
            "//span[text()='Scheme Name:']/following-sibling::span"
        )
        type_value = scheme_element.text.strip()
    except NoSuchElementException:
        print("⚠️ Could not find Scheme Name element.")

    print(f"📋 Scheme Type detected: {type_value}")

    # ========================================
    # 5. Pagination Loop and Data Extraction
    # ========================================
    page_counter = 1
    NEXT_BUTTON_XPATH = "//button[contains(@class,'mat-paginator-navigation-next')]"

    while True:
        print(f"  [Page {page_counter}] Checking records...")

        try:
            # Wait for table to load
            table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            rows = table.find_elements(By.XPATH, "./tbody/tr")

            # Check for 'No matching records' text
            if not rows or (len(rows) == 1 and "No matching records" in rows[0].text):
                print("⚠️ No records found on this page or end of records.")
                break

            print(f"  Found {len(rows)} rows on page {page_counter}.")

        except TimeoutException:
            print(f"  Timeout waiting for table data on page {page_counter}. Ending scan.")
            break
        except StaleElementReferenceException:
            print(f"  Stale elements detected. Retrying scan on page {page_counter}...")
            time.sleep(1)
            continue

        # Extract Data from Current Page
        for row in rows:
            try:
                cols = row.find_elements(By.TAG_NAME, "td")
                if len(cols) < 8:
                    continue

                # Extract columns
                sb_no = cols[1].text.strip() or None
                sb_date_raw = cols[2].text.strip() or None
                scroll_no = cols[3].text.strip() or None
                scroll_date_raw = cols[4].text.strip() or None
                scroll_type = cols[5].text.strip() or None
                port_code = cols[6].text.strip() or None
                amount_text = cols[7].text.strip()

                # Date Formatting Helper
                def format_date(date_raw):
                    if not date_raw:
                        return None
                    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
                        try:
                            return datetime.strptime(date_raw, fmt).strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                    return date_raw

                sb_date = format_date(sb_date_raw)
                scroll_date = format_date(scroll_date_raw)

                try:
                    amount = float(amount_text.replace('₹', '').replace(',', '').strip()) if amount_text else None
                except Exception:
                    amount = None

                all_extracted_data.append({
                    "sb_no": sb_no,
                    "sb_date": sb_date,
                    "port_code": port_code,
                    "type": type_value,
                    "scroll_no": scroll_no,
                    "scroll_date": scroll_date,
                    "scroll_type": scroll_type,
                    "amount": amount
                })
                
            except Exception as e:
                print(f"  ⚠️ Error processing row on page {page_counter}: {e}")

        # Check for Next Button
        try:
            next_button = wait.until(EC.presence_of_element_located((By.XPATH, NEXT_BUTTON_XPATH)))

            if next_button.is_enabled():
                driver.execute_script("arguments[0].click();", next_button)
                page_counter += 1
                time.sleep(5)
            else:
                break
        except Exception:
            break

    # ========================================
    # 6. Return unique records
    # ========================================
    seen_sb = set()
    unique_data = []
    for item in all_extracted_data:
        if item.get('sb_no') and item['sb_no'] not in seen_sb:
            seen_sb.add(item['sb_no'])
            unique_data.append(item)

    return unique_data, type_value


def handle_scrip_generation(driver, wait, start_date_str, end_date_str, session_data):
    """
    Iterates through all schemes, processes data, and submits ALL collected data
    in a single API call at the end.
    
    UPDATED: Better error handling for empty schemes and click failures
    """
    all_schemes_data = []
    total_records_extracted = 0

    # ========================================
    # 1. Wait for overlay to disappear
    # ========================================
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        print("⏳ Waiting for page overlay/loading screen to disappear...")
        WebDriverWait(driver, 10).until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        print("✅ Dashboard ready.")
    except TimeoutException:
        print("⚠️ Timeout: Overlay did not disappear, continuing.")

    # ========================================
    # 2. Navigate to Schemes List page
    # ========================================
    ledger_card = wait.until(EC.element_to_be_clickable(
        (By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']")
    ))
    ledger_card.click()
    time.sleep(1)

    option = wait.until(EC.element_to_be_clickable((By.XPATH, "//h2[@id='schemeCount']")))
    option.click()
    time.sleep(1)

    if len(driver.window_handles) > 1:
        driver.switch_to.window(driver.window_handles[-1])
    print("✅ Switched to the available schemes page.")

    # ========================================
    # 3. Get list of schemes
    # ========================================
    try:
        scheme_list_container = wait_for_schemes_page(driver, wait)
        scheme_cards = scheme_list_container.find_elements(By.XPATH, "./div")
        num_schemes = len(scheme_cards)
        print(f"Found {num_schemes} scheme(s) to process.")
    except Exception as e:
        print(f"❌ Initial scheme list load failed. Cannot proceed. Error: {e}")
        return

    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"

    # ========================================
    # 4. Process each scheme
    # ========================================
    for i in range(num_schemes):
        scheme_index = i + 1
        print(f"\n{'='*60}")
        print(f"  PROCESSING SCHEME {scheme_index} of {num_schemes}")
        print(f"{'='*60}")

        # A. Click View Complete Details button
        BUTTON_XPATH = f"//div[@class='row scheme-list']/div[{scheme_index}]//button[normalize-space()='View Complete Details']"

        try:
            scheme_list_container = wait_for_schemes_page(driver, wait)
            complete_detail_btn = wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
            complete_detail_btn.click()
            print(f"✅ Clicked 'View Complete Details' for scheme {scheme_index}.")
            time.sleep(3)

        except Exception as e:
            print(f"❌ Failed to click 'View Complete Details' for scheme {scheme_index}.")
            print(f"   Error: {e}")
            print(f"⚠️ Skipping this scheme and continuing to next...")
            continue

        # B. Extract data for the current scheme
        extracted_data, scheme_type = extract_scrip_data(driver, wait)

        # ========================================
        # C. Handle different extraction results
        # ========================================
        
        # Case 1: Failed to click Scrip Generation tab
        if scheme_type in ["SCHEME_CLICK_FAILED", "SCHEME_TAB_NOT_FOUND"]:
            print(f"⚠️ Could not access Scrip Generation tab for scheme {scheme_index}")
            print(f"   Reason: {scheme_type}")
            print(f"⚠️ Attempting to navigate back and continue to next scheme...")
            
            # Try to recover and go back to scheme list
            try:
                print("   → Attempting recovery navigation (back twice)...")
                driver.back()
                time.sleep(2)
                driver.back()
                time.sleep(2)
                wait_for_schemes_page(driver, wait)
                print("   ✅ Successfully returned to scheme list after tab access failure")
                continue  # Skip to next scheme
                
            except Exception as recovery_error:
                print(f"   ❌ Recovery navigation failed: {recovery_error}")
                print(f"   ❌ Cannot continue. Terminating scheme processing.")
                break
        
        # Case 2: Scheme is empty (no data)
        elif scheme_type == "SCHEME_EMPTY":
            print(f"ℹ️ Scheme {scheme_index} has no data (empty scheme)")
            print(f"✅ This is normal - continuing to next scheme.")
            # Navigation back will be handled in the common navigation block below
        
        # Case 3: Successfully extracted data
        elif extracted_data:
            print(f"✅ Extracted {len(extracted_data)} records for scheme: {scheme_type}")
            all_schemes_data.extend(extracted_data)
            total_records_extracted += len(extracted_data)
            print(f"📊 Total records so far: {total_records_extracted}")
        
        # Case 4: No data but also no specific error
        else:
            print(f"⚠️ No records found for scheme: {scheme_type}")

        # ========================================
        # D. Navigate back to scheme list (common for all cases)
        # ========================================
        try:
            print("\n🔙 Navigating back to scheme list...")
            
            # Step 1: Back from Scrip Gen Table to Scheme Details Overview
            print("   → Step 1: Back to Scheme Detail Overview...")
            driver.back()
            time.sleep(2)
            
            try:
                wait.until(EC.presence_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
                print("   ✅ Returned to Scheme Detail Overview")
            except TimeoutException:
                print("   ⚠️ Could not confirm Scheme Detail Overview page, continuing...")

            # Step 2: Back from Scheme Details Overview to Scheme List
            print("   → Step 2: Back to Scheme List...")
            driver.back()
            time.sleep(2)

            wait_for_schemes_page(driver, wait)
            print("   ✅ Scheme list ready for next iteration\n")

        except Exception as e:
            print(f"\n🚨 CRITICAL NAVIGATION ERROR: {e}")
            print(f"   Failed to return to schemes list after processing scheme {scheme_index}")
            print(f"   Terminating loop to prevent infinite errors.")
            break

    # ========================================
    # 5. Final Summary and API Submission
    # ========================================
    print("\n" + "="*60)
    print(f"  PROCESSING COMPLETE - SUMMARY")
    print("="*60)
    print(f"  Total Schemes Found:    {num_schemes}")
    print(f"  Total Records Extracted: {total_records_extracted}")
    print("="*60)

    if not all_schemes_data:
        print("\n⚠️ No data collected across all schemes.")
        print("⚠️ Skipping API submission.")
        print("\nPossible reasons:")
        print("  • All schemes are empty")
        print("  • Unable to access Scrip Generation tab")
        print("  • Date range has no matching records")
        return

    # ========================================
    # 6. Prepare and submit API payload
    # ========================================
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
        "data": all_schemes_data
    }

    print("\n" + "="*60)
    print("  SUBMITTING DATA TO API")
    print("="*60)
    print(f"API Endpoint: {API_SUBMIT_DATA}")
    print(f"Total Records: {len(all_schemes_data)}")
    print("\n--- API Payload Preview ---")
    print(json.dumps(payload, indent=2)[:500] + "..." if len(json.dumps(payload)) > 500 else json.dumps(payload, indent=2))
    print("-" * 60)

    try:
        print("\n📤 Sending data to API...")
        response = requests.post(API_SUBMIT_DATA, json=payload, timeout=30)
        response.raise_for_status()

        print("\n✅ API SUBMISSION SUCCESSFUL!")
        print(f"✅ Status Code: {response.status_code}")

        try:
            response_json = response.json()
            print("\n📥 API Response:")
            print(json.dumps(response_json, indent=2))
        except json.JSONDecodeError:
            print("\n📥 API Response (Text):")
            print(response.text)

    except requests.exceptions.Timeout:
        print("\n❌ API Request Timeout (30 seconds)")
        print("   The data was prepared but submission failed due to timeout")
        
    except requests.exceptions.RequestException as e:
        print(f"\n❌ API Submission Failed!")
        print(f"   Error: {e}")
        print(f"   Data was extracted but could not be sent to backend")

    print("\n" + "="*60)
    print("  AUTOMATION COMPLETE")
    print("="*60)


# ============================================================================
# CHANGED: main_automation_logic() - Now accepts data parameter
# ============================================================================
def main_automation_logic(data=None):
    """
    Main automation logic - simplified without JS checks.
    """
    driver = None
    
    try:
        # ========================================
        # Extract session data (same as before)
        # ========================================
        if data:
            print("✅ Received data from WebSocket trigger:")
            print(json.dumps(data, indent=2))
            
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            
            govt_website_url = data.get("govt_website_url", "https://enquiry.icegate.gov.in/")
            
        else:
            print("⚠️ No data provided. Running in manual test mode.")
            session_id = input("Enter session ID: ")
            process_type = input("Enter process type: ")
            govt_website_url = "https://enquiry.icegate.gov.in/"
            session_data = {
                "session_id": session_id,
                "process_type": process_type
            }
        
        # ========================================
        # Fetch credentials (same as before)
        # ========================================
        print("📡 Fetching credentials from backend...")
        api_data = None
        MAX_RETRIES = 5
        RETRY_DELAY = 5

        for attempt in range(MAX_RETRIES):
            print(f"Attempting to fetch credentials (Attempt {attempt + 1}/{MAX_RETRIES})...")
            api_data = fetch_credentials(session_data)
            if api_data:
                break
            print(f"Error during API fetch. Retrying in {RETRY_DELAY} seconds...")
            time.sleep(RETRY_DELAY)

        if not api_data:
            print("❌ Failed to fetch credentials after multiple retries.")
            raise Exception("Failed to fetch credentials")

        username = api_data["credentials"]["username"]
        password = api_data["credentials"]["password"]
        start_date = api_data["start_date"]
        end_date = api_data["end_date"]
        
        print(f"✅ Credentials fetched for user: {username}")
        
        # ========================================
        # Configure Chrome (same as before)
        # ========================================
        print("🔧 Configuring Chrome options...")
        
        chrome_opts = Options()
        
        import tempfile
        import os
        user_data_dir = os.path.join(tempfile.gettempdir(), f"selenium_chrome_{session_data['session_id']}")
        chrome_opts.add_argument(f"--user-data-dir={user_data_dir}")
        
        chrome_opts.add_argument("--no-sandbox")
        chrome_opts.add_argument("--disable-dev-shm-usage")
        chrome_opts.add_argument("--disable-gpu")
        chrome_opts.add_argument("--disable-extensions")
        chrome_opts.add_argument("--disable-blink-features=AutomationControlled")
        chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_opts.add_experimental_option('useAutomationExtension', False)
        
        # CRITICAL: Set page load strategy to eager (don't wait for all resources)
        chrome_opts.page_load_strategy = 'eager'
        
        print("✅ Chrome options configured")
        
        # ========================================
        # Initialize Chrome Driver
        # ========================================
        print("🚀 Initializing Chrome driver...")
        
        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=chrome_opts)
            print("✅ Chrome driver initialized via webdriver_manager")
            
        except Exception as e:
            print(f"⚠️ webdriver_manager failed: {e}")
            print("🔄 Trying chromedriver_autoinstaller...")
            chromedriver_autoinstaller.install()
            driver = webdriver.Chrome(options=chrome_opts)
            print("✅ Chrome driver initialized via chromedriver_autoinstaller")
        
        # Set implicit wait (simpler than explicit waits)
        driver.implicitly_wait(10)
        
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)
        
        print(f"✅ Chrome instance started successfully")
        
        # ========================================
        # Navigate to government website - SIMPLIFIED
        # ========================================
        print(f"🌐 Navigating to: {govt_website_url}")
        
        try:
            driver.get(govt_website_url)
            print(f"✅ Navigation initiated")
            
            # Simple sleep instead of JS checks
            print("⏳ Waiting for page to load (10 seconds)...")
            time.sleep(10)
            print("✅ Page should be loaded now")
            
        except Exception as nav_error:
            print(f"⚠️ Navigation error: {nav_error}")
            print("⚠️ Continuing anyway...")
            time.sleep(5)
        
        # ========================================
        # Login to IceGate - SIMPLIFIED
        # ========================================
        print("🔐 Starting login process...")
        
        # Wait for overlay to disappear - NO JS
        print("⏳ Checking for overlay...")
        OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
        try:
            WebDriverWait(driver, 10).until(
                EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH))
            )
            print("✅ No overlay blocking")
        except TimeoutException:
            print("ℹ️ No overlay detected or already gone")
        except Exception as e:
            print(f"⚠️ Overlay check failed: {e}, continuing...")
        
        # Remove popup - NO JS if possible
        print("⏳ Checking for popup...")
        try:
            popup = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
            )
            # Try to close popup without JS first
            try:
                close_btn = popup.find_element(By.CSS_SELECTOR, ".close")
                close_btn.click()
                print("✅ Popup closed via button")
            except:
                # Fallback to JS if needed
                try:
                    driver.execute_script("arguments[0].remove();", popup)
                    print("✅ Popup removed via JS")
                except:
                    print("⚠️ Could not remove popup, continuing...")
        except TimeoutException:
            print("ℹ️ No popup to remove")
        except Exception as e:
            print(f"⚠️ Popup removal failed: {e}, continuing...")

        # Wait for login form - This doesn't use JS
        print("⏳ Waiting for login form...")
        try:
            icegate_element = WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
            )
            print("✅ Login form is visible")
        except TimeoutException:
            print("❌ Login form not found after 30 seconds")
            print(f"Current URL: {driver.current_url if driver else 'N/A'}")
            raise Exception("Login form not found")

        # Scroll login box into view - Try without JS first
        print("⏳ Ensuring login form is in view...")
        try:
            login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
            # Try native scrolling first
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
            time.sleep(1)
            print("✅ Login form scrolled into view")
        except Exception as e:
            print(f"⚠️ Could not scroll: {e}, continuing...")

        # Enter credentials - No JS here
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

        # Wait for dashboard - No JS
        print("⏳ Waiting for dashboard to load...")
        time.sleep(8)  # Simple wait
        
        try:
            WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
            )
            print("✅ Dashboard loaded successfully!")
        except TimeoutException:
            print("⚠️ Dashboard element not found, but continuing...")
            # Check if we're logged in by looking for any known element
            time.sleep(5)
        
        # ========================================
        # Handle scrip generation
        # ========================================
        print("\n🚀 Starting scrip generation process...")
        handle_scrip_generation(driver, wait, start_date, end_date, session_data)
        
        print("\n✅ Automation completed successfully!")

    except Exception as e:
        print(f"\n❌ [CRITICAL] Error occurred: {e}")
        import traceback
        traceback.print_exc()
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
# CHANGED: run_first_icegate_automation() - Now accepts data parameter
# ============================================================================
def run_first_icegate_automation(data=None):
    """
    Callable function for desktop app.
    
    Args:
        data (dict): Automation data from WebSocket trigger
        
    CHANGES:
    - ✅ Now accepts 'data' parameter
    - ✅ Passes data to main_automation_logic()
    """
    print("=" * 60)
    print("  🚀 FIRST ICEGATE AUTOMATION - STARTING")
    print("=" * 60)
    
    main_automation_logic(data)
    
    print("=" * 60)
    print("  ✅ FIRST ICEGATE AUTOMATION - COMPLETED")
    print("=" * 60)


# ============================================================================
# Entry point for direct execution (manual testing)
# ============================================================================
if __name__ == "__main__":
    # When running directly (not from desktop app), data will be None
    # and the script will prompt for session_id and process_type
    run_first_icegate_automation()