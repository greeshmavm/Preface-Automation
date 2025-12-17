"""
Second ICEGATE Automation - Refactored for WebSocket Desktop App
"""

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
from selenium.webdriver import ActionChains
from selenium.webdriver.common.keys import Keys
from Auto_folder.api_client import get_api_client
from desktop_app.config import API_SESSION_DATA
from datetime import datetime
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
API_SB_LIST = "api/v1/reconciliation/shipping/bill/list"
API_UPDATE_SCRIP = "api/v1/reconciliation/scrip-number/update"

class UserCancelledAutomationException(Exception):
    """Raised when user explicitly cancels the automation"""
    pass   
# class UserCancelledAutomationException(Exception):
#     def __init__(self, message="User cancelled automation"):
#         super().__init__(message)

def fetch_credentials(session_data,api_client):
    #Fetch login credentials from backend API.
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"]
    }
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
        print(f"❌ Failed to connect to API: {e}")
        raise APIException(
            section="Credentials-Fetch from API",
            user_message="Unable to reach the server right now. Please try again in a moment.",
            technical_details=f"ConnectionError: {str(e)}"
        )
        


def login_to_icegate(driver, wait, username, password):
    #Force auto-login into ICEGATE.
    driver.switch_to.window(driver.window_handles[-1])
    driver.refresh()
    # try:
    #     popup = WebDriverWait(driver, 5).until(
    #         EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
    #     )
    #     driver.execute_script("arguments[0].remove();", popup)
    # except TimeoutException:
    #     pass


    try:
        popup_elements = driver.find_elements(By.ID, "ym-auto-pop-up-content")
        if popup_elements and popup_elements[0].is_displayed():
            print("⏳ Popup detected, closing it...")
            popup = popup_elements[0]
            try:
                close_btn = popup.find_element(By.CSS_SELECTOR, ".close")
                close_btn.click()
                print("✅ Popup closed via button")
            except:
                driver.execute_script("arguments[0].remove();", popup)
                print("✅ Popup removed via JS")
        else:
            print("✅ No popup present")
    except Exception as e:
        print(f"⚠️ Popup handling failed: {e}, continuing...")
    
    MAX_LOGIN_RETRIES = 3
    login_successful = False
    loader_shown = False
    show_loader_blocking(driver,"⏳ Authenticating login information.")
    loader_shown=True
    for attempt in range(MAX_LOGIN_RETRIES):
        print(f"\n🔑 Login form filling attempt {attempt + 1}/{MAX_LOGIN_RETRIES}")
        try:
            # Show loader for retries (after first attempt fails)
            if attempt > 0:
                if not loader_shown:
                    show_loader_blocking(driver, "⏳ Network seems slow.<br>Retrying login… Please wait…")
                    loader_shown = True
                
                print("🔄 Refreshing page before retry...")
                driver.refresh()
                time.sleep(2)
                
                # Re-handle popup after refresh if needed
                try:
                    popup_elements = driver.find_elements(By.ID, "ym-auto-pop-up-content")
                    if popup_elements:
                        driver.execute_script("arguments[0].remove();", popup_elements[0])
                        print("✅ Removed popup after refresh")
                except:
                    pass
                # Wait for login form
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
                time.sleep(2)
                form_filled =True
                if loader_shown:
                    try:
                        hide_loader(driver)
                        loader_shown = False
                    except:
                        pass
                    break
        except Exception as e:
            print(f"❌ Error filling login form on attempt {attempt + 1}: {e}")
        if attempt < MAX_LOGIN_RETRIES - 1:
                print("🔄 Will retry filling the form...")
                time.sleep(2)
                continue
        else:
            print(f"❌ Failed to fill login form after {MAX_LOGIN_RETRIES} attempts")   
             # Hide retry loader if shown
            if loader_shown:
                try:
                    hide_loader(driver)
                    loader_shown = False
                except:
                    pass
    if not form_filled:
        try:
            show_loader_blocking(driver,"The page is taking longer than usual to load.<br>Please try again later")
            time.sleep(3)
            hide_loader(driver)
        except:
            pass
        raise ElementNotFoundException(
                section="Login_box",
                user_message="The page is not fully ready yet.Please wait a moment and try again.",
                technical_details=f"Login failed: {e}"
            )
    print("login form filled successfully")


def process_scheme_data(driver, wait, sb_data, scheme_name,api_client,status_callback=None):
    """
    Handles navigation to Scrip tab, pagination, matching SBs, and API update
    for a single scheme.
    """
    port_code = sb_data.get("port_code", "")
    port_code_id = sb_data.get("port_code_id", "")
    sb_numbers = set(sb_data["sb_no"])
    api_start = datetime.strptime(sb_data["start_date"], "%Y-%m-%d")
    api_end = datetime.strptime(sb_data["end_date"], "%Y-%m-%d")

    # Navigate to Scrip tab
    MAX_RETRIES = 2
    click_success = False
    loader_shown = False  # Track if loader is displayed
    show_loader_blocking(driver,"Loading scrip Generation Tab..")
    loader_shown=True
    for attempt in range(1, MAX_RETRIES + 1):
        print(f"\n⏳ Trying to click 'Scrip Generation' tab... Attempt {attempt}/{MAX_RETRIES}")

        try:
            if attempt > 1:
                if not loader_shown:
                    show_loader_blocking(driver, "⏳ Network seems slow. <br> Retrying the page, Please wait.")
                    loader_shown = True
            
            print("wait for scrip gen tab")
            scrip_gen_tab = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//*[contains(text(),'Scrip Generation')]"))
            )
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", scrip_gen_tab)
            time.sleep(0.5)
            scrip_gen_tab.click()
            print("scrip gen tab clicked")
            time.sleep(1)

            click_success = True
            print("🎯 SUCCESS: 'Scrip Generation' tab clicked.")
            if loader_shown:
                hide_loader(driver) # hide loader if it was shown during retries
                loader_shown = False
            break 

            

        except Exception as e:
            print(f"❌ Attempt {attempt} failed: {e}")
            if attempt < MAX_RETRIES:
                print("🔁 Refreshing page and retrying...\n")
                driver.refresh()
                time.sleep(2)
            else:
                # All retries failed
                if loader_shown:
                    hide_loader(driver)
                
                show_loader_blocking(driver, "❌ The page is taking longer than usual to load.<br> Please try again in a moment.")
                time.sleep(3)
                hide_loader(driver)
                
                raise ElementNotFoundException(
                    section="Scrip Generation Tab",
                    user_message="The page is taking longer than usual to load.<br> Please try again in a moment.",
                    technical_details=f"Failed to click 'Scrip Generation' tab after {MAX_RETRIES} attempts: {e}")

   
    MAX_PAGINATION_RETRIES = 3
    pagination_set = False
    for pag_attempt in range(1, MAX_PAGINATION_RETRIES + 1):
        try:
            dropdown = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "mat-select[role='listbox']")))
            dropdown.click()
            time.sleep(1)

            option_100 = wait.until(EC.element_to_be_clickable((By.XPATH, "//mat-option//span[normalize-space()='100']")))
            option_100.click()
            print("pagination set as 100")
            time.sleep(3)
            pagination_set=True
            break
        except Exception as e:
            print(f"❌ Failed to set pagination for {scheme_name}. Error: {e}")
            if pag_attempt < MAX_PAGINATION_RETRIES:
                print("🔄 Retrying pagination...")
                time.sleep(1)
            else:
                print(f"❌ Failed to set pagination after {MAX_PAGINATION_RETRIES} attempts")
                show_loader_blocking(driver, "❌ The page is taking longer than usual to load. <br> Please try again in a moment.")
                time.sleep(3)
                hide_loader(driver)
                try:
                    driver.back()
                except:
                    pass
                return 0
                    # <-- indicates failure, caller will continue with next scheme
   

    total_matched_rows = 0
    page_counter = 1
    checked_total_amount=0
    show_loader_blocking(
        driver,
        "⏳ Matching ICEGATE data.<br>Please do not click or close this window."
    )

    while True:
        try:
            table = wait.until(EC.presence_of_element_located((By.TAG_NAME, "table")))
            rows = table.find_elements(By.XPATH, ".//tbody/tr")
            rows_on_page = len(rows)
            print(f"  Found {rows_on_page} rows on page {page_counter}.")

            if rows_on_page == 0:
                print("  No more records found.")
                break

        except TimeoutException:
            print(f"  Timeout waiting for table data on page {page_counter}. Ending scan.")
            # raise PageLoadException(
            #     section="Scrip_Gen Table",
            #     user_message="Table did not load fully. Please try again.",
            #     technical_details=f"Timeout waiting for table on page {page_counter}."
            # )
            break
        except StaleElementReferenceException:
            print(f"  Stale elements detected on page {page_counter}. Retrying scan...")
            time.sleep(1)
            continue
        # except Exception as e:
        #     raise PageLoadException(
        #     section="SCrip_Gen_Table",
        #     user_message="The page couldn’t load fully. Please try again.",
        #     technical_details=f"The page is not fully loaded {e}"
        # )

        for index, row in enumerate(rows, start=1):
            try:
                cells = row.find_elements(By.TAG_NAME, "td")
                if len(cells) < 7:
                    continue

                sb_no = cells[1].text.strip()
                sb_date_str = cells[2].text.strip()
                row_port_code = cells[6].text.strip()

                # Parse date
                sb_date = None
                for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
                    try:
                        sb_date = datetime.strptime(sb_date_str, fmt)
                        break
                    except ValueError:
                        continue

                is_match = (
                    sb_no in sb_numbers and
                    row_port_code == port_code 
                    #sb_date and api_start <= sb_date <= api_end
                )

                if is_match:
                    print(f"   ✓ Match found: SB {sb_no} | Port {row_port_code} | Date {sb_date_str}")
                    
                    # Find the mat-checkbox element
                    try:
                        # Try to find the actual input checkbox first
                        checkbox_input = cells[0].find_element(By.XPATH, ".//input[@type='checkbox']")
                        checkbox_container = cells[0].find_element(By.XPATH, ".//mat-checkbox")
                        
                        # Scroll into view
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox_container)
                        time.sleep(0.3)
                        
                        # Check if already checked
                        is_already_checked = checkbox_input.is_selected()
                        
                        if not is_already_checked:
                            # Method 1: Try clicking the label/div (most reliable for Angular Material)
                            try:
                                checkbox_label = cells[0].find_element(By.XPATH, ".//label[contains(@class, 'mat-checkbox-layout')]")
                                driver.execute_script("arguments[0].click();", checkbox_label)
                                time.sleep(0.2)
                                print(f"      → Clicked via label")
                            except:
                                # Method 2: Click the container
                                driver.execute_script("arguments[0].click();", checkbox_container)
                                time.sleep(0.2)
                                print(f"      → Clicked via container")
                            
                            # Verify checkbox is now checked
                            time.sleep(0.3)
                            if checkbox_input.is_selected():
                                print(f"      ✅ Checkbox verified as CHECKED")
                                try:
                                    sb_no = cells[1].text.strip()
                                    amt_text = cells[7].text.strip().replace(',', '').replace('₹', '')
                                    if not amt_text:
                                        print(f"⚠️ Empty sanctioned amount for SB {sb_no}")
                                        continue

                                    sanctioned_amount = float(amt_text)
                                    checked_total_amount += sanctioned_amount
                                    total_matched_rows += 1
                                    print(f"✅ SB No: {sb_no} | Sanctioned Amount: ₹{sanctioned_amount:,.2f}")
                                except Exception as e:
                                    print("exception on checkbox selection", str(e))
                                    pass
                            else:
                                print(f"      ⚠️ Checkbox click may have failed - trying again")
                                
                                # Try one more time with ActionChains
                                try:
                                    actions = ActionChains(driver)
                                    actions.move_to_element(checkbox_container).click().perform()
                                    time.sleep(0.3)
                                    
                                    if checkbox_input.is_selected():
                                        try:
                                            sb_no = cells[1].text.strip()
                                            amt_text = cells[7].text.strip().replace(',', '').replace('₹', '')
                                            if not amt_text:
                                                print(f"⚠️ Empty sanctioned amount for SB {sb_no}")
                                                continue

                                            sanctioned_amount = float(amt_text)
                                            checked_total_amount += sanctioned_amount
                                            total_matched_rows += 1
                                            print(f"✅ SB No: {sb_no} | Sanctioned Amount: ₹{sanctioned_amount:,.2f}")
                                        except:
                                            pass
                                    else:
                                        print(f"      ❌ Checkbox still not checked after retry")
                                except Exception as action_error:
                                    print(f"      ❌ ActionChains failed: {action_error}")
                        else:
                            pass
                            
                    except Exception as checkbox_error:
                        print(f"      ❌ Error handling checkbox: {checkbox_error}")                     
                        continue

            except Exception as e:
                print(f"  ⚠️ Error in row {index} on page {page_counter}: {e}")
                time.sleep(1)
                # raise ElementNotFoundException(
                #         section="Checkbox Handling",
                #         user_message=f"Page is not fully loaded due to slow network, please try later.",
                #         technical_details=str(e)
                #     )

        # Check for Next Button
        try:
            next_button_xpath = "//button[contains(@class,'mat-paginator-navigation-next')]"
            next_button = wait.until(EC.presence_of_element_located((By.XPATH, next_button_xpath)))

            if next_button.is_enabled():
                driver.execute_script("arguments[0].click();", next_button)
                page_counter += 1
                time.sleep(2)
            else:
                break
        except Exception:
            break

    print(f"\n✅ Total matched rows for {scheme_name}: {total_matched_rows}")
    hide_loader(driver)

    if total_matched_rows == 0:
        for sb in sb_data.get("sb_no", []):
         print("⚠️ No matching SBs found for this scheme!")
         print("📌 SB list received from API:")
         print("   →", sb)

        show_loader_blocking(
        driver,
        "⚠️ No matching Shipping Bills found on ICEGATE.\n"
        "Please verify Shipping Bill numbers."
        )
        time.sleep(1)
        hide_loader(driver)

        # return 0
        return total_matched_rows,sb_data
    # --- Step: Fetch API comparison values ---
    port_code = sb_data.get("port_code", "N/A")
    api_total_amount = sb_data.get("total_amount", 0.0)
    api_total_count = sb_data.get("total_count", 0)
    print(f"total matched row",total_matched_rows)
    print(f"checked amount",checked_total_amount)
    # --- Step: Hide loader before showing modal ---
    hide_loader(driver)

    # --- Step: Inject confirmation modal ---
    modal_script = f"""
    if (!document.getElementById('confirmModal')) {{
        var overlay = document.createElement('div');
        overlay.id = 'confirmModal';
        overlay.style.position = 'fixed';
        overlay.style.top = '0';
        overlay.style.left = '0';
        overlay.style.width = '100%';
        overlay.style.height = '100%';
        overlay.style.backgroundColor = 'rgba(0, 0, 0, 0.6)';
        overlay.style.zIndex = '999999';
        overlay.style.display = 'flex';
        overlay.style.alignItems = 'center';
        overlay.style.justifyContent = 'center';
        overlay.innerHTML = `
            <div style="background: white; color: black; padding: 25px 35px; border-radius: 12px; width: 420px; text-align: center; font-family: Arial, sans-serif;">
                <h3 style="margin-bottom: 10px;">Confirm Scrip Generation</h3>
                <p><b>Port Code:</b> {port_code}</p>
                <p><b>SB count from preface portal:</b> {api_total_count}</p>
                <p><b>SB count from ICEGATE:</b> {total_matched_rows}</p>
                <p><b>Total amount from Preface portal:</b> ₹{api_total_amount:,.2f}</p>
                <p><b>Total amount from ICEGATE:</b> ₹{checked_total_amount:,.2f}</p>
                <p style="margin-top: 10px; color: #555;">Please confirm if the above data matches.</p>
                <div style="margin-top: 20px; display: flex; justify-content: space-around;">
                    <button id="confirmOk" style="padding: 8px 18px; background-color: #28a745; color: white; border: none; border-radius: 6px; cursor: pointer;">Confirm</button>
                    <button id="confirmCancel" style="padding: 8px 18px; background-color: #dc3545; color: white; border: none; border-radius: 6px; cursor: pointer;">Cancel</button>
                </div>
            </div>`;
        document.body.appendChild(overlay);
        document.getElementById('confirmOk').onclick = function() {{
            window.userConfirmation = 'ok';
            overlay.remove();
        }};
        document.getElementById('confirmCancel').onclick = function() {{
            window.userConfirmation = 'cancel';
            overlay.remove();
        }};
    }}
    """
    driver.execute_script("window.userConfirmation = null;")
    driver.execute_script(modal_script)

    # --- Step: Wait for manual user response ---
    print("⏸ Waiting for user confirmation on modal...")
    user_choice = None
    while user_choice is None:
        try:
            choice = driver.execute_script("return window.userConfirmation || null;")
            if choice in ["ok", "cancel"]:
                user_choice = choice
            else:
                time.sleep(1)
        except Exception:
            time.sleep(1)

    if user_choice == "cancel":
        print("❌ User cancelled confirmation. Aborting process.")
        show_loader_safe(driver, "⚠️ Unable to proceed. Process cancelled by user.")
        time.sleep(2)
        hide_loader(driver)
        raise UserCancelledAutomationException("Scrip Generation Cancelled by user")
        # raise UserCancelledAutomationException(
        #     section="Scrip Confirmation modal",
        #     user_message="The page is not load fully. Please try again.",
        #     technical_details="Scrip generation cancelled by user"
        # )


    print("✅ User confirmed data, proceeding with scrip generation...")
    driver.execute_script("window.__USER_CONFIRMED_SCRIP__ = true;")

    show_loader_safe(driver, "Generating scrip number... please wait.")
    time.sleep(1)



    # ========================================================================
    # PRODUCTION CODE: Generate Scrip by Clicking Button and Extract from Modal
    # ========================================================================
    # if total_matched_rows > 0:
    #     try:
    #         # Step 1: Click "Create Scrip" button
    #         print("\n🔘 [STEP 1/5] Waiting for 'Create Scrip' button to be clickable...")
    #         try:
    #             create_scrip = wait.until(
    #                 EC.element_to_be_clickable((By.XPATH, "//button[normalize-space()='Create Scrip']"))
    #             )
    #             print("✅ 'Create Scrip' button found!")
                
    #             # Scroll button into view
    #             driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", create_scrip)
    #             time.sleep(1)
                
    #             # Click button
    #             create_scrip.click()
    #             print("✅ 'Create Scrip' button clicked successfully!")
                
    #         except TimeoutException:
    #             print("❌ [ERROR] 'Create Scrip' button not found within timeout period")
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data
    #         except Exception as btn_error:
    #             print(f"❌ [ERROR] Failed to click 'Create Scrip' button: {btn_error}")
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data

    #         # Step 2: Wait for modal to appear (FIXED - handles Angular animation)
    #         print("\n🪟 [STEP 2/5] Waiting for scrip modal to appear...")
            
    #         # Brief pause for click to register
    #         time.sleep(1)
            
    #         try:
    #             # Wait for mat-dialog-container to be present in DOM
    #             print("   Looking for modal in DOM...")
    #             modal = WebDriverWait(driver, 10).until(
    #                 EC.presence_of_element_located(
    #                     (By.XPATH, "//mat-dialog-container[@role='dialog']")
    #                 )
    #             )
    #             print("   ✅ Modal found in DOM")
                
    #             # Wait for Angular Material animation to complete
    #             print("   ⏳ Waiting for modal animation to complete...")
    #             time.sleep(1.5)  # Standard Angular Material animation duration
                
    #             # Verify modal is now visible
    #             if modal.is_displayed():
    #                 print("✅ Scrip modal is visible and ready!")
    #             else:
    #                 print("   ⚠️ Modal in DOM but not visible, waiting longer...")
    #                 WebDriverWait(driver, 5).until(
    #                     lambda d: modal.is_displayed()
    #                 )
    #                 print("✅ Modal is now visible!")
                
    #         except TimeoutException:
    #             print("❌ [ERROR] Scrip modal did not appear in DOM within 10 seconds")
    #             print("   → Checking for error messages...")
                
    #             # Check for error messages on page
    #             try:
    #                 error_msg = driver.find_element(
    #                     By.XPATH, 
    #                     "//div[contains(@class, 'alert-danger') or contains(@class, 'error')]"
    #                 )
    #                 if error_msg.is_displayed():
    #                     print(f"   ⚠️ Error message found: {error_msg.text}")
    #             except NoSuchElementException:
    #                 print("   → No error message found")
                
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data
                
    #         except Exception as modal_error:
    #             print(f"❌ [ERROR] Failed to detect modal: {modal_error}")
    #             import traceback
    #             traceback.print_exc()
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data

    #         # Step 3: Extract Scrip Number from modal (FIXED - improved XPath)
    #         print("\n🔎 [STEP 3/5] Extracting Scrip Number from modal...")
    #         try:
    #             # Method 1: Extract only direct text (exclude copy icon)
    #             print("   Trying primary XPath (direct text extraction)...")
    #             try:
    #                 scrip_container = WebDriverWait(driver, 5).until(
    #                     EC.presence_of_element_located(
    #                         (By.XPATH, "//div[contains(@class, 'scrip-number')]//div[contains(@class, 'pl-2')]")
    #                     )
    #                 )
    #                 # Get only direct text content, ignoring child elements
    #                 scrip_no = driver.execute_script(
    #                     "return arguments[0].childNodes[0].textContent.trim();", 
    #                     scrip_container
    #                 )
    #                 print(f"   ✅ Found via direct text extraction")
                    
    #             except (TimeoutException, Exception):
    #                 # Method 2: Fallback to text-based approach
    #                 print("   ⚠️ Primary method failed, trying fallback...")
    #                 scrip_no_elem = WebDriverWait(driver, 5).until(
    #                     EC.presence_of_element_located(
    #                         (By.XPATH, "//div[contains(text(), 'Scrip Number')]/following-sibling::div")
    #                     )
    #                 )
    #                 # Use JS to get direct text only
    #                 scrip_no = driver.execute_script(
    #                     "return arguments[0].childNodes[0].textContent.trim();", 
    #                     scrip_no_elem
    #                 )
    #                 print(f"   ✅ Found via fallback method")
                
    #             # Validate scrip number
    #             if not scrip_no:
    #                 raise ValueError("Scrip number element found but text is empty")
                
    #             # Verify format (should be numeric)
    #             if not scrip_no.replace('-', '').replace('/', '').isdigit():
    #                 print(f"   ⚠️ Warning: Scrip number has unexpected format: {scrip_no}")
                
    #             print(f"✅ Scrip Number extracted successfully: {scrip_no}")
                
    #         except TimeoutException:
    #             print("❌ [ERROR] Scrip Number element not found in modal")
    #             print("   → Modal opened but scrip number element is missing")
                
    #             # Debug: Print modal content
    #             try:
    #                 modal_text = modal.text
    #                 print(f"   → Modal content: {modal_text[:200]}...")
    #             except:
    #                 pass
                
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data
                
    #         except ValueError as val_error:
    #             print(f"❌ [ERROR] {val_error}")
    #             print("   → Scrip number element exists but contains no text")
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data
                
    #         except Exception as scrip_error:
    #             print(f"❌ [ERROR] Failed to extract scrip number: {scrip_error}")
    #             import traceback
    #             traceback.print_exc()
    #             print("   → Skipping API update for this scheme")
    #             return total_matched_rows,sb_data

    #         # Step 4: Close the modal
    #         print("\n🚪 [STEP 4/5] Attempting to close modal...")
    #         try:
    #             close_btn = modal.find_element(By.XPATH, ".//span[@class='material-icons pointer']")
    #             driver.execute_script("arguments[0].click();", close_btn)
    #             print("✅ Modal closed successfully")
    #             time.sleep(1)
                
    #         except NoSuchElementException:
    #             print("⚠️ [WARNING] Close button not found in modal")
    #             print("   → Trying alternative close methods...")
                
    #             # Try alternative close methods
    #             try:
    #                 # Method 1: ESC key
    #                 from selenium.webdriver.common.keys import Keys
    #                 modal.send_keys(Keys.ESCAPE)
    #                 print("   ✅ Modal closed using ESC key")
    #                 time.sleep(1)
    #             except:
    #                 try:
    #                     # Method 2: Click backdrop
    #                     backdrop = driver.find_element(By.CSS_SELECTOR, ".cdk-overlay-backdrop")
    #                     backdrop.click()
    #                     print("   ✅ Modal closed by clicking backdrop")
    #                     time.sleep(1)
    #                 except:
    #                     print("   ⚠️ Could not close modal, but continuing anyway...")
                        
    #         except Exception as close_error:
    #             print(f"⚠️ [WARNING] Could not close modal: {close_error}")
    #             print("   → Continuing with API update anyway...")

    #         # Step 5: Send Scrip Number to API
    #         print(f"\n📤 [STEP 5/5] Sending Scrip Number to API...")
    #         payload = {
    #             "port_code_id": port_code_id,
    #             "scrip_code": scrip_no
    #         }
            
    #         print(f"   Payload: {json.dumps(payload, indent=2)}")
    #         print(f"   Endpoint: {API_UPDATE_SCRIP}")
            
    #         try:
    #             resp = api_client.post(
    #                API_UPDATE_SCRIP,
    #                json=payload,
    #                timeout=10
    #             )
    #             resp.raise_for_status()
                
    #             print(f"✅ API Update Successful!")
    #             print(f"   Status Code: {resp.status_code}")
                
    #             try:
    #                 response_json = resp.json()
    #                 print(f"   Response: {json.dumps(response_json, indent=2)}")
    #             except json.JSONDecodeError:
    #                 print(f"   Response (text): {resp.text}")
                    
    #         except requests.exceptions.Timeout:
    #             print(f"❌ [ERROR] API request timed out after 10 seconds")
    #             print(f"   → Scrip number '{scrip_no}' was extracted but failed to send to backend")
                
    #         except requests.exceptions.HTTPError as http_error:
    #             print(f"❌ [ERROR] API request failed with HTTP error: {http_error}")
    #             print(f"   Status Code: {resp.status_code}")
    #             try:
    #                 error_response = resp.json()
    #                 print(f"   Error Response: {json.dumps(error_response, indent=2)}")
    #             except:
    #                 print(f"   Error Response (text): {resp.text}")
    #             print(f"   → Scrip number '{scrip_no}' was extracted but failed to send to backend")
                
    #         except requests.exceptions.RequestException as req_error:
    #             print(f"❌ [ERROR] API request failed: {req_error}")
    #             print(f"   → Scrip number '{scrip_no}' was extracted but failed to send to backend")
                
    #         except Exception as api_error:
    #             print(f"❌ [ERROR] Unexpected error during API call: {api_error}")
    #             import traceback
    #             traceback.print_exc()
    #             print(f"   → Scrip number '{scrip_no}' was extracted but failed to send to backend")

    #     except Exception as e:
    #         print(f"\n❌ [CRITICAL ERROR] Unexpected error in scrip generation process: {e}")
    #         import traceback
    #         traceback.print_exc()
    #         print("   → Skipping API update for this scheme")
    #         return total_matched_rows,sb_data

    # ========================================================================
    # TESTING CODE (COMMENTED): Static Scrip Generation
    # Uncomment this block for testing without clicking "Create Scrip" button
    # ========================================================================
    if total_matched_rows > 0:
        print("\n🧪 [TESTING MODE] Generating static scrip number...")
        scrip_code = f"SCR{random.randint(100000, 999999)}"
        # commented scrip send to api for testing purpose
        # payload = {"port_code_id": port_code_id, "scrip_code": scrip_code,"checked_total_amount": checked_total_amount,
        # "checked_total_count": total_matched_rows}
        # print(f"📤 Sending Static Scrip Code: {scrip_code} → API ...")
        # try:
        #     resp = api_client.post(
        #         API_UPDATE_SCRIP,
        #         json=payload,
        #         timeout=10
        #     )
        #     resp.raise_for_status()
        #     print("✅ API Update Response:", resp.json())
        # except Exception as e:
        #     print(f"❌ Failed to send update: {e}")

    return total_matched_rows,sb_data

def handle_scrip_generation(driver, wait, session_data, api_client, status_callback=None):
    """Iterate through schemes, call processing, and navigate back."""
    payload = {"session_id": session_data["session_id"], "process_type": session_data["process_type"]}
    MAX_API_RETRIES = 3
    sb_data = None
    api_loader_shown = False
    # sb_data = {
    #     "port_code": "INMAA4",
    #     "port_code_id": 292,
    #     "start_date": "2023-02-01",
    #     "end_date": "2024-02-12",
    #     "total_amount": 39063,
    #     "total_count": 50,
    #     "sb_no": [
    #         "3913605", "3926901", "3807426", "3844182", "3981612",
    #         "4017211", "4054083", "3981611", "3840928", "3874972",
    #         "3913592", "4091970", "4125118", "4222157", "4160975",
    #         "3644687", "3840941", "3875898", "3926900", "3952564",
    #         "3981127", "3573466", "3575874", "3676234", "3709809",
    #         "3742730", "3743414", "3775641", "3775644", "3804840",
    #         "3644676", "3709808", "4252247", "4323979", "4125269",
    #         "4160974", "4191358", "4343716", "4451844", "4473815",
    #         "4225526", "4323978", "4379855", "4054890", "4091922",
    #         "4251613", "4253188", "4279059", "4315807", "4417444"
    #     ]
    # }
    
    for api_attempt in range(1, MAX_API_RETRIES + 1):
        print(f"\n📡 Fetching SB list from API (attempt {api_attempt}/{MAX_API_RETRIES})...")
        try:
            if api_attempt>1:
                if not api_loader_shown:
                        show_loader_blocking(driver, "⏳ Network seems slow. Retrying connection…")
                        api_loader_shown = True

        
            response = api_client.post(
                API_SB_LIST,
                json=payload,
                timeout=10
            )
            response.raise_for_status()
            sb_data = response.json().get("data")
            print("📦 API SB LIST RESPONSE (FULL):")
            print(json.dumps(response.json(), indent=2))

        except Exception as e:
            print(f"❌ Error fetching SB list: {e}")
            # show_loader_blocking(driver, "❌ Unable to reach the server. Please try again later.")
            # return
            if api_attempt < MAX_API_RETRIES:
                    print("🔄 Retrying API call...")
                    time.sleep(2)
            else:
                # All retries failed
                if api_loader_shown:
                    hide_loader(driver)
                
                show_loader_blocking(driver, "❌ Unable to reach the server. Please try again later.")
                time.sleep(3)
                hide_loader(driver)
                
                raise APIException(
                    section="API - Fetch SB List",
                    user_message="Unable to reach the server. Please try again later.",
                    technical_details=f"Failed to fetch SB list after {MAX_API_RETRIES} attempts: {e}"
                )

    if not sb_data or not sb_data.get("sb_no"):
        print("⚠️ No SB numbers received from API. Exiting early.")
        show_loader_blocking(driver, "⚠️ No data available to process.")
        time.sleep(1)
        hide_loader(driver)
        raise APIException(
            section="API - SB List Validation",
            user_message="No data available to process.",
            technical_details="API returned empty or invalid SB data"
        )
        return
    
    # Navigate to Schemes List
    OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
    try:
        wait.until(EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH)))
        print("✅ Overlay is gone.")
    except TimeoutException:
        print("⚠️ Timeout: Overlay did not disappear, attempting click anyway.")

    # =========================================================
    # Added Retry and Refresh for Credit ledger & scheme count
    # =========================================================
    MAX_RETRIES = 3
    success = False
    loader_shown = False
    show_loader_blocking(driver,"Loading the Dashboard.Please wait")
    loader_shown =True
    for attempt in range(1, MAX_RETRIES + 1):
        print(f"--- Attempt {attempt} of {MAX_RETRIES} ---")

        try:
            if attempt > 1:
                if not loader_shown:
                    show_loader_blocking(driver, "⏳ Network seems slow.<br> Refreshing page and retrying…")
                    loader_shown = True
            # Step 1: Wait for and click the Ledger Card
            print("Waiting for Ledger Card...")
            ledger_card = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
            )
            ledger_card.click()
            time.sleep(1)
            
            # Step 2: Wait for the schemeCount element
            print("Waiting for schemeCount element to load...")
            option = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//h2[@id='schemeCount']"))
            )
            option.click()
            time.sleep(1)

            # Success - hide loader if shown
            success = True
            if loader_shown:
                hide_loader(driver)
            print("✅ Successfully completed Credit Ledger and schemeCount click.")
            break

        except (TimeoutException, NoSuchElementException) as e:
            print(f"❌ Attempt {attempt} failed: {type(e).__name__} - {e}")
            
            if attempt < MAX_RETRIES:
                # Show loader only after first attempt fails
                if not loader_shown and attempt == 1:
                    show_loader_blocking(driver, "⏳ Network seems slow. Refreshing page and retrying…")
                    loader_shown = True
                else:
                    # Update loader message for subsequent retries
                    show_loader_blocking(driver, f"⏳ Retry attempt {attempt + 1} of {MAX_RETRIES}…")

                print("🔄 Refreshing page and retrying...")
                driver.refresh()
                time.sleep(2)
            else:
                # Final attempt failed
                if loader_shown:
                    hide_loader(driver)
                show_loader_blocking(driver, "❌ Network seems slow, please try again later.")
                time.sleep(0.5)
                hide_loader(driver)
                print(f"❌ Maximum retries ({MAX_RETRIES}) reached. Operation failed.")
                raise ElementNotFoundException(
                    section="Credit Ledger / Scheme Count",
                    user_message="The page is taking longer than usual to load.<br> Please try again in a moment.",
                    technical_details=f"Failed to click Credit Ledger/schemeCount after {MAX_RETRIES} attempts: {e}"
                )

    # if not success:
    #     print("❌ Failed to complete Ledger Card and schemeCount click after all retries.")
    #     return

    time.sleep(1)

    if len(driver.window_handles) > 1:
        driver.switch_to.window(driver.window_handles[-1])
    
     # =========================================================
    # 4. LOAD SCHEME LIST - ADD RETRY LOGIC
    # =========================================================
    # Iterate through schemes
    SCHEME_CONTAINER_XPATH = "//div[@class='row scheme-list']"
    SCHEME_CARD_XPATH = SCHEME_CONTAINER_XPATH + "/div"
    MAX_SCHEME_LOAD_RETRIES = 3
    scheme_cards = None
    scheme_loader_shown = False
    for scheme_attempt in range(1, MAX_SCHEME_LOAD_RETRIES + 1):
        print(f"\n⏳ Loading scheme list (attempt {scheme_attempt}/{MAX_SCHEME_LOAD_RETRIES})...")
        try:
            if scheme_attempt>1:
                 if not scheme_loader_shown:
                    show_loader_blocking(driver, "⏳ Loading schemes. Please wait…")
                    scheme_loader_shown = True
        
            scheme_cards = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
            num_schemes = len(scheme_cards)
            if scheme_loader_shown:
                hide_loader(driver)
                scheme_loader_shown = False
            print(f"Found {num_schemes} scheme(s) to process.")
            break
        except Exception as e:
            print(f"❌ Could not find scheme list container. Exiting scheme processing. Error: {e}")
            if scheme_attempt < MAX_SCHEME_LOAD_RETRIES:
                print("🔄 Refreshing and retrying...")
                driver.refresh()
                time.sleep(2)
            else:
                # All retries failed
                if scheme_loader_shown:
                    hide_loader(driver)
                
                show_loader_blocking(driver, "❌ The page is taking longer than usual to load. <br> Please try again in a moment.")
                time.sleep(3)
                hide_loader(driver)
                
                raise PageLoadException(
                    section="Scheme List",
                    user_message="The page is taking longer than usual to load. <br>Please try again in a moment.",
                    technical_details=f"Could not load scheme list after {MAX_SCHEME_LOAD_RETRIES} attempts: {e}"
                )

    total_schemes_processed = 0
    SCHEME_DETAILS_TITLE_XPATH = "//div[contains(text(),'Overview')]"
    # =========================================================
    # 5. PROCESS EACH SCHEME
    # =========================================================
    for i in range(num_schemes):
        try:
            scheme_cards_refreshed = wait.until(EC.presence_of_all_elements_located((By.XPATH, SCHEME_CARD_XPATH)))
            if i >= len(scheme_cards_refreshed):
                print(f"⚠️ Index {i} is out of bounds after refresh. Terminating loop.")
                break

            scheme_index = i + 1
            scheme_title_element = driver.find_element(
                By.XPATH, f"{SCHEME_CARD_XPATH}[{scheme_index}]//div[contains(@class, 'scheme-title')]"
            )
            scheme_name = scheme_title_element.text.strip()
        except Exception as e:
            print(f"⚠️ Could not get scheme name: {e}")
            scheme_name = f"Scheme {i + 1} (Name Unknown)"

        # ==============================================================================
        # Added retry and Refresh, showloader messages to view Complete Details button
        # ==============================================================================
        BUTTON_XPATH = f"{SCHEME_CARD_XPATH}[{scheme_index}]//button[normalize-space()='View Complete Details']"
        MAX_BUTTON_RETRIES = 3
        btn_success = False
        btn_loader_shown = False
        
        for btn_attempt in range(1, MAX_BUTTON_RETRIES + 1):
            print(f"🟦 Attempt {btn_attempt}/{MAX_BUTTON_RETRIES} → Clicking 'View Complete Details' for {scheme_name}")

            try:
                complete_detail_btn = driver.find_element(By.XPATH, BUTTON_XPATH)
                wait.until(EC.element_to_be_clickable((By.XPATH, BUTTON_XPATH)))
                complete_detail_btn.click()
                time.sleep(1)
                print("✅ complete_detail_btn clicked")
                
                driver.switch_to.window(driver.window_handles[-1])
                
                # Hide loader if it was shown
                if btn_loader_shown:
                    hide_loader(driver)
                    
                btn_success = True
                break 
                
            except Exception as e:
                print(f"❌ Attempt {btn_attempt} failed for button click. Error: {e}")
                
                if btn_attempt < MAX_BUTTON_RETRIES:
                    # Show loader only after first failure
                    if not btn_loader_shown and btn_attempt == 1:
                        show_loader_blocking(driver, f"⏳ Loading {scheme_name}. Please wait…")
                        btn_loader_shown = True
                    else:
                        # Update loader message for further retries
                        show_loader_blocking(driver, f"⏳ Network seems slow. Retrying the page, Please wait…")
                    
                    print("🔄 Refreshing page and retrying...")
                    driver.refresh()
                    time.sleep(2)
                    
                    try:
                        wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
                    except Exception as refresh_error:
                        print(f"⚠️ Could not locate scheme container after refresh: {refresh_error}")
                else:
                    # Final failure
                    if btn_loader_shown:
                        hide_loader(driver)
                    
                    show_loader_blocking(driver, "The page is taking longer than usual to load.<br> Please try again later.")
                    print(f"❌ All retries failed for View Complete Details button for {scheme_name}.")
                    break

        # Only proceed if button click was successful
        if not btn_success:
            print(f"⚠️ Skipping processing for {scheme_name} due to button click failure.")
            continue

        # Process the scheme
        try:
            # 🔁 RESET confirmation flag BEFORE processing this scheme
            driver.execute_script("window.__USER_CONFIRMED_SCRIP__ = false;")
            matched_count,sb_data = process_scheme_data(driver, wait, sb_data, scheme_name, api_client, status_callback)
            # old code three lines
            # if matched_count > 0:
            #     total_schemes_processed += 1
            #  navigate_back_to_scheme_list(driver, wait)   
            
            if matched_count > 0:
                total_schemes_processed += 1

            # 🔑 ONLY go back if NO records matched OR user cancelled
            user_confirmed = driver.execute_script(
                "return window.__USER_CONFIRMED_SCRIP__ === true;"
            )

            if matched_count == 0 or not user_confirmed:
                navigate_back_to_scheme_list(driver, wait)

            # driver.back()
            # time.sleep(1)
            # wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_DETAILS_TITLE_XPATH)))
            # driver.back()
            # time.sleep(1)
            # try:
            #     wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            #     print(f"✅ Successfully returned to Scheme List for next iteration.")
            # except Exception as e:
            #     print(f"⚠️ Could not verify scheme details page: {e}")
                # raise PageLoadException(
                #     section="Navigation - Back to Scheme List",
                #     user_message="The page is taking longer than usual to load. Please try again later.",
                #     technical_details="Could not navigate back to scheme list"
                # )

        except UserCancelledAutomationException:
            print(f"⚠️ User cancelled automation for {scheme_name}. Stopping all processing.")
            raise  # Re-raise to propagate to main()
            
        except Exception as e:
            print(f"❌ Failed to process or navigate back for {scheme_name}. Terminating loop. Error: {e}")
            try:
                driver.back()
                time.sleep(1)
                wait.until(EC.visibility_of_element_located((By.XPATH, SCHEME_CONTAINER_XPATH)))
            except:
                pass
            break

    print(f"\n✅ Processing complete. Total schemes processed: {total_schemes_processed}/{num_schemes}")
    # Return sb_data so that main() does not treat it as failure
    return matched_count,sb_data
   

def fetch_and_submit_scrip_details(driver, wait, api_total_amount, expected_sb_list, API_UPDATE_SCRIP, api_client,
                                   test_date="20.08.2025", max_retries=3,port_code_id=None,checked_total_amount=None,checked_total_count=None,):
    """
    Fetch Scrip Details from IceGate table, validate SB list, and submit Scrip No + Expiry Date to API
    """
        
    def normalize_date(v):
        if not v:
            return ""
        return (
            v.replace("\u200b", "")
            .replace("\xa0", "")
            .replace("/", ".")
            .replace("-", ".")
            .strip()
        )

    def normalize_amount(v):
        if not v:
            return 0
        return int(float(
            v.replace("₹", "")
            .replace(",", "")
            .replace("\u200b", "")
            .replace("\xa0", "")
            .strip()
        ))

    
    MAX_RETRIES = 2
    loader_shown = False
    show_loader_blocking(driver,"Loading scrip Details Tab...")
    loader_shown=True
    for attempt in range(1, MAX_RETRIES + 1):
        try:

            if attempt > 1 and not loader_shown:
                show_loader_blocking(driver, "⏳ Network seems slow.<br> Retrying the page, Please wait…")
                loader_shown = True
            # Wait for tab to be present
            scrip_details_tab = wait.until(
                EC.presence_of_element_located((By.XPATH, "//div[@role='tab'][.//div[contains(text(),'Scrip Details')]]"))
            )
            # Scroll the tab into view first
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", scrip_details_tab)

            # Try multiple click methods
            click_successful = False

            # Method 1: JavaScript click (most reliable when element is intercepted)
            try:
                driver.execute_script("arguments[0].click();", scrip_details_tab)
                time.sleep(1)

                # WAIT FOR TABLE HEADER CHANGE
                try:
                    WebDriverWait(driver, 20).until(
                        EC.visibility_of_element_located((
                            By.XPATH, "//th[contains(text(),'Scrip No')]"
                        ))
                    )
                    print("✅ Scrip Details table loaded")
                except:
                    print("❌ Scrip Details table did NOT load")
                    continue
                click_successful = True
            except Exception as js_error:
                print(f"⚠️ JS click failed: {js_error}")
                pass

            # Method 2: ActionChains click (if JS failed)
            if not click_successful:
                try:
                    from selenium.webdriver import ActionChains
                    actions = ActionChains(driver)
                    actions.move_to_element(scrip_details_tab).click().perform()
                    click_successful = True
                except Exception as action_error:
                    print(f"⚠️ ActionChains click failed: {action_error}")
                    pass

            # Method 3: Regular click (last resort)
            if not click_successful:
                try:
                    scrip_details_tab.click()
                    click_successful = True
                except Exception as regular_error:
                    print(f"⚠️ Regular click failed: {regular_error}")
                    pass
            if click_successful:
                print("🎯 Scrip Details tab clicked successfully")
                if loader_shown:
                    hide_loader(driver)
                    loader_shown = False
                break
                # click failed  refresh the page and retry
            print("scrip details tab click failed and retrying...")
            driver.refresh()
        except Exception as e:
            print(f"❌ Failed to locate 'Scrip Details' tab on attempt{attempt}: Error: {e}")
            if attempt == MAX_RETRIES:
                show_loader_blocking(driver, "The page is taking longer than usual to load.<br> Please try again later")
                time.sleep(0.1)  # give user time to see message
                hide_loader(driver)
                raise ElementNotFoundException(
                    section="Scrip_Details tab",
                    user_message="The page couldn’t load fully. Please try again.",
                    technical_details=f"Unable to click Scrip_Details tab,{e}"
                )
            return [], "SCHEME_TAB_NOT_FOUND"
    try:
    
        print("🔄 Sorting Issue Date column (DESC)...")

        header_xpath = "//th[contains(@class,'mat-column-scripIssueDate')]"
        header_el = wait.until(EC.element_to_be_clickable((By.XPATH, header_xpath)))

        # Click until aria-sort becomes "descending"
        for _ in range(5):
            driver.execute_script(
            "arguments[0].scrollIntoView({block:'center'});", header_el
            )
            aria_sort = header_el.get_attribute("aria-sort")

            if aria_sort == "descending":
                print("✅ Issue Date sorted (descending)")
                break

            driver.execute_script("arguments[0].click();", header_el)
            time.sleep(1)

            # Re-fetch header (Angular re-renders DOM)
            header_el = driver.find_element(By.XPATH, header_xpath)
        else:
                print("⚠️ Issue Date sorting did not reach descending order")

    except Exception as sort_err:
        print(f"⚠️ Could not sort Issue Date column: {sort_err}")
       
    show_loader_blocking(driver, "🔍 Searching for matching Scrip details...")

    for attempt in range(1, max_retries + 1):
        try:
            if attempt > 1:
                show_loader_blocking(driver, f"🔄 Retrying Scrip fetch (Attempt {attempt}/{max_retries})...")

            print(
                f"\n📌 Looking for rows with Date = {test_date}, Amount = {api_total_amount} (Attempt {attempt}/{max_retries})")

            rows = driver.find_elements(By.XPATH, "//table//tbody/tr")
            header = driver.find_elements(By.XPATH, "//table//th")
            header_text = " ".join(h.text for h in header)

            if "Scrip No" not in header_text:
                print("❌ Wrong table loaded. Retrying...")
                continue

            if not rows:
                raise ValueError("No table rows found on page")

            for row in rows:
                cols = row.find_elements(By.TAG_NAME, "td")
                if len(cols) < 7:
                    continue

                scrip_no = cols[0].text.strip()
                # issue_date = cols[1].text.strip()
                # expiry_date = cols[2].text.strip()
                # amount = cols[3].text.replace("₹", "").replace(",", "").strip()

                # # Check issue date and amount
                # if issue_date != test_date or float(amount) != float(api_total_amount):
                #     continue
                raw_issue_date = cols[1].text.strip()
                raw_expiry_date = cols[2].text.strip()
                raw_amount = cols[3].text.strip()

                issue_date = normalize_date(raw_issue_date)
                expiry_date = normalize_date(raw_expiry_date)
                expiry_date_api = datetime.strptime(expiry_date, "%d.%m.%Y").strftime("%Y-%m-%d")

                amount = normalize_amount(raw_amount)
                api_amount = normalize_amount(str(api_total_amount))
                
                # print(f"📅 Expiry Date for API (YYYY-MM-DD): {expiry_date_api}")

                # Debug prints (optional)
                # print("DEBUG ISSUE_DATE:", repr(issue_date))
                # print("DEBUG TEST_DATE:", repr(normalize_date(test_date)))
                # print("DEBUG AMOUNT:", amount, "API:", api_amount)

                # Correct matching condition
                if issue_date != normalize_date(test_date):
                    continue

                if amount != api_amount:
                    continue


                # Click 'View SB's' and fetch SB list
                try:
                    show_loader_blocking(driver, f"📋 Validating SB list for Scrip {scrip_no}...")

                    view_sb_link = cols[-1].find_element(By.XPATH, ".//a[text()=\"View SB's\"]")
                    driver.execute_script(
                            "arguments[0].scrollIntoView({block:'center'});", view_sb_link
                    )

                    # Try clicking with JavaScript first to avoid interception
                    try:
                        driver.execute_script("arguments[0].click();", view_sb_link)
                    except Exception as e:
                        # If intercepted, scroll into view and retry
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", view_sb_link)
                        time.sleep(0.5)
                        driver.execute_script("arguments[0].click();", view_sb_link)
                        print("view sb link clicked")
                    time.sleep(1)

                    popup = wait.until(
                        EC.visibility_of_element_located((By.XPATH, "//mat-dialog-container[@role='dialog']")))
                    sb_elements = popup.find_elements(By.XPATH, ".//ul/li")
                    popup_sb_list = [li.text.strip() for li in sb_elements]

                    # Validate SB list
                    print("Expected sb list:",expected_sb_list)
                    print("Pop_up sb list:", popup_sb_list)
                    if not all(sb in popup_sb_list for sb in expected_sb_list):
                        print(f"❌ SB list mismatch for Scrip {scrip_no} → skipping row")
                        try:
                            close_btn = popup.find_element(By.XPATH, "//span[@class='material-icons pointer']")
                            driver.execute_script("arguments[0].click();", close_btn)
                            time.sleep(0.5)
                        except:
                            pass
                        continue

                    # Close modal
                    try:
                        close_btn = popup.find_element(By.XPATH, "//span[@class='material-icons pointer']")
                        driver.execute_script("arguments[0].click();", close_btn)
                        time.sleep(0.5)
                    except:
                        pass

                except NoSuchElementException as nse:
                    print(f"❌ View SB's button not found for Scrip {scrip_no}: {nse}")
                    continue

                except TimeoutException as te:
                    print(f"⚠️ Popup did not appear for Scrip {scrip_no}: {te}")
                    try:
                        # Try to close any open popups
                        driver.find_element(By.XPATH, "//span[@class='material-icons pointer']").click()
                    except:
                        pass
                    continue

                except Exception as eci:
                    print(f"⚠️ Element blocked for Scrip {scrip_no}: {eci}")
                    hide_loader(driver)
                    raise ElementNotFoundException(
                        section="Scrip Details - View SB's Button",
                        user_message="Click is intercepted:Do not click or close the window. Please try again.",
                        technical_details=f"ElementClickInterceptedException on View SB's button for Scrip {scrip_no}"
                    )

                except Exception as e:
                    print(f"❌ Error fetching SB list for Scrip {scrip_no}: {e}")
                    try:
                        # Try to close popup if it's open
                        driver.find_element(By.XPATH, "//span[@class='material-icons pointer']").click()
                    except:
                        pass
                    continue

                # If all validations passed
                print(f"✅ MATCH FOUND: Scrip No: {scrip_no}, Expiry Date: {expiry_date}, Amount: {amount}")
                row_details = {
                    "scrip_no": scrip_no,
                    "scrip_expiry": expiry_date_api,
                    "issue_date": issue_date,
                    "amount": amount,
                    "sb_list": popup_sb_list
                }

                # Submit scrip details to api
                
                payload = {
                    "port_code_id": port_code_id,
                    "scrip_code": scrip_no,
                    "scrip_expiry": expiry_date_api, # ✅ YYYY-MM-DD
                    "checked_total_amount": checked_total_amount,
                    "checked_total_count": checked_total_count
                }
            
                show_loader_blocking(driver, f"📤 Submitting Scrip details ")
                try:
                    response = api_client.post(API_UPDATE_SCRIP, json=payload, timeout=10)
                    print(f"API status code: {response.status_code}")
                    # print response
                    response_json= None
                    try:
                        response_json = response.json()
                        print("📨 API Response body:")
                        print(json.dumps(response_json, indent=2))
                    except ValueError:
                        print("📨 API Response (raw text):")
                        print(response.text)
                    # ❗ Raise only AFTER printing response
                    response.raise_for_status()
                    # ✅ SUCCESS LOADER
                    hide_loader(driver)
                    show_loader_safe(driver, "✅ Scrip details submitted successfully!")
                    time.sleep(1)
                    print(f"✅ API submitted successfully for Scrip {scrip_no}")
                    # hide_loader(driver)
                    return {"row_details": row_details, "api_response": response.json()}

                except requests.exceptions.Timeout:
                    print(f"⚠️ API timeout for Scrip {scrip_no}")
                    hide_loader(driver)
                    show_loader_blocking(
                            driver,
                            "⚠️ Failed to submit scrip details.<br>Please try again."
                    )
                    time.sleep(2)
                    hide_loader(driver)
                    raise APIException(
                        section="API Submission",
                        user_message="The server took too long to respond. Please try again.",
                        technical_details=f"API timeout when submitting Scrip {scrip_no}"
                    )

                except requests.exceptions.HTTPError as http_err:
                    print(f"❌ API HTTP error for Scrip {scrip_no}: {http_err}")
                    hide_loader(driver)
                    show_loader_blocking(
                        driver,
                        "❌ Failed to submit scrip details."
                    )
                    time.sleep(2)
                    hide_loader(driver)
                    raise APIException(
                        section="API Submission",
                        user_message=f"Server returned an error. Please contact support.",
                        technical_details=f"HTTP {response.status_code}: {str(http_err)}"
                    )

                except requests.exceptions.RequestException as api_error:
                    print(f"❌ Failed to submit API for Scrip {scrip_no}: {api_error}")
                    hide_loader(driver)
                    show_loader_blocking(
                        driver,
                        "❌ Network seems slow.Please try again"
                    )
                    time.sleep(2)
                    hide_loader(driver)
                    raise APIException(
                        section="API Submission",
                        user_message="Failed to submit data to server. Please check your connection and try again.",
                        technical_details=f"RequestException: {str(api_error)}"
                    )

            # If no matching row found in this attempt
            print(f"⚠️ No matching row found in attempt {attempt}")

            if attempt < max_retries:
                print(f"🔄 Refreshing page and retrying...")
                driver.refresh()
                time.sleep(3)
                # Wait for table to reload
                try:
                    WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, "//table//tbody/tr"))
                    )
                except TimeoutException:
                    print(f"⚠️ Table did not reload after refresh")
                    if attempt == max_retries - 1:
                        hide_loader(driver)
                        raise ElementNotFoundException(
                            section="Scrip Details Table",
                            user_message="Unable to load the Scrip details table. Please try again later.",
                            technical_details="Table did not appear after page refresh"
                        )
            else:
                print("❌ No matching row found after all attempts.")
                hide_loader(driver)
                raise ElementNotFoundException(
                    section="Scrip Details",
                    user_message=f"No Scrip found matching Date: {test_date} and Amount: {api_total_amount}. Please verify the details.",
                    technical_details=f"No matching row after {max_retries} attempts"
                )

        except (ElementNotFoundException, APIException):
            # Re-raise custom exceptions to be handled by caller
            raise

        except ValueError as ve:
            print(f"⚠️ Value error during Scrip fetch (Attempt {attempt}/{max_retries}): {ve}")

            if attempt < max_retries:
                print(f"🔄 Refreshing page and retrying in 3 seconds...")
                try:
                    driver.refresh()
                    time.sleep(3)
                    WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, "//table//tbody/tr"))
                    )
                except Exception as refresh_error:
                    print(f"⚠️ Error refreshing page: {refresh_error}")
            else:
                hide_loader(driver)
                raise ElementNotFoundException(
                    section="Scrip Details Table",
                    user_message="Unable to find Scrip details table. Please try again.",
                    technical_details=str(ve)
                )

        except Exception as e:
            print(f"⚠️ Unexpected error during Scrip fetch (Attempt {attempt}/{max_retries}): {e}")

            if attempt < max_retries:
                print(f"🔄 Refreshing page and retrying in 3 seconds...")
                try:
                    driver.refresh()
                    time.sleep(3)
                    WebDriverWait(driver, 10).until(
                        EC.presence_of_element_located((By.XPATH, "//table//tbody/tr"))
                    )
                except Exception as refresh_error:
                    print(f"⚠️ Error refreshing page: {refresh_error}")
            else:
                hide_loader(driver)
                raise NetworkException(
                    section="Scrip Details Fetch",
                    user_message="An unexpected error occurred. Please try again later.",
                    technical_details=f"Unexpected error after {max_retries} attempts: {str(e)}"
                )

    # Should not reach here, but for safety
    hide_loader(driver)
    return None
# def navigate_back_to_scheme_list(driver, wait):
#     # 1) From Scrip Details → go to Scrip Generation tab
#     try:
#         scrip_gen_tab = wait.until(
#             EC.element_to_be_clickable((By.XPATH, "//div[contains(text(),'Scrip Generation')]"))
#         )
#         driver.execute_script("arguments[0].click();", scrip_gen_tab)
#         time.sleep(1)
#     except:
#         print("⚠️ Could not click 'Scrip Generation' tab")

#     # 2) From Scrip Generation → go to Overview tab
#     try:
#         overview_tab = wait.until(
#             EC.element_to_be_clickable((By.XPATH, "//div[contains(text(),'Overview')]"))
#         )
#         driver.execute_script("arguments[0].click();", overview_tab)
#         time.sleep(1)
#     except:
#         print("⚠️ Could not click 'Overview' tab")

#     # 3) Back to Scheme List
#     # try:
#     #     driver.back()  # Exit Scheme Details Window
#     #     time.sleep(1)
#     #     wait.until(EC.visibility_of_element_located((By.XPATH, "//h5[contains(text(),'Scheme')]")))
#     # except:
#     #     print("⚠️ Could not return back to Scheme List")
#     try:
#         time.sleep(1)

#         # ✅ SAFETY CHECK — did we really reach Scheme List?
#         if "available-schemes" not in driver.current_url:
#             print("⚠️ Back navigation failed, forcing Scheme List URL")
#             driver.get(
#                 "https://foservices.icegate.gov.in/#/credit-ledger/available-schemes"
#             )

#         # ✅ FINAL GUARANTEE — wait for Scheme List DOM
#         wait.until(
#             EC.presence_of_element_located(
#                 (By.XPATH, "//div[@class='row scheme-list']")
#             )
#         )

#         time.sleep(3)

#         print("✅ Successfully returned to Scheme List")

#     except Exception as e:
#         print(f"⚠️ Failed to navigate back to Scheme List: {e}")
def navigate_back_to_scheme_list(driver, wait):
    """
    Reliable navigation back to Scheme List with retries and proper loader handling.
    Affects ONLY navigation back logic.
    """

    MAX_RETRIES = 3
    loader_shown = False

    for attempt in range(1, MAX_RETRIES + 1):
        print(f"🔙 Navigating back to Scheme List (attempt {attempt}/{MAX_RETRIES})")

        try:
            # 🔹 Always hide any previous loader before new step
            try:
                hide_loader(driver)
                loader_shown = False
            except:
                pass

            # ===============================
            # STEP 1: Go to Scrip Generation
            # ===============================
            show_loader_blocking(driver, "🔙 Returning to Scrip Generation tab...")
            loader_shown = True

            scrip_gen_tab = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//div[contains(text(),'Scrip Generation')]"))
            )
            driver.execute_script("arguments[0].click();", scrip_gen_tab)
            time.sleep(1)

            hide_loader(driver)
            loader_shown = False

            # ===============================
            # STEP 2: Go to Overview
            # ===============================
            show_loader_blocking(driver, "🔙 Returning to Overview tab...")
            loader_shown = True

            overview_tab = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//div[contains(text(),'Overview')]"))
            )
            driver.execute_script("arguments[0].click();", overview_tab)
            time.sleep(1)

            hide_loader(driver)
            loader_shown = False

            # ===============================
            # STEP 3: Ensure Scheme List
            # ===============================
            show_loader_blocking(driver, "🔙 Loading Scheme List...")
            loader_shown = True

            # If Angular routing failed, force URL
            if "available-schemes" not in driver.current_url:
                driver.get("https://foservices.icegate.gov.in/#/credit-ledger/available-schemes")

            wait.until(
                EC.presence_of_element_located(
                    (By.XPATH, "//div[@class='row scheme-list']")
                )
            )

            hide_loader(driver)
            loader_shown = False

            print("✅ Successfully returned to Scheme List")
            return  # ✅ EXIT FUNCTION SUCCESSFULLY

        except Exception as e:
            print(f"⚠️ Navigation attempt {attempt} failed: {e}")

            try:
                hide_loader(driver)
                loader_shown = False
            except:
                pass

            if attempt < MAX_RETRIES:
                show_loader_blocking(
                    driver,
                    "⏳ Network seems slow. Retrying navigation…"
                )
                loader_shown = True
                time.sleep(2)
                driver.refresh()
                time.sleep(2)
            else:
                show_loader_blocking(
                    driver,
                    "❌ The page is taking too long to respond.Please try again later."
                )
                time.sleep(3)
                hide_loader(driver)
                print("❌ Failed to navigate back to Scheme List after retries")
                return


def main(data=None,api_client=None,ui_callback=None, status_callback=None):
    #Main automation logic.
    driver = None
    def update_ui(message, level="info"):
        """Safely update UI if callback is provided"""
        if ui_callback:
            try:
                ui_callback(message, level)
            except Exception as e:
                print(f"⚠️ UI update failed: {e}")
    cancellation_occurred = False
    try:
        if data:
            print("✅ Received data from WebSocket trigger:")
            print(json.dumps(data, indent=2))
            session_data = {
                "session_id": data.get("session_id"),
                "process_type": data.get("process_type")
            }
            govt_website_url = data.get("govt_website_url", "https://foservices.icegate.gov.in/#/login")
        else:#check this logic is needed or not.
            print("⚠️ No data provided. Running in manual test mode.")
            session_id = input("Enter session ID: ")
            process_type = input("Enter process type: ")
            govt_website_url = "https://foservices.icegate.gov.in/#/login"
            session_data = {
                "session_id": session_id,
                "process_type": process_type
            }
        creds = fetch_credentials(session_data,api_client)
        if not creds:
            print("❌ Cannot continue without credentials.")
            raise Exception("Failed to fetch credentials")
        username = creds["credentials"]["username"]
        password = creds["credentials"]["password"]
        # ============================================================
        # 3. SETUP CHROME OPTIONS (FIXED)
        # ============================================================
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
        
        # Additional stability options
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
        prefs = {
            "profile.managed_default_content_settings.images": 2,
            "profile.default_content_setting_values.images": 2
        }
        chrome_opts.add_experimental_option("prefs", prefs)
        
        # Suppress console logs
        chrome_opts.add_experimental_option('excludeSwitches', ['enable-logging'])
        
        print(f"🔧 Chrome profile directory: {user_data_dir}")
        # try:
        #     service = Service(ChromeDriverManager().install())
        #     driver = webdriver.Chrome(service=service, options=chrome_opts)
        #     # ✅ INITIALIZE CONFIRMATION FLAG (VERY IMPORTANT)
        #     driver.execute_script("window.__USER_CONFIRMED_SCRIP__ = false;")
        #     # driver.set_network_conditions(
        #     #     offline=False,
        #     #     latency=2000,                # 800 ms delay
        #     #     download_throughput=20 * 1024,   # 50 KB/s
        #     #     upload_throughput=10 * 1024      # 20 KB/s
        #     # )
        #     print("✅ Chrome driver initialized via webdriver_manager")
        # except Exception as e1:
        #     print(f"⚠️ webdriver_manager failed: {e1}, trying direct initialization...")
        #     try:
        #         driver = webdriver.Chrome(options=chrome_opts)
        #         # ✅ INITIALIZE CONFIRMATION FLAG
        #         driver.execute_script("window.__USER_CONFIRMED_SCRIP__ = false;")
        #         # driver.set_network_conditions(
        #         #     offline=False,
        #         #     latency=2000,                # 800 ms delay
        #         #     download_throughput=10 * 1024,   # 50 KB/s
        #         #     upload_throughput=20 * 1024      # 20 KB/s
        #         # )
        #         print("✅ Chrome driver initialized directly")
        #     except Exception as e2:
        #         print(f"❌ Direct initialization also failed: {e2}")
        #     except Exception as e_general:
        #     # Catch-all for any unexpected errors
        #         print(f"❌ Unexpected error during driver initialization: {e_general}")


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
        # driver.implicitly_wait(10)
        update_ui("🌐Loading ICEGATE website...", "warning")
        driver.maximize_window()    
        wait = WebDriverWait(driver, 60)
        # =======================================
        # Added Retry, Show_loader for URl loading
        # =======================================
        MAX_NAV_RETRIES = 3
        page_loaded = False
        loader_shown =False
        show_loader_blocking(driver, "⏳ Establishing connection with the ICEGATE portal…")
        loader_shown = True
        for attempt in range(MAX_NAV_RETRIES):
            try:
                
                if attempt == 0 and not loader_shown:
                    show_loader_blocking(driver, "⏳ Loading ICEGATE page, please wait...")
                    loader_shown = True
                print(f"📍 Navigation attempt {attempt + 1}/{MAX_NAV_RETRIES}")
                driver.get(govt_website_url)
                WebDriverWait(driver, 10).until(
                    lambda d: d.execute_script("return document.readyState") == "complete"
                )
                time.sleep(2)
                print("✅ Page loaded successfully")
                page_loaded = True
                if loader_shown:
                    hide_loader(driver)
                break  # Exit loop if successful
            except Exception as nav_error:
                print(f"⚠️ Navigation error on attempt {attempt + 1}: {nav_error}")
                if attempt < MAX_NAV_RETRIES - 1:
                    if not loader_shown and attempt==0:
                        show_loader_blocking(driver,"Network seems slow.<br> Retrying...Please wait.")
                        loader_shown= True
                    else:
                        show_loader_blocking(driver, f"⏳ The icegate page is taking too long to respond.<br> Retrying.. please wait...")
                    print(f"🔄 Retrying in 3 seconds...")
                    time.sleep(3)
                else:
                    if loader_shown:
                        hide_loader(driver)
                        show_loader_blocking(driver,"Network seems slow. Please try again later")
                        print("❌ Failed to load page after all retries")

        if not page_loaded:
            # raise Exception(f"Failed to navigate to {govt_website_url} after {MAX_NAV_RETRIES} attempts")
            raise PageLoadException(
                section="Login page Navigation",
                user_message="The page could not be loaded, due to slow network. Please try again later.",
                technical_details=f"Failed to navigate to {govt_website_url} after {MAX_NAV_RETRIES} attempts."
            )
        update_ui("✅ ICEGATE website loaded successfully!", "success") 
        OVERLAY_XPATH = "//div[contains(@class, 'overlay') and contains(@style, 'z-index: 99999')]"
        try:
            WebDriverWait(driver, 10).until(
                EC.invisibility_of_element_located((By.XPATH, OVERLAY_XPATH))
            )
        except TimeoutException:
            print("ℹ️ No overlay detected")
        except Exception as e:
            print(f"⚠️ Overlay check failed: {e}, continuing...")
        try:
            popup = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
            )
            try:
                close_btn = popup.find_element(By.CSS_SELECTOR, ".close")
                close_btn.click()
            except:
                try:
                    driver.execute_script("arguments[0].remove();", popup)
                except:
                    print("⚠️ Could not remove popup, continuing...")
        except TimeoutException:
            print("ℹ️ No popup to remove")
        except Exception as e:
            print(f"⚠️ Popup removal failed: {e}, continuing...")
            # raise ElementNotFoundException(
            #     section="Login_Pop up ",
            #     user_message="The page couldn’t load fully. Please try again.",
            #     technical_details=f"Popup removal failed {e}"
            # )

        # ===========================================================
        # Added Retry, Refresh and Show_loader messagee to Login form
        # ===========================================================
        MAX_LOGIN_RETRIES=3
        login_successful =False
        icegate_element = None
        loader_shown= False
        show_loader_blocking(
            driver,
            "⏳ Loading ICEGATE login page…Please wait."
        )
        loader_shown = True

        for attempt in range(MAX_LOGIN_RETRIES):
            print(f"🔄 Login attempt {attempt + 1}/{MAX_LOGIN_RETRIES}")
            try:
                icegate_element = WebDriverWait(driver, 30).until(
                    EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
                )
                print("✅ Login form found!")
                login_successful= True
                if loader_shown:
                # Hide loader if it was shown
                    hide_loader(driver)   
                break  # ✅ Exit loop on success
                
            except TimeoutException:
                print(f"❌ Login form not found (attempt {attempt + 1}/{MAX_LOGIN_RETRIES})")
                
                if attempt < MAX_LOGIN_RETRIES - 1:
                    if not loader_shown and attempt == 0:
                        show_loader_blocking(driver, "⏳ ICEGATE login form not found.<br> Retrying...Please wait.")
                        loader_shown = True
                else:
                # Update loader message for subsequent retries
                    show_loader_blocking(driver, f"⏳ Retry attempt {attempt + 1} of {MAX_LOGIN_RETRIES}...")
            print("🔄 Refreshing page and retrying in 5 seconds...")
            time.sleep(2)
            driver.refresh()
            time.sleep(2)  # Wait for page to reload
                    
                    # ✅ Re-check for overlays/popups after refresh
            try:
                popup = WebDriverWait(driver, 3).until(
                    EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
                )
                driver.execute_script("arguments[0].remove();", popup)
                print("✅ Removed popup after refresh")
            except:
                pass
            else:
                    show_loader_blocking(driver, "❌ ICEGATE login failed after multiple attempts.<br> Please try again later.")
                    print("❌ Login form not found after all retries.")
                    time.sleep(0.5)  # keep loader visible for a few seconds
                    hide_loader(driver)
                    raise Exception("Login form not found after multiple retries and refreshes")

        # ✅ Check if we actually found the login form
        if not icegate_element:
             raise Exception("Failed to locate login form element")



        try:
            login_box = driver.find_element(By.CSS_SELECTOR, "#login-box")
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", login_box)
            time.sleep(1)
        except Exception as e:
            print(f"⚠️ Could not scroll: {e}, continuing...")
        try:
            icegate_element.clear()
            icegate_element.send_keys(username)
            password_field = driver.find_element(By.ID, "password")
            password_field.clear()
            password_field.send_keys(password)
            login_btn = driver.find_element(By.CSS_SELECTOR, ".btn.login")
            login_btn.click()
        except Exception as e:
            print(f"❌ Error entering credentials: {e}")
            raise
        time.sleep(2)
        try:
            WebDriverWait(driver, 30).until(
                EC.visibility_of_element_located((By.XPATH, "//h5[normalize-space()='eScrip - Credit Ledger']"))
            )
            login_successful=True
        except TimeoutException:
            print("⚠️ Dashboard element not found, but continuing...")
            time.sleep(2)
        if not login_successful:
            raise Exception("login failed")
        # show_loader_blocking(driver, "⏳ Matching ICEGATE data.<br> Please do not click or close this window.")
        time.sleep(1)  # small pause to ensure JS executes properly

        show_loader_safe(driver, "⏳ Scrip generation started.<br> Please do not click or close this window.")
        try:
            matched_count,sb_data = handle_scrip_generation(driver, wait, session_data, api_client, status_callback)
        except UserCancelledAutomationException:
            print("ℹ️ User clicked CANCEL. Stopping automation cleanly.")
            cancellation_occurred = True
            return
        # check user click confirm button on scrip confirmation modal
        user_confirmed = driver.execute_script(
            "return window.__USER_CONFIRMED_SCRIP__ === true;"
        )


        # handle_scrip_generation(driver, wait, session_data,api_client, status_callback)
        hide_loader(driver)
        if not matched_count:
            print("⚠️ Scrip Generation did not complete. Skipping Scrip Details comparison.")
            return
        show_loader_safe(driver, "✅ Scrip generated successfully!")
        time.sleep(3)
        hide_loader(driver)
        # ============ ONLY RUN SCRIP DETAILS FETCHING IF USER CLICKED CONFIRM BUTTON==============
        if user_confirmed:
            show_loader_safe(driver, "⏳ Fetching Scrip Details From 'Scrip Details' Tab...")
        # =========================
        # Testing purpose added hardcoded manual sb list
        # =======================
        MANUAL_SB_LIST = ["3913605", "3926901", "3807426", "3844182", "3981612",
                "4017211", "4054083", "3981611", "3840928", "3874972",
                "3913592", "4091970", "4125118", "4222157", "4160975",
                "3644687", "3840941", "3875898", "3926900", "3952564",
                "3981127", "3573466", "3575874", "3676234", "3709809",
                "3742730", "3743414", "3775641", "3775644", "3804840",
                "3644676", "3709808", "4252247", "4323979", "4125269",
                "4160974", "4191358", "4343716", "4451844", "4473815",
                "4225526", "4323978", "4379855", "4054890", "4091922",
                "4251613", "4253188", "4279059", "4315807", "4417444",
        ]
        
        # fetching scrip details exceuted only if user clicked
        # ---------------------------------------------------
        if user_confirmed:
            # ENSURE we are still inside Scheme Details window

            show_loader_safe(driver, "⏳ Fetching Scrip Details From 'Scrip Details' Tab...")
            
            result = fetch_and_submit_scrip_details(
                driver=driver,
                wait=wait,
                api_total_amount=sb_data["total_amount"],
                expected_sb_list=MANUAL_SB_LIST,
                API_UPDATE_SCRIP=API_UPDATE_SCRIP,
                api_client=api_client,
                port_code_id=sb_data.get("port_code_id"),
                test_date="20.08.2025"
            )
            # ==========================================
            # PRODUCTION USE OR CURRENT DATE And Real SBS
            # ==========================================
            # if user_confirmed:

            #     show_loader_safe(driver, "⏳ Fetching Scrip Details...")
            
            # UNCOMMENT THE BELOW CODE BLOCK F
            # today_date = datetime.today().strftime("%d.%m.%Y")

            # result = fetch_and_submit_scrip_details(
            #     driver=driver,
            #     wait=wait,
            #     api_total_amount=sb_data["total_amount"],
            #     expected_sb_list=sb_data["sb_no"],
            #     API_UPDATE_SCRIP=API_UPDATE_SCRIP,
            #     api_client=api_client,
            #     test_date=today_date
            # )
        else:
            show_loader_safe(driver, "⚠️ Process cancelled by user.<br> No further actions will be executed.")
            time.sleep(2)
            return

        hide_loader(driver)
        if result:
            show_loader_blocking(driver,"✅ Scrip Details Submitted Successfully!")
        else:
            show_loader_safe(driver, "⚠️ Scrip Details Not Found!") 
            # raise UserCancelledAutomationException("User cancelled scrip generation")   
        # ============================
        # GO BACK AFTER THIRD FLOW ONLY
        # ============================
        # if user_confirmed:
        #     print("🔙 Navigating back after Scrip Details flow...")

        #     # Go from Scrip Details → Scrip Generation
        #     driver.back()
        #     time.sleep(1)
        #     wait.until(EC.visibility_of_element_located(
        #         (By.XPATH, "//div[contains(text(),'Scrip Generation')]")
        #     ))

        #     # Go from Scrip Generation → Scheme Overview
        #     driver.back()
        #     time.sleep(1)
        #     wait.until(EC.visibility_of_element_located(
        #         (By.XPATH, "//div[contains(text(),'Overview')]")
        #     ))

        #     # Go from Overview → Scheme List
        #     driver.back()
        #     time.sleep(1)
        #     wait.until(EC.visibility_of_element_located(
        #         (By.XPATH, "//div[@class='row scheme-list']"))
        #     )
        #     time.sleep(1)

        #     print("🔙 Successfully returned to Scheme List")


        #     hide_loader(driver)

        #     if result:
        #         show_loader_safe(driver, "✅ Scrip Details Submitted Successfully!")
        #     else:
        #         show_loader_safe(driver, "⚠️ Scrip Details Not Found!")
        if user_confirmed:
            print("🔙 Navigating back after Scrip Details flow...")

            navigate_back_to_scheme_list(driver, wait)

            if result:
                show_loader_safe(driver, "✅ Scrip Details Submitted Successfully!")
            else:
                show_loader_safe(driver, "⚠️ Scrip Details Not Found!")




        print("\n✅ Automation completed successfully!")
    except UserCancelledAutomationException as e:
        # ✅ NEW: Mark cancellation but don't call status_callback yet
        print(f"ℹ️ User cancelled automation: {e}")
        cancellation_occurred = True  
        hide_loader(driver)
    except WebDriverException as e:
        print("❌ WebDriver Error:", e)
        raise
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        if driver:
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
        
        if cancellation_occurred:
            print("📤 Sending cancellation status after browser close...")
            if status_callback:
                # try:
                #     status_callback('scrip_canceled', 'Scrip Generation Cancelled')
                #     print("📤 Status callback sent: scrip_canceled")
                # except Exception as callback_error:
                #     print(f"⚠️ Failed to send status callback: {callback_error}")

            # ✅ Now re-raise the exception to propagate to run_automation()
            # raise UserCancelledAutomationException("Scrip Generation Cancelled by user")
                status_callback('scrip_canceled', 'Scrip Generation Cancelled')
            return
def run_second_icegate_automation(data=None,ui_callback=None, status_callback=None):
    print("  🚀 SECOND ICEGATE AUTOMATION - STARTING")
    
    api_client = get_api_client()
    main(data,api_client,ui_callback,status_callback)
    
    print("  ✅ SECOND ICEGATE AUTOMATION - COMPLETED")
    
if __name__ == "__main__":
    run_second_icegate_automation()