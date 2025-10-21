import socket
import time
import json
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options  # Added Options import for consistency
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException, TimeoutException, NoSuchElementException, \
    StaleElementReferenceException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from datetime import datetime
import chromedriver_autoinstaller



chromedriver_autoinstaller.install()
#
# def wait_for_session_details(driver):
#     """Wait indefinitely for session_id and process_type to appear in localStorage."""
#     print("⏳ Waiting for session details (no timeout)...")
#
#     while True:
#         try:
#             session_id = driver.execute_script("return window.localStorage.getItem('session_id');")
#             process_type = driver.execute_script("return window.localStorage.getItem('process_type');")
#         except WebDriverException as e:
#             print(f"⚠️ WebDriver error during script execution: {e}")
#             time.sleep(2)
#             continue  # keep retrying
#
#         if session_id and process_type:
#             print(f"\n✅ Session details found!")
#             print(f"Session ID: {session_id}")
#             print(f"Process Type: {process_type}")
#             print("--------------------------")
#             return {"session_id": session_id, "process_type": process_type}
#
#         time.sleep(2)  # wait before checking again
def wait_for_session_details_socket(host="127.0.0.1", port=9000, timeout=60):
    """
    Wait for session_id and process_type via a TCP socket connection.
    Expects a JSON payload like: {"session_id": "...", "process_type": "..."}
    """
    print(f"⏳ Waiting for session details via socket on {host}:{port}...")
    start_time = time.time()

    while True:
        try:
            with socket.create_connection((host, port), timeout=5) as s:
                data = s.recv(1024).decode('utf-8')
                if data:
                    try:
                        session_data = json.loads(data)
                        if "session_id" in session_data and "process_type" in session_data:
                            print("\n✅ Session details received via socket!")
                            print(f"Session ID: {session_data['session_id']}")
                            print(f"Process Type: {session_data['process_type']}")
                            print("--------------------------")
                            return session_data
                    except json.JSONDecodeError:
                        print("⚠️ Received invalid JSON. Waiting for valid session data...")
        except (socket.timeout, ConnectionRefusedError):
            pass  # Keep retrying
        except Exception as e:
            print(f"⚠️ Socket error: {e}")

        if time.time() - start_time > timeout:
            print(f"❌ Timeout: Could not receive session details in {timeout} seconds.")
            return None

        time.sleep(2)


def fetch_credentials(session_data):
    """Fetch login credentials from local API."""
    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/automation/session-data"
    payload = {"session_id": session_data["session_id"], "process_type": session_data["process_type"]}

    try:
        response = requests.post(api_url, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            print(f" Start Date: {data['data']['start_date']}")
            print(f" End Date: {data['data']['end_date']}")
            print(f" Username: {creds['username']}")
            # Password is sensitive, generally avoid printing in production, but keeping for verification here
            # print(f" Password: {creds['password']}")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        return None


def login_to_icegate(driver, wait, username, password, child_window):
    """Perform IceGate login."""
    try:
        # Wait for any potential overlay to disappear after switch
        OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
        try:
            WebDriverWait(driver, 5).until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        except TimeoutException:
            pass  # Ignore if overlay doesn't appear

        driver.switch_to.window(child_window)
        print(f"🌐 Switched to IceGate tab: {driver.current_url}")
        time.sleep(3)

        # Remove blocking popup
        try:
            popup = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
            )
            driver.execute_script("arguments[0].remove();", popup)
            print("Popup removed.")
        except TimeoutException:
            pass

        icegate_element = WebDriverWait(driver, 30).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
        )

        # Ensure login box is in view before entering credentials
        login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
        time.sleep(1)

        icegate_element.clear()
        icegate_element.send_keys(username)

        password_field = driver.find_element(By.ID, "password")
        password_field.clear()
        password_field.send_keys(password)

        login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
        login_btn.click()
        time.sleep(5)
        print("🔑 Login complete. Waiting for dashboard stability...")

        # Explicit wait for the dashboard to load (e.g., waiting for the ledger card)
        WebDriverWait(driver, 30).until(
            EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
        )
        print("✅ Dashboard loaded.")
    except Exception as e:
        print(f"❌ [ERROR] IceGate login failed: {e}")
        raise


def wait_for_schemes_page(driver, wait):
    """Waits for the scheme list container to be visible after navigation."""
    SCHEME_LIST_XPATH = "//div[@class='row scheme-list']"
    print("⏳ Waiting for scheme list page to stabilize...")
    try:
        # Wait for the main container that holds the schemes list
        container = wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_LIST_XPATH)))
        time.sleep(2)  # Added short buffer sleep after visibility for stability
        print("✅ Scheme list page is stable.")
        return container
    except TimeoutException:
        raise Exception("Failed to return to scheme list page (Timeout).")
    except Exception as e:
        raise Exception(f"Failed to return to scheme list page: {e}")


def extract_scrip_data(driver, wait):

    all_extracted_data = []

    # 1. Click Scrip Generation tab
    print("Clicking 'Scrip Generation' tab...")
    try:
        scrip_gen_tab = wait.until(EC.element_to_be_clickable(
            (By.XPATH, "//*[contains(text(),'Scrip Generation')]")
        ))
        scrip_gen_tab.click()
        time.sleep(5)  # Wait for table content to start loading
    except Exception as e:
        print(f"❌ Failed to click 'Scrip Generation' tab. Error: {e}")
        return [], "SCHEME_CLICK_FAILED"

    # 2. Pagination setup (to 100)
    try:
        print("Attempting to set pagination to 10...")
        dropdown = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']")))
        dropdown.click()
        time.sleep(1)

        # Use 100 as requested in the original code's intent
        option_10 = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='10']"))
        )
        option_10.click()
        time.sleep(4)  # Increased wait for table reload after pagination change
        print("✅ Changed pagination to 100 records per page.")
    except Exception as e:
        print(f"⚠️ Warning: Failed to set pagination to 100. Proceeding with default view. Error: {e}")
        time.sleep(3)

    # 3. Get Scheme Name (required for 'type' field)
    type_value = "UNKNOWN_SCHEME"
    try:
        scheme_element = driver.find_element(By.XPATH, "//span[text()='Scheme Name:']/following-sibling::span")
        type_value = scheme_element.text.strip()
    except NoSuchElementException:
        print("⚠️ Could not find Scheme Name element.")

    print(f"Scheme Type detected: {type_value}")

    # 4. Pagination Loop and Data Extraction
    page_counter = 1
    NEXT_BUTTON_XPATH = "//button[contains(@class,'mat-paginator-navigation-next')]"

    while True:
        print(f"  [Page {page_counter}] Checking records...")

        try:
            # Wait for table to load on the new page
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
                    if not date_raw: return None
                    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
                        try:
                            return datetime.strptime(date_raw, fmt).strftime("%Y-%m-%d")
                        except ValueError:
                            continue
                    return date_raw  # Return raw if format is unknown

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
                    "type": type_value,  # Include 'type' (scheme name) with the record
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
                time.sleep(5)  # Wait for the new page data to load
            else:
                break  # Next button disabled, last page reached
        except Exception:
            break  # Element not found or other issue, assume last page

    # 5. Return the unique records and scheme type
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
    """
    all_schemes_data = []
    total_records_extracted = 0

    # 1. Wait for page overlay to disappear after dashboard load (Safety)
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        print("⏳ Waiting for page overlay/loading screen to disappear...")
        WebDriverWait(driver, 10).until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        print("✅ Dashboard ready.")
    except TimeoutException:
        print("⚠️ Timeout: Overlay did not disappear, continuing.")

    # Initial navigation to the Schemes List page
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

    for i in range(num_schemes):
        scheme_index = i + 1
        print(f"\n--- PROCESSING SCHEME {scheme_index} ---")

        # A. Click View Complete Details button for the current scheme
        BUTTON_XPATH = f"//div[@class='row scheme-list']/div[{scheme_index}]//button[normalize-space()='View Complete Details']"

        try:
            # Re-synchronize driver context and re-locate the button
            scheme_list_container = wait_for_schemes_page(driver, wait)
            complete_detail_btn = wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))

            complete_detail_btn.click()
            print(f"✅ Clicked 'View Complete Details' for scheme {scheme_index}.")
            time.sleep(3)

        except Exception as e:
            print(f"❌ Failed to click 'View Complete Details' for scheme {scheme_index}. Skipping. Error: {e}")
            continue

        # B. Extract data for the current scheme
        extracted_data, scheme_type = extract_scrip_data(driver, wait)

        if extracted_data:
            print(f"✅ Extracted {len(extracted_data)} records for scheme: {scheme_type}.")
            all_schemes_data.extend(extracted_data)
            total_records_extracted += len(extracted_data)
        else:
            print(f"⚠️ No records found for scheme {scheme_type}.")


        # C. FIXED TWO-STEP BACK NAVIGATION
        try:
            # 1. Back from Scrip Gen Table to Scheme Details Overview
            print("Navigating back once (to Scheme Detail Overview).")
            driver.back()
            time.sleep(2)
            wait.until(EC.presence_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
            print("✅ Returned to Scheme Detail Overview.")

            # 2. Back from Scheme Details Overview to Scheme List
            print("Navigating back a second time (to Scheme List).")
            driver.back()
            time.sleep(2)

            # Wait for the schemes page to fully load before the next iteration begins
            wait_for_schemes_page(driver, wait)
            print("✅ Scheme list ready for next iteration.")

        except Exception as e:
            print(f"🚨 CRITICAL NAVIGATION ERROR: Failed to return to schemes list. Terminating loop. Error: {e}")
            break

    print("\n\n================================================")
    print(f"  FINAL SUBMISSION: {total_records_extracted} Records from ALL Schemes")
    print("================================================")

    if not all_schemes_data:
        print("⚠️ No data collected across all schemes. Skipping API submission.")
        return

    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
        "data": all_schemes_data
    }

    # Print the payload to console in the exact requested format
    print("\n--- API Payload (Requested Format) ---")
    print(json.dumps(payload, indent=4))
    print("-" * 50)

    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/automation/submit/data"

    try:
        response = requests.post(api_url, json=payload, timeout=30)  # Increased timeout for large payload
        response.raise_for_status()

        print("✅ API Submission Successful.")
        print("✅ API Response Status Code:", response.status_code)

        try:
            response_json = response.json()
            print("✅ API Response (JSON):")
            print(json.dumps(response_json, indent=4))
        except json.JSONDecodeError:
            print("✅ API Response (Text):")
            print(response.text)

    except requests.exceptions.RequestException as e:
        print(f"❌ CRITICAL: Failed to send final consolidated data to API (Error: {e})")

    print("\n--- FINAL PROCESSING COMPLETE ---")


# def main_automation_logic():
#     driver = None
#     try:
#         # Chrome Options setup
#         chrome_opts = Options()
#         # You can add options here, e.g., chrome_opts.add_argument("--incognito")
#
#         service = Service(ChromeDriverManager().install(), options=chrome_opts, start_timeout=60)
#         driver = webdriver.Chrome(service=service)
#         driver.maximize_window()
#         wait = WebDriverWait(driver, 60)
#         driver.get("http://192.168.1.14:3000")
#
#         parent_window = driver.current_window_handle
#         session_data = wait_for_session_details(driver)
#
#         if not session_data:
#             print("❌ Session data not found. Exiting.")
#             return
#
#         # Retry Logic for API Connection
#         api_data = None
#         MAX_RETRIES = 5
#         RETRY_DELAY = 5
#
#         for attempt in range(MAX_RETRIES):
#             print(f"Attempting to fetch credentials (Attempt {attempt + 1}/{MAX_RETRIES})...")
#             api_data = fetch_credentials(session_data)
#             if api_data:
#                 break
#             print(f"Error during API fetch. Retrying in {RETRY_DELAY} seconds...")
#             time.sleep(RETRY_DELAY)
#
#         if not api_data:
#             print("❌ Failed to fetch credentials after multiple retries. Exiting.")
#             return
#
#         username = api_data["credentials"]["username"]
#         password = api_data["credentials"]["password"]
#         start_date = api_data["start_date"]
#         end_date = api_data["end_date"]
#
#         # Switch to IceGate tab
#         child_window = None
#         for handle in driver.window_handles:
#             if handle != parent_window:
#                 child_window = handle
#                 break
#
#         if child_window:
#             login_to_icegate(driver, wait, username, password, child_window)
#             handle_scrip_generation(driver, wait, start_date, end_date, session_data)
#         else:
#             print("[ERROR] IceGate tab not found.")
#
#     except Exception as e:
#         print(f"[CRITICAL] Error occurred: {e}")
#     finally:
#         if driver:
#             print("\n🧹 Closing browser...")
#             driver.quit()
#             print("✅ Browser closed successfully.")

# --------------------------------------------------------
# ENTRY POINT FOR EXTERNAL LAUNCHER
# --------------------------------------------------------
# def run_first_icegate_automation():
#     """Callable function for launcher.py."""
#     main_automation_logic()
#
# # --------------------------------------------------------
# # ENTRY POINT FOR DIRECT EXECUTION
# # --------------------------------------------------------
# if __name__ == "__main__":
#     run_first_icegate_automation()
def main_automation_logic():
    driver = None
    try:
        chrome_opts = Options()
        service = Service(ChromeDriverManager().install(), options=chrome_opts, start_timeout=60)
        driver = webdriver.Chrome(service=service)
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)
        driver.get("http://192.168.1.14:3000")

        parent_window = driver.current_window_handle

        # --- SOCKET-BASED SESSION FETCH ---
        session_data = wait_for_session_details_socket(host="127.0.0.1", port=9000, timeout=120)
        if not session_data:
            print("❌ Session data not received. Exiting.")
            return

        # Retry Logic for API Connection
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
            print("❌ Failed to fetch credentials after multiple retries. Exiting.")
            return

        username = api_data["credentials"]["username"]
        password = api_data["credentials"]["password"]
        start_date = api_data["start_date"]
        end_date = api_data["end_date"]

        # Switch to IceGate tab
        child_window = None
        for handle in driver.window_handles:
            if handle != parent_window:
                child_window = handle
                break

        if child_window:
            login_to_icegate(driver, wait, username, password, child_window)
            handle_scrip_generation(driver, wait, start_date, end_date, session_data)
        else:
            print("[ERROR] IceGate tab not found.")

    except Exception as e:
        print(f"[CRITICAL] Error occurred: {e}")
    finally:
        if driver:
            print("\n🧹 Closing browser...")
            driver.quit()
            print("✅ Browser closed successfully.")
def run_first_icegate_automation():
    """Callable function for launcher.py."""
    main_automation_logic()

# --------------------------------------------------------
# ENTRY POINT FOR DIRECT EXECUTION
# --------------------------------------------------------
if __name__ == "__main__":
    run_first_icegate_automation()