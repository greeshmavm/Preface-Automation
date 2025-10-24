"""
Third DGFT Automation - Refactored for WebSocket Desktop App

CHANGES FROM ORIGINAL:
1. ✅ Removed localStorage-based session fetch
2. ✅ Updated function signature: main(data=None)
3. ✅ Made backend URL configurable
4. ✅ Navigate directly to DGFT website (no frontend)
5. ✅ Added Chrome stability configuration
6. ✅ All automation logic remains UNCHANGED
"""

import time
import json
import platform
from datetime import datetime
from collections import defaultdict

import requests
from PIL import Image, ImageFilter
import pytesseract
from selenium import webdriver
from selenium.webdriver import ActionChains
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager
import chromedriver_autoinstaller

chromedriver_autoinstaller.install()


# ============================================================================
# CONFIGURATION - Update these URLs to match your environment
# ============================================================================
BACKEND_URL = "http://192.168.1.33:8000"  # Your Django backend URL
FRONTEND_URL = "http://192.168.1.14:3000"  # Your React frontend URL (not used in automation)

# API endpoints
API_SESSION_DATA = f"{BACKEND_URL}/api/v1/reconciliation/automation/session-data"
API_SESSION_BRC = f"{BACKEND_URL}/api/v1/reconciliation/shipping/bill/list/brc"
API_SUBMIT_DGFT = f"{BACKEND_URL}/api/v1/reconciliation/dgft/details/update"

# ============================================================================
# TESSERACT CONFIGURATION - Auto-detect based on OS
# ============================================================================
def setup_tesseract():
    """
    Auto-configure Tesseract path based on operating system
    """
    system = platform.system()
    
    if system == "Windows":
        # Common Windows installation paths
        possible_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            r"C:\Tesseract-OCR\tesseract.exe"
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                print(f"✅ Tesseract found at: {path}")
                return True
        
        print("⚠️ Tesseract not found. Please install from:")
        print("   https://github.com/UB-Mannheim/tesseract/wiki")
        return False
        
    elif system == "Linux":
        # Linux typically has tesseract in PATH
        try:
            import subprocess
            result = subprocess.run(['which', 'tesseract'], 
                                   capture_output=True, text=True)
            if result.returncode == 0:
                tesseract_path = result.stdout.strip()
                pytesseract.pytesseract.tesseract_cmd = tesseract_path
                print(f"✅ Tesseract found at: {tesseract_path}")
                return True
            else:
                print("⚠️ Tesseract not found. Install with:")
                print("   sudo apt-get install tesseract-ocr")
                return False
        except:
            # If 'which' fails, assume it's in PATH
            print("ℹ️ Assuming tesseract is in system PATH")
            return True
            
    elif system == "Darwin":  # macOS
        # macOS with Homebrew
        possible_paths = [
            "/usr/local/bin/tesseract",
            "/opt/homebrew/bin/tesseract"
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                pytesseract.pytesseract.tesseract_cmd = path
                print(f"✅ Tesseract found at: {path}")
                return True
        
        print("⚠️ Tesseract not found. Install with:")
        print("   brew install tesseract")
        return False
    
    return True

# Initialize Tesseract on import
import os
setup_tesseract()

# Captcha configuration
EXPECTED_CAPTCHA_LENGTH = 6


# ============================================================================
# REMOVED: wait_for_session_details() function
# REASON: Session data now comes from WebSocket trigger via function parameter
# ============================================================================


def fetch_credentials(session_data):
    """
    Fetch login credentials from backend API.
    
    NO CHANGES - Works exactly as before
    """
    payload = {"session_id": session_data["session_id"], "process_type": session_data["process_type"]}

    try:
        response = requests.post(API_SESSION_DATA, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            print(f" Username: {creds['username']}")
            print(f" Password: {creds['password']}")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        return None


def preprocess_captcha(img):
    """
    Clean captcha image for OCR.
    
    NO CHANGES - Works exactly as before
    """
    img = img.convert("L")
    img = img.point(lambda x: 0 if x < 140 else 255, "1")
    img = img.filter(ImageFilter.SHARPEN)
    img = img.resize((img.width * 2, img.height * 2))
    return img


def dgft_login(driver, wait, creds):
    """
    DGFT login with OCR captcha & credentials from API.
    
    NO CHANGES - Works exactly as before
    """
    try:
        login_link = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#skip")))
        driver.execute_script("arguments[0].click();", login_link)
        print("[INFO] Clicked Login link via JS.")
    except Exception as e:
        print(f"[ERROR] Could not click #skip: {e}")
        return False

    username_field = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#username")))
    username_field.send_keys(creds["credentials"]["username"])
    
    password_field = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#password")))
    password_field.send_keys(creds["credentials"]["password"])

    # CAPTCHA OCR block
    captcha_img_element = wait.until(EC.presence_of_element_located((By.ID, "captcha")))
    refresh_button = driver.find_element(By.CSS_SELECTOR, ".fa.fa-refresh.font-20")
    captcha_text = None
    old_src = captcha_img_element.get_attribute("src")

    for attempt in range(5):
        if attempt > 0:
            refresh_button.click()
            time.sleep(1)

        for _ in range(10):
            new_src = captcha_img_element.get_attribute("src")
            if new_src != old_src:
                break
            time.sleep(0.5)
        old_src = new_src

        captcha_img_element.screenshot("captcha.png")
        img = preprocess_captcha(Image.open("captcha.png"))

        captcha_text = pytesseract.image_to_string(
            img,
            config="--psm 8 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
        ).strip()

        if captcha_text and len(captcha_text) == EXPECTED_CAPTCHA_LENGTH:
            break

    if captcha_text and len(captcha_text) == EXPECTED_CAPTCHA_LENGTH:
        captcha_input = wait.until(EC.presence_of_element_located((By.ID, "txt_Captcha")))
        captcha_input.clear()
        captcha_input.send_keys(captcha_text)
        driver.find_element(By.CSS_SELECTOR, "button[onclick='fn_JLoginSubmit()']").click()

        WebDriverWait(driver, 60).until(lambda d: "checkLogin" in d.current_url or "ApplicationRH" in d.current_url)
    else:
        driver.execute_script("alert('OCR failed! Please enter captcha manually.');")

    # Wait for login completion
    logged_in = False
    for _ in range(120):
        try:
            driver.find_element(By.XPATH, "//a[normalize-space()='Services']")
            logged_in = True
            break
        except NoSuchElementException:
            time.sleep(1)

    if not logged_in:
        input("⚠️ Press Enter here after completing manual login...")
        try:
            wait.until(EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']")))
            logged_in = True
        except TimeoutException:
            print("❌ Login still not detected. Exiting.")

    return logged_in


def fetch_sb_details(session_data):
    """
    Get Shipping Bill Details from API.
    
    NO CHANGES - Works exactly as before
    """
    print("📡 Requesting SB details from API...")
    payload = {"session_id": session_data["session_id"], "process_type": session_data["process_type"]}

    try:
        response = requests.post(API_SESSION_BRC, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data.get("type") == "success" and 'sb_no_list' in data["data"]:
            d = data["data"]
            print(f"✅ SB details fetched successfully from API. Total date ranges: {len(d['sb_no_list'])}")
            return d
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ API Request failed: {e}")
        return None


def extract_ebrc_details(driver, wait):
    """
    Extract data from the View eBRC table.
    
    NO CHANGES - Works exactly as before
    """
    ebrc_records = []
    table_container_xpath = "//div[@id='div_eBRCTable']"

    try:
        print("⏳ Waiting for eBRC table to become visible...")

        WebDriverWait(driver, 20).until(
            EC.visibility_of_element_located((By.XPATH, table_container_xpath))
        )
        print("✅ eBRC table container found.")

        data_rows = WebDriverWait(driver, 10).until(
            EC.presence_of_all_elements_located((By.XPATH, f"{table_container_xpath}//tbody/tr"))
        )

        print(f"Total rows found: {len(data_rows)}")

        if not data_rows:
            print("⚠️ No <tr> elements found in tbody. Assuming no records.")
            return []

        if len(data_rows) == 1:
            try:
                data_rows[0].find_element(By.XPATH, ".//td[normalize-space()='No matching records found']")
                print("⚠️ eBRC table contains the 'No matching records found' message.")
                return []
            except NoSuchElementException:
                pass

        print(f"🔍 Extracting {len(data_rows)} data row(s)...")

        for row in data_rows:
            try:
                cols = row.find_elements(By.TAG_NAME, "td")

                if len(cols) < 6:
                    continue
                if 'Bank Realisation Number' in cols[0].text:
                    continue

                brc_no = cols[0].text.strip()
                brc_date_issue = cols[1].text.strip()
                value_text = cols[3].text.strip().replace(',', '')

                try:
                    fob_value = float(value_text)
                    realized_value = fob_value
                except ValueError:
                    fob_value = 0.0
                    realized_value = 0.0

                sb_no = cols[5].text.strip()
                brc_id = cols[4].text.strip()

                record = {
                    "sb_no": sb_no,
                    "fob": fob_value,
                    "brc_no": brc_no,
                    "brc_date": brc_date_issue,
                    "brc_realised_value": realized_value,
                    "ifsc_code": "",
                    "brc_id": brc_id,
                }
                ebrc_records.append(record)

            except Exception as row_e:
                print(f"⚠️ Error extracting data from a row: {row_e}")
                continue

    except TimeoutException:
        print("⚠️ Failed to find the eBRC details table (Timeout).")
    except Exception as e:
        print(f"❌ Unhandled error during eBRC extraction: {e}")

    return ebrc_records


def process_shipping_bills(driver, wait, date_range_data, all_dgft_records):
    """
    Process shipping bills for a date range.
    
    NO CHANGES - Works exactly as before
    """
    start_date_api = date_range_data["start_date"]
    end_date_api = date_range_data["end_date"]
    sb_list = date_range_data["sb_no"]

    try:
        start_date_portal = datetime.strptime(start_date_api, "%Y-%m-%d").strftime("%d/%m/%Y")
        end_date_portal = datetime.strptime(end_date_api, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError as e:
        print(f"❌ Date conversion failed for dates {start_date_api} to {end_date_api}: {e}")
        return

    start_date = start_date_portal
    end_date = end_date_portal

    print(f"\n--- PROCESSING DATE RANGE: {start_date} to {end_date} ---")

    # Fill date fields
    try:
        from_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='fromDateOfSelectedBil']")))
        to_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='toDateOfSelectedBil']")))

        driver.execute_script("arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                              from_date, start_date)
        driver.execute_script("arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                              to_date, end_date)
        print(f"📅 Date range set: {start_date} | {end_date}")

    except Exception as e:
        print(f"❌ Error while filling date fields for {start_date}: {e}")
        return

    # Click search
    try:
        search_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@id='repSearchBtn']")))
        time.sleep(1)
        search_btn.click()
        print("✅ Search button clicked.")

        print("⏳ Waiting for status bar/loading overlay to disappear...")
        try:
            WebDriverWait(driver, 15).until(EC.invisibility_of_element_located((By.ID, "statusbar")))
            WebDriverWait(driver, 15).until(
                EC.invisibility_of_element_located((By.XPATH, "//div[@class='blockUI blockOverlay']")))
            print("✅ Loading elements disappeared.")
        except TimeoutException:
            print("⚠️ Warning: Loading elements did not disappear.")

        try:
            WebDriverWait(driver, 30).until(
                EC.presence_of_element_located((By.XPATH, "//div[@id='billRepositoryTable_wrapper']"))
            )
            print("✅ Results table container found.")

            print("⏳ Waiting for table data (tbody) to stabilize...")
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.XPATH, "//table[@id='billRepositoryTable']/tbody/tr[1]/td[1]"))
            )
            print("✅ Table data appears stable. Giving short buffer.")
            time.sleep(3)

        except TimeoutException:
            try:
                driver.find_element(By.XPATH, "//td[normalize-space()='No matching records found']")
                print("⚠️ Search returned 'No matching records found'. Skipping this date range.")
                return
            except NoSuchElementException:
                print("❌ Timeout (30s): Results table did not appear after search. Assuming search failed.")
                return

    except Exception as e:
        print(f"❌ Error while clicking search button: {e}")
        return

    # Iterate through results
    for sb_no in sb_list:
        print(f"\n-> Checking for SB No: {sb_no}")

        try:
            sb_link_xpath = f"//tbody//a[normalize-space()='{sb_no}']"
            sb_link = WebDriverWait(driver, 20).until(EC.element_to_be_clickable((By.XPATH, sb_link_xpath)))
            print(f"   [FOUND] Shipping Bill {sb_no} link located.")

            sb_row_xpath = f"{sb_link_xpath}/ancestor::tr[1]"

            driver.execute_script("arguments[0].click();", sb_link)
            print("   [ACTION] Clicked Shipping Bill link to EXPAND row details.")

            view_ebrc_link_xpath = f"{sb_row_xpath}/following-sibling::tr//a[contains(@onclick, 'viewEbrcForSB') and normalize-space()='View eBRC']"
            view_ebrc_clicked = False

            try:
                view_ebrc_link = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, view_ebrc_link_xpath)))
                driver.execute_script("arguments[0].click();", view_ebrc_link)
                print("   [ACTION] Clicked 'View eBRC' link.")
                view_ebrc_clicked = True
            except Exception as click_e:
                print(f"   [WARN] View eBRC link click failed: {click_e}.")

            if not view_ebrc_clicked:
                raise TimeoutException(f"Failed to locate and click 'View eBRC' for {sb_no}.")

            second_child_div_xpath = "//div[@id='div_eBRCTable']/div[2]"
            try:
                second_child_div = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, second_child_div_xpath))
                )
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", second_child_div)
                print("   [ACTION] Scrolled target content block into view.")
                time.sleep(1)
            except TimeoutException:
                pass

            # Extract Data
            ebrc_records = extract_ebrc_details(driver, wait)
            all_dgft_records.extend(ebrc_records)
            print(f"   [INFO] Extracted {len(ebrc_records)} eBRC record(s) for SB {sb_no}.")

            # Close modal
            try:
                modal_close_xpath = "//button[contains(@onclick, 'fn_close') or contains(text(), 'Close')] | //button[@class='close'] | //span[@aria-hidden='true' and text()='×']"

                modal_close_btn = WebDriverWait(driver, 10).until(
                    EC.element_to_be_clickable((By.XPATH, modal_close_xpath)))

                driver.execute_script("arguments[0].click();", modal_close_btn)
                print("   [ACTION] Closed eBRC details modal/pop-up successfully.")
                time.sleep(2)
            except TimeoutException:
                print("   [WARN] Could not find modal close button. Assuming details were inline or self-closed.")
            except Exception as close_e:
                print(f"   [WARN] Error during modal close attempt: {close_e}")

        except TimeoutException:
            print(
                f"\n   [SKIP-TIMEOUT] Shipping Bill link for {sb_no} not found or View eBRC link didn't appear in time.")
        except NoSuchElementException:
            print(f"   [WARN-NO-ELEMENT] Link or child row element was missing for SB {sb_no}.")
        except Exception as e:
            print(f"   [CRITICAL-ERROR] General error processing SB {sb_no}: {e}")

    print(f"--- FINISHED PROCESSING DATE RANGE: {start_date} to {end_date} ---")


def fetch_iec_number(driver, wait, current_handle=None, max_retries=3):
    """
    Fetch IEC Number from DGFT portal.
    
    NO CHANGES - Works exactly as before
    """
    print("\n🔍 Fetching IEC Number from DGFT portal...")

    for attempt in range(1, max_retries + 1):
        try:
            print(f"--- Attempt {attempt}/{max_retries} ---")

            services_menu = wait.until(
                EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']"))
            )
            services_menu.click()
            print("Service option clicked")
            time.sleep(1)

            iec_submenu = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='IEC Profile Management']"))
            )
            iec_submenu.click()
            print("IEC Profile management submenu clicked")
            time.sleep(2)

            print("Current URL:", driver.current_url)

            IEC_detail = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//div[@id='ContContent']//div[3]//div[1]//div[1]//a[1]")
                )
            )
            IEC_detail.click()
            print("Navigated to IEC detail page... waiting for IEC number field...")

            iec_number_xpath = "//label[normalize-space()='IEC Number']/following-sibling::p"
            iec_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.XPATH, iec_number_xpath))
            )

            iec_number = iec_element.text.strip()
            if not iec_number:
                raise ValueError("IEC field found but empty")

            print(f"✅ IEC Number: {iec_number}")
            return iec_number

        except Exception as e:
            print(f"⚠️ Failed to fetch IEC number (Attempt {attempt}): {e}")

            if attempt < max_retries:
                print("🔄 Refreshing page and retrying...")
                driver.refresh()
                time.sleep(3)
            else:
                print("❌ All attempts failed to fetch IEC number.")
                print("Current URL:", driver.current_url)
                return None


def submit_dgft_data(session_data, dgft_records_list, iec_number):
    """
    Submit the final extracted DGFT data to the backend API.
    
    NO CHANGES - Works exactly as before
    """
    print("\n📦 Attempting to submit DGFT details...")

    cleaned_records = []
    for record in dgft_records_list:
        try:
            brc_date_formatted = datetime.strptime(record.get("brc_date", ""), "%d/%m/%Y").strftime("%Y-%m-%d")
        except:
            brc_date_formatted = record.get("brc_date") if record.get("brc_date") else None
        
        scraped_value = record.get("fob") if record.get("fob") is not None else 0.0
        
        cleaned_record = {
            "sb_no": record.get("sb_no") or None,
            "brc_no": record.get("brc_no") or None,
            "brc_date": brc_date_formatted,
            "brc_realised_value": scraped_value,
            "ifsc_code": record.get("ifsc_code") or None,
        }
        cleaned_records.append(cleaned_record)

    # Group by sb_no
    grouped_data = defaultdict(list)
    for record in cleaned_records:
        sb_no = record.get("sb_no")
        if sb_no:
            brc_data = {
                "fob": record.get("fob"),
                "brc_no": record.get("brc_no"),
                "brc_date": record.get("brc_date"),
                "brc_realised_value": record.get("brc_realised_value"),
                "ifsc_code": record.get("ifsc_code"),
            }
            grouped_data[sb_no].append(brc_data)

    final_dgft_records = []
    for sb_no, brc_list in grouped_data.items():
        final_dgft_records.append({
            "sb_no": sb_no,
            "brc_data": brc_list
        })

    final_payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
        "iec_code": iec_number,
        "dgft_records": final_dgft_records
    }
    
    print("\n🧾 --- FINAL PAYLOAD ---")
    print(json.dumps(final_payload, indent=4))
    print("------------------------\n")

    print(f"Submitting {len(final_dgft_records)} unique SB records to DGFT endpoint...")

    try:
        response = requests.post(API_SUBMIT_DGFT, json=final_payload, timeout=15)
        response.raise_for_status()

        print(f"Status Code: {response.status_code}")

        try:
            response_json = response.json()
            print("✅ DGFT API Response (JSON):")
            print(json.dumps(response_json, indent=4))
        except json.JSONDecodeError:
            print("⚠️ DGFT API Response (Text/Malformed JSON):")
            print(response.text)

        return response_json.get("data", {}).get("updated_count", 0)

    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to submit DGFT details (Error: {e})")
        return 0


# ============================================================================
# UPDATED: main() - Now accepts data parameter and opens DGFT directly
# ============================================================================
def main(data=None):
    """
    Main DGFT automation logic.
    
    UPDATED:
    - Opens DGFT website directly (no frontend)
    - Uses data parameter from WebSocket
    - Added Chrome stability configuration
    - All automation logic remains unchanged
    """
    driver = None
    all_extracted_records = []

    try:
        # ========================================
        # Extract session data
        # ========================================
        if data:
            print("✅ Received data from WebSocket trigger:")
            print(json.dumps(data, indent=2))
            
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            
            govt_website_url = data.get("govt_website_url", "https://dgft.gov.in/")
            
        else:
            print("⚠️ No data provided. Running in manual test mode.")
            session_id = input("Enter session ID: ")
            process_type = input("Enter process type: ")
            govt_website_url = "https://dgft.gov.in/"
            session_data = {
                "session_id": session_id,
                "process_type": process_type
            }
        
        # ========================================
        # STEP 1: Fetch credentials FIRST
        # ========================================
        print("📡 Fetching credentials from backend...")
        creds = fetch_credentials(session_data)
        if not creds:
            raise Exception("Failed to fetch credentials")
        
        print(f"✅ Credentials fetched for user: {creds['credentials']['username']}")
        
        # ========================================
        # STEP 2: Configure Chrome with separate profile
        # ========================================
        print("🔧 Configuring Chrome options...")
        
        chrome_opts = Options()
        
        # Use separate user data directory to avoid conflicts
        import tempfile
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
            print("✅ Chrome driver initialized via webdriver_manager")
        except Exception as e:
            print(f"⚠️ webdriver_manager failed: {e}")
            print("🔄 Trying chromedriver_autoinstaller...")
            chromedriver_autoinstaller.install()
            driver = webdriver.Chrome(options=chrome_opts)
            print("✅ Chrome driver initialized via chromedriver_autoinstaller")
        
        driver.implicitly_wait(10)
        driver.maximize_window()
        wait = WebDriverWait(driver, 30)
        
        print(f"✅ Chrome instance started successfully")
        
        # ========================================
        # STEP 4: Navigate to DGFT website DIRECTLY
        # ========================================
        print(f"🌐 Navigating to: {govt_website_url}")
        
        try:
            driver.get(govt_website_url)
            print(f"✅ Navigation initiated")
            
            # Simple wait for page load
            print("⏳ Waiting for page to load (10 seconds)...")
            time.sleep(10)
            print("✅ Page should be loaded now")
            
        except Exception as nav_error:
            print(f"⚠️ Navigation error: {nav_error}")
            print("⚠️ Continuing anyway...")
            time.sleep(5)
        
        # ========================================
        # STEP 5: Login to DGFT
        # ========================================
        print("\n🔐 Starting DGFT login process...")
        
        if dgft_login(driver, wait, creds):
            print("✅ Successfully logged into DGFT")
            
            # ========================================
            # STEP 6: Fetch IEC Number
            # ========================================
            iec_number = fetch_iec_number(driver, wait)
            if iec_number:
                print(f"✅ IEC Number fetched successfully: {iec_number}")
            else:
                print("⚠️ IEC Number could not be fetched. Will continue without it.")
                iec_number = None

            # ========================================
            # STEP 7: Fetch SB details from API
            # ========================================
            sb_data = fetch_sb_details(session_data)
            if not sb_data or 'sb_no_list' not in sb_data:
                raise Exception("Failed to fetch valid SB details (sb_no_list) from API")

            # ========================================
            # STEP 8: Navigate to eBRC section
            # ========================================
            try:
                print("\n🌐 Navigating to eBRC section...")
                
                services_menu = wait.until(
                    EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']"))
                )
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", services_menu)
                ActionChains(driver).move_to_element(services_menu).perform()
                services_menu.click()
                time.sleep(2)

                ebrc_option = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='eBRC']")))
                ebrc_option.click()
                time.sleep(1)

                view_cancel = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='View / Cancel eBRC']"))
                )
                view_cancel.click()
                time.sleep(1)
                print("✅ Opened View/Cancel eBRC section.")

            except Exception as e:
                print(f"❌ Failed to open eBRC section: {e}")
                raise

            # ========================================
            # STEP 9: Shipping Bill Selection with Retry
            # ========================================
            max_retries = 3
            success = False
            date_fields_xpath = "//input[@id='fromDateOfSelectedBil'] | //input[@id='toDateOfSelectedBil']"

            for attempt in range(max_retries):
                print(f"🔄 Attempting to select 'Shipping Bill' option (Attempt {attempt + 1}/{max_retries})...")

                try:
                    sbfield = wait.until(EC.visibility_of_element_located((By.XPATH, "//select[@id='txt_selectBill']")))
                    sbfield.click()

                    sb_dropdown_option = wait.until(
                        EC.element_to_be_clickable((By.XPATH, "//option[@id='shippingBill']"))
                    )
                    sb_dropdown_option.click()

                    print("✅ Selected 'Shipping Bill' option.")

                    driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", sbfield)
                    print("[FIX] Fired 'change' event on the dropdown.")

                    WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, date_fields_xpath))
                    )

                    print("✅ Date fields successfully loaded and clickable.")
                    success = True
                    break

                except TimeoutException:
                    print("⚠️ Date fields did NOT appear after selection. Retrying...")
                    time.sleep(1)

                except Exception as e:
                    print(f"❌ Error during selection attempt {attempt + 1}: {e}. Retrying...")
                    time.sleep(2)

            if not success:
                raise Exception("❌ Failed to select Shipping Bill and load date fields after multiple retries.")

            # ========================================
            # STEP 10: Process all date ranges
            # ========================================
            print(f"\n📋 Processing {len(sb_data['sb_no_list'])} date range(s)...")
            
            for idx, date_range in enumerate(sb_data['sb_no_list'], 1):
                print(f"\n{'='*60}")
                print(f"  PROCESSING DATE RANGE {idx} of {len(sb_data['sb_no_list'])}")
                print(f"{'='*60}")
                process_shipping_bills(driver, wait, date_range, all_extracted_records)

            print(f"\n{'='*60}")
            print(f"  DATA EXTRACTION COMPLETE")
            print(f"{'='*60}")
            print(f"Total Records Extracted: {len(all_extracted_records)}")
            print(f"{'='*60}")

            # ========================================
            # STEP 11: Final Submission
            # ========================================
            if all_extracted_records:
                print("\n📤 Submitting extracted data to backend...")
                submit_dgft_data(session_data, all_extracted_records, iec_number)
                print("✅ Data submission complete!")
            else:
                print("\n⚠️ No eBRC records were extracted to submit.")
                print("Possible reasons:")
                print("  • No matching records in the date range")
                print("  • Shipping bills not found")
                print("  • Network/website issues")

        else:
            print("❌ DGFT login failed or captcha not completed.")
            raise Exception("DGFT login failed")

    except Exception as e:
        import traceback
        print(f"\n❌ [CRITICAL] Fatal Error: {e}")
        traceback.print_exc()
        raise

    finally:
        if driver:
            time.sleep(2)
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
# UPDATED: run_third_ebrc_automation() - Now accepts data parameter
# ============================================================================
def run_third_ebrc_automation(data=None):
    """
    Callable function for desktop app.
    
    Args:
        data (dict): Automation data from WebSocket trigger
        
    CHANGES:
    - ✅ Now accepts 'data' parameter
    - ✅ Passes data to main()
    """
    print("=" * 60)
    print("  🚀 THIRD DGFT AUTOMATION - STARTING")
    print("=" * 60)
    
    main(data)
    
    print("=" * 60)
    print("  ✅ THIRD DGFT AUTOMATION - COMPLETED")
    print("=" * 60)


# ============================================================================
# Entry point for direct execution (manual testing)
# ============================================================================
if __name__ == "__main__":
    run_third_ebrc_automation()