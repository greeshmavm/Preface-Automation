"""Fifth DGFT Automation"""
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
import threading
import sys
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select
import tkinter as tk
# paste modal
submitted_value = None
modal_open = False
# when ebrc paste modal cancelled
modal_cancelled = False
tk_root = None
pause_flag = False
shutdown_flag =False


def wait_if_paused():
    global pause_flag
    while pause_flag:
        if tk_root is None or not tk_root.winfo_exists():
            pause_flag = False
            break
        time.sleep(0.1)

# def trace_calls(frame, event, arg):
#     wait_if_paused()
#     return trace_calls

# def start_global_trace():
#     sys.settrace(trace_calls)
def close_control_window():
    global tk_root
    try:
        if tk_root and tk_root.winfo_exists():
            if tk_root.tk.call("info", "commands"):
                tk_root.after(0, tk_root.destroy)
                # tk_root.quit()   # ✅ SAFE
                print("🧹 Automation Control window closed")
    except Exception as e:
        print(f"⚠️ Failed to close control window: {e}")
def browser_watchdog(driver):
    """
    Monitors browser state.
    If browser is manually closed, shuts down control window & exits safely.
    """
    global pause_flag,shutdown_flag
    while True:
        time.sleep(1)
        if shutdown_flag:
            break
        try:
            # This fails immediately if browser is closed
            _ = driver.current_url
        except Exception:
            print("🛑 Browser closed manually — shutting down automation UI")
            shutdown_flag=True
            pause_flag = False
            close_control_window()
            break




def control_window():
    global pause_flag,tk_root
    if tk_root and tk_root.winfo_exists():
        return
    root = tk.Tk()
    tk_root = root
    root.title("Automation Control")
    root.geometry("250x150")
    root.attributes("-topmost", True)

    status_label = tk.Label(root, text="Status: Running", fg="green", font=("Arial", 12))
    status_label.pack(pady=10)

    def pause_action():
        global pause_flag
        pause_flag = True
        status_label.config(text="Status: Paused", fg="red")
        print("⏸ Automation Paused")

    def resume_action():
        global pause_flag
        pause_flag = False
        status_label.config(text="Status: Running", fg="green")
        print("▶ Automation Resumed")
     # ✅ Closing automation controlling modal
    def on_close():
        global pause_flag
        pause_flag = False
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)

    tk.Button(root, text="Pause", width=20, command=pause_action).pack(pady=5)
    tk.Button(root, text="Resume", width=20, command=resume_action).pack(pady=5)

    root.mainloop()

def show_input_modal(title="PASTE eBRC NUmber", label_text="Paste eBRC No here"):
    global submitted_value, modal_open, modal_submitted

    if modal_open:
        return

    modal_open = True
    modal_submitted = False
    submitted_value = None

    def submit_action():
        global submitted_value, modal_open, modal_submitted
        value = entry.get().strip()
        if not value:
            error_label.config(text="❌ eBRC Number Required", fg="red")
            return
        submitted_value = value
        modal_cancelled= False
        modal_submitted = True
        modal_open = False
        modal.destroy()

    def on_close():
        global modal_open, modal_submitted
        modal_cancelled=True   # ✅ USER CANCELLED
        modal_submitted = True
        modal_open = False
        modal.destroy()

    modal = tk.Toplevel()
    modal.title(title)
    modal.geometry("400x220")
    modal.attributes("-topmost", True)
    modal.protocol("WM_DELETE_WINDOW", on_close)

    tk.Label(modal, text=label_text, font=("Arial", 11)).pack(pady=10)
    entry = tk.Entry(modal, width=45, font=("Arial", 10))
    entry.pack(pady=5)

    error_label = tk.Label(modal, text="")
    error_label.pack()

    tk.Button(modal, text="Submit", width=15, command=submit_action).pack(pady=10)



def interruptible_sleep(duration):
    """
    Blocks execution for the specified duration but checks the pause_flag
    every 0.1 seconds, allowing the user to pause the automation during the sleep.
    """
    start_time = time.time()
    while time.time() - start_time < duration:
        wait_if_paused() # Check the global pause flag
        time.sleep(0.1) # Sleep for a very short, interruptible interval



# API_SESSION_BRC = "api/v1/ebrc/irm/sb/match/list"
API_SESSION_DATA = "api/v1/ebrc/automation/session/data"

API_FETCH_SB_IRM = "api/v1/ebrc/irm/sb/match/list"
API_UPDATE_BRC = "api/v1/ebrc/irm/sb/match/update-brc"


def fetch_credentials(session_data,api_client):
    if shutdown_flag:
        print("⚠ Automation stopped — skipping API call")
        return None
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
    
def fetch_sb_irm_list(api_client, session_id):
    """
    Fetch SB + IRM data for processing
    """
    if shutdown_flag:
        print("⚠ Automation stopped — skipping API call")
        return None
    payload = {
        "session_id": session_id,
        "process_type": "IRM_SB_MATCH"
    }

    print("📤 MATCH LIST API PAYLOAD:", payload)
    
    try:
        # ✅ 1. Make API call FIRST
        resp = api_client.post(
            API_FETCH_SB_IRM,
            json=payload,
            timeout=15
        )
        
        print("📥 MATCH LIST API STATUS:", resp.status_code)
        # print("📥 MATCH LIST RAW RESPONSE:", resp.text)
        print(f"response irm list:",resp)

        # ✅ 3. Raise HTTP errors (4xx / 5xx)
        resp.raise_for_status()

        # ✅ 4. Parse JSON
        data = resp.json()
        print("📥 MATCH LIST API PARSED RESPONSE:", data)

        # ✅ 5. Validate response structure
        if data.get("type") != "success":
            raise Exception(data.get("message", "Unknown API failure"))

        irm_list = data.get("data", {}).get("IRM_LIST", [])

        if not irm_list:
            print("⚠️ MATCH LIST API returned empty IRM_LIST")

        return irm_list

    except requests.exceptions.RequestException as e:
        print("❌ MATCH LIST API network error:", str(e))
        raise NetworkException(
            section="SB-IRM Match List API",
            user_message="Unable to fetch SB/IRM list from server.",
            technical_details=str(e)
        )

    except ValueError as e:
        print("❌ MATCH LIST API invalid JSON:", str(e))
        raise Exception("Invalid JSON received from SB/IRM API")

    except Exception as e:
        print("❌ MATCH LIST API logical error:", str(e))
        raise

def submit_ebrc_number(
    api_client,
    session_id,

    process_type,
    sb_no,
    ebrc_no,
    irm_list
):
    """
    Final submission after DGFT success
    """
    if shutdown_flag:
        print("⚠ Automation stopped — skipping API call")
        return None
    payload = {
        "session_id": session_id,
        "process_type":process_type,
        "sb_no": sb_no,
        "brc_number": ebrc_no,
        # "irms": irm_list   # [{irm_no, amount}]
        "irms": [
            {"irm_no": irm["irm_no"]}     # ✅ ONLY irm_no
            for irm in irm_list]
    }
    print("📤 UPDATE BRC PAYLOAD:", json.dumps(payload, indent=2))
    resp = api_client.post(
        API_UPDATE_BRC,
        json=payload,
        timeout=15
    )
    resp.raise_for_status()
    print(f"submit brc:",resp   )
    return resp.json()
    
   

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
            interruptible_sleep(2)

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
                    interruptible_sleep(1)
                    continue
                # else fall through to final failure handling below

        except Exception as click_err:
            # hide loader and log the click error
            hide_loader(driver)
            print(f"❌ Failed to click login link on attempt {attempt}: {click_err}")

            if attempt < MAX_LOGIN_RETRY:
                interruptible_sleep(1)
                continue
            # else fall through to final failure handling below

    # FINAL FAILURE (after all retries)
    if not login_loaded:
        # show a final, user-friendly loader message before giving up
        show_loader_nonblocking(
            driver,
            "⚠️ Login page is not responding due to heavy load. Please try again later."
        )
        interruptible_sleep(2)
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
            
            interruptible_sleep(0.5)
            
        except Exception as e:
            print(f"⚠️ Check error: {e}")
            interruptible_sleep(0.5)

    
    hide_loader(driver)
    
    if not captcha_found:
        elapsed = int(time.time() - start_time)
        show_loader_nonblocking(
            driver,
            "⚠️ Captcha failed to load. The page may be experiencing issues."
        )
        interruptible_sleep(3)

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
            interruptible_sleep(0.5)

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
            interruptible_sleep(0.5)

        except Exception as e:  
            login_check_errors.append(str(e)) 
            interruptible_sleep(0.5)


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


def handle_irm(driver, wait, IRM_NO, IRM_amt_for_EBrc, fallback_time=30):
    required_fields = [
        "bankName",
        "purposeCodeValue",
        "remittanceAmount",
        "remittanceIssueDate",
        "irmIssueDate",
        "remianingIRMAmount"
    ]

    MAX_IRM_RETRY = 3
    MAX_AMOUNT_RETRY = 3
    MAX_ADD_CLICK_RETRY = 3
    MAX_VALIDATION_RETRY = 3

    # =========================
    # 1️⃣ IRM NO + AUTOFILL
    # =========================
    try:
        show_loader_nonblocking(driver,"🔄 Entering IRM Number & waiting for DGFT autofill...")
    except:
        pass

    irm_no_field = None
    auto_fill_success = False

    for attempt in range(1, MAX_IRM_RETRY + 1):
        wait_if_paused()
        try:
            irm_no_field = wait.until(EC.presence_of_element_located((By.ID, "irmNumber")))
            irm_no_field.clear()
            irm_no_field.send_keys(IRM_NO)

            ActionChains(driver).send_keys(Keys.TAB).perform()
            driver.execute_script("arguments[0].dispatchEvent(new Event('blur'));", irm_no_field)
            driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", irm_no_field)

            interruptible_sleep(1)

            auto_fill_success = True
            for f in required_fields:
                val = driver.find_element(By.ID, f).get_attribute("value")
                if not val or not val.strip():
                    auto_fill_success = False
                    break

            if auto_fill_success:
                print("✔ IRM No entered & DGFT autofill successful")
                break

            print(f"⚠ Autofill incomplete, retrying IRM TAB (Attempt {attempt}/{MAX_IRM_RETRY})")
            try:
                show_loader_nonblocking(driver,
                    f"⚠ DGFT autofill slow… Retrying IRM ({attempt}/{MAX_IRM_RETRY})"
                )
            except:
                pass

        except Exception as e:
            print(f"❌ IRM entry failed (Attempt {attempt}):", e)

        interruptible_sleep(1)

    if not auto_fill_success:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            f"❌ IRM {IRM_NO} autofill failed<br>Skipping this Shipping Bill"
        )
        interruptible_sleep(2)
        hide_loader(driver)

        # raise Exception("DGFT autofill failed after retries for IRM")
        return False

    # =========================
    # 2️⃣ AMOUNT ENTRY
    # =========================
    amount_ok = False

    for attempt in range(1, MAX_AMOUNT_RETRY + 1):
        wait_if_paused()
        try:
            try:
                show_loader_nonblocking(driver,
                    f"💰 Entering Amount for eBRC ({attempt}/{MAX_AMOUNT_RETRY})")
            except:
                pass

            amt_field = wait.until(EC.presence_of_element_located((By.ID, "amountForEbrc")))
            driver.execute_script("arguments[0].value='';", amt_field)
            amt_field.send_keys(str(IRM_amt_for_EBrc))
            amt_field.send_keys(Keys.TAB)

            interruptible_sleep(0.8)

            entered_val = amt_field.get_attribute("value").strip()
            if entered_val == str(IRM_amt_for_EBrc):
                print("✔ Amount for eBRC accepted")
                amount_ok = True
                break

            print("⚠ Amount rejected, retrying...")

        except Exception as e:
            print(f"❌ Amount entry failed (Attempt {attempt}):", e)

    if not amount_ok:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            f"❌Amount for eBRC could not be entered after retries {IRM_NO} skipped"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False


    # =========================
    # 3️⃣ ADD IRM CLICK
    # =========================
    add_clicked = False

    for attempt in range(1, MAX_ADD_CLICK_RETRY + 1):
        wait_if_paused()
        try:
            try:
                show_loader_nonblocking(driver,
                    f"➕ Clicking Add IRM ({attempt}/{MAX_ADD_CLICK_RETRY})"
                )
            except:
                pass

            add_btn = wait.until(EC.element_to_be_clickable((By.ID, "addEBRC")))
            driver.execute_script("arguments[0].click();", add_btn)

            interruptible_sleep(1)

            add_clicked = True
            print("✔ Add IRM clicked")
            break

        except Exception as e:
            print(f"⚠ Add IRM click failed (Attempt {attempt}):", e)

    if not add_clicked:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            f"❌ The DGFT page is taking longer than usual to load. <br>IRM {IRM_NO} skipped"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False

    # =========================
    # 4️⃣ DGFT VALIDATION
    # =========================
    validation_ok = False

    for attempt in range(1, MAX_VALIDATION_RETRY + 1):
        wait_if_paused()
        interruptible_sleep(0.8)

        error_elems = []
        error_elems.extend(
            driver.find_elements(By.XPATH, "//span[contains(@class,'error') or contains(@class,'invalid')]")
        )
        error_elems.extend(
            driver.find_elements(By.XPATH, "//span[contains(text(),'Amount') or contains(text(),'zero') or contains(text(),'e-BRC')]")
        )

        error_texts = [e.text.strip() for e in error_elems if e.text.strip()]

        if not error_texts:
            validation_ok = True
            print("✔ No DGFT validation errors")
            break

        print(f"🔴 DGFT Validation (Attempt {attempt}):", error_texts)

        try:
            show_loader_nonblocking(driver,"🔁 Fixing DGFT validation errors...")
        except:
            pass

        amt_field = driver.find_element(By.ID, "amountForEbrc")
        driver.execute_script("arguments[0].value='';", amt_field)
        amt_field.send_keys(str(IRM_amt_for_EBrc))
        amt_field.send_keys(Keys.TAB)

        interruptible_sleep(1)

        try:
            add_btn = wait.until(EC.element_to_be_clickable((By.ID, "addEBRC")))
            driver.execute_script("arguments[0].click();", add_btn)
        except:
            break

    if not validation_ok:
        hide_loader(driver)
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            f"❌ DGFT validation failed<br>IRM {IRM_NO} skipped"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False

        # =========================
    # 5️⃣ MODAL HANDLING
    # =========================
    try:
        wait_if_paused()
        modal_body = wait.until(
            EC.presence_of_element_located(
                (By.XPATH, "//div[contains(@class,'bootbox') and contains(@class,'modal')]//div[@class='modal-body']")
            )
        )

        ok_button = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//button[contains(@class,'bootbox-accept')]")
            )
        )
        driver.execute_script("arguments[0].click();", ok_button)
        print("✔ Confirmation modal accepted")

    except Exception as e:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            f"❌ The DGFT page is taking longer than usual to load {IRM_NO} skipped"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False

    # =========================
    # 6️⃣ FINAL CONFIRM
    # =========================
    try:
        wait.until(EC.presence_of_element_located((By.ID, "generateEbrcTable")))
        print("✅ IRM attached successfully")
        try:
            show_loader_nonblocking(driver,"✅ IRM attached successfully")
            
        except:
            pass
    finally:
        hide_loader(driver)

    return True





def Invoice_Details(driver, wait, ad_code, sb_no, sb_date, port_code):
    MAX_RETRY = 3

    # =========================
    # 1️⃣ FILL INVOICE FIELDS
    # =========================
    try:
        show_loader_nonblocking(driver,"🧾 Filling Invoice Details...")
    except:
        pass

    filled_ok = False

    for attempt in range(1, MAX_RETRY + 1):
        wait_if_paused()
        try:
            if attempt > 1:
                try:
                    show_loader_nonblocking(driver,
                        f"🔄 Retrying Invoice Details ({attempt}/{MAX_RETRY})"
                    )
                except:
                    pass

            # ---- AD CODE ----
            ADcode_field = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='adCode']"))
            )
            ADcode_field.clear()
            ADcode_field.send_keys(ad_code)
            print("✔ AD code filled")

            # ---- SB NO ----
            SB_no_Field = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='shippingBillNumber']"))
            )
            SB_no_Field.clear()
            SB_no_Field.send_keys(sb_no)
            print("✔ Shipping bill number filled")

            # ---- SB DATE ----
            Sb_date_field = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='shippingBillDate']"))
            )
            Sb_date_field.clear()
            driver.execute_script(
                "arguments[0].value = arguments[1]; arguments[0].dispatchEvent(new Event('change'));",
                Sb_date_field, sb_date
            )
            print("✔ Shipping bill date filled")

            # ---- PORT CODE ----
            PortCode_field = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//div[@id='portCode_chosen']"))
            )
            PortCode_field.click()
            print("✔ Port code dropdown clicked")

            wait_if_paused()
            search_input = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//input[@class='chosen-search-input ui-autocomplete-input']")
                )
            )
            interruptible_sleep(0.5)
            search_input.clear()
            search_input.send_keys(port_code)
            driver.execute_script(
                "arguments[0].dispatchEvent(new Event('input'));",
                search_input
            )

            option = wait.until(
                EC.element_to_be_clickable((By.XPATH, f"//li[contains(text(),'{port_code}')]"))
            )
            option.click()
            print("✔ Port code filled successfully")

            filled_ok = True
            break

        except Exception as e:
            print(f"⚠ Invoice fill failed (Attempt {attempt}):", e)
            interruptible_sleep(1)

    if not filled_ok:
        hide_loader(driver)
        # raise Exception("Failed to fill invoice details after retries")
        return False

    # =========================
    # 2️⃣ SEARCH BUTTON
    # =========================
    clicked = False

    for attempt in range(1, MAX_RETRY + 1):
        wait_if_paused()
        try:
            try:
                show_loader_nonblocking(driver,
                    f"🔍 Submitting Invoice Search ({attempt}/{MAX_RETRY})"
                )
            except:
                pass

            interruptible_sleep(0.5)
            search_button = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//button[@class='btn btn-blue-custom font-12 px-5 py-2 ']")
                )
            )
            driver.execute_script("arguments[0].click();", search_button)

            print("✔ Search button clicked")
            clicked = True
            break

        except Exception as e:
            print(f"⚠ Search click failed (Attempt {attempt}):", e)
            interruptible_sleep(1)

    if not clicked:
        hide_loader(driver)
        # raise Exception("Failed to click search button after retries")
        return False

    # =========================
    # 3️⃣ SUCCESS
    # =========================
    try:
        show_loader_nonblocking(driver,"✅ Invoice details submitted successfully")
    except:
        pass
    finally:
        hide_loader(driver)

    return True


def post_search_fallback(driver, wait, dataset,session_id,process_type,api_client, show_manual_gui=None,update_ui=None):

    MAX_RETRY = 3

    # =========================
    # 0️⃣ INITIAL WAIT
    # =========================
    wait_if_paused()
    interruptible_sleep(1)

    # =========================
    # 1️⃣ SB MODAL CHECK + AUTOFILL
    # =========================
    sb_handled = False

    show_loader_nonblocking(
        driver,
        "🔍 Checking Shipping Bill availability..."
    )

    for attempt in range(1, MAX_RETRY + 1):
        wait_if_paused()
        try:
            if attempt > 1:
                show_loader_nonblocking(
                    driver,
                    f"🔄 Retrying SB check ({attempt}/{MAX_RETRY})"
                )

            sb_not_found = False

            try:
                popup = WebDriverWait(driver, 3).until(
                    EC.presence_of_element_located(
                        (By.XPATH, "//div[contains(@class,'bootbox') and contains(@class,'modal')]")
                    )
                )

                print("⚠ SB not found in Repo modal detected")
                sb_not_found = True

                close_btn = popup.find_element(
                    By.XPATH, ".//button[contains(@class,'bootbox-close-button')]"
                )
                driver.execute_script("arguments[0].click();", close_btn)

                WebDriverWait(driver, 10).until(
                    EC.invisibility_of_element(popup)
                )

            except TimeoutException:
                print("✔ SB found in repository (DGFT auto-filled)")

            if sb_not_found:
                show_loader_nonblocking(
                    driver,
                    "✍ Filling SB details.<br> Please wait."
                )

                currency_dropdown = Select(
                    wait.until(
                        EC.element_to_be_clickable((By.ID, "shippingBillCurrencyCode"))
                    )
                )
                currency_dropdown.select_by_visible_text(dataset["currency_code"])

                value_field = wait.until(
                    EC.presence_of_element_located((By.ID, "shippingValueCurrencycode"))
                )
                value_field.clear()
                value_field.send_keys(dataset["fob_value"])

            sb_handled = True
            show_loader_nonblocking(driver, "✅ Invoice details filled successfully")
            update_ui("✅Invoice details filled successfully")
            break

        except Exception as e:
            print(f"⚠ SB handling failed (Attempt {attempt}):", e)
            interruptible_sleep(1)

    if not sb_handled:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            "❌ Failed to process Shipping Bill<br>Skipping this SB"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False

    # =========================
    # 2️⃣ INVOICE & FREIGHT
    # =========================
    MAX_RETRY=3
    
    show_loader_nonblocking(
        driver,
        "🧾 Preparing to fill Invoice & Freight details..."
    )
    for attempt in range(1, MAX_RETRY + 1):

        try:
            show_loader_nonblocking(driver, "🧾 Filling invoice details...")

            wait_if_paused()
            invoice_field = wait.until(EC.element_to_be_clickable((By.ID, "invoiceNumber")))
            invoice_field.clear()
            invoice_field.send_keys(dataset["invoice_number"])

            wait_if_paused()
            freight_field = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='freight']"))
            )
            freight_field.clear()
            freight_field.send_keys(dataset["freight_value"])
            show_loader_nonblocking(
            driver,
            "✅ Invoice & Freight details filled successfully"
            )
            interruptible_sleep(1)
            hide_loader(driver)
            break

        except Exception as e:
            hide_loader(driver)
            
            if attempt < MAX_RETRY:
                show_loader_nonblocking(
                    driver,
                    f"⚠️ Failed to fill Invoice/Freight<br>...Retrying({attempt}/{MAX_RETRY})"
                )
                interruptible_sleep(2)
                hide_loader(driver)
            else:
                show_loader_nonblocking( "❌ Failed to fill Invoice/Freight after multiple attempts<br>"
                "Skipping this SB")
                interruptible_sleep(1)
                hide_loader(driver)
                update_ui("Failed to fill Invoice/ Freight Value<br>The page is taking longer than usual to load.<br>please try again later")
                return False

    # =========================
    # 3️⃣ SAVE & NEXT
    # =========================
    hide_loader(driver)
    show_loader_nonblocking(
        driver,
        "⏸ Please verify all the entered details on screen<br>"
        "Click <b>PAUSE</b> if you need time to review"
    )
    interruptible_sleep(2)
    hide_loader(driver)

    # Give user time to react (press Pause)
    interruptible_sleep(3)

    # If user paused, automation will wait here safely
    wait_if_paused()

   
    
    saved = False
    MAX_RETRY=3
    show_loader_nonblocking(
        driver,"💾 Preparing to save details..." )

    for attempt in range(1, MAX_RETRY + 1):
        wait_if_paused()
        try:
            show_loader_nonblocking(
                driver,
                f"💾 Saving details ({attempt}/{MAX_RETRY})"
            )

            save_btn = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//button[@id='btnNext']"))
            )
            driver.execute_script("arguments[0].click();", save_btn)

            saved = True
            show_loader_nonblocking(
                driver,
                "✅ Successfully moved to Declaration page"
            )
            interruptible_sleep(0.1)
            hide_loader(driver)
            update_ui("✅ Successfully moved to Declaration page")
            break

        except Exception as e:
            print(f"⚠ Save failed (Attempt {attempt}):", e)
            if attempt < MAX_RETRY:
                show_loader_nonblocking(
                    driver,
                    f"⚠ Save failed<br>Retrying... ({attempt}/{MAX_RETRY})"
                )
                interruptible_sleep(1)
                hide_loader(driver)

    if not saved:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            "❌ Failed to move to Declaration page"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        raise ElementNotFoundException(
                            section="Navigation - Button Click from Ivoice filling page",
                            user_message="Unable to proceed to Declaration page<br>The page is taking longer than usual to respond. Please try again later",
                            technical_details="ElementClickInterceptedException on button element"
        )

    # =========================
    # 4️⃣ DECLARATION CHECKBOX
    # =========================
    try:
        show_loader_nonblocking(driver, "☑ Confirming declaration...")
        wait_if_paused()
        interruptible_sleep(1)

        checkbox = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//label[contains(text(),'Tick the box as acceptance of declaration')]")
            )
        )
        driver.execute_script("arguments[0].click();", checkbox)

    except Exception as e:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            "❌ Declaration confirmation failed<br>Skipping this SB"
        )
        interruptible_sleep(2)
        hide_loader(driver)
        return False

    # =========================
    # 5️⃣ USER PASTE MODAL
    # =========================
    hide_loader(driver)
    show_loader_nonblocking(driver, "🛑 Please paste & submit the eBRC number in the modal.<br> Only after manually signing the eBRC.")
    interruptible_sleep(3)
    hide_loader(driver)

    if tk_root:
        tk_root.after(
            0,
            lambda: show_input_modal(
                title="PASTE eBRC No",
                label_text="Paste eBRC Number here"
            )
        )

    global modal_submitted
    modal_submitted = False
    modal_cancelled = False   # ✅ RESET BEFORE MODAL


    while not modal_submitted:
        wait_if_paused()
        interruptible_sleep(0.5)
    if modal_cancelled or not submitted_value:
        hide_loader(driver)
        show_loader_nonblocking(
            driver,
            "❌ eBRC paste modal cancelled by user."
        )
        interruptible_sleep(2)
        hide_loader(driver)
        update_ui("❌ eBRC paste cancelled by user")
        return None

    hide_loader(driver)
    show_loader_nonblocking(driver, "✅ eBRC Number received, continuing...")
    interruptible_sleep(1)
    hide_loader(driver)
    update_ui("✅ eBRC Number received, continuing...")

    print("📌 Submitted eBRC Number:", submitted_value)
    try:
        submit_ebrc_number(
            api_client=api_client,
            session_id=session_id,
            process_type=process_type,
            sb_no=dataset.get('sb_no'),
            ebrc_no=submitted_value,
            irm_list=dataset["irms"]
        )
        print("✅ eBRC number submitted to API successfully")
    except Exception as e:
        print(f"❌ Failed to submit eBRC number to API: {e}")
    return True

def wait_for_page_unlock(driver, timeout=20):
    WebDriverWait(driver, timeout).until(
        lambda d: (
            len(d.find_elements(By.CSS_SELECTOR, "div.modal-backdrop")) == 0
            and d.execute_script("return document.body.style.overflow") != "hidden"
        )
    )

def delete_all_drafts_if_present(driver, wait):
    """
    Deletes all existing draft applications if present.
    Returns True if any draft was deleted, False otherwise.
    """
    MAX_DELETE_RETRY=3
    wait_if_paused()

    # ✅ REAL draft check (radio buttons only)
    radios = driver.find_elements(
        By.XPATH,
        "//input[contains(@class,'appDraft')]"
    )

    if not radios:
        print("✅ No draft applications present. Skipping delete step.")
        return False
    total=len(radios)
    deleted=0

    show_loader_nonblocking(
        driver,
        f"🗑 {len(radios)} draft(s) found.<br>"
        "Preparing to delete drafts before starting new application..."
    )

    for retry_count in range(1, MAX_DELETE_RETRY + 1):

        wait_if_paused()

        radios = driver.find_elements(
            By.XPATH,
            "//input[contains(@class,'appDraft')]"
        )

        if not radios:
            hide_loader(driver)
            show_loader_nonblocking(driver, "✅ All draft applications deleted successfully")
            hide_loader(driver)
            print("✅ All draft applications deleted.")
            return True
        deleted+=1
        show_loader_nonblocking(
            driver,
            f"🗑 Deleting draft {deleted} / {total}..."
        )
        print(f"⚠ {len(radios)} draft(s) remaining. Deleting...")

        try:
            # 1️⃣ Click first radio
            driver.execute_script("arguments[0].click();", radios[0])
            interruptible_sleep(0.3)

            # 2️⃣ Action dropdown (same row)
            action_btn = radios[0].find_element(
                By.XPATH, "./ancestor::tr//button[contains(@class,'dropdown-toggle')]"
            )
            driver.execute_script("arguments[0].click();", action_btn)

            # 3️⃣ Delete
            delete_btn = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//a[contains(@class,'deleteDraft')]")
                )
            )
            driver.execute_script("arguments[0].click();", delete_btn)

            # 4️⃣ Confirm OK
            ok_btn = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, "//button[contains(@class,'bootbox-accept')]")
                )
            )
            driver.execute_script("arguments[0].click();", ok_btn)

            wait.until(EC.invisibility_of_element(ok_btn))
            interruptible_sleep(1)
            # 🔔 Close success popup
            try:
                success_close = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//button[contains(@class,'bootbox-close-button')]")
                    )
                )
                driver.execute_script("arguments[0].click();", success_close)
                # wait.until(EC.invisibility_of_element(success_close))
                # WebDriverWait(driver, 30).until(
                #      EC.invisibility_of_element_located(
                #         (By.CSS_SELECTOR, ".modal-backdrop")
                #     )
                # )
                WebDriverWait(driver, 15).until(
                    lambda d: (
                        not d.find_elements(By.CSS_SELECTOR, "div.bootbox.modal.show")
                        and not d.find_elements(By.CSS_SELECTOR, "div.modal-backdrop")
                        and not d.find_elements(By.XPATH, "//input[contains(@class,'appDraft')]")
                    )
                )
            except TimeoutException:
                pass
            # WebDriverWait(driver, 30).until(
            #     lambda d: (
            #         len(d.find_elements(By.CSS_SELECTOR, "div.bootbox.modal.show")) == 0
            #         and len(d.find_elements(By.CSS_SELECTOR, "div.modal-backdrop")) == 0
            #     ))
            

            interruptible_sleep(0.5)

        except Exception as e:
            print("⚠ Delete retry due to DOM refresh:", e)
            show_loader_nonblocking(
                driver,
                "⚠ Page refreshed by DGFT.<br>Retrying delete..."
            )
            interruptible_sleep(1)
            continue
    hide_loader(driver)
    show_loader_nonblocking(
        driver,
        "❌ Failed to delete drafts after multiple retries.<br>"
        "PLease try agian"
    )
    interruptible_sleep(2)
    hide_loader(driver)
    return False
    # raise ElementNotFoundException(
    #     section="Navigation - Button Click",
    #     user_message="Button is blocked by another element. Please try again.",
    #     technical_details="ElementClickInterceptedException on button element"
    # )



# def navigate_to_generate_ebrc(driver, wait):
#     MAX_RETRY = 3

    # for attempt in range(1, MAX_RETRY + 1):
    #     try:

    #         if attempt == 1:
    #             show_loader_nonblocking(
    #                 driver,
    #                 "🔄 Opening Generate e-BRC ..."
    #             )
    #         else:
    #             show_loader_nonblocking(
    #                 driver,
    #                 f"🔄 Retrying navigation ({attempt}/{MAX_RETRY})<br>"
    #                 "DGFT page seems slow…"
    #             )

    #         wait_if_paused()

    #         services_menu = wait.until(
    #             EC.element_to_be_clickable(
    #                 (By.XPATH, "//a[normalize-space()='Services']")
    #             )
    #         )
    #         driver.execute_script("arguments[0].click();", services_menu)
    #         interruptible_sleep(1)

    #         # =========================
    #         # EBRC
    #         # =========================
    #         ebrc = wait.until(
    #             EC.element_to_be_clickable(
    #                 (By.XPATH, "//a[normalize-space()='eBRC']")
    #             )
    #         )
    #         driver.execute_script("arguments[0].click();", ebrc)
    #         interruptible_sleep(1)

    #         gen_ebrc = wait.until(
    #             EC.element_to_be_clickable(
    #                 (By.XPATH, "//h5[normalize-space()='Generate e-BRC']")
    #             )
    #         )
    #         driver.execute_script("arguments[0].click();", gen_ebrc)
    #         interruptible_sleep(2)

    #         # =========================
    #         # DELETE EXISTING DRAFTS
    #         # =========================
    #         show_loader_nonblocking(
    #             driver,
    #             "🗑 Checking & deleting existing draft applications..."
    #         )
    #         deleted= delete_all_drafts_if_present(driver, wait)
    #         if deleted:
    #               print("🗑 Draft cleanup completed")
    #         else:
    #             print("➡ No drafts found. Continuing directly")

    #         hide_loader(driver)

    #         start_new = wait.until(
    #             EC.element_to_be_clickable((By.ID, "btnNewApp"))
    #         )
    #         driver.execute_script("arguments[0].click();", start_new)

    #         hide_loader(driver)
    #         show_loader_nonblocking(
    #             driver,
    #             "✅ New Generate e-BRC application started"
    #         )
    #         interruptible_sleep(1)
    #         hide_loader(driver)

    #         print("🔄 New Generate e-BRC application started")
    #         return True

    #     except Exception as e:
    #         print(f"⚠ Navigation failed (Attempt {attempt}):", e)
    #         interruptible_sleep(1)

    # # =========================
    # # FINAL FAILURE (FATAL)
    # # =========================
    # hide_loader(driver)
    # show_loader_nonblocking(
    #     driver,
    #     "❌ Unable to open Generate e-BRC module<br>"
    #     "Please check network or page state."
    # )
    # interruptible_sleep(2)
    # hide_loader(driver)
    # raise ElementNotFoundException(
    #     section="Navigate to services",
    #     user_message="Network seems slow.<br> Please try again later.",
    #     technical_details=f"Failed to navigate to services menu after {MAX_RETRY} retries. "
                          
    # )
def navigate_to_generate_ebrc(driver, wait):
    MAX_NAV_RETRY = 3
    MAX_DRAFT_CLEAN_RETRY = 3
    MAX_RETRY = 3


    def go_to_generate_ebrc():
        """
        Always navigate fresh via Services -> eBRC -> Generate e-BRC
        """
        for attempt in range(1, MAX_RETRY + 1):
            try:

                show_loader_nonblocking(
                    driver,
                    "🔄 Navigating to Generate e-BRC module..."
                )

                wait_if_paused()

                services_menu = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='Services']"))
                )
                driver.execute_script("arguments[0].click();", services_menu)
                interruptible_sleep(1)

                ebrc_menu = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//a[normalize-space()='eBRC']"))
                )
                driver.execute_script("arguments[0].click();", ebrc_menu)
                interruptible_sleep(1)

                gen_ebrc = wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='Generate e-BRC']"))
                )
                driver.execute_script("arguments[0].click();", gen_ebrc)

                interruptible_sleep(2)
                hide_loader(driver)
                return
            except Exception as e:
                print(f"⚠ Menu navigation failed ({attempt}/{MAX_RETRY}):", e)

                if attempt == MAX_RETRY:
                    hide_loader(driver)
                    # raise
                    raise ElementNotFoundException(
                    section="open generate ebrc option ",
                    user_message="The page is taking longer than usual to load.<br> Please try again",
                    technical_details="Drafts kept reappearing after multiple refresh cycles"
                    )

                show_loader_nonblocking(
                    driver,
                    f"⚠ The page is taking longer than usual to load.<br>Retrying navigation ({attempt}/{MAX_RETRY})"
                )
                interruptible_sleep(2)

    # =========================
    # 1️⃣ INITIAL NAVIGATION
    # =========================
    for attempt in range(1, MAX_NAV_RETRY + 1):
        try:
            show_loader_nonblocking(
                driver,
                f"🔄 Navigating to Generate e-BRC module... "
                f"({attempt}/{MAX_NAV_RETRY})"
            )
            go_to_generate_ebrc()
            show_loader_nonblocking(
                driver,
                "✅ Generate e-BRC module opened successfully"
            )
            hide_loader(driver)
            break
        except Exception as e:
            print(f"⚠ Navigation failed ({attempt}/{MAX_NAV_RETRY}):", e)
            hide_loader(driver)
            if attempt == MAX_NAV_RETRY:
                show_loader_nonblocking(
                    driver,
                    "❌ Unable to open Generate e-BRC page<br>"
                    "The page is taking longer than usual to load.<br>"
                    "Please try again later"
                )
                interruptible_sleep(2)
                hide_loader(driver)

                raise ElementNotFoundException(
                    section="Navigate Generate e-BRC",
                    user_message="Unable to open Generate e-BRC page<br>The page is taking longer than usual to load.<br>Please try again later",
                    technical_details="Navigation failed after retries"
                )
            show_loader_nonblocking(
                driver,
                f"⚠ The page is taking longer than usual to load.<br>Retrying navigation ({attempt}/{MAX_NAV_RETRY})"
            )
            interruptible_sleep(1)

    # =========================
    # 2️⃣ DRAFT CLEAN LOOP
    # =========================
    for clean_attempt in range(1, MAX_DRAFT_CLEAN_RETRY + 1):
        wait_if_paused()

        show_loader_nonblocking(
            driver,
            f"🗑 Checking existing drafts ({clean_attempt}/{MAX_DRAFT_CLEAN_RETRY})"
        )

        drafts_deleted = delete_all_drafts_if_present(driver, wait)

        if drafts_deleted:
            # 🔄 Refresh & re-navigate
            show_loader_nonblocking(
                driver,
                "🔄 Drafts deleted<br>Refreshing page to reset DGFT state..."
            )
            interruptible_sleep(1)

            driver.refresh()
            wait_for_page_unlock(driver)
            interruptible_sleep(2)

            show_loader_nonblocking(
                driver,
                "🔁 Re-opening Generate e-BRC after refresh..."
            )
            interruptible_sleep(1)

            go_to_generate_ebrc()
            continue

        # ✅ NO DRAFT FOUND — SAFE TO START
        show_loader_nonblocking(
            driver,
            "✅ No draft found<br>Starting new Generate e-BRC application"
        )
        interruptible_sleep(1)
        break
    else:
        raise ElementNotFoundException(
            section="Draft cleanup",
            user_message="Unable to clear existing drafts",
            technical_details="Drafts kept reappearing after multiple refresh cycles"
        )

    # =========================
    # 3️⃣ START NEW APPLICATION
    # =========================
    for attempt in range(1, MAX_RETRY + 1):

        try:
            show_loader_nonblocking(
                driver,
                f"🚀 Starting new Generate e-BRC application "
                f"({attempt}/{MAX_RETRY})"
            )
            start_new = wait.until(
                EC.element_to_be_clickable((By.ID, "btnNewApp"))
            )
            driver.execute_script("arguments[0].click();", start_new)

            show_loader_nonblocking(
                driver,
                "🚀 New Generate e-BRC application started"
            )
            interruptible_sleep(1)
            hide_loader(driver)
            print("🚀 Generate e-BRC application started successfully")
            break
        except Exception as e:
            hide_loader(driver)
            if attempt == MAX_RETRY:
                show_loader_nonblocking(
                    driver,
                    "❌ Failed to start new Generate e-BRC application<br>The page is taking longer than usual to load.<Please try agian>"
                    
                )
                interruptible_sleep(2)
                hide_loader(driver)
                raise ElementNotFoundException(
                    section="Start New Application",
                    user_message="Failed to start new Generate e-BRC application",
                    technical_details=str(e)
                )



def Gen_ebrc(driver, wait, dataset,session_id,process_type,api_client,update_ui):
    MAX_SB_RETRY = 3   # retry whole SB once if DGFT hiccups

    for sb_attempt in range(1, MAX_SB_RETRY + 1):
        try:
            # =========================
            # 0️⃣ START SB
            # =========================
            show_loader_nonblocking(
                driver,
                f"🚀 Processing SB NO:{dataset['sb_no']}<br>"
                f"Attempt {sb_attempt}/{MAX_SB_RETRY}"
            )
            interruptible_sleep(1)

            print("Opening Generate eBRC module")

            # =========================
            # 1️⃣ ATTACH IRMs
            # =========================
            for idx, irm in enumerate(dataset["irms"], start=1):
                show_loader_nonblocking(
                    driver,
                    f"🔹 Attaching IRM {idx}/{len(dataset['irms'])}<br>{irm['irm_no']}"
                )

                ok = handle_irm(
                    driver,
                    wait,
                    irm["irm_no"],
                    irm["amount"]
                )

                # if not ok :
                if ok is False:
                    hide_loader(driver)
                    show_loader_nonblocking(
                        driver,
                        f"❌ IRM adding failed<br>Skipping SB {dataset['sb_no']}"
                    )
                    interruptible_sleep(2)
                    hide_loader(driver)
                    update_ui(f"❌ IRM adding failed<br>Skipping SB {dataset['sb_no']}")
                    return False   # ❌ SB FAILED

                interruptible_sleep(1)

            # =========================
            # 2️⃣ CONFIRM IRM TABLE
            # =========================
            rows = driver.find_elements(
                By.XPATH, "//table[@id='generateEbrcTable']//tbody/tr"
            )

            if len(rows) != len(dataset["irms"]):
                hide_loader(driver)
                show_loader_nonblocking(
                    driver,
                    f"❌ IRM mismatch in table<br>Skipping SB {dataset['sb_no']}"
                )
                interruptible_sleep(2)
                hide_loader(driver)
                return False

            show_loader_nonblocking(driver, "✔ All IRMs Attached successfully")
            update_ui("✅All IRMs Attached successfully")
            # =========================
            # USER VERIFICATION PAUSE
            # =========================
            hide_loader(driver)
            show_loader_nonblocking(
                driver,
                "⏸ Please verify all entered details on screen<br>"
                "Click <b>PAUSE</b> if you need time to review"
            )
            interruptible_sleep(2)
            hide_loader(driver)

            # Give user time to react (press Pause)
            interruptible_sleep(3)

            # If user paused, automation will wait here safely
            wait_if_paused()

            


            # =========================
            # 3️⃣ MOVE TO INVOICE
            # =========================
            MAX_NEXT_RETRY = 3

            show_loader_nonblocking(
                driver,
                "➡️ Preparing to proceed to next step..."
            )
            for attempt in range(1, MAX_NEXT_RETRY + 1):
                try:
                    # ▶️ On attempt
                    show_loader_nonblocking(
                        driver,
                        f"➡️ Proceeding to next step... ({attempt}/{MAX_NEXT_RETRY})"
                    )

                    next_button = wait.until(
                        EC.element_to_be_clickable((By.ID, "btnNext"))
                    )
                    driver.execute_script("arguments[0].click();", next_button)
                    show_loader_nonblocking(
                        driver,
                        "✅ Successfully moved to the Invoice details page"
                    )
                    interruptible_sleep(1)
                    hide_loader(driver)
                    update_ui("✅ Successfully moved to the Invoice details page")
                    break
                except Exception as e:
                    hide_loader(driver)
                    print(f"⚠ Next button click failed ({attempt}/{MAX_NEXT_RETRY}):", e)

                    if attempt == MAX_NEXT_RETRY:
                        show_loader_nonblocking(
                            driver,
                            "❌ Unable to proceed to the next step<br>"
                            "The page is taking longer than usual to respond"
                        )    
                        interruptible_sleep(2)
                        hide_loader(driver)
                        raise ElementNotFoundException(
                            section="Navigation - Button Click from Add IRM page",
                            user_message="Unable to proceed to Invoice details page<br>The page is taking longer than usual to respond. Please try again later",
                            technical_details="ElementClickInterceptedException on button element"
                        )
                

                        
                    # 🔁 Retry
                    show_loader_nonblocking(
                        driver,
                        f"⚠ The page is taking longer than usual to respond<br>"
                        f"Retrying... ({attempt + 1}/{MAX_NEXT_RETRY})"
                    )
                    interruptible_sleep(2)

            # =========================
            # 4️⃣ INVOICE DETAILS
            # =========================
            ok = Invoice_Details(
                driver,
                wait,
                dataset["ad_code"],
                dataset["sb_no"],
                dataset["sb_date"],
                dataset["port_code"]
            )

            # if not ok:
            if ok is False:
                hide_loader(driver)
                show_loader_nonblocking(
                    driver,
                    f"❌  Failed to fill invoice details<br> Skipping SB {dataset['sb_no']}"
                )
                interruptible_sleep(2)
                hide_loader(driver)
                return False

            # =========================
            # 5️⃣ POST SEARCH + DECLARATION
            # =========================
            ok = post_search_fallback(driver, wait, dataset,session_id,process_type,api_client,update_ui=update_ui)

            if not ok:
                hide_loader(driver)
                show_loader_nonblocking(
                    driver,
                    f"❌ Failed to Search shipping bill in Repository.<br>Skipping SB {dataset['sb_no']}"
                )
                interruptible_sleep(2)
                hide_loader(driver)
                update_ui(f"❌ Failed to Search shipping bill in Repository.Skipping SB {dataset['sb_no']}")

                return False

            # =========================
            # 6️⃣ SUCCESS
            # =========================
            hide_loader(driver)
            show_loader_nonblocking(
                driver,
                f"✅ eBRC genereted successfully <br> for SB {dataset['sb_no']}"
            )
            interruptible_sleep(2)
            hide_loader(driver)
            update_ui(f"✅ eBRC genereted successfully <br> for  SB {dataset['sb_no']}")

            return True   # ✅ SB SUCCESS

        except Exception as e:
            print(f"⚠ SB attempt {sb_attempt} failed:", e)

            hide_loader(driver)
            show_loader_nonblocking(
                driver,
                f"⚠ Temporary DGFT issue<br>"
                f"Retrying SB {dataset['sb_no']} ({sb_attempt}/{MAX_SB_RETRY})"
            )
            interruptible_sleep(2)
            hide_loader(driver)
    show_loader_nonblocking(
        driver,
        f"❌ SB {dataset['sb_no']} failed after retries<br>Moving to next SB"
    )
    interruptible_sleep(2)
    hide_loader(driver)
    return False



def main(data=None,api_client=None,ui_callback=None):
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
            # 🔍 Start browser watchdog thread
            # threading.Thread(
            #     target=browser_watchdog,
            #     args=(driver,),
            #     daemon=True
            # ).start()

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
                interruptible_sleep(2)
                # time.sleep(2)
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
                    # time.sleep(2)
                    interruptible_sleep(2)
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
            
            # 🔴 ADD THIS — REQUIRED
            threading.Thread(
                target=control_window,
                daemon=True
            ).start()
            update_ui("✅ Successfully logged into DGFT!", "success") 
            threading.Thread(
                target=browser_watchdog,
                args=(driver,),
                daemon=True
            ).start()
            # =========================
            # FETCH SB + IRM DATA FROM API
            # =========================
            sb_irm_list = fetch_sb_irm_list(
                api_client,
                session_data["session_id"]
            )

            if not sb_irm_list:
                # raise Exception("No SB/IRM data received from API")
                raise ElementNotFoundException(
                        section="IRM data received from API",
                        user_message="Server error. Please try agian later",
                        technical_details=f"No data received from API for processing sign ebrc"
                )

            print(f"📦 Total SBs received from API: {len(sb_irm_list)}")
             # =========================
            # PROCESS EACH SB
            # =========================
            for idx, dataset in enumerate(sb_irm_list, start=1):
                print(f"\n🚀 Processing SB {idx}/{len(sb_irm_list)} → {dataset['sb_no']}")
                try:
                    navigate_to_generate_ebrc(driver, wait)
                    # 🔐 CRITICAL: wait until DGFT fully unlocks the page
                    wait_for_page_unlock(driver)

                    Gen_ebrc(
                        driver=driver,
                        wait=wait,
                        dataset=dataset,
                        session_id=session_data["session_id"],
                        process_type=session_data["process_type"],
                        api_client=api_client,
                        update_ui=update_ui
                    )
                except LoginException:
                    print("❌ Session expired. Stopping automation.")
                    break
                except Exception as e:
                    print(f"⚠ SB {dataset['sb_no']} failed unexpectedly:", e)
                    continue

        else:
            print("❌ DGFT login failed or captcha not completed.")
            update_ui("✅ DGFT login failed!", "success") 
            raise Exception("DGFT login failed")

    except Exception as e:
        import traceback
        print(f"\n❌ [CRITICAL] Fatal Error: {e}")
        traceback.print_exc()
        raise

    finally:
        # ✅ CLOSE AUTOMATION CONTROL WINDOW FIRST
        close_control_window()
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



def run_Fifth_ebrc_automation(data=None,ui_callback=None):
    print("  🚀 Fifth EBRC AUTOMATION - STARTING")
    api_client = get_api_client()
    main(data, api_client, ui_callback)
    print("  ✅ Fifth EBRC AUTOMATION - COMPLETED")


if __name__ == "__main__":
    run_Fifth_ebrc_automation()