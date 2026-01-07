"""Fourth DGFT Automation"""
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
API_SESSION_BRC = "api/v1/ebrc/irm/create"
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

def open_irm_orm_page(driver, wait,update_ui=None):
    MAX_NAV_RETRIES = 3
    loader_shown = False
    show_loader_nonblocking(driver,"Loading Dashboard...")
    loader_shown = True
    for attempt in range(1, MAX_NAV_RETRIES + 1):
        try:
            if attempt == 1:
                show_loader_nonblocking(driver, " Opening IRM / ORM Repository…")
                update_ui("Opening IRM / ORM Repository…")

                loader_shown = True
            else:
                show_loader_nonblocking(
                    driver,
                    f"🔄 The page is taking longer than usual to load. <br>Retrying... ({attempt}/{MAX_NAV_RETRIES})"
                )
                print("Opening IRM/ORM Repository...")
                services_menu = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='Services']")))
                driver.execute_script("arguments[0].click();", services_menu)
                time.sleep(1)

                ebrc = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='eBRC']")))
                driver.execute_script("arguments[0].click();", ebrc)
                time.sleep(1)

                irm_repo = wait.until(EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='IRM / ORM Repository']")))
                driver.execute_script("arguments[0].click();", irm_repo)
                time.sleep(2)
                show_loader_nonblocking(
                    driver,
                    "✅ IRM / ORM Repository opened successfully"
                )
                hide_loader(driver)
                print("✅ IRM/ORM Repository page opened.")
                update_ui("✅ IRM / ORM Repository opened successfully")
                return
        except Exception as e:
            print(f"⚠️ Navigation attempt {attempt} failed: {e}")

            if attempt == MAX_NAV_RETRIES:
                show_loader_nonblocking(driver, "❌ Unable to open IRM / ORM Repository.<br>"
                    "Please check your internet connection and try again.")
                hide_loader(driver)
                raise ElementNotFoundException(
                      section="IRM/ORM Repository option",
                        user_message="The page couldn’t load fully. Please try again.",
                        technical_details=f"Unable to click/ Not found : {str(e)}"
                )
                
            
def set_dgft_date(driver, element, date_value):
    # ... (Keep your existing date function) ...
    driver.execute_script("""
        arguments[0].value = arguments[1];
        arguments[0].dispatchEvent(new Event('input', { bubbles: true }));
        arguments[0].dispatchEvent(new Event('change', { bubbles: true }));
        arguments[0].dispatchEvent(new Event('blur'));
    """, element, date_value)
    time.sleep(0.3)

def process_date_range(driver, wait, start_date, end_date, headers,update_ui=None):
    print(f"\n🔄 Processing date range: {start_date} → {end_date}")
    MAX_RANGE_RETRIES = 3
    loader_shown = False
    show_loader_nonblocking(driver,f"Processing date ranges: {start_date} → {end_date}")
    update_ui(f"Processing date ranges: {start_date} → {end_date}")
    loader_shown=True
    for attempt in range(1, MAX_RANGE_RETRIES + 1):
        try:
            if attempt == 1:
                show_loader_nonblocking(
                    driver,
                    f"📅 Fetching records ({start_date} → {end_date})"
                )
                loader_shown = True
            else:
                show_loader_nonblocking(
                    driver,
                    f"🔄 Retrying date range ({attempt}/{MAX_RANGE_RETRIES})"
                )

                from_date = wait.until(EC.element_to_be_clickable((By.ID, "remittanceDateFrom")))
                to_date = wait.until(EC.element_to_be_clickable((By.ID, "remittanceDateTo")))

                dgft_start = datetime.strptime(start_date, "%Y-%m-%d").strftime("%d/%m/%Y")
                dgft_end   = datetime.strptime(end_date, "%Y-%m-%d").strftime("%d/%m/%Y")
                set_dgft_date(driver, from_date, dgft_start)
                set_dgft_date(driver, to_date, dgft_end)
                show_loader_nonblocking(
                    driver,
                    f"✅ Dates set ({dgft_start} → {dgft_end})"
                )
                # val = driver.execute_script("return arguments[0].value;")
                # print("📅 Date field value after set:", val)

                search_btn = wait.until(EC.element_to_be_clickable((By.ID, "ebrcSearch")))
                driver.execute_script("arguments[0].click();", search_btn)
                show_loader_nonblocking(
                    driver,
                    "🔍 Searching records… please wait"
                )
                update_ui("Searching records… please wait.")

                # Wait for the initial search results to load
                time.sleep(3)

                all_records = []
                current_page = 1

        # ----------------------------------------------------
        # PAGINATION LOOP START
        # ----------------------------------------------------
                while True:
                    print(f"   → Fetching data from Page {current_page}...")

                    # 1. Extract data from the current page
                    records = extract_ebrc_table_with_expand(driver, wait, headers)
                    all_records.extend(records)

                    try:
                        next_button_li = wait.until(EC.presence_of_element_located((By.ID, "availableEbrc_next")))

                        if "disabled" in next_button_li.get_attribute("class"):
                            print("   → Reached the last page. Stopping pagination.")
                            break

                        next_link = next_button_li.find_element(By.TAG_NAME, "a")
                        driver.execute_script("arguments[0].click();", next_link)
                        current_page += 1
                        time.sleep(1)

                        wait.until(EC.staleness_of(next_button_li))  # Wait for the old button structure to disappear/refresh

                    except Exception as e:
                        # If the next button element isn't found, assume a single page or error
                        print(f"   → Error or Next button element not found: {e}. Assuming single page.")
                        show_loader_nonblocking(
                            driver,
                            "❌  The page failed to load fully. Please try again later."
                        )
                        update_ui(
                            "❌ The page failed to load fully. Please try again later."
                        )
                        break

                hide_loader(driver)
                print(f"✅ Date range completed: {len(all_records)} records")
                return all_records
        except Exception as e:
            print(f"⚠️ Date range attempt {attempt} failed: {e}")

            if attempt == MAX_RANGE_RETRIES:
                if loader_shown:
                    hide_loader(driver)
                print("❌ Date range failed after retries")
                return []

def get_table_headers(driver,wait,max_retries=3, update_ui=None):
    print("Extracting table headers...")
    loader_shown = False
    show_loader_nonblocking( driver,"Loading IRM table.. ")
    loader_shown =True
    for attempt in range(1, max_retries + 1):
        try:
            if attempt == 1:
                show_loader_nonblocking(driver, "📊 Loading table headers…")
                loader_shown = True
            else:
                show_loader_nonblocking(
                    driver,
                    f"🔄 Table is taking longer than usual.<br>"
                    f"Retrying table header extraction ({attempt}/{max_retries})…"
                )
                table = wait.until(
                EC.presence_of_element_located((By.ID, "availableEbrc"))
                )
                driver.execute_script(
                "arguments[0].scrollIntoView({behavior:'smooth', block:'center'});",
                table
                )
                time.sleep(1)

                # Locate the specific headers in the table
                thead_row = wait.until(EC.presence_of_element_located((By.XPATH, "//table[@id='availableEbrc']/thead/tr")))
                th_elements = thead_row.find_elements(By.TAG_NAME, "th")

                headers = []
                for th in th_elements:
                    # get_attribute("textContent") gets text even if hidden
                    header_text = th.get_attribute("textContent").strip()

                    # Clean up DataTables sorting text and remove trailing colons/spaces
                    header_text = header_text.replace("activate to sort column ascending", "") \
                        .replace("activate to sort column descending", "") \
                        .strip()
                    # Handle the first column (the expander button)
                    if header_text == "#":
                        header_text = "Row Index"
                    headers.append(header_text)

                print(f"Found {len(headers)} headers: {headers}")
                show_loader_nonblocking(driver, "✅ Table headers extracted successfully")
                if loader_shown:
                    hide_loader(driver)
                return headers
        except Exception as e:
            print("Error getting headers:", e)
            if attempt == max_retries:
                show_loader_nonblocking(
                    driver,
                    "❌ The page is taking longer than usual to load.<br>please try later."
                )
                update_ui(" ❌ The page failed to load fully. Please try again later.")
                if loader_shown:
                    hide_loader(driver)

                return []

def extract_ebrc_table_with_expand(driver, wait, headers):
    print("\nExtracting records (using fixed index mapping)...")

    try:
        tbody = wait.until(EC.presence_of_element_located((By.XPATH, "//table[@id='availableEbrc']/tbody")))
        rows = tbody.find_elements(By.TAG_NAME, "tr")
    except:
        print("No data table found.")
        return []

    results = []

    for row in rows:
        # Skip the 'child' rows (the expansion drawers)
        row_class = row.get_attribute("class")
        if "child" in row_class:
            continue

        # Extract ALL columns, even hidden ones
        cols = row.find_elements(By.TAG_NAME, "td")

        # Skip empty rows (e.g., "No data available")
        if len(cols) == 1 and "No data" in cols[0].get_attribute("textContent"):
            continue

        # Extract textContent from all cells
        row_values = [c.get_attribute("textContent").strip() for c in cols]

        # We need at least 19 columns for all data points
        if len(row_values) < 19:
            print("Warning: Row found with less than 19 columns. Skipping.")
            continue
    
        record_dict = {}

        record_dict["IRM Number"] = row_values[1]
        record_dict["IRM Issue Date"] = row_values[2]
        record_dict["IEC Number"] = row_values[3]
        record_dict["Firm Name"] = row_values[4]
        record_dict["Purpose Code"] = row_values[5]
        record_dict["FCC"] = row_values[6]

        record_dict["Remittance Amount(A)"] = row_values[7]
        record_dict["Remittance Date"] = row_values[8]
        record_dict["Amount Matched With e-BRC(B)"] = row_values[9]
        record_dict["Balance Remaining (D = A - B - C)"] = row_values[10]
        record_dict["Status"] = row_values[11]

        record_dict["Remittance AD Code"] = row_values[12]
        record_dict["Pan"] = row_values[13]
        record_dict["Transmission Transaction Id"] = row_values[14]
        record_dict["Remitter Name"] = row_values[15]
        record_dict["Remitter Country"] = row_values[16]
        record_dict["ORM Amount(C)"] = row_values[17]
        record_dict["Bank Name"] = row_values[18]

        results.append(record_dict)

    return results

def submit_irm_records(driver,api_client, data, irm_data):
    """
    Submits IRM records to backend API
    """

    if not irm_data:
        print("⚠️ No IRM records to submit.")
        return None

    payload = {
        "session_id": data["session_id"],
        "process_type": data["process_type"],    
        "irm_period_id": data["IRM_period_id"],
        "irm_data": irm_data
    }

    print("📄 IRM records being submitted to API:")
    print(json.dumps(irm_data, indent=2, ensure_ascii=False))

    print("📤 Submitting IRM records to API...")
    print(f"📦 Total IRMs: {len(irm_data)}")
    try:
        try:
            show_loader_nonblocking(driver,"📤 Submitting IRM records...")
        except:
            pass

        response = api_client.post(
            "api/v1/ebrc/irm/create",
            json=payload,
            timeout=30
        )

        response.raise_for_status()
        result = response.json()

        print("✅ IRM submission completed")
        print(json.dumps(result, indent=2))
        try:
            hide_loader(driver)
            show_loader_nonblocking(driver,"✅ IRM records submitted successfully")
            time.sleep(1)
            hide_loader(driver)
        except:
            pass

        return result
    except TimeoutException:
        try:
            hide_loader(driver)
            show_loader_nonblocking(driver,"⏳ Server is taking too long to respond...")
        except:
            pass

        raise NetworkException(
            section="API Request",
            user_message="The server is taking too long to respond. Please wait a moment and try again.",
            technical_details="API request timeout after 30 seconds"
        )

    except requests.exceptions.HTTPError as http_err:
        try:
            hide_loader(driver)
            show_loader_nonblocking(driver,"❌ Failed to submit IRM records.Server side issue.")
        except:
            pass
        raise NetworkException(
            section="API Request",
            user_message="Failed to submit IRM records. Server issue.",
            technical_details=f"HTTP error: {http_err} | Response: {response.text if response else 'No response'}"
        )
    except Exception as e:
        try:
            hide_loader(driver)
            show_loader_nonblocking(driver,"Failed to submit IRM records.Please try agin later")
            time.sleep(1)
        except:
            pass

        raise NetworkException(
            section="API Request",
            user_message="Failed to submit IRM records. please try agin later.",
            technical_details=str(e)
        )
        


def main(data=None,api_client=None,ui_callback=None):
    driver = None
    def update_ui(message, level="info"):
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    all_extracted_records = []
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
                        # ---------------------------------------------
            # NETWORK THROTTLING (LATENCY SIMULATION)
            # ---------------------------------------------
            # try:
            #     driver.execute_cdp_cmd("Network.enable", {})

            #     driver.execute_cdp_cmd(
            #         "Network.emulateNetworkConditions",
            #         {
            #             "offline": False,
            #             "latency": 1500,               # 2000 ms = 2 seconds latency
            #             "downloadThroughput": 10 * 1024,  # 10 KB/s
            #             "uploadThroughput": 20 * 1024     # 20 KB/s
            #         }
            #     )

            #     print("🌐 Network latency simulation ENABLED")

            # except Exception as e:
            #     print(f"⚠️ Failed to apply network throttling: {e}")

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
            open_irm_orm_page(driver, wait,update_ui=update_ui)
            headers=get_table_headers(driver,wait,update_ui=update_ui)
            if not headers:
                raise ElementNotFoundException(
                    section="IRM Table",
                    user_message="Unable to load IRM table headers",
                    technical_details="get_table_headers returned empty list"
                )
            start_date = data.get("start_date")
            end_date   = data.get("end_date")
            if not start_date or not end_date:
                raise ElementNotFoundException(
                    section="Date Range",
                    user_message="Date range missing from API",
                    technical_details=f"start_date={start_date}, end_date={end_date}"
                )
            records = process_date_range(
                driver,
                wait,
                start_date,
                end_date,
                headers,update_ui=update_ui
            )

            all_extracted_records.extend(records)
            # ------------------------------
            # BUILD IRM API PAYLOAD
            # ------------------------------
            irm_data = []

            for r in all_extracted_records:
                irm_data.append({
                    "irm_number": r.get("IRM Number"),

                    "irm_issue_date": datetime.strptime(
                        r.get("IRM Issue Date"), "%d/%m/%Y"
                    ).strftime("%Y-%m-%d"),

                    "iec_number": r.get("IEC Number"),
                    "firm_name": r.get("Firm Name"),
                    "purpose_code": r.get("Purpose Code"),
                    "fcc": r.get("FCC"),

                    "remittance_amount": r.get("Remittance Amount(A)"),

                    "remittance_date": datetime.strptime(
                        r.get("Remittance Date"), "%d/%m/%Y"
                    ).strftime("%Y-%m-%d"),

                    "remittance_ad_code": r.get("Remittance AD Code"),
                    "pan": r.get("Pan"),
                    "transmission_transaction_id": r.get("Transmission Transaction Id"),
                    "remittance_name": r.get("Remitter Name")
                })
            print(f"🎯 Total IRM/ORM records extracted: {len(all_extracted_records)}")
            update_ui(
                f"🎯 Extracted {len(all_extracted_records)} IRM/ORM records",
                "success"
            )
                # --------------------------------------------------
                # SUBMIT IRM RECORDS TO API (FUNCTION CALL)
                # --------------------------------------------------
            if irm_data:
                api_response = submit_irm_records(driver,
                    api_client=api_client,
                    data=data,
                    irm_data=irm_data
                )

                if api_response is not None:
                    print("📥 API Response:")
                    print(json.dumps(api_response, indent=2))
                else:
                    print("⚠️ No API response received")
                update_ui(
                    f"✅ IRM Submitted | Created: {api_response['data']['total_created']} | "
                    f"Updated: {api_response['data']['total_updated']} | "
                    f"Failed: {api_response['data']['total_failed']}",
                    "success"
                )
            else:
                print("⚠️ No IRM records found to submit")
                show_loader_nonblocking(driver,"⚠️ No IRM records found to submit")
                update_ui("⚠️ No IRM records found to submit", "warning")
                time.sleep(1)
                return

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



def run_Fourth_ebrc_automation(data=None,ui_callback=None):
    print("  🚀 Fourth EBRC AUTOMATION - STARTING")
    api_client = get_api_client()
    main(data, api_client, ui_callback)
    print("  ✅ Fourth EBRC AUTOMATION - COMPLETED")


if __name__ == "__main__":
    run_Fourth_ebrc_automation()