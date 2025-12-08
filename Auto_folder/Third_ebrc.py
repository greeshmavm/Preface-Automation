"""Third DGFT Automation"""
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
from desktop_app.config import API_SESSION_DATA,EXPECTED_CAPTCHA_LENGTH
from Auto_folder.api_client import get_api_client

def show_loader_safe(driver, message="Automation running... please wait."):
    """Show a non-blocking loader overlay."""
    script = f"""
    if (!document.getElementById('customLoader')) {{
        var loader = document.createElement('div');
        loader.id = 'customLoader';
        loader.style.position = 'fixed';
        loader.style.top = '0';
        loader.style.left = '0';
        loader.style.width = '100%';
        loader.style.height = '100%';
        loader.style.backgroundColor = 'rgba(0, 0, 0, 0.3)';
        loader.style.zIndex = '10';
        loader.style.pointerEvents = 'none';
        loader.style.display = 'flex';
        loader.style.flexDirection = 'column';
        loader.style.alignItems = 'center';
        loader.style.justifyContent = 'center';
        loader.style.color = 'white';
        loader.style.fontSize = '22px';
        loader.style.fontFamily = 'Arial, sans-serif';
        loader.innerHTML = `
            <div style="border: 6px solid #f3f3f3;
                        border-top: 6px solid #3498db;
                        border-radius: 50%;
                        width: 50px;
                        height: 50px;
                        animation: spin 1s linear infinite;">
            </div>
            <p style="margin-top: 15px;">{message}</p>
        `;
        var style = document.createElement('style');
        style.innerHTML = `
        @keyframes spin {{
            0% {{ transform: rotate(0deg); }}
            100% {{ transform: rotate(360deg); }}
        }}
        `;
        document.head.appendChild(style);
        document.body.appendChild(loader);
    }}
    """
    driver.execute_script(script)

def show_loader_nonblocking(driver, message):
    js = f"""
    var loader = document.getElementById('prefaceLoader');
    if (!loader) {{
        loader = document.createElement('div');
        loader.id = 'prefaceLoader';
        loader.style.position = 'fixed';
        loader.style.top = '0';
        loader.style.left = '0';
        loader.style.width = '100%';
        loader.style.height = '100%';
        loader.style.backgroundColor = 'rgba(0, 0, 0, 0.7)';
        loader.style.zIndex = '2147483647';
        loader.style.display = 'flex';
        loader.style.flexDirection = 'column';
        loader.style.alignItems = 'center';
        loader.style.justifyContent = 'center';
        loader.style.color = 'white';
        loader.style.fontSize = '22px';
        loader.style.fontFamily = 'Arial, sans-serif';
        loader.style.textAlign = 'center';
        loader.style.pointerEvents = 'none';  // 🟢 allow clicks to pass through
        document.body.appendChild(loader);
    }}
    loader.innerHTML = '<div>' + arguments[0] + '</div>';
    loader.style.display = 'flex';
    """
    driver.execute_script(js, message)

def hide_loader(driver):
    js_code = """
    try {
        let loader = document.getElementById('prefaceLoader');
        if (loader) loader.remove();
    } catch (e) {
        console.error("❌ Error hiding loader:", e);
    }
    """
    driver.execute_script(js_code)

API_SESSION_BRC = "api/v1/reconciliation/shipping/bill/list/brc"
API_SUBMIT_DGFT = "api/v1/reconciliation/dgft/details/update"

def setup_tesseract():
    """ Auto-configure Tesseract path based on operating system """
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
        return False
    
    return True

import os
setup_tesseract()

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


def preprocess_captcha(img):
    """ Clean captcha image for OCR. """
    img = img.convert("L")
    img = img.point(lambda x: 0 if x < 140 else 255, "1")
    img = img.filter(ImageFilter.SHARPEN)
    img = img.resize((img.width * 2, img.height * 2))
    return img


def dgft_login(driver, wait, creds):
    """ DGFT login with OCR captcha & credentials from API. """
    try:
        login_link = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "#skip")))
        driver.execute_script("arguments[0].click();", login_link)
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


def fetch_iec_number(driver, wait, current_handle=None, max_retries=3):
    """Fetch IEC Number from DGFT portal."""
    for attempt in range(1, max_retries + 1):
        try:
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
            return iec_number
        except Exception as e:
            print(f"⚠️ Failed to fetch IEC number (Attempt {attempt}): {e}")
            if attempt < max_retries:
                print("🔄 Refreshing page and retrying...")
                driver.refresh()
                time.sleep(2)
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
        return 0


def main(data=None,api_client=None,ui_callback=None):
    """ Main DGFT automation logic."""
    driver = None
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

         
        # ============================================================
        # 4. INITIALIZE CHROME DRIVER
        # ============================================================
        try:
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=chrome_opts)
            print("✅ Chrome driver initialized via webdriver_manager")
        except Exception as e:
            print(f"⚠️ webdriver_manager failed: {e}, trying direct initialization...")
            try:
                driver = webdriver.Chrome(options=chrome_opts) 
                print("✅ Chrome driver initialized directly")
            except Exception as e2:
                print(f"❌ Direct initialization also failed: {e2}")
                raise Exception(f"Failed to initialize Chrome driver: {e2}")
        # driver.implicitly_wait(10)
        driver.maximize_window()
        wait = WebDriverWait(driver, 60)
        MAX_NAV_RETRIES = 3
        page_loaded = False
        for attempt in range(MAX_NAV_RETRIES):
            try:
                print(f"📍 Navigation attempt {attempt + 1}/{MAX_NAV_RETRIES}")
                driver.get(govt_website_url)
                # Simple wait for page load
                print("⏳ Waiting for page to load (10 seconds)...")
                time.sleep(2)
                print("✅ Page loaded successfully")
                page_loaded = True
                break  # Exit loop if successful
            except Exception as nav_error:
                print(f"⚠️ Navigation error on attempt {attempt + 1}: {nav_error}")
                if attempt < MAX_NAV_RETRIES - 1:
                    print(f"🔄 Retrying in 3 seconds...")
                    time.sleep(2)
                else:
                    print("❌ Failed to load page after all retries")

        if not page_loaded:
            raise Exception(f"Failed to navigate to {govt_website_url} after {MAX_NAV_RETRIES} attempts")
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

            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    WebDriverWait(driver, PAGE_LOAD_TIMEOUT).until(
                        lambda d: d.execute_script('return document.readyState') == 'complete',
                        message="Page did not reach 'complete' state within the timeout."
                    )
                    wait_element = WebDriverWait(driver, PAGE_ELEMENT_TIMEOUT)
                    
                    services_menu = wait_element.until(
                        EC.presence_of_element_located((By.XPATH, "//a[normalize-space()='Services']"))
                    )
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", services_menu)
                    ActionChains(driver).move_to_element(services_menu).perform()
                    services_menu.click()
                    
                    break

                except (TimeoutException, NoSuchElementException):
                    if attempt < MAX_RETRIES:
                        driver.refresh()
                        time.sleep(1)
                    else:
                        raise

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
                raise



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