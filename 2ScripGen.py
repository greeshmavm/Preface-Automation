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
# def wait_for_session_details(driver):
#     """Wait indefinitely for session_id and process_type to appear in localStorage."""
#     print("⏳ Waiting for session details in localStorage (no timeout)...")
#
#     while True:
#         try:
#             session_id = driver.execute_script("return window.localStorage.getItem('session_id')")
#             process_type = driver.execute_script("return window.localStorage.getItem('process_type')")
#         except Exception as e:
#             print(f"⚠️ WebDriver error while checking localStorage: {e}")
#             time.sleep(2)
#             continue
#
#         if session_id and process_type:
#             print("\n✅ --- SESSION DATA FOUND ---")
#             print(f"Session ID   : {session_id}")
#             print(f"Process Type : {process_type}")
#             print("-----------------------------")
#             return {"session_id": session_id, "process_type": process_type}
#
#         time.sleep(1)


def wait_for_session_details(driver, timeout=1800):
    print("🔎 Waiting for session details in localStorage...")
    start = time.time()
    while time.time() - start < timeout:
        session_id = driver.execute_script("return window.localStorage.getItem('session_id')")
        process_type = driver.execute_script("return window.localStorage.getItem('process_type')")
        if session_id and process_type:
            print("\n--- SESSION DATA FOUND ---")
            print(f"Session ID   : {session_id}")
            print(f"Process Type : {process_type}")
            return {"session_id": session_id, "process_type": process_type}
        time.sleep(1)
    raise TimeoutException("⏰ Timeout: session_id and process_type not found.")


def fetch_credentials(session_data):
    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/automation/session-data"
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"]
    }

    try:
        response = requests.post(api_url, json=payload, timeout=30)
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
    """Force auto-login into ICEGATE."""
    print("\n🌐 Switching to IceGate tab for login...")
    driver.switch_to.window(driver.window_handles[-1])
    print("Current URL:", driver.current_url)
    driver.refresh()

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

        WebDriverWait(driver, 30).until(
            EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
        )

        print("✅ Login successful (assumed after wait).")
    except Exception as e:
        print(f"❌ [LOGIN ERROR] Could not login: {e}")
        raise


def parse_sb_date(sb_date_str):
    """Parses a date string with multiple possible formats."""
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(sb_date_str, fmt)
        except ValueError:
            continue
    return None

def process_scheme_data(driver, wait, target_sb_numbers, api_data, current_scheme_name):
    """
    TEMPORARY: Handles matching ALL SBs from the target_sb_numbers set
    since the API is currently not providing scheme_type per SB.
    """

    # 1. Prepare fast look-up sets
    port_code = api_data.get("port_code", "")
    port_code_id = api_data.get("port_code_id", "")

    if not target_sb_numbers:
        print(f"⚠️ No target SBs provided for matching in scheme: {current_scheme_name}.")
        return 0

    api_start = datetime.strptime(api_data["start_date"], "%Y-%m-%d")
    api_end = datetime.strptime(api_data["end_date"], "%Y-%m-%d")

    # --- A. Navigate to Scrip tab (after 'View Complete Details' is clicked) ---
    # ... (Scrip tab navigation logic remains the same) ...
    try:
        scrip_gen_tab = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
        )
        scrip_gen_tab.click()
        time.sleep(3)
    except Exception as e:
        print(f"❌ Failed to click 'Scrip Generation' tab for {current_scheme_name}. Error: {e}")
        return 0
    try:
        dropdown = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']")))
        dropdown.click()
        time.sleep(1)

        option_100 = wait.until(EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='100']")))
        option_100.click()
        time.sleep(3)

        print(f"📄 Pagination set to 10 per page for {current_scheme_name}.")
    except Exception as e:
        print(f"❌ Failed to set pagination for {current_scheme_name}. Proceeding with default. Error: {e}")

    # --- C. PAGINATION LOOP AND SB MATCHING ---
    print(f"\n🔍 Matching records in table for {current_scheme_name} (Target SBs: {len(target_sb_numbers)})...")

    total_matched_rows = 0
    page_counter = 1
    mutable_sb_set = target_sb_numbers.copy()  # Use a copy for safe removal

    while True:
        print(f"  [Page {page_counter}] Checking records...")

        # ... (Table loading logic remains the same) ...
        try:
            table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            rows = table.find_elements(By.XPATH, ".//tbody/tr")
            rows_on_page = len(rows)

            if rows_on_page == 0 or (rows_on_page == 1 and "No matching records" in rows[0].text):
                print("  No more records found on the page.")
                break

            print(f"  Found {rows_on_page} rows on page {page_counter}.")
        except Exception:
            break

        for index, row in enumerate(rows, start=1):
            try:
                cells = row.find_elements(By.TAG_NAME, "td")
                if len(cells) < 7:
                    continue

                sb_no = cells[1].text.strip()
                sb_date_str = cells[2].text.strip()
                row_port_code = cells[6].text.strip()

                sb_date = parse_sb_date(sb_date_str)

                # Matching logic (checks against ALL SBs received from API)
                is_match = (
                        sb_no in mutable_sb_set and
                        row_port_code == port_code and
                        sb_date and api_start <= sb_date <= api_end
                )

                if is_match:

                    try:
                        # 1. Target the clickable mat-checkbox parent element
                        checkbox_container = cells[0].find_element(By.XPATH, ".//mat-checkbox")

                        # 2. Scroll into view
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox_container)
                        time.sleep(0.3)


                        checkbox_container.click()
                        time.sleep(0.5)

                        print(f"  ✅ Row {index}: MATCHED and CLICKED → SB No: {sb_no}")

                    except WebDriverException as click_e:
                        print(f"  ⚠️ Click Error on SB {sb_no}: {click_e}. Trying JS fallback.")

                        # Fallback to JavaScript click on the container if native click failed
                        try:
                            driver.execute_script("arguments[0].click();", checkbox_container)
                            time.sleep(0.5)
                            print(f"  ✅ Row {index}: MATCHED and CLICKED (JS Fallback) → SB No: {sb_no}")
                        except WebDriverException as js_e:
                            print(f"  ❌ JS Click Fallback failed on SB {sb_no}: {js_e}. Skipping row.")
                            continue

                    total_matched_rows += 1
                    mutable_sb_set.discard(sb_no)


            except Exception:
                time.sleep(1)
        # ... (Next button logic remains the same) ...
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

    print(f"\n✅ Total matched rows for {current_scheme_name}: {total_matched_rows}")

    # --- D. Generate scrip code & send update ---
    # ... (API update logic remains the same) ...
    if total_matched_rows > 0:
        scrip_code = f"SCR{random.randint(100000, 999999)}"
        update_url = "http://192.168.1.33:8000/api/v1/reconciliation/scrip-number/update"
        payload = {"port_code_id": port_code_id, "scrip_code": scrip_code}
        print(f"📤 Sending Scrip Code: {scrip_code} → API ...")
        try:
            resp = requests.post(update_url, json=payload, timeout=10)
            print("API Update Response:", resp.json())
        except Exception:
            print("❌ Failed to send update.")

    return total_matched_rows



def handle_scrip_generation(driver, wait, session_data):
    """
    Fetches the SB number list and iterates through schemes.
    FIXED: Now correctly parses the 'sb_no' list from the API response.
    """

    # --- STEP 1: Fetch SB List from API ---
    print("\n--- Fetching Shipping Bill List from API ---")
    sb_list_url = "http://192.168.1.33:8000/api/v1/reconciliation/shipping/bill/list"
    payload = {"session_id": session_data["session_id"], "process_type": "SCRIP_GENERATION"}

    try:
        response = requests.post(sb_list_url, json=payload, timeout=10)
        response.raise_for_status()

        full_response = response.json()
        print("\n--- FULL API RESPONSE FOR SB LIST ---")
        print(json.dumps(full_response, indent=4))
        print("-------------------------------------")

        api_data = full_response.get("data", {})
    except Exception as e:
        print(f"❌ Error fetching SB list: {e}")
        return


    sb_numbers_list = api_data.get("sb_no", [])

    if not sb_numbers_list:
        print("⚠️ No SB numbers received from API under key 'sb_no'. Exiting early.")
        return

    sb_numbers_set = set(sb_numbers_list)
    port_code = api_data.get("port_code", "N/A")
    print(f"✅ Received {len(sb_numbers_set)} total SB(s) from API for Port: {port_code}.")

    print("\n🌐 Navigating to Scrip Generation page...")
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        wait.until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
    except TimeoutException:
        pass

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

    # --- STEP 3: Iterate through schemes ---
    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_CARD_XPATH = SCHEME_CONTAINER_XPATH + "/div"
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"

    try:
        scheme_cards = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
        num_schemes = len(scheme_cards)
        print(f"Found {num_schemes} scheme(s) to process.")
    except Exception:
        print("❌ Could not find scheme list container. Exiting scheme processing.")
        return

    total_schemes_processed = 0

    for i in range(num_schemes):
        try:
            scheme_cards_refreshed = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
            if i >= len(scheme_cards_refreshed):
                break

            scheme_index = i + 1
            scheme_title_element = driver.find_element(
                By.XPATH, f"{SCHEME_CARD_XPATH}[{scheme_index}]//div[contains(@class, 'scheme-title')]"
            )
            scheme_name = scheme_title_element.text.strip().upper()
        except Exception:
            scheme_name = f"SCHEME_{i + 1}_NAME_UNKNOWN"

        print(f"\n--- PROCESSING SCHEME {scheme_index}: {scheme_name} ---")


        BUTTON_XPATH = f"{SCHEME_CARD_XPATH}[{scheme_index}]//button[normalize-space()='View Complete Details']"

        try:
            complete_detail_btn = driver.find_element(By.XPATH, BUTTON_XPATH)
            wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
            complete_detail_btn.click()
            print(f"✅ Clicked 'View Complete Details' for {scheme_name}.")
            time.sleep(3)
            driver.switch_to.window(driver.window_handles[-1])

            # B. Process data for the scheme
            # TEMPORARY: Pass the set of ALL SB numbers for matching
            matched_count = process_scheme_data(driver, wait, sb_numbers_set, api_data, scheme_name)

            if matched_count > 0:
                total_schemes_processed += 1

            # C. Navigate back to scheme list for next iteration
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





# --------------------------------------------------------
#  MAIN EXECUTION (UNCHANGED)
# --------------------------------------------------------
def main():
    print("🚀 Starting ICEGATE Scrip Automation...\n")

    chrome_opts = Options()
    chrome_opts.add_argument("--incognito")

    driver = None
    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_opts)
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)

        driver.get("http://192.168.1.14:3000")

        # step 1: wait for session details
        session_data = wait_for_session_details(driver)

        # step 2: fetch credentials
        creds = fetch_credentials(session_data)
        if not creds:
            print("❌ Cannot continue without credentials.")
            return

        username = creds["credentials"]["username"]
        password = creds["credentials"]["password"]

        # switch to icegate tab & login
        if len(driver.window_handles) > 1:
            login_to_icegate(driver, wait, username, password)
        else:
            print("❌ IceGate tab not found!")
            return

        # step 3: handle scrip generation
        handle_scrip_generation(driver, wait, session_data)

    except WebDriverException as e:
        print("❌ WebDriver Error:", e)
    except TimeoutException as e:
        print("❌ Timeout Error:", e)
    except Exception as e:
        print(f"❌ An unexpected error occurred: {e}")
    finally:
        if driver:
            print("\n🧹 Closing browser...")
            driver.quit()
            print("✅ Browser closed successfully.")


if __name__ == "__main__":
    main()