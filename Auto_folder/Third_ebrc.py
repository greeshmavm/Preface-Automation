"""Third DGFT Automation"""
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
import chromedriver_autoinstaller
from desktop_app.config import API_SESSION_DATA
from Auto_folder.api_client import get_api_client
from Auto_folder.loader_utils import show_loader_safe, show_loader_nonblocking, hide_loader
from Auto_folder.exceptions import (
    ElementNotFoundException,
    LoginException,
    NetworkException,
)
API_SESSION_BRC = "api/v1/reconciliation/shipping/bill/list/brc"
API_SUBMIT_DGFT = "api/v1/reconciliation/dgft/details/update"

import os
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
        
        if data.get("type") == "success":
            creds = data["data"]["credentials"]
            print("✅ API Response OK. Credentials fetched.")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        return None


def dgft_login(driver, wait, creds):
# ----------------------------
# CLICK LOGIN LINK WITH RETRY
# ----------------------------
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


def fetch_sb_details(session_data, api_client):
    """Get Shipping Bill Details from API and return both date range and flattened SB list."""
    payload = {
        "session_id": session_data.get("session_id"),
        "process_type": session_data.get("process_type")
    }

    try:
        response = api_client.post(API_SESSION_BRC, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()

        if data.get("type") == "success" and 'sb_no_list' in data.get("data", {}):
            d = data["data"]
            first_range = d.get("sb_no_list", [{}])[0]
            print(f"✅ SB details fetched successfully from API. Total date ranges: {len(d['sb_no_list'])}")
            print(f"Full API data: {data}")

            # --- Extract date range ---
            start_date = first_range.get("start_date")
            end_date = first_range.get("end_date")
            date_range = {"start_date": start_date, "end_date": end_date}
            print(f"📅 Date range extracted: {date_range}")

            # --- Flatten SB list ---
            api_sb_list = []
            for sb_entry in d.get("sb_no_list", []):
                sb_numbers = sb_entry.get("sb_no", [])
                if sb_numbers:
                    api_sb_list.extend(sb_numbers)

            print(f"✅ Flattened SB list: {api_sb_list}")
            print(f"Total SBs to process: {len(api_sb_list)}")

            return date_range, api_sb_list  # return both

        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return {}, []

    except requests.exceptions.RequestException as e:
        print(f"❌ API Request failed: {e}")
        return {}, []
    except Exception as e:
        print(f"❌ Unexpected error fetching SB details: {e}")
        return {}, []     
    

def extract_ebrc_details(driver, wait):
    """Extract data from the View eBRC table."""
    print('starting ebrc deatils fetching')
    ebrc_records = []
    table_container_xpath = "//div[@id='div_eBRCTable']"
    # table_container_xpath=    "//div[@id='eBRCTable_wrapper']"

    next_button_xpaths2 = [
    "//li[@id='eBRCTable_next' and not(contains(@class,'disabled'))]/a",
    "//li[contains(@class, 'paginate_button') and contains(@class,'next') and not(contains(@class,'disabled'))]/a",
    ]
    try:
        # Wait for the container to stabilize
        # WebDriverWait(driver, 20).until(
        #     EC.visibility_of_element_located((By.XPATH, table_container_xpath))
        # )
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, f"{table_container_xpath}//tbody/tr"))
        )

        try:

            # data_rows = WebDriverWait(driver, 10).until(
            # EC.p((By.XPATH, f"{table_container_xpath}//tbody/tr"))
            # )
            # data_rows = driver.find_elements(By.XPATH, f"{table_container_xpath}//tbody/tr")
            data_rows = driver.find_elements(By.XPATH, "//table[@id='eBRCTable']/tbody/tr")
            if not isinstance(data_rows, list):
                data_rows = [data_rows]
            

            print(f"Total rows found: {len(data_rows)}")
            driver.save_screenshot("ebrccontainer.png")
        except Exception as e:
            print(f"container not found : {e}")

        print(f"data row_extraction part: {data_rows}")
        print(f"Total rows found: {len(data_rows)}")
        if not data_rows:
            print("⚠️ No <tr> elements found in tbody. Assuming no records.")
            return ebrc_records

        if len(data_rows) == 1:
            try:
                data_rows[0].find_element(By.XPATH, ".//td[normalize-space()='No matching records found']")
                print("⚠️ eBRC table contains the 'No matching records found' message.")
                return ebrc_records
            except NoSuchElementException:
                pass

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
        raise TimeoutException(
            section="Extract Ebrc",
            user_message="The page couldn’t load fully.Please try again.",
            technical_details="Timeout waiting for ebrc table  "
        )

    except Exception as e:
        print(f"❌ Unhandled error during eBRC extraction: {e}")
    print("ebrc_records:",ebrc_records)
    return ebrc_records
    


def process_shipping_bills(driver, wait, date_range, all_dgft_records,api_client,api_sb_list):
    """Process shipping bills for a date range."""
    start_date_api = date_range["start_date"]
    end_date_api = date_range["end_date"]
    sb_list = api_sb_list
    try:
        start_date_portal = datetime.strptime(start_date_api, "%Y-%m-%d").strftime("%d/%m/%Y")
        end_date_portal = datetime.strptime(end_date_api, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError as e:
        print(f"❌ Date conversion failed for dates {start_date_api} to {end_date_api}: {e}")
        return
    print(f"start date: {start_date_portal}")
    print(f"end date: {end_date_portal}")
    start_date = start_date_portal
    end_date = end_date_portal
    # Fill date fields

    for idx, sb_no in enumerate(api_sb_list, 1):
        try:
            sbfield = wait.until(EC.visibility_of_element_located((By.XPATH, "//select[@id='txt_selectBill']")))
            sbfield.click()

            sb_dropdown_option = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//option[@id='shippingBill']"))
            )
            sb_dropdown_option.click()

            print("✅ Selected 'Shipping Bill' option.")

            driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", sbfield)
        except Exception as e:
            print(f"unable to fill shipping bill dropdown: {e}")
            continue
        try:
            message = f"⏳ Fetching eBRC data, (Sbno:{sb_no}) Range {idx}/{len(api_sb_list)}"
            show_loader_nonblocking(driver,message)
            sb_no_field= wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='billOfEntryNumebr']")))
            sb_no_field.clear()
            sb_no_field.send_keys(sb_no)

        except Exception as e:
            print(f"unable to fill sb field: {e}")
            continue
    
        try:

            from_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='fromDateOfSelectedBil']")))
            to_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='toDateOfSelectedBil']")))
            driver.execute_script("arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                                from_date, start_date)
            driver.execute_script("arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                                to_date, end_date)
        except Exception as e:
            print(f"❌ Error while filling date fields for {start_date_portal} to {end_date_portal}: {e}")
            try:
                reset_button = wait.until(EC.element_to_be_clickable((By.XPATH,"//button[@id='resetBtn']" )))
                driver.execute_script("arguments[0].click();", reset_button)
                break
            except Exception as e:
                print(f"unable to click Reset button") 
                break

        # Click search
        try:
            search_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@id='repSearchBtn']")))
            search_btn.click()
        
            try:
                WebDriverWait(driver, 15).until(EC.invisibility_of_element_located((By.ID, "statusbar")))
                WebDriverWait(driver, 15).until(
                    EC.invisibility_of_element_located((By.XPATH, "//div[@class='blockUI blockOverlay']")))
            except :
                print("⚠️ Warning: Loading elements did not disappear.")

        
        except Exception as e:
                print(f"❌ Timeout (30s): Results table did not appear after search. Assuming search failed.:{e}")
                try:
                    reset_button = wait.until(EC.element_to_be_clickable((By.XPATH,"//button[@id='resetBtn']" )))
                    driver.execute_script("arguments[0].click();", reset_button)
                    break
                except Exception as e:
                    print(f"unable to click Reset button") 
                    break

        table_xpath = "//table[@id='billRepositoryTable']"
        try:
            table_element = wait.until(EC.presence_of_element_located((By.XPATH, table_xpath)))
            print("Table is loaded!")
        except:
            try:
                reset_button = wait.until(EC.element_to_be_clickable((By.XPATH,"//button[@id='resetBtn']" )))
                driver.execute_script("arguments[0].click();", reset_button)
                break
            except Exception as e:
                print(f"unable to click Reset button") 
                break
        try:
            # Click SB link
            print('clicking on sb view brc', sb_no)
            view_ebrc_xpath = f"//a[@data-sbnumber='{sb_no}']"
            print("Checking for table loaded or not")
            # WebDriverWait(driver, 10).until(
            #      EC.staleness_of(driver.find_element(By.XPATH, "//table[@id='billRepositoryTable']"))
            #  )
            print("table loaded")

            view_ebrc_clicked = False
            try:
                view_ebrc_el= driver.find_element(By.XPATH, view_ebrc_xpath)
                    
                driver.execute_script("arguments[0].click();", view_ebrc_el)
                view_ebrc_clicked = True
                print(f"✔ View eBRC clicked for SB: {sb_no}")

            except Exception as e:
                view_ebrc_clicked = False
                print(f"❌ Unable to click View ebrc")
            if view_ebrc_clicked:
                # Extract table
                ebrc_records = extract_ebrc_details(driver, wait)
                all_dgft_records.extend(ebrc_records)
                print(f"📥 Extracted {len(ebrc_records)} records for SB: {sb_no}")

            try:
                reset_button = wait.until(EC.element_to_be_clickable((By.XPATH,"//button[@id='resetBtn']" )))
                driver.execute_script("arguments[0].click();", reset_button)
            except Exception as e:
                print(f"unable to click Reset button")

            
        except Exception as e:
            print(f"💥 Error processing SB {sb_no}: {e}")
            try:
                reset_button = wait.until(EC.element_to_be_clickable((By.XPATH,"//button[@id='resetBtn']" )))
                driver.execute_script("arguments[0].click();", reset_button)
            except Exception as e:
                print(f"unable to click Reset button")
                raise LoginException(
                    section="Reset button clicking",
                    user_message="The page couldn’t load fully.Please try again.",
                    technical_details="Timeout waiting for ebrc table  "
                )


def fetch_iec_number(driver, wait, current_handle=None, max_retries=3):
    """Fetch IEC Number from DGFT portal."""
    show_loader_nonblocking(driver,"Fetching IEC number.DO not click or close this window")
    for attempt in range(1, max_retries + 1):
        try:
              if attempt > 1:
                show_loader_nonblocking(driver,
                    f"Retrying to fetch IEC Number... Attempt {attempt}/{max_retries}. Please wait."
                )
                services_menu = wait.until(
                    EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']"))
                )
                services_menu.click()
                iec_submenu = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='IEC Profile Management']"))
                )
                iec_submenu.click()
                IEC_detail = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//div[@id='ContContent']//div[3]//div[1]//div[1]//a[1]")
                    )
                )
                IEC_detail.click()
                iec_number_xpath = "//label[normalize-space()='IEC Number']/following-sibling::p"
                iec_element = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, iec_number_xpath))
                )

                iec_number = iec_element.text.strip()
                if not iec_number:
                    raise ValueError("IEC field found but empty")
                 # SUCCESS MESSAGE
                show_loader_nonblocking(driver,"IEC Number fetched successfully.")
                return iec_number
        except Exception as e:
            print(f"⚠️ Failed to fetch IEC number (Attempt {attempt}): {e}")
            if attempt < max_retries:
                print("🔄 Refreshing page and retrying...")
                show_loader_nonblocking(driver,f"Refreshing page and retrying.. (Attempt {attempt + 1}/{max_retries}).please wait.")
                driver.refresh()
                time.sleep(3)
            else:
                print("❌ All attempts failed to fetch IEC number.")
                print("Current URL:", driver.current_url)
                return None


def submit_dgft_data(session_data, dgft_records_list, iec_number,api_client):
    """Submit the final extracted DGFT data to the backend API."""
    cleaned_records = []
    print("dgft_records_list:",dgft_records_list)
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
    print("cleaned_records:",cleaned_records)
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
    print("grouped_data:",grouped_data)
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
    print("final_payload:",final_payload)
    try:
        response = api_client.post(
            API_SUBMIT_DGFT,
            json=final_payload,
            timeout=15
        )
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
        # return 0
        raise NetworkException(
        section="DGFT Data Submission",
        user_message="Failed to submit DGFT data. Please check your internet connection or try again later.",
        technical_details=str(e)
    )


def main(data=None,api_client=None,ui_callback=None):
    """ Main DGFT automation logic."""
    driver = None
    def update_ui(message, level="info"):
        """Safely update UI if callback is provided"""
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    all_extracted_records = []
    def update_ui(message, level="info"):
        """Safely update UI if callback is provided"""
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    try:
        if data:
            print("✅ Received data from WebSocket trigger:")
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
        creds = fetch_credentials(session_data,api_client)
        if not creds:
            raise Exception("Failed to fetch credentials")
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
        # Disable image loading for faster performance
        # prefs = {
        #     "profile.managed_default_content_settings.images": 2,
        #     "profile.default_content_setting_values.images": 2
        # }
        # chrome_opts.add_experimental_option("prefs", prefs)


        
        # Suppress console logs
        chrome_opts.add_experimental_option('excludeSwitches', ['enable-logging'])
        
        print(f"🔧 Chrome profile directory: {user_data_dir}")

         
        # ============================================================
        # 4. INITIALIZE CHROME DRIVER
        # ============================================================
        # try:
        #     service = Service(ChromeDriverManager().install())
        #     driver = webdriver.Chrome(service=service, options=chrome_opts)
        #     # driver.set_network_conditions(
        #     #     offline=False,
        #     #     latency=800,                # 800 ms delay
        #     #     download_throughput=20 * 1024,   # 50 KB/s
        #     #     upload_throughput=10 * 1024      # 20 KB/s
        #     # )
        #     print("✅ Chrome driver initialized via webdriver_manager")
        # except Exception as e:
        #     print(f"⚠️ webdriver_manager failed: {e}, trying direct initialization...")
        #     try:
        #         driver = webdriver.Chrome(options=chrome_opts)
        #         # driver.set_network_conditions(
        #         #     offline=False,
        #         #     latency=800,                # 800 ms delay
        #         #     download_throughput=50 * 1024,   # 50 KB/s
        #         #     upload_throughput=20 * 1024      # 20 KB/s
        #         # )
        #         print("✅ Chrome driver initialized directly")
        #     except Exception as e2:
        #         print(f"❌ Direct initialization also failed: {e2}")
        #         raise Exception(f"Failed to initialize Chrome driver: {e2}")
        
        try:
            print("🔄 Initializing Chrome browser...")
            update_ui("🚀 Chrome is trying to open... Please wait", "warning")
            driver = webdriver.Chrome(options=chrome_opts)
            print("✅ Chrome browser initialized successfully")
            update_ui("✅ Chrome has opened successfully!", "success")
        except Exception as e:
            print(f"❌ Failed to initialize Chrome browser: {e}")
            print("💡 Tip: ChromeDriver should be installed automatically on app startup")
            raise NetworkException(
                section="WebDriver Initialization",
                user_message="Failed to start the browser. Please ensure Chrome is installed and try again.",
                technical_details=f"Chrome initialization error: {str(e)}"
            )

        # driver.implicitly_wait(10)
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
            # raise Exception(f"Failed to navigate to {govt_website_url} after {MAX_NAV_RETRIES} attempts")
            raise ElementNotFoundException(
                section=" website site loading",
                user_message="Network seems slow. Please try again later",
                technical_details="failed to load website home page"
            )
        update_ui("✅ DGFT website loaded successfully!", "success") 
        if dgft_login(driver, wait, creds):
            hide_loader(driver)
            print("✅ Successfully logged into DGFT")
            iec_number = fetch_iec_number(driver, wait)
            if iec_number:
                print(f"✅ IEC Number fetched successfully: {iec_number}")
            else:
                print("⚠️ IEC Number could not be fetched. Will continue without it.")
                iec_number = None
            date_range, api_sb_list = fetch_sb_details(session_data,api_client)
            if (
                not api_sb_list 
            ):
                raise Exception("Failed to fetch valid SB details (sb_no_list) from API")
            
            PAGE_LOAD_TIMEOUT = 30 
            PAGE_ELEMENT_TIMEOUT = 30 
            MAX_RETRIES = 3
            loader_shown= False

            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    if attempt>1:
                        if not loader_shown:
                            show_loader_nonblocking(driver,"⏳Network seems slow. Refreshing page and retrying...")
                            loader_shown=True
                        else:
                            show_loader_nonblocking(driver, f"⏳Retrying...Please wait. (Attempt {attempt}/{MAX_RETRIES})")

                    WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
                        lambda d: d.execute_script('return document.readyState') == 'complete',
                        message="Page did not reach 'complete' state within the timeout."
                    )
                    wait_element = WebDriverWait(driver, PAGE_ELEMENT_TIMEOUT)
                    
                    services_menu = wait_element.until(
                        EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']"))
                    )
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", services_menu)
                    print("service menu clicked")
                    ActionChains(driver).move_to_element(services_menu).perform()
                    services_menu.click()
                    if loader_shown:
                        hide_loader(driver)
                    
                    break

                except (TimeoutException, NoSuchElementException)as e:
                    if attempt < MAX_RETRIES:
                        driver.refresh()
                        time.sleep(1)
                    else:
                        if loader_shown:
                            hide_loader(driver)
                 
            # Show final, failure-specific message
                        show_loader_nonblocking(driver, "❌ Element not found after multiple retries. System seems busy.")
                        time.sleep(1)
                            
                            # Now hide the final loader and raise the exception
                        hide_loader(driver)
                            
                        raise ElementNotFoundException(
                                section="Services_Menu_Click",
                                user_message="The page failed to load fully.Please try again later.",
                                technical_details=f"Failed to locate or click Services menu after {MAX_RETRIES} attempts. Last Error: {type(e).__name__}"
                        )
                    
            # View/ cancel ebrc with Retry logic
            try:
                wait_element = WebDriverWait(driver, PAGE_ELEMENT_TIMEOUT)
                ebrc_option = wait_element.until(EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='eBRC']")))
                ebrc_option.click()
                time.sleep(1)

                view_cancel = wait_element.until(
                    EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='View / Cancel eBRC']"))
                )
                view_cancel.click()
                time.sleep(1)
                
            except Exception as e:
                print(f"⚠️ First attempt failed to click View eBRC option: {e}")
                
                max_retries = 2
                retry_count = 0
                view_ebrc_success = False
                
                while retry_count < max_retries:
                    retry_count += 1
                    
                    # Show loader during retry
                    message = f"🔄 Network seems slow. Retrying.. Please wait... (Attempt {retry_count}/{max_retries})"
                    show_loader_nonblocking(driver, message)
                    
                    try:

                        view_cancel = wait_element.until(
                            EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='View / Cancel eBRC']"))
                        )
                        view_cancel.click()
                        time.sleep(1)
                        
                        # Success - hide loader
                        hide_loader(driver)
                        view_ebrc_success = True
                        print(f"✅ View eBRC option clicked successfully on retry attempt {retry_count}")
                        break
                        
                    except Exception as retry_error:
                        print(f"⚠️ Retry attempt {retry_count} failed: {retry_error}")
                        time.sleep(1)
                
                # If all retries failed
                if not view_ebrc_success:
                    message = "❌ The page failed to load fully. Please try again later."
                    show_loader_nonblocking(driver, message)
                    time.sleep(2)  # Show error message briefly
                    hide_loader(driver)
                    
                    raise ElementNotFoundException(
                        section="View ebrc option",
                        user_message="The page couldn't load fully. Please try again later.",
                        technical_details=f"Failed to click View ebrc option after {max_retries} retries"
                    )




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
                    raise ElementNotFoundException(
                        section="Fields on ebrc table fetching page",
                        user_message="Network seems slow. Please try again later..",
                        technical_details="Timeout waiting for element #dataTable after 30 seconds"
                    )

                    time.sleep(2)

            if not success:
                raise Exception("❌ Failed to select Shipping Bill and load date fields after multiple retries.")
            print("Checking if loader already exists in DOM before showing it...")
            print(driver.execute_script("return !!document.getElementById('prefaceLoader');"))
            show_loader_nonblocking(driver, "⏳ Fetching eBRC data... Please do not click or close this window.")
            time.sleep(1.2)
            # hide_loader(driver)
            # time.sleep(1)
            try:
                # message=f"⏳ Fetching eBRC data({sb_no}Range {len(api_sb_list)})"
                # show_loader_nonblocking(driver,message)
                # time.sleep(0.3)
                print(f" ⏳ PROCESSING DATE RANGE {len(api_sb_list)}")
                driver.execute_script("""
                    const loader = document.getElementById('prefaceLoader');
                    if (loader) loader.style.pointerEvents = 'none';
                        """) 
                process_shipping_bills(driver, wait, date_range, all_extracted_records,api_client,api_sb_list)
                hide_loader(driver)
                WebDriverWait(driver, 5).until_not(
                    lambda d: d.execute_script(
                        "return document.getElementById('prefaceLoader') && "
                
                        "window.getComputedStyle(document.getElementById('prefaceLoader')).display !== 'none'"
                    )
                )
            except Exception as e:
                print(str(e))
            time.sleep(0.5)
            hide_loader(driver)
            time.sleep(0.5)
            print(f"\n{'='*60}")
            print(f"  DATA EXTRACTION COMPLETE")
            print(f"{'='*60}")
            print(f"Total Records Extracted: {len(all_extracted_records)}")
            print(f"{'='*60}")
            hide_loader(driver)
            time.sleep(1)
            if all_extracted_records:
                show_loader_safe(driver, "✅ eBRC data fetched successfully.")
                print("all_extracted_records:",all_extracted_records)
                show_loader_safe(driver,"Submitting eBRC data to Preface portal")
                submit_dgft_data(session_data, all_extracted_records, iec_number,api_client)
                hide_loader(driver)
                show_loader_safe(driver, "✅ DGFT automation completed successfully")
                time.sleep(3)
                hide_loader(driver)
                print("✅ Data submission complete!")
            else:
                hide_loader(driver)
                show_loader_safe(driver, "⚠️ No eBRC records found. Process completed.")
                time.sleep(3)
                hide_loader(driver)
                error_message = "⚠️ No eBRC records find in DGFT."
                print(f"\n{error_message}")
                print("Possible reasons:")
                print("  • No matching records in the date range")
                print("  • Shipping bills not found")
                print("  • Network/website issues")
                # Update UI with the warning
                update_ui(error_message, "warning")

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


def run_third_ebrc_automation(data=None,ui_callback=None):
    print("  🚀 THIRD DGFT AUTOMATION - STARTING")
    api_client = get_api_client()
    main(data, api_client, ui_callback)
    print("  ✅ THIRD DGFT AUTOMATION - COMPLETED")


if __name__ == "__main__":
    run_third_ebrc_automation()