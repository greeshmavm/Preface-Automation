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
import base64
import os
import threading
import sys
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
import tkinter as tk

API_SESSION_DATA = "api/v1/ebrc/automation/session/data"
API_EBRC_CERT_LIST = "api/v1/ebrc/certificate/generation/list"
API_EBRC_UPLOAD_CONFIRM = "api/v1/ebrc/certificate/upload/confirm"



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

def fetch_ebrc_certificate_list(session_data, api_client):
    payload = {
        "session_id": session_data["session_id"],
        "process_type": "EBRC_CERTIFICATE"
    }

    try:
        response = api_client.post(
            API_EBRC_CERT_LIST,
            json=payload,
            timeout=10
        )
        response.raise_for_status()
        data = response.json()

        if data.get("type") != "success":
            raise Exception(data.get("message", "Unknown API error"))

        cert_list = data["data"].get("CERTIFICATE_LIST", [])
        print(f"📥 eBRC Certificate records fetched: {len(cert_list)}")

        return cert_list

    except Exception as e:
        raise NetworkException(
            section="eBRC Certificate API",
            user_message="Unable to fetch eBRC certificate details.",
            technical_details=str(e)
        )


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

def wait_and_rename(download_dir, sb_no, brc_no):
    timeout = 30
    for _ in range(timeout):
        files = [f for f in os.listdir(download_dir) if f.endswith(".pdf")]
        if files:
            original_file = os.path.join(download_dir, files[0])
            new_name = f"{sb_no}_BRC_{brc_no}.pdf"
            new_path = os.path.join(download_dir, new_name)
            os.rename(original_file, new_path)
            print("✔ File renamed:", new_name)
            return new_path
        time.sleep(1)

    # raise Exception("Download did not complete.")
    
    raise NetworkException(
        section="Download ebrc_pdf",
        user_message="Unable to download ebrc certificate. Plaese try again later.",
        technical_details="Download did not complete"
    )



def Download_eBRC(driver, wait, ebrc_certificates, session_data, api_client,main_window_handle=None,existing_windows=None,update_ui=None):
    upload_success = False            
    upload_results = []
    MAX_RETRY=3
    navigation_success = False
    nav_error= None
    show_loader_nonblocking(driver,"🔄 Opening View / Cancel eBRC section...")
    for attempt in range(1, MAX_RETRY + 1):

        try:
            show_loader_nonblocking(
                driver,
                f"🔄 Navigating to View / Cancel eBRC section (Attempt {attempt}/{MAX_RETRY})"
            )
            # Navigation steps...
            services_menu = wait.until(
                EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']")))
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", services_menu)
            ActionChains(driver).move_to_element(services_menu).perform()
            services_menu.click()
            time.sleep(2)

            ebrc_option = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='eBRC']")))
            ebrc_option.click()
            time.sleep(1)

            view_cancel = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='View / Cancel eBRC']")))
            view_cancel.click()
            time.sleep(1)
            print("✅ Opened View/Cancel eBRC section.")
            navigation_success = True
            show_loader_nonblocking(
            driver,
            "✅ View / Cancel eBRC section opened successfully"
            )
            break


        except Exception as e:
            nav_error=e
            print(f"[ERROR] Failed to open eBRC section: {e}")
            show_loader_nonblocking(driver,f"⚠ Navigation failed.<br> ..Please wait. ({attempt}/{MAX_RETRY}")
            if attempt < MAX_RETRY:
                show_loader_nonblocking(
                    driver,
                    f"⚠ Navigation failed (Attempt {attempt}/{MAX_RETRY})<br>Retrying..."
                )
                time.sleep(2)
            else:
                show_loader_nonblocking(
                    driver,
                    "❌ Unable to open View / Cancel eBRC section.<br> Please try agin later."
                )

    if not navigation_success:
        hide_loader(driver)
        show_loader_nonblocking(driver,"The page is taking longer than usual to load.<br> Please try again later")
        raise ElementNotFoundException(
        section="View/cancel option clicking",
        user_message="The page is taking longer than usual to load.<br> Please try again later.",
        technical_details="Unable to click on element"
    )


    # ------------------------------------------------------------------
    # SHIPPING BILL SELECTION WITH RETRY FOR DATE FIELDS ---
    # ------------------------------------------------------------------
    
    

    for cert in ebrc_certificates:

        selected_brc = cert["brc_no"]
        start_date = cert["start_date"]
        end_date = cert["end_date"]

        print(f"\n🔄 Processing eBRC: {selected_brc} ({start_date} → {end_date})")

        max_retries = 3
        date_fields_ready= False

        show_loader_nonblocking(driver, "🔄 Preparing page for downloading ebrc...")
        for attempt in range(max_retries):
            print(f"🔄 Attempting to select 'Ebrc' option (Attempt {attempt + 1}/{max_retries})...")
            show_loader_nonblocking(
            driver,
            f"🔄 Selecting Bank Realisation(eBRC) option.(Attempt {attempt+1}/{max_retries})"
            )

            try:
                # 1. Wait for the SELECT element (dropdown)
                sbfield = wait.until(EC.visibility_of_element_located((By.XPATH, "//select[@id='txt_selectBill']")))
                # sbfield.click()
                driver.execute_script("""
                arguments[0].value = 'bankRealisation';
                arguments[0].dispatchEvent(new Event('change'));
                """, sbfield)

                # 2. Wait for the option and click it
                sb_dropdown_option = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//option[@id='bankRealisation']")))
                sb_dropdown_option.click()

                wait.until(
                EC.visibility_of_element_located((By.ID, "fromDateOfSelectedBil"))
                )
                wait.until(
                    EC.visibility_of_element_located((By.ID, "toDateOfSelectedBil"))
                )
                show_loader_nonblocking(driver, "✅ Date fields loaded successfully")
                hide_loader(driver)
                print("✅ Date fields are now visible")
                date_fields_ready = True
                break
            except Exception as e:
                print(f"failed to load date fields (Attempt {attempt + 1}/{max_retries}):{e}")
                show_loader_nonblocking(
                    driver,
                    f"⚠ Date fields not loaded. Retrying ({attempt}/{max_retries})..."
                )
        if not date_fields_ready:
            print("❌ Failed to load date fields after multiple attempts")
            show_loader_nonblocking(driver,"The page is taking longer than usual to load.<br> Please try agin later."
                                        )
            hide_loader(driver)
            raise ElementNotFoundException(
                section="eBRC Search - Date Fields",
                user_message="The page is taking longer than usual to load. Please try again later.",
                technical_details="fromDateOfSelectedBil / toDateOfSelectedBil not visible after retries"
            )
            return False

        
        time.sleep(1)
        MAX_RETRY = 3
        Failure = None
        
        show_loader_nonblocking(
            driver,
            f"🔄 Preparing to search eBRC details<br>Maximum retries: {MAX_RETRY}"
        )
        for attempt in range(1, MAX_RETRY + 1):

            try:
                show_loader_nonblocking(
                driver,
                f"🔄 Searching eBRC details (Attempt {attempt}/{MAX_RETRY})<br>"
                f"BRC: {selected_brc}"
                )
                BRC_no_field= wait.until(EC.presence_of_element_located((By.XPATH, "//input[@id='billOfEntryNumebr']")))
                BRC_no_field.clear()
                BRC_no_field.send_keys(selected_brc)

                # 1. FILL DATE FIELDS
           
                from_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='fromDateOfSelectedBil']")))
                to_date = wait.until(EC.element_to_be_clickable((By.XPATH, "//input[@id='toDateOfSelectedBil']")))

                driver.execute_script(
                    "arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                    from_date, start_date
                )

                driver.execute_script(
                    "arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                    to_date, end_date
                )

                print(f"📅 Date range set: {start_date} | {end_date}")
                show_loader_nonblocking(driver, "✅ eBRC search inputs filled  successfully")
                break

            except Exception as e:
                Failure=e
                print(f"❌ Error while filling date fields for {start_date}: {e}")
                if attempt < MAX_RETRY:
                    show_loader_nonblocking(
                        driver,
                        f"⚠ Failed to fill details (Attempt {attempt}/{MAX_RETRY})<br>"
                        "Retrying..."
                    )
                    
                else:
                    show_loader_nonblocking(
                        driver,
                        "❌ Failed to fill eBRC search inputs after all retries"
                    )
        else:
            raise ElementNotFoundException(
                section="eBRC Search - Input Fields",
                user_message="The page couldn’t load fully. Please try again later.",
                technical_details=str(Failure)
            )

        MAX_SEARCH_RETRY = 3
        search_click_error = None

        show_loader_nonblocking(
            driver,
            f"🔎 Preparing to click Search button<br>"
            f"Maximum retries: {MAX_SEARCH_RETRY}"
        )
        for attempt in range(1, MAX_SEARCH_RETRY + 1):
            try:
                show_loader_nonblocking(
                    driver,
                    f"🔎 Clicking Search button (Attempt {attempt}/{MAX_SEARCH_RETRY})"
                )
                search_btn = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//button[@id='repSearchBtn']"))
                )
                driver.execute_script("arguments[0].click();", search_btn)
                print("🔎 Clicked Search")
                show_loader_nonblocking(
                    driver,
                    "✅ Search button clicked successfully"
                )
                # ⏳ wait briefly for table to refresh
                time.sleep(2)
                break
            except Exception as e:
                search_click_error = e
                print(f"⚠ Search click failed (Attempt {attempt}): {e}")

                if attempt < MAX_SEARCH_RETRY:
                    show_loader_nonblocking(
                        driver,
                        f"⚠ Search click failed (Attempt {attempt}/{MAX_SEARCH_RETRY})<br>"
                        "Retrying Search button..."
                    )
                    time.sleep(2)
                else:
                    show_loader_nonblocking(
                        driver,
                        "❌ Unable to click Search button after all retries"
                    )

        else:
            raise ElementNotFoundException(
                section="eBRC Search - Search Button",
                user_message="The page couldn’t load fully. Please try again later.",
                technical_details=str(search_click_error)
            )
           

        # 🔍 Check for "No data available in table"
        try:
            no_data_cell = driver.find_element(
                By.XPATH, "//td[contains(@class,'dataTables_empty')]"
            )

            if no_data_cell.is_displayed():
                msg = f"❌ No eBRC found for {selected_brc} ({start_date} → {end_date})"
                print(msg)

                # 🔔 Show loader message to user
                show_loader_nonblocking(driver, msg)
                time.sleep(2)
                hide_loader(driver)
                update_ui(f"❌ No eBRC found for {selected_brc} ({start_date} → {end_date})")

                continue

                # 🚫 Skip this BRC and move to next
                break   # exits retry loop for this BRC

        except NoSuchElementException:
            # ✅ Table has data → continue normal flow
            pass

        ebrc_table= wait.until(EC.presence_of_element_located((By.XPATH,"//table[@id='eBRCTable']")))
        brc_no_intable = f"//table[@id='eBRCTable']//tbody//tr//td[1]//a[contains(text(), '{selected_brc}')]"
        brc_no_intable = f"//table[@id='eBRCTable']//tbody//tr//td[1]//a[contains(text(), '{selected_brc}')]"

        # Extract SB Number (3rd column)
        try:
            sb_no_xpath = "//table[@id='eBRCTable']//tbody//tr[1]//td[3]"
            sb_no_element = wait.until(EC.presence_of_element_located((By.XPATH, sb_no_xpath)))
            sb_no = sb_no_element.text.strip()
            print("📌 Extracted Shipping Bill No:", sb_no)
        except:
            print("❌ SB No not found!")
            sb_no = "UNKNOWN_SB"

        # try:
        #     brc_link = wait.until(EC.element_to_be_clickable((By.XPATH, brc_no_intable)))
        #     driver.execute_script("arguments[0].click();", brc_link)
        #     print("✅ Clicked BRC:", selected_brc)

        # except Exception as e:
        #     print("❌ BRC not found:", selected_brc, "| Error:", e)
        MAX_RETRY=3
        RETRY_DELAY = 2
        show_loader_nonblocking(driver, "⏳ Searching for eBRC...")
        ebrc_found=False
        for attempt in range(1, MAX_RETRY + 1):
            try:
                show_loader_nonblocking(
                    driver,
                    f"🔄 Attempt {attempt}/{MAX_RETRY}: locating eBRC..."
                )

                brc_link = wait.until(
                    EC.element_to_be_clickable((By.XPATH, brc_no_intable))
                )
                driver.execute_script("arguments[0].click();", brc_link)
                show_loader_nonblocking(driver, "✅ eBRC clicked successfully")
                time.sleep(1)
                hide_loader(driver)
                ebrc_found= True
                break
            except TimeoutException:
                if attempt < MAX_RETRY:
                    show_loader_nonblocking(
                        driver,
                        f"⚠️ eBRC link not found. Retrying ({attempt}/{MAX_RETRY})..."
                    )
                    time.sleep(RETRY_DELAY)
                else:
                    # FINAL FAILURE
                    show_loader_nonblocking(
                        driver,
                        "❌ No eBRC present for this date range"
                    )
                    time.sleep(2)
                    hide_loader(driver)
            except Exception as e:
                show_loader_nonblocking(
                    driver,
                    "❌ Unable to find ebrc download link."
                )
                time.sleep(2)
                hide_loader(driver)
                print("Error:", e)
                break  # exit retry loop

        if not ebrc_found:
            print(f"➡️ Continuing to next date range: {start_date} → {end_date}")
            continue  # next date range

        # ✅ eBRC FOUND → continue normal flow here
        print(f"🎯 eBRC processed for {start_date} → {end_date}")

        MAX_RETRIES = 3
        RETRY_DELAY = 2

        # loader before first attempt
        show_loader_nonblocking(driver, "⏳ Preparing to click Print button...")

        existing_windows = driver.window_handles.copy()
        print_success = False

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                show_loader_nonblocking(
                    driver,
                    f"🔄  Clicking Print button:Attempt {attempt}/{MAX_RETRIES}."
                )

                print_button = wait.until(
                    EC.presence_of_element_located((By.XPATH, "//button[@id='printBtn']"))
                )

                driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});",
                    print_button
                )
                driver.execute_script("arguments[0].click();", print_button)

                # wait UNTIL new window opens (event-based, not fixed time)
                WebDriverWait(driver, 10).until(
                    EC.new_window_is_opened(existing_windows)
                )

                show_loader_nonblocking(
                    driver,
                    "✅ Print window opened successfully"
                )
                time.sleep(1)

                hide_loader(driver)
                print_success = True
                break

            except TimeoutException:
                if attempt < MAX_RETRIES:
                    show_loader_nonblocking(
                        driver,
                        f"⚠️ Print window not opened. Retrying ({attempt}/{MAX_RETRIES})..."
                    )
                    time.sleep(RETRY_DELAY)
                else:
                    show_loader_nonblocking(
                        driver,
                        "❌ Print window did not open"
                    )
                    time.sleep(2)
                    hide_loader(driver)

            except Exception as e:
                show_loader_nonblocking(
                    driver,
                    "❌ Unable to click Print button.<br>The page is taking longer than usual to load."
                )
                time.sleep(2)
                hide_loader(driver)
                print(f"Print button error: {e}")
                break  # non-fatal, exit retry loop

        if not print_success:
            print("➡️ Continuing flow without print window")
            continue


        # Find the new window handle that isn't the main one
        new_window_handle = None
        for handle in driver.window_handles:
            if handle != main_window_handle:
                new_window_handle = handle
                break

        if new_window_handle:
            driver.switch_to.window(new_window_handle)
            print(f"New tab detected. Switched focus to: {driver.current_url}")

            # Verify it is a blob URL just in case
            if "blob:" not in driver.current_url:
                print("⚠️ Warning: Expected a blob URL but got something else.")
            pdf_blob_url = driver.current_url

            if not pdf_blob_url.startswith("blob:"):
                print("❌ Current tab is not a blob URL")
                return False
            print("📌 Extracted actual PDF blob URL:", pdf_blob_url)

            # --- JAVASCRIPT DOWNLOAD ---
            get_blob_js = """
                var uri = arguments[0];
                var callback = arguments[1];
                var xhr = new XMLHttpRequest();
                xhr.responseType = 'blob';
                xhr.onload = function() {
                    var reader = new FileReader();
                    reader.onloadend = function() { callback(reader.result); };
                    reader.readAsDataURL(xhr.response);
                };
                xhr.open('GET', uri, true);
                xhr.send();
            """

            base64_data_url = driver.execute_async_script(get_blob_js, pdf_blob_url)
            base64_content = base64_data_url.split(",")[1]

            file_bytes = base64.b64decode(base64_content)

            # --- SAVE AS SB NO ---
            download_dir = os.path.join(os.path.expanduser("~"), "Downloads")
            safe_sb = sb_no.replace("/", "_")
            file_path = os.path.join(download_dir, f"{safe_sb}.pdf")

            with open(file_path, "wb") as f:
                f.write(file_bytes)

            print(f"🎉 SUCCESS: Saved file as {safe_sb}.pdf")
            # ===============================
            # ⬆️ UPLOAD PDF TO S3
            # ===============================
            upload_success = upload_pdf_to_s3(
                presigned_url=cert["presigned_url"],
                presigned_fields=cert["presigned_fields"],
                file_path=file_path
            )

            upload_results.append({
                "brc_number": selected_brc,
                "file_upload": upload_success
            })

            # # =========================================
            # # 📤 CALL UPLOAD CONFIRMATION API (PER eBRC)
            # # =========================================
            # if upload_success:
            #     confirm_payload = {
            #         "session_id": session_data["session_id"],
            #         "process_type": "CERTIFICATE_GENERATION",
            #         "upload_results": [
            #             {
            #                 "brc_number": selected_brc,
            #                 "file_upload": upload_success
            #             }
            #         ]
            #     }
            #     print("📤 CONFIRM API URL:", API_EBRC_UPLOAD_CONFIRM)
            #     print("📤 CONFIRM PAYLOAD:")
            #     print(json.dumps(confirm_payload, indent=2))
            #     try:
            #         response = api_client.post(
            #             API_EBRC_UPLOAD_CONFIRM,
            #             json=confirm_payload,
            #             timeout=10
            #         )
            
                   
            #         print("📥 Confirm API Status:", response.status_code)
            #         print(f"Upload pdf response",response)
            #         print("📥 CONFIRM RESPONSE:", response.json())
            #         if response.status_code in (200, 201):
            #             print(f"✅ Confirmed upload for BRC: {selected_brc}")
            #         else:
            #             print(f"❌ Confirmation failed for BRC: {selected_brc}")

            #     except Exception as e:
            #         print(f"❌ Upload confirmation failed for BRC {selected_brc}: {e}")
            # else:
            #     print(f"⚠ Skipping confirmation for {selected_brc} due to upload failure")   


            # --- Cleanup: Close the PDF tab and switch back ---
            driver.close()
            driver.switch_to.window(main_window_handle)
            print("Closed PDF tab and switched back to main window.")
            continue
            # break

        else:
            print("❌ Error: New tab handle not found after clicking print.")
            return False
    # =========================================
    # 📤 CALL UPLOAD CONFIRMATION API (PER eBRC)
    # =========================================
    if upload_success:
        confirm_payload = {
            "session_id": session_data["session_id"],
            "process_type": session_data["process_type"],
            "upload_results": [
                {
                    "brc_number": selected_brc,
                    "file_upload": upload_success
                }
            ]
        }
        print("📤 CONFIRM API URL:", API_EBRC_UPLOAD_CONFIRM)
        print("📤 CONFIRM PAYLOAD:")
        print(json.dumps(confirm_payload, indent=2))
        try:
            response = api_client.post(
                API_EBRC_UPLOAD_CONFIRM,
                json=confirm_payload,
                timeout=10
            )
    
            
            print("📥 Confirm API Status:", response.status_code)
            print(f"Upload pdf response",response)
            print("📥 CONFIRM RESPONSE:", response.json())
            if response.status_code in (200, 201):
                print(f"✅ Confirmed upload for BRC: {selected_brc}")
            else:
                print(f"❌ Confirmation failed for BRC: {selected_brc}")

        except Exception as e:
            print(f"❌ Upload confirmation failed for BRC {selected_brc}: {e}")
    else:
        print(f"⚠ Skipping confirmation for {selected_brc} due to upload failure")   
        
            
    # print("\n✅ All eBRC processing completed")
    # return True

def upload_pdf_to_s3(presigned_url, presigned_fields, file_path):
    """
    Upload PDF to S3 using presigned POST URL.
    Returns True if upload success, else False.
    """
    try:
        with open(file_path, "rb") as f:
            files = {
                "file": (os.path.basename(file_path), f, "application/pdf")
            }

            response = requests.post(
                presigned_url,
                data=presigned_fields,
                files=files,
                timeout=30
            )

        print(f"Upload pdf to s3:",response)

        if response.status_code in (200, 204):
            print("✅ PDF uploaded to S3 successfully")
            return True
        else:
            print("❌ S3 upload failed:", response.status_code, response.text)
            return False

    except Exception as e:
        print("❌ Exception during S3 upload:", e)
        # raise NetworkException(
        #     section="S3 Upload",
        #     user_message="Unable to upload eBRC certificate. Please try again later.",
        #     technical_details=str(e)
        # )
        return False



def main(data=None,api_client=None,ui_callback=None,main_window_handle=None,existing_windows=None,):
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
             # 🔽 NEW: Fetch eBRC details from API
            ebrc_certificates = fetch_ebrc_certificate_list(
                session_data=session_data,
                api_client=api_client
            )

            if not ebrc_certificates:
                raise Exception("No eBRC certificates available for download")
                    
            
            update_ui("✅ Successfully logged into DGFT!", "success") 
        else:
            print("❌ DGFT login failed or captcha not completed.")
            update_ui("✅ DGFT login failed!", "success") 
            raise Exception("DGFT login failed")
        # ===============================
        # 📥 DOWNLOAD eBRC
        # ===============================
        update_ui("📥 Starting eBRC download...", "info")

        main_window_handle = driver.current_window_handle

        download_success = Download_eBRC(
            driver=driver,
            wait=wait,
            ebrc_certificates=ebrc_certificates,
            session_data=session_data,
            api_client=api_client,
            main_window_handle=main_window_handle,
            existing_windows=existing_windows,update_ui=update_ui
        )

        if download_success:
            update_ui("🎉 eBRC downloaded successfully!", "success")
        else:
            update_ui("❌ eBRC download failed.", "error")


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