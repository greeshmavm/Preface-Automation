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


# --------------------------------------------------------
#  WAIT FOR SESSION DATA
# --------------------------------------------------------
def wait_for_session_details(driver, timeout=700):
    print("🔎 Waiting for session details in localStorage...")
    start = time.time()
    while time.time() - start < timeout:
        session_id = driver.execute_script("return window.localStorage.getItem('session_id')")
        process_type = driver.execute_script("return window.localStorage.getItem('process_type')")
        if session_id and process_type:
            print("\n--- SESSION DATA FOUND ---")
            print(f"Session ID   : {session_id}")
            print(f"Process Type : {process_type}")
            print("--------------------------")
            return {"session_id": session_id, "process_type": process_type}
        time.sleep(1)
    raise TimeoutException("⏰ Timeout: session_id and process_type not found.")


# --------------------------------------------------------
#  FETCH CREDENTIALS FROM API
# --------------------------------------------------------
def fetch_credentials(session_data):
    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/automation/session-data"
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"]
    }

    try:
        response = requests.post(api_url, json=payload, timeout=10)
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


# --------------------------------------------------------
#  LOGIN TO ICEGATE
# --------------------------------------------------------
def login_to_icegate(driver, wait, username, password):
    """Force auto-login into ICEGATE."""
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


# --------------------------------------------------------
#  SCHEME & PAGINATION PROCESSING
# --------------------------------------------------------
def process_scheme_data(driver, wait, sb_data, scheme_name):
    """
    Handles navigation to Scrip tab, pagination, matching SBs, and API update
    for a single scheme.
    """

    port_code = sb_data.get("port_code", "")
    port_code_id = sb_data.get("port_code_id", "")
    sb_numbers = set(sb_data["sb_no"])
    api_start = datetime.strptime(sb_data["start_date"], "%Y-%m-%d")
    api_end = datetime.strptime(sb_data["end_date"], "%Y-%m-%d")

    # --- A. Navigate to Scrip tab (after 'View Complete Details' is clicked) ---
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
        time.sleep(3)  # Increased wait for table reload

        # FIXED: Changed '100' to '50' in the log message
        print(f"📄 Pagination set to 50 per page for {scheme_name}.")
    except Exception as e:
        print(f"❌ Failed to set pagination for {scheme_name}. Error: {e}")
        # Attempt to reset by going back if pagination fails, but return 0 matches
        try:
            driver.back()
        except:
            pass
        return 0

    # --- C. PAGINATION LOOP AND SB MATCHING (Simplified Next Button Logic) ---
    print(f"\n🔍 Matching rows for {scheme_name}...")

    total_matched_rows = 0
    page_counter = 1

    while True:
        print(f"  [Page {page_counter}] Checking records...")

        try:
            # Wait for table to load on the new page
            table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            rows = table.find_elements(By.XPATH, ".//tbody/tr")
            rows_on_page = len(rows)
            print(f"  Found {rows_on_page} rows on page {page_counter}.")

            # If no rows are found, assume the end of the data.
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

                # Parse date with possible formats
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
                    # Use multiple clicks to ensure state change registers
                    for _ in range(3):
                        driver.execute_script("arguments[0].click();", checkbox)
                        time.sleep(0.1)

                    total_matched_rows += 1
                    # print(f"  ✅ Row {index}: MATCHED → SB No: {sb_no}")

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
                time.sleep(4)  # Increased wait for next page load
            else:
                break
        except Exception:
            break

    print(f"\n✅ Total matched rows for {scheme_name}: {total_matched_rows}")

    # --- D. Generate scrip code & send update ---
    if total_matched_rows > 0:
        scrip_code = f"SCR{random.randint(100000, 999999)}"
        update_url = "http://192.168.1.33:8000/api/v1/reconciliation/scrip-number/update"
        payload = {"port_code_id": port_code_id, "scrip_code": scrip_code}
        print(f"📤 Sending Scrip Code: {scrip_code} → API ...")
        try:
            resp = requests.post(update_url, json=payload, timeout=10)
            print("API Update Response:", resp.json())
        except Exception as e:
            print("❌ Failed to send update:", e)

    return total_matched_rows



def handle_scrip_generation(driver, wait, session_data):
    """Iterate through schemes, call processing, and navigate back."""

    # ... (STEP 1: Fetch SB List from API - remains the same) ...
    print("\n--- Fetching Shipping Bill List from API ---")
    sb_list_url = "http://192.168.1.33:8000/api/v1/reconciliation/shipping/bill/list"
    payload = {"session_id": session_data["session_id"], "process_type": "SCRIP_GENERATION"}

    try:
        response = requests.post(sb_list_url, json=payload, timeout=10)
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

    # --- Navigate to Schemes List (remains the same) ---
    print("\n🌐 Navigating to Scrip Generation page...")
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        print("⏳ Waiting for page overlay/loading screen to disappear...")
        wait.until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        print("✅ Overlay is gone.")
    except TimeoutException:
        print("⚠️ Timeout: Overlay did not disappear, attempting click anyway.")

    # 2. Click the Ledger Card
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

    # --- Iterate through schemes ---
    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_CARD_XPATH = SCHEME_CONTAINER_XPATH + "/div"  # XPath for individual scheme cards

    # Get the number of scheme cards present
    try:
        scheme_cards = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
        num_schemes = len(scheme_cards)
        print(f"Found {num_schemes} scheme(s) to process.")
    except Exception:
        print("❌ Could not find scheme list container. Exiting scheme processing.")
        return

    total_schemes_processed = 0
    # Define a key element on the scheme details overview page for the first check
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"

    for i in range(num_schemes):
        # We need to re-find scheme cards on each iteration
        try:
            scheme_cards_refreshed = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
            if i >= len(scheme_cards_refreshed):
                print(f"⚠️ Index {i} is out of bounds after refresh. Terminating loop.")
                break

            scheme_index = i + 1  # 1-based index for XPath
            scheme_title_element = driver.find_element(
                By.XPATH, f"{SCHEME_CARD_XPATH}[{scheme_index}]//div[contains(@class, 'scheme-title')]"
            )
            scheme_name = scheme_title_element.text.strip()
        except Exception:
            scheme_name = f"Scheme {i + 1} (Name Unknown)"  # Fallback name

        print(f"\n--- PROCESSING SCHEME {scheme_index}: {scheme_name} ---")

        # A. Click View Complete Details button
        BUTTON_XPATH = f"{SCHEME_CARD_XPATH}[{scheme_index}]//button[normalize-space()='View Complete Details']"

        try:
            # Re-find the button element inside the loop and click
            complete_detail_btn = driver.find_element(By.XPATH, BUTTON_XPATH)
            wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
            complete_detail_btn.click()
            print(f"✅ Clicked 'View Complete Details' for {scheme_name}.")
            time.sleep(3)
            driver.switch_to.window(driver.window_handles[-1])

            # B. Process data for the scheme
            matched_count = process_scheme_data(driver, wait, sb_data, scheme_name)

            if matched_count > 0:
                total_schemes_processed += 1

            # C. Navigate back to scheme list for next iteration (FIXED TWO-STEP BACK)

            # --- Step 1: Back from Scrip Gen Table to Scheme Details Overview ---
            print("Navigating back once (to Scheme Detail Overview)...")
            driver.back()
            time.sleep(2)
            wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
            print("✅ Returned to Scheme Detail Overview.")

            # --- Step 2: Back from Scheme Details Overview to Scheme List ---
            print("Navigating back a second time (to Scheme List)...")
            driver.back()
            time.sleep(2)

            # Wait for the SCHEME_CONTAINER_XPATH to confirm landing on the final page
            wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            print(f"✅ Successfully returned to Scheme List for next iteration.")


        except Exception as e:
            # This catches errors from button click, processing, or the TWO-STEP back failure
            print(f"❌ Failed to process or navigate back for {scheme_name}. Terminating loop. Error: {e}")

            # Attempt a final recovery to Scheme List and then break
            try:
                driver.back()
                time.sleep(1)
                wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            except:
                pass
            break  # Exit the loop immediately

    print(f"\n--- SCHEME PROCESSING COMPLETE ---")
    print(f"Total schemes processed and updated: {total_schemes_processed}")

# --------------------------------------------------------
#  MAIN
# --------------------------------------------------------
def main():
    print("🚀 Starting ICEGATE Scrip Automation...\n")

    chrome_opts = Options()
    chrome_opts.add_argument("--incognito")

    driver = None
    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_opts)
        driver.maximize_window()
        wait = WebDriverWait(driver, 50)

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

        # step 3: handle scrip generation
        handle_scrip_generation(driver, wait, session_data)

    except WebDriverException as e:
        print("❌ WebDriver Error:", e)
    finally:
        if driver:
            print("\n🧹 Closing browser...")
            driver.quit()
            print("✅ Browser closed successfully.")

def run_second_icegate_automation():
    """Callable function for launcher."""
    main()
if __name__ == "__main__":
    run_second_icegate_automation()


