"""
First ICEGATE Automation - FIXED VERSION
"""
import time
import json
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException, TimeoutException, NoSuchElementException, StaleElementReferenceException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from datetime import datetime
import chromedriver_autoinstaller
from Auto_folder.api_client import get_api_client
from desktop_app.config import API_SESSION_DATA
from Auto_folder.loader_utils import show_loader_safe, show_loader_blocking, hide_loader
from Auto_folder.exceptions import (
    NetworkException,
    ElementNotFoundException,
    PageLoadException,
    LoginException,
    DataExtractionException,
    APIException,
    UnexpectedStateException
)
API_SUBMIT_DATA = "api/v1/reconciliation/automation/submit/data"


def fetch_credentials(session_data, api_client):
    """Fetch login credentials from backend API."""
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"]
    }
    try:
        print(f"📡 Fetching credentials from API...")
        response = api_client.post(
            API_SESSION_DATA,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        data = response.json()
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        raise APIException(
            section="Credentials-Fetch from API",
            user_message="Unable to reach the server right now. Please try again in a moment.",
            technical_details=f"ConnectionError: {str(e)}"
        )
        return None

def wait_for_schemes_page(driver, wait):
    """Waits for the scheme list container to be visible after navigation."""
    SCHEME_LIST_XPATH = "//div[@class='row scheme-list']"
    try:
        container = wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_LIST_XPATH)))
        try:
            WebDriverWait(driver, 2).until(
                EC.presence_of_element_located((By.XPATH, "//div[@class='row scheme-list']//div[contains(@class, 'scheme')]"))
            )
        except TimeoutException:
            raise TimeoutException(
                section="Scheme_list",
                user_message="Website page is not fully loaded. Please try again.",
                technical_details="Timeout waiting for element)"
            )
        
        print("✅ Scheme list page is stable.")
        return container
    except TimeoutException:
        raise Exception("Failed to return to scheme list page (Timeout).")
    except Exception as e:
        raise PageLoadException(
                section="Scheme_list",
                user_message="Website page is not fully loaded. Please try again.",
                technical_details=" Failed to find scheme list)"
            )
    
def extract_scrip_data(driver, wait):
    """ Extract scrip data from current scheme with improved element interaction. """
    all_extracted_data = []
    # =====================================================
    # REFRESH & RETRY added for Scrip_Gen tab clicking
    # ====================================================
    MAX_RETRIES=2 
    loader_shown = False
    for attempt in range(1,MAX_RETRIES+1):
        try:
            if not loader_shown and attempt==1:
                show_loader_blocking(driver,"⏳ Loading Scrip Generation tab. Please wait…")
                loader_shown=True
            elif attempt > 1 and not loader_shown:
                hide_loader(driver)
                show_loader_blocking(driver, "⏳ Network seems slow. Retrying the page, Please wait…")
            # Wait for tab to be present
            scrip_gen_tab = wait.until(
                EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
            )
            # Scroll the tab into view first
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", scrip_gen_tab)
            
            # Try multiple click methods
            click_successful = False
            
            # Method 1: JavaScript click (most reliable when element is intercepted)
            try:
                driver.execute_script("arguments[0].click();", scrip_gen_tab)
                click_successful = True
            except Exception as js_error:
                print(f"⚠️ JS click failed: {js_error}")
                pass
            
            # Method 2: ActionChains click (if JS failed)
            if not click_successful:
                try:
                    from selenium.webdriver import ActionChains
                    actions = ActionChains(driver)
                    actions.move_to_element(scrip_gen_tab).click().perform()
                    click_successful = True
                except Exception as action_error:
                    print(f"⚠️ ActionChains click failed: {action_error}")
                    pass
            
            # Method 3: Regular click (last resort)
            if not click_successful:
                try:
                    scrip_gen_tab.click()
                    click_successful = True
                except Exception as regular_error:
                    print(f"⚠️ Regular click failed: {regular_error}")
                    pass
            if click_successful:
                print("🎯 Scrip Generation tab clicked successfully")
                if loader_shown:
                    hide_loader(driver)
                    loader_shown=False
                break 
            # click failed  refresh the page and retry
            print("scrip_gen tab click failed and retrying...")
            driver.refresh()
        except Exception as e:
            print(f"❌ Failed to locate 'Scrip Generation' tab on attempt{attempt}: Error: {e}")       
            if attempt == MAX_RETRIES:
                show_loader_blocking(driver, "❌ Unable to reach 'Scrip Generation' tab. Please try later.")
                time.sleep(0.1)  # give user time to see message
                hide_loader(driver)
                raise ElementNotFoundException(
                    section="Scrip_Gen tab",
                    user_message="The page couldn’t load fully. Please try again.",
                    technical_details=f"Unable to click Scrip_Gen tab,{e}"
                )
            return [], "SCHEME_TAB_NOT_FOUND"
        
    print("⏳ Checking if scheme has data...")
    try:
        # Wait a moment for table to appear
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
            # raise ElementNotFoundException(
            #         section="Scrip_Gen table",
            #         user_message="The scrip generation table contain no data.",
            #         technical_details=f"Scrip_Gen_Table:No records found,{e}"
            # )

    try:
        print("Attempting to set pagination to 100...")
        # Wait for dropdown to be clickable
        dropdown = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']"))
        )
        
        # Scroll dropdown into view
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", dropdown)
        
        # Click dropdown using JS (more reliable)
        driver.execute_script("arguments[0].click();", dropdown)
        time.sleep(0.3)

        option_100 = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='100']"))
        )
        driver.execute_script("arguments[0].click();", option_100)
        try:
            WebDriverWait(driver, 3).until(EC.staleness_of(driver.find_element(By.TAG_NAME, "table")))
            WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.TAG_NAME, "table")))
        except:
                time.sleep(0.5)
                # raise ElementNotFoundException(
                #     section="Scrip_Gen table",
                #     user_message="The page couldn’t load fully. Please try again..",
                #     technical_details=f"Failed to load table adding pagination,"
                # )
    except Exception as e:
        print(f"⚠️ Warning: Failed to set pagination to 100. Error: {e}")
        print("⚠️ Proceeding with default pagination...")
        # raise ElementNotFoundException(
        #             section="Scrip_Gen table: set Paginaion",
        #             user_message="The page couldn’t load fully. Please try again..",
        #             technical_details=f"Unable to set pagination,{e}"
        #         )

    type_value = "UNKNOWN_SCHEME"
    try:
        scheme_element = driver.find_element(
            By.XPATH, 
            "//span[text()='Scheme Name:']/following-sibling::span"
        )
        type_value = scheme_element.text.strip()
    except NoSuchElementException:
        print("⚠️ Could not find Scheme Name element.")
    #     raise NoSuchElementException(
    #     section="Scheme Name",
    #     user_message="",
    #     technical_details="Timeout waiting for element #dataTable after 30 seconds"
    # )

    show_loader_blocking(driver, "⏳ Starting data extraction... Please do not click or close this window." )
    page_counter = 1
    total_extracted = 0
    NEXT_BUTTON_XPATH = "//button[contains(@class,'mat-paginator-navigation-next')]"

    while True:
        print(f"  [Page {page_counter}] Fetching records from page {page_counter}...")
        show_loader_blocking(driver, f"⏳ Extracting data from page {page_counter}... Total records: {total_extracted}")
        # =====================================================
        # ADD RETRY LOGIC FOR FETCHING ROWS
        # =====================================================
        MAX_ROW_FETCH_RETRIES =3
        rows= None
        table= None

        for row_attempt in range(MAX_ROW_FETCH_RETRIES):
            try:
                if row_attempt > 0:
                    print(f"  🔄 Retry {row_attempt}/{MAX_ROW_FETCH_RETRIES - 1} - Waiting for table rows...")


                # Wait for table to load
                table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
                rows = table.find_elements(By.XPATH, "./tbody/tr")

                if  rows and len(rows) > 0:
                    print(f"  ✅ Found {len(rows)} row(s) on page {page_counter}")
                    break
                else:
                    print(f"  ⚠️ No rows found on attempt {row_attempt + 1}")
                    if row_attempt < MAX_ROW_FETCH_RETRIES - 1:
                        # Wait and retry
                        continue
                    else:
                        print("  ⚠️ No rows found after all retries")
                        break


                # # Check for 'No matching records' text
                # if not rows or (len(rows) == 1 and "No matching records" in rows[0].text):
                #     print("⚠️ No records found on this page or end of records.")
                #     break

            except TimeoutException:
                print(f"  Timeout waiting for table data on page {page_counter}. Ending scan.")
                if row_attempt < MAX_ROW_FETCH_RETRIES - 1:
                    continue
                # break
            except StaleElementReferenceException:
                print(f"  Stale elements detected. Retrying scan on page {page_counter}...")
                time.sleep(1)
                if row_attempt < MAX_ROW_FETCH_RETRIES - 1:
                    continue
                else:
                    break
                
            except Exception as e:
                print(f"  ❌ Error fetching table on attempt {row_attempt + 1}: {e}")
                if row_attempt < MAX_ROW_FETCH_RETRIES - 1:
                    continue
                else:
                    hide_loader(driver)
                    raise PageLoadException(
                        section="SCrip_Gen_Table",
                        user_message="The page couldn’t load fully. Please try again.",
                        technical_details="The page is not fully loaded"
                    )
        if not rows or len(rows) == 0:
            print("⚠️ No records found on this page. Moving to next page check...")
            # Check if there's a next button before breaking
            try:
                next_button = wait.until(EC.presence_of_element_located((By.XPATH, NEXT_BUTTON_XPATH)))
                if not next_button.is_enabled():
                    print("⚠️ Next button disabled. End of records.")
                    break
            except:
                print("⚠️ No next button found. End of records.")
                break
        # Check for 'No matching records' text
        if len(rows) == 1 and "No matching records" in rows[0].text:
            print("⚠️ 'No matching records' message found. End of data.")
            break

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
                total_extracted += 1
                print(f"🧾 Extracted record #{total_extracted}: SB {sb_no} | Date: {sb_date} | Amount: {amount}")

                
            except Exception as e:
                print(f"  ⚠️ Error processing row on page {page_counter}: {e}")
                continue
                # raise PageLoadException(
                #     section="SCrip_Gen_Table: Fetching rows",
                #     user_message="The page couldn’t load fully. Please try again.",
                #     technical_details=f"The page is not fully loaded, unable to fetch table rows{e}"
                # )


        # Check for Next Button
        try:
            next_button = wait.until(EC.presence_of_element_located((By.XPATH, NEXT_BUTTON_XPATH)))

            if next_button.is_enabled():
                print(f"📄 Completed page {page_counter}. Moving to page {page_counter + 1}...")
                show_loader_blocking(driver, f"⏳ Loading page {page_counter + 1}... Total records: {total_extracted}")
                driver.execute_script("arguments[0].click();", next_button)
                page_counter += 1
                try:
                    WebDriverWait(driver, 3).until(EC.staleness_of(table))
                    WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.TAG_NAME, "table")))
                except:
                    time.sleep(0.3)
            else:
                print(f"✅ Reached end of data. Total pages processed: {page_counter}")
                break
        except Exception:
            print(f"✅ No more pages available. Total pages processed: {page_counter}")
            break

    seen_sb = set()
    unique_data = []
    duplicate_count = 0
    for item in all_extracted_data:
        if item.get('sb_no') and item['sb_no'] not in seen_sb:
            seen_sb.add(item['sb_no'])
            unique_data.append(item)
        else:
            duplicate_count += 1

    print(f"📊 Extraction Summary: {len(unique_data)} unique records extracted")
    if duplicate_count > 0:
        print(f"   (Removed {duplicate_count} duplicate records)")

    hide_loader(driver)
    show_loader_blocking(driver, f"✅ Extracted {len(unique_data)} records from scheme '{type_value}'")
    time.sleep(1)
    hide_loader(driver)
    return unique_data, type_value

# [Keep all your existing helper functions: wait_for_schemes_page, extract_scrip_data, handle_scrip_generation]
# ... (I'm not repeating them here to save space, but keep them as-is)
def handle_scrip_generation(driver, wait, session_data,api_client):
    """
    Iterates through all schemes, processes data, and submits ALL collected data
    in a single API call at the end.
    """

    all_schemes_data = []
    total_records_extracted = 0
    hide_loader(driver)
    show_loader_blocking(driver, "⏳ Preparing dashboard... Please wait")

    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        overlay_elements = driver.find_elements(By.XPATH, OVERLAY_XPATH)
        if overlay_elements and overlay_elements[0].is_displayed():
            print("⏳ Waiting for dashboard overlay to disappear...")
            show_loader_blocking(driver, "⏳ Dashboard is loading... Please wait")
            WebDriverWait(driver, 10).until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
            print("✅ Dashboard ready")
        else:
            print("✅ Dashboard ready (no overlay)")
        hide_loader(driver)
    except Exception as e:
        print(f"❌ Dashboard overlay check failed: {e}")
        hide_loader(driver)
        show_loader_blocking(driver, "❌ Dashboard failed to load. Please try again.")
        time.sleep(1)
        hide_loader(driver)
        raise PageLoadException(
            section="Dashboard",
            user_message="The page couldn't load fully. Please try again.",
            technical_details="The Dashboard page is not fully loaded"
        )


    # ======================================================================
    # Added Retry and refresh for Creditledger card and scheme count clicking
    # =======================================================================
    
    MAX_RETRIES = 2
    success = False
    loader_shown= False
    for attempt in range(1,MAX_RETRIES+1):
        print(f"--- Attempt {attempt + 1} of {MAX_RETRIES} ---")

        try:
            if not loader_shown and attempt == 1:
                show_loader_blocking(driver, "⏳ Loading page. Please wait…")
                loader_shown = True
            # Step 1: Wait for and click the Ledger Card
            print("Waiting for Ledger Card...")
            ledger_card_xpath = "//h5[normalize-space()='eScrip - Credit Ledger']"
            ledger_card = wait.until(EC.element_to_be_clickable((By.XPATH, ledger_card_xpath)))
            ledger_card.click()
            
            # Step 2: Wait for the schemeCount element to be present after clicking the card
            # Using a shorter wait for this element as it should appear quickly after the click.
            print("Waiting for schemeCount element to load...")
            scheme_count_xpath = "//h2[@id='schemeCount']"
            WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, scheme_count_xpath))
            )
            
            # Step 3: Click the schemeCount element (This is the critical step that might fail)
            print("Attempting to click schemeCount...")
            option = wait.until(EC.element_to_be_clickable((By.XPATH, scheme_count_xpath)))
            option.click()
            
            # If all steps succeed, set success to True and break the loop
            print("Successfully completed all steps.")
            success = True
            if loader_shown: # hide loader if it was shown during retries
                hide_loader(driver)
                loader_shown=False
            break

        except Exception as e:
            print(f"Error on attempt {attempt + 1}: {type(e).__name__} occurred.")
            
            if attempt < MAX_RETRIES:
                # If this is not the final attempt, reload and retry
                if loader_shown:
                    hide_loader(driver)
                show_loader_blocking(driver, "⏳ Refreshing page and retrying…")
                loader_shown = True
                print("Reloading page and retrying...")
                driver.refresh()
            else:
                if loader_shown:
                    hide_loader(driver)
                # This was the final attempt, log the failure
                show_loader_blocking(driver, "❌ Network seems slow ,please try later.")
                loader_shown=True
                print(f"Maximum retries ({MAX_RETRIES}) reached. The operation failed.")

                # Optional: Raise the exception or perform final failure handling here
                # raise e 

    if not success:
        # Handle the final failure case here if needed, e.g., assert or log a critical error.
        print("Test failed to complete the required actions after all retries.")


    time.sleep(0.3)
    if len(driver.window_handles) > 1:
        WebDriverWait(driver, 3).until(lambda d: len(d.window_handles) > 1)

    if len(driver.window_handles) > 1:
        print("🔄 Switching to new window/tab...")
        driver.switch_to.window(driver.window_handles[-1])

    try:
        scheme_list_container = wait_for_schemes_page(driver, wait)
        scheme_cards = scheme_list_container.find_elements(By.XPATH, "./div")
        num_schemes = len(scheme_cards)
    except Exception as e:
        print(f"❌ Initial scheme list load failed. Cannot proceed. Error: {e}")
        raise PageLoadException(
        section="Dashboard",
        user_message="The page couldn’t load fully. Please try again.",
        technical_details=f"Initial scheme list load failed: {e}"
    )
    show_loader_blocking(driver, "⏳ Fetching data... Please do not click or close this window.")
    # available schemes xpath,including two schemes
    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"

    for i in range(num_schemes):
        scheme_index = i + 1
        print(f"\n{'='*60}")
        print(f"  PROCESSING SCHEME {scheme_index} of {num_schemes}")
        print(f"{'='*60}")
        show_loader_blocking(driver, f"⏳ Processing scheme {scheme_index} of {num_schemes}... Total records so far: {total_records_extracted}")

        # A. Click View Complete Details button
        BUTTON_XPATH = f"//div[@class='row scheme-list']/div[{scheme_index}]//button[normalize-space()='View Complete Details']"

        # ==============================================================================
        # ADDED REFRESH & RETRY for SChemes List container,if first scheme failed- break the flow
        # ==============================================================================
        skip_scheme= False
        Failure =False
        MAX_RETRIES=2
        for attempt in range(1,MAX_RETRIES+1):
            if attempt == 1:
                show_loader_blocking(driver,"⏳ Loading page. Please wait…")
            else:
                try:
                    hide_loader(driver)
                except:
                    pass
                show_loader_blocking(driver, 
                "⏳ Network seems slow. Refreshing the page and retrying…."
             )
            try:
                scheme_list_container = wait_for_schemes_page(driver, wait)
                complete_detail_btn = wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
                complete_detail_btn.click()
                try:
                    WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
                    )
                    # ✅ SUCCESS → always hide loader
                    hide_loader(driver)
                    break
                except TimeoutException:
                    hide_loader(driver)
                    break

            except Exception as e:
                print(f"❌ Failed to click 'View Complete Details' for scheme {scheme_index}.")
                print(f"   Error: {e}")

                if attempt<MAX_RETRIES:
                    print("Refreshing page& retrying..")
                    driver.refresh()
                else:
                     # 🔴 Final failure loader
                    print(f"❌ Max retries reached for scheme {scheme_index}")
                    hide_loader(driver)
                    show_loader_blocking(
                        driver,
                        f"❌ Unable to load scheme {scheme_index}. {'Stopping process...' if scheme_index==1 else 'Skipping to next scheme...'}"
                    )
                    time.sleep(1.5)
                    hide_loader(driver)

                    if scheme_index==1:
                        Failure=True
                    else:
                        skip_scheme =True
                    break
        if Failure:
                print("❌ Stopping entire process because first scheme failed.")
                raise  PageLoadException(
                    section="Back to scheme list page",
                    user_message="The page couldn't load fully. Please try again.",
                    technical_details=f"Failed navigation to scheme list for scheme 1: {e}")
        if skip_scheme:
            print(f"⚠️ Skipping scheme {scheme_index}, moving to next scheme...")
            continue

            



        # B. Extract data for the current scheme
        extracted_data, scheme_type = extract_scrip_data(driver, wait)

        # Case 1: Failed to click Scrip Generation tab
        if scheme_type in ["SCHEME_CLICK_FAILED", "SCHEME_TAB_NOT_FOUND"]:
            print(f"⚠️ Could not access Scrip Generation tab for scheme {scheme_index}")
            print(f"   Reason: {scheme_type}")
            
            # Try to recover and go back to scheme list
            try:
                driver.back()
                try:
                    WebDriverWait(driver, 5).until(
                        EC.presence_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH))
                    )
                except TimeoutException:
                    time.sleep(0.5)
                    raise PageLoadException(
                        section="Back to scheme list page",
                        user_message="The page couldn’t load fully. Please try again.",
                        technical_details=f"Unable to find overview tab"
                    )
                driver.back()
                time.sleep(0.5)
                wait_for_schemes_page(driver, wait)
                print("   ✅ Successfully returned to scheme list after tab access failure")
                continue  # Skip to next scheme
                
            except Exception as recovery_error:
                print(f"   ❌ Recovery navigation failed: {recovery_error}")
                break
            except Exception as e:
                    raise PageLoadException(
                        section="Back to scheme list page",
                        user_message="The page couldn’t load fully. Please try again.",
                        technical_details=f"Failed:Navigation to scheme list: {e}"
                    )
            
        # Case 2: Scheme is empty (no data)
        elif scheme_type == "SCHEME_EMPTY":
            print(f"ℹ️ Scheme {scheme_index} has no data (empty scheme)")
            print(f"✅ This is normal - continuing to next scheme.")
        
        # Case 3: Successfully extracted data
        elif extracted_data:
            print(f"✅ Extracted {len(extracted_data)} records for scheme: {scheme_type}")
            all_schemes_data.extend(extracted_data)
            total_records_extracted += len(extracted_data)
            show_loader_blocking(driver, f"✅ Scheme {scheme_index} complete! Total records: {total_records_extracted}")
            time.sleep(0.5)

        # Case 4: No data but also no specific error
        else:
            print(f"⚠️ No records found for scheme: {scheme_type}")

        try:
            print("\n🔙 Navigating back to scheme list...")
            show_loader_blocking(driver, "⏳ Returning to scheme list...")

            # Step 1: Back from Scrip Gen Table to Scheme Details Overview
            print("   → Step 1: Navigating back to scheme overview...")
            driver.back()
            time.sleep(0.5)

            try:
                wait.until(EC.presence_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
                print("   ✅ Returned to Scheme Detail Overview")
            except TimeoutException:
                print("   ⚠️ Could not confirm Scheme Detail Overview page, continuing...")
                raise PageLoadException(
                        section="Overview tab",
                        user_message="The page couldn't load fully. Please try again.",
                        technical_details=f"Failed:Navigation to overview tab: {e}"
                    )
            # Step 2: Back from Scheme Details Overview to Scheme List
            print("   → Step 2: Navigating back to scheme list...")
            driver.back()
            time.sleep(0.5)

            wait_for_schemes_page(driver, wait)
            print("   ✅ Back to scheme list - ready for next scheme\n")
            hide_loader(driver)

        except Exception as e:
            print(f"\n❌ CRITICAL NAVIGATION ERROR: {e}")
            hide_loader(driver)
            show_loader_blocking(driver, f"❌ Navigation error: {str(e)[:50]}...")
            time.sleep(1)
            hide_loader(driver)
            break

    print(f"\n{'='*60}")
    print(f"  ✅ ALL SCHEMES PROCESSED - SUMMARY")
    print(f"  Total Records Extracted: {total_records_extracted}")
    print(f"  Total Schemes Processed: {num_schemes}")
    print("="*60)
    show_loader_blocking(driver, f"✅ Extraction complete! Total: {total_records_extracted} records from {num_schemes} schemes")
    time.sleep(1)

    if not all_schemes_data:
        print("\n⚠️ No data collected across all schemes.")
        print("⚠️ Skipping API submission.")
        print("\nPossible reasons:")
        print("  • All schemes are empty")
        print("  • Unable to access Scrip Generation tab")
        print("  • Date range has no matching records")
        # return

    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
        "data": all_schemes_data
    }
    print(json.dumps(payload, indent=2)[:500] + "..." if len(json.dumps(payload)) > 500 else json.dumps(payload, indent=2))
    print("-" * 60)

    try:
        print(f"\n📤 Submitting {len(all_schemes_data)} records to server...")
        show_loader_blocking(driver, f"⏳ Submitting {len(all_schemes_data)} records to server...")

        response = api_client.post(
            API_SUBMIT_DATA,
            json=payload,
            timeout=30
        )
        response.raise_for_status()

        print("\n✅ API SUBMISSION SUCCESSFUL!")
        print(f"✅ Status Code: {response.status_code}")
        hide_loader(driver)
        show_loader_blocking(driver, f"✅ Successfully submitted {len(all_schemes_data)} records!")
        time.sleep(1)

        try:
            response_json = response.json()
            print("\n📥 API Response:")
            print(json.dumps(response_json, indent=2))
        except json.JSONDecodeError:
            print("\n📥 API Response (Text):")
            print(response.text)

    except requests.exceptions.Timeout:
        print("\n❌ API Request Timeout (30 seconds)")
        hide_loader(driver)
        show_loader_blocking(driver, "❌ Server is taking too long to respond. Please try again later.")
        time.sleep(2)
        hide_loader(driver)
        raise APIException(
            section="API Request",
            user_message="The server is taking too long to respond. Please wait a moment and try again.",
            technical_details="API request timeout after 30 seconds"
        )

    except requests.exceptions.RequestException as e:
        print(f"\n❌ API Submission Failed!")
        print(f"   Error: {e}")
        hide_loader(driver)
        show_loader_blocking(driver, f"❌ Failed to submit data: {str(e)[:50]}...")
        time.sleep(2)
        hide_loader(driver)
        raise APIException(
            section="API Request",
            user_message="Failed to submit data to server. Please check your connection and try again.",
            technical_details=f"API request error: {e}"
        )

    

    print("\n" + "="*60)
        # Remove loader and show completion message
    hide_loader(driver)
    show_loader_safe(driver, "✅ Icegate data fetching completed successfully!")
    time.sleep(3)
    hide_loader(driver)

    print("  AUTOMATION COMPLETE")
    print("="*60)

def main_automation_logic(data=None, api_client=None, ui_callback=None):
    """
    Main automation logic with improved error handling and Chrome setup.
    """
    driver = None
    def update_ui(message, level="info"):
        """Safely update UI if callback is provided"""
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    try:
        if data:
            print("✅ Received data from trigger:")
            print(json.dumps(data, indent=2))
            
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            
            if not session_data["session_id"] or not session_data["process_type"]:
                raise ValueError("❌ Missing session_id or process_type in data")
            
            govt_website_url = data.get("govt_website_url", "https://enquiry.icegate.gov.in/")
            
        else:
            print("⚠️ No data provided. Stopping automation.")
            raise ValueError("No input data provided to automation")
        
        # ============================================================
        # 2. FETCH CREDENTIALS WITH RETRY
        # ============================================================
        api_data = None
        MAX_RETRIES = 5
        RETRY_DELAY = 5

        for attempt in range(MAX_RETRIES):
            print(f"\n🔄 Fetching credentials (Attempt {attempt + 1}/{MAX_RETRIES})...")
            api_data = fetch_credentials(session_data, api_client)
            if api_data:
                break
            if attempt < MAX_RETRIES - 1:
                print(f"⏳ Retrying in {RETRY_DELAY} seconds...")
                time.sleep(RETRY_DELAY)

        if not api_data:
            raise Exception("❌ Failed to fetch credentials after multiple retries")

        username = api_data["credentials"]["username"]
        password = api_data["credentials"]["password"]
        start_date = api_data.get("start_date")
        end_date = api_data.get("end_date")
        
        print(f"✅ Credentials loaded for user: {username}")
        
        # ============================================================
        # 3. SETUP CHROME OPTIONS (OPTIMIZED FOR SPEED)
        # ============================================================
        print("⚙️ Initializing Chrome browser...")
        update_ui("⚙️ Preparing browser settings...", "info")
        chrome_opts = Options()
        chrome_opts.add_argument("--incognito")
        import tempfile
        import os
        user_data_dir = os.path.join(
            tempfile.gettempdir(),
            f"selenium_chrome_{session_data['session_id']}"
        )

        # Create directory if it doesn't exist
        os.makedirs(user_data_dir, exist_ok=True)

        # Core performance arguments
        chrome_opts.add_argument(f"--user-data-dir={user_data_dir}")
        chrome_opts.add_argument("--no-sandbox")
        chrome_opts.add_argument("--disable-dev-shm-usage")
        chrome_opts.add_argument("--disable-gpu")

        # Speed optimization arguments
        chrome_opts.add_argument("--disable-extensions")
        chrome_opts.add_argument("--disable-background-networking")
        chrome_opts.add_argument("--disable-sync")
        chrome_opts.add_argument("--disable-default-apps")
        chrome_opts.add_argument("--disable-translate")
        chrome_opts.add_argument("--disable-popup-blocking")
        chrome_opts.add_argument("--no-first-run")
        chrome_opts.add_argument("--no-default-browser-check")
        chrome_opts.add_argument("--disable-backing-store-limit")
        chrome_opts.add_argument("--disable-background-timer-throttling")
        chrome_opts.add_argument("--disable-renderer-backgrounding")
        chrome_opts.add_argument("--disable-backgrounding-occluded-windows")

        # Anti-detection
        chrome_opts.add_argument("--disable-blink-features=AutomationControlled")
        chrome_opts.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        chrome_opts.add_experimental_option('useAutomationExtension', False)

        # Use eager page load strategy for faster initialization
        chrome_opts.page_load_strategy = 'normal'

        # Disable image loading for faster performance
        prefs = {
            "profile.managed_default_content_settings.images": 2,
            "profile.default_content_setting_values.images": 2
        }
        chrome_opts.add_experimental_option("prefs", prefs)

       
        chrome_opts.add_experimental_option('excludeSwitches', ['enable-logging'])
        
        # ============================================================
        # 4. INITIALIZE CHROME DRIVER (OPTIMIZED)
        # ============================================================
        # try:
        #     print("🚀 Starting Chrome browser (optimized for speed)...")
        #     service = Service(ChromeDriverManager().install())
        #     driver = webdriver.Chrome(service=service, options=chrome_opts)
        #     print("✅ Chrome browser started successfully")
        # except Exception as e1:
        #     print(f"⚠️ webdriver_manager failed: {e1}")
        #     print("🔄 Trying direct Chrome initialization...")

        #     try:
        #         driver = webdriver.Chrome(options=chrome_opts)
        #         print("✅ Chrome browser started successfully (direct mode)")
        #     except Exception as e2:
        #         print(f"❌ Direct initialization failed: {e2}")
        #         raise APIException(
        #             section="WebDriver Initialization",
        #             user_message="Failed to start the browser. Please ensure Chrome is installed and try again.",
        #             technical_details=f"webdriver_manager error: {e1}\nDirect initialization error: {e2}")
        # except Exception as e_general:
        #     print(f"❌ Unexpected error during driver initialization: {e_general}")
        #     raise APIException(
        #         section="WebDriver Initialization",
        #         user_message="An unexpected error occurred while starting the browser. Please try again.",
        #         technical_details=str(e_general)
        #     )

        try:
            print("🔄 Initializing Chrome browser...")
            update_ui("🚀 Chrome is trying to open... Please wait", "warning") 
            driver = webdriver.Chrome(options=chrome_opts)
            print("✅ Chrome browser initialized successfully")
            update_ui("✅ Chrome has opened successfully!", "success")
        except Exception as e:
            print(f"❌ Failed to initialize Chrome browser: {e}")
            print("💡 Tip: ChromeDriver should be installed automatically on app startup")
            raise APIException(
                section="WebDriver Initialization",
                user_message="Failed to start the browser. Please ensure Chrome is installed and try again.",
                technical_details=f"Chrome initialization error: {str(e)}"
            )

        update_ui("🌐Loading ICEGATE website...", "warning")
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)
        
        print(f"\n🌐 Navigating to: {govt_website_url}")
        
        # ============================================================
        # 5. NAVIGATE TO WEBSITE WITH RETRY
        # ============================================================
        MAX_NAV_RETRIES = 3
        page_loaded = False
        loader_shown= False
        show_loader_blocking(driver, "⏳ Establishing connection with the ICEGATE portal…")
        for attempt in range(MAX_NAV_RETRIES):
            try:
                print(f"📍 Navigation attempt {attempt + 1}/{MAX_NAV_RETRIES}")

                driver.get(govt_website_url)

                # 🔹 Show loader AFTER navigation starts
                if attempt == 0:
                    show_loader_blocking(driver, "⏳ Loading page, please wait...")
                else:
                    show_loader_blocking(
                        driver,
                        "⏳ Network seems slow. Loading page… Please wait…"
                    )
                
                
                # Wait for page to be ready
                WebDriverWait(driver, 20).until(
                    lambda d: d.execute_script('return document.readyState') == 'complete'
                )
                
                print("✅ Page loaded successfully")
                update_ui("✅ ICEGATE website loaded successfully!", "success") 
                print(f"📍 Current URL: {driver.current_url}")
                page_loaded = True
                if loader_shown:
                    try:
                        hide_loader(driver)
                        loader_shown=False
                    except:
                        pass

                break
                
            except Exception as nav_error:
                print(f"⚠️ Navigation error on attempt {attempt + 1}: {nav_error}")
                if loader_shown:
                    try:
                        hide_loader(driver)
                        loader_shown= False
                    except:
                        pass
                if attempt < MAX_NAV_RETRIES - 1:
                    print(f"🔄 Retrying in 2 seconds...")
                    time.sleep(2)
                else:
                    print("❌ Failed to load page after all retries")
                    show_loader_blocking(driver, "❌ The page failed to load fully. Please try again later.")
                    time.sleep(1)
                    hide_loader(driver)

        if not page_loaded:
             raise PageLoadException(
                section="Page Navigation",
                user_message="We couldn't load the page. This may be due to slow network or server issues. Please try again after some time.",
                technical_details=f"Failed to navigate to {govt_website_url} after {MAX_NAV_RETRIES} attempts"
            )
        # Small delay to ensure page is interactive
        time.sleep(1)
        
        # ============================================================
        # 6. HANDLE PAGE OVERLAYS AND POPUPS
        # ============================================================
        
        # Handle loading overlay
        OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
        try:
            overlay_elements = driver.find_elements(By.XPATH, OVERLAY_XPATH)
            if overlay_elements and overlay_elements[0].is_displayed():
                print("⏳ Overlay detected, waiting for it to disappear...")
                WebDriverWait(driver, 10).until(
                    EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH))
                )
                print("✅ Overlay disappeared")
        except Exception as e:
            print(f"⚠️ Overlay check: {e}")
            raise APIException(
                section="Overlay",
                user_message="The page is not fully ready yet. Please wait a moment and try again.",
                technical_details=f"Overlay check error: {e}"
            )

        # Handle popup
        try:
            popup_elements = driver.find_elements(By.ID, "ym-auto-pop-up-content")
            if popup_elements and popup_elements[0].is_displayed():
                print("⏳ Popup detected, closing it...")
                show_loader_blocking(driver, "⏳ Closing popup...")
                driver.execute_script("arguments[0].remove();", popup_elements[0])
                print("✅ Popup removed")
                hide_loader(driver)
                time.sleep(0.3)
        except Exception as e:
            print(f"⚠️ Popup handling: {e}")
            raise APIException(
                section="Pop-up in login page",
                user_message="The page is not fully ready yet.Please wait a moment and try again.",
                technical_details=f"Popup handling error: {e}"
            )
                
        # ============================================================
        # 7. LOGIN WITH RETRY LOGIC
        # ============================================================
        MAX_LOGIN_RETRIES = 3
        login_successful = False
        icegate_element = None
        loader_shown = False
        
        for attempt in range(MAX_LOGIN_RETRIES):
            print(f"\n🔑 Login attempt {attempt + 1}/{MAX_LOGIN_RETRIES}")
            if attempt > 0:
                try:
                    if not loader_shown:
                        if attempt== 0:
                            show_loader_blocking(driver, "⏳ Loading login page. Please wait…")
                        else:
                            show_loader_blocking(driver, "⏳ Network seems slow. Retrying login… Please wait…")
                            loader_shown = True
                except:
                    pass
            
            try:
                # Wait for login form
                icegate_element = WebDriverWait(driver, 30).until(
                    EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
                )
                print("✅ Login form found!")
                if loader_shown:
                    try:
                        hide_loader(driver)
                        loader_shown=False
                    except:
                        pass
                    
                break
                
            except TimeoutException:
                print(f"❌ Login form not found (attempt {attempt + 1}/{MAX_LOGIN_RETRIES})")

                
                
                if attempt < MAX_LOGIN_RETRIES - 1:
                    print("🔄 Refreshing page...")
                    if loader_shown:
                        try:
                            hide_loader(driver)
                            loader_shown=False
                        except:
                            pass
                    driver.refresh()
                    time.sleep(2)

                    # Re-handle popup after refresh
                    try:
                        popup_elements = driver.find_elements(By.ID, "ym-auto-pop-up-content")
                        if popup_elements:
                            driver.execute_script("arguments[0].remove();", popup_elements[0])
                    except:
                        pass
                else:
                    print("❌ Failed to load login form after all retries")
            
                    # Hide retry loader if shown
                    if loader_shown:
                        try:
                            hide_loader(driver)
                            loader_shown = False
                        except:
                            pass

        if not icegate_element:
            try:

                show_loader_blocking(driver, "The page couldn’t load fully. Please try later.")
                time.sleep(0.1)
                hide_loader(driver)
            except:
                pass
            # raise Exception("Failed to locate login form")
            raise ElementNotFoundException(
                section="Login form",
                user_message="The page couldn’t load fully. Please try again.",
                technical_details="Login form is not found"
            )


        
        # Scroll to login form
        try:
            login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
            time.sleep(0.5)
        except Exception as e:
            print(f"⚠️ Scroll warning: {e}")
            raise ElementNotFoundException(
                section="Login form",
                user_message="The page couldn't load fully. Please try again.",
                technical_details="failed to scroll into login form"
            )
        # Enter credentials
        print("🔐 Entering credentials...")
        show_loader_blocking(driver, "🔐 Logging in...")
        icegate_element.clear()
        icegate_element.send_keys(username)

        password_field = driver.find_element(By.ID, "password")
        password_field.clear()
        password_field.send_keys(password)

        login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
        login_btn.click()
        print("✅ Login credentials submitted")
        
        # Wait for dashboard
        time.sleep(2)
        show_loader_blocking(driver, "⏳ Loading dashboard...")
        try:
            WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
            )
            print("✅ Dashboard loaded successfully")
            login_successful = True
            hide_loader(driver)
            show_loader_safe(driver, "✅ Login successful! Preparing session...")
            time.sleep(1)

        except TimeoutException:
            print("❌ Dashboard not loaded after login")
            hide_loader(driver)
            show_loader_blocking(driver, "❌ Login failed - Dashboard not loaded. Please check credentials.")
            time.sleep(2)
            hide_loader(driver)
            # Take screenshot for debugging

            try:
                screenshot_path = f"login_failed_{int(time.time())}.png"
                driver.save_screenshot(screenshot_path)
                print(f"📸 Screenshot saved: {screenshot_path}")
            except:
                pass
            # raise Exception("Login failed - Dashboard not loaded")
            raise PageLoadException(
                section="Login_Dashboard",
                user_message="The page couldn’t load fully. Please try again.",
                technical_details="Login failed-Dashboard not loaded"
            )


        # ============================================================
        # 8. RUN MAIN AUTOMATION
        # ============================================================
        handle_scrip_generation(driver, wait, session_data, api_client)
        print("\n✅ Automation completed successfully!")

    except Exception as e:
        print(f"\n❌ [CRITICAL] Error occurred: {e}")
        
        import traceback
        traceback.print_exc()
        
        # Try to take screenshot on error
        if driver:
            try:
                screenshot_path = f"error_{int(time.time())}.png"
                driver.save_screenshot(screenshot_path)
                print(f"📸 Error screenshot: {screenshot_path}")
            except:
                
                pass
        
        raise APIException(
            section="Automation Execution",
            user_message="An unexpected issue occurred while processing your request. Please try again in a little while..",
            technical_details=str(e)
        )
        
    finally:
        if driver:
            try:
                hide_loader(driver)
                driver.quit()
                print("✅ Browser closed successfully")
            except:
                print("⚠️ Browser may have already closed")
        
        # Clean up temp directory
        try:
            import shutil
            if 'user_data_dir' in locals() and os.path.exists(user_data_dir):
                shutil.rmtree(user_data_dir, ignore_errors=True)
                print("✅ Cleaned up temporary Chrome profile")
        except Exception as e:
            print(f"⚠️ Cleanup warning: {e}")


def run_first_icegate_automation(data=None, ui_callback=None):
    """Entry point for first ICEGATE automation"""
    try:
        print("\n" + "="*60)
        print("  STARTING FIRST ICEGATE AUTOMATION")
        print("="*60 + "\n")
        
        api_client = get_api_client()
        main_automation_logic(data, api_client, ui_callback)
        
    except Exception as e:
        print(f"❌ Automation failed: {e}")
        
        raise APIException(
            section="ICEGATE Automation",
            user_message="The automation could not be completed.The page is taking too long to respond. Please try again later.",
            technical_details=str(e)
        )


if __name__ == "__main__":
    # Test mode - requires manual data input
    test_data = {
        "session_id": "test_session_123",
        "process_type": "ICEGATE",
        "govt_website_url": "https://enquiry.icegate.gov.in/"
    }
    run_first_icegate_automation(test_data)