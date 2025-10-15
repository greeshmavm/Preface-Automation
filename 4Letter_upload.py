import re
import time
import json
from urllib.parse import urlparse

import requests
import tempfile
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import WebDriverException, TimeoutException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.by import By
from datetime import datetime

# ------------------ XPATH DEFINITIONS ------------------
ESANCHIT_XPATH_OPTIONS = [
    "//a[normalize-space()='eSANCHIT']",
    "//a[contains(@class,'mat-tree-node') and .//span[normalize-space()='eSANCHIT']]//button",
    "//a[contains(@class,'mat-tree-node') and .//span[normalize-space()='eSANCHIT']]",
    "//span[normalize-space()='eSANCHIT']",
    "//button[contains(@class,'mat-icon-button') and (ancestor::a//span[normalize-space()='eSANCHIT'] or following::span[normalize-space()='eSANCHIT'])]",
    "//div[.//span[normalize-space()='eSANCHIT']]//button",
]

ESANCHIT_APP_LINK_XPATH = "//a[normalize-space()='eSANCHIT' and not(contains(@class, 'mat-tree-node'))]"
UPLOAD_DOC_BUTTON_XPATH = "//button[normalize-space()='Upload Documents']"
FILE_INPUT_FIELD_XPATH = "//input[@id='fileIn']"
SERVICES_CARD_XPATH = "//h5[normalize-space()='Services']"


def wait_for_session_details(driver):
    """Wait indefinitely for session_id and process_type to appear in localStorage."""
    print("⏳ Waiting for session details (no timeout)...")

    while True:
        try:
            session_id = driver.execute_script("return window.localStorage.getItem('session_id');")
            process_type = driver.execute_script("return window.localStorage.getItem('process_type');")
        except WebDriverException as e:
            print(f"⚠️ WebDriver error: {e}")
            time.sleep(2)
            continue

        if session_id and process_type:
            print(f"✅ Session details found! Session ID: {session_id}, Process Type: {process_type}")
            return {"session_id": session_id, "process_type": process_type}
    time.sleep(1)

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
            print("API Response OK. Credentials fetched.")
            print(f"   Start Date: {data['data']['start_date']}")
            print(f"   End Date: {data['data']['end_date']}")
            print(f"   Username: {creds['username']}")
            print(f"   Password: {creds['password']}")

            return data["data"]
        else:
            print("❌ API returned error:", data.get("message", "Unknown error"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to connect to API or request error: {e}")
        return None

# ------------------ API HELPERS ------------------
def fetch_transfer_letter_file(session_data):
    """Fetch the file URL for upload from local API."""
    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/transfer-letter/get-file"
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
    }
    try:
        print("📡 Fetching transfer letter file details...")
        response = requests.post(api_url, json=payload, timeout=10)
        print("response:",response)
        response.raise_for_status()
        data = response.json()
        if data.get("type") == "success":
            file_url = data["data"]["file_url"]
            print(f"✅ File URL retrieved: {file_url}")
            return data["data"]
        else:
            print("❌ API returned error:", data.get("message"))
            return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Error fetching file URL: {e}")
        return None


# def download_temp_file(file_url):
#     """Download file to a temporary directory and return its local path."""
#     try:
#         print("⬇️ Downloading file from URL...")
#         response = requests.get(file_url, stream=True, timeout=20)
#         response.raise_for_status()
#         temp_dir = tempfile.gettempdir()
#         local_path = os.path.join(temp_dir, os.path.basename(file_url))
#         with open(local_path, "wb") as f:
#             for chunk in response.iter_content(1024):
#                 f.write(chunk)
#         print(f"✅ File downloaded to: {local_path}")
#         return local_path
#     except Exception as e:
#         print(f"❌ Failed to download file: {e}")
#         return None
#
def download_temp_file(file_url):
    """Download file to a temporary directory and return its safe local path."""
    try:
        print("⬇️ Downloading file from URL...")
        response = requests.get(file_url, stream=True, timeout=20)
        response.raise_for_status()
        print("response:",response)

        temp_dir = tempfile.gettempdir()

        # 1️⃣ Extract filename without query params
        parsed_url = urlparse(file_url)
        raw_filename = os.path.basename(parsed_url.path)

        # 2️⃣ Remove or replace invalid characters (Windows-safe)
        safe_filename = re.sub(r'[<>:"/\\|?*\x00-\x1F]', '_', raw_filename)

        # 3️⃣ Optionally trim very long filenames (Windows max path = 255 chars)
        if len(safe_filename) > 150:
            name, ext = os.path.splitext(safe_filename)
            safe_filename = name[:100] + "_trimmed" + ext

        local_path = os.path.join(temp_dir, safe_filename)

        # 4️⃣ Write to disk
        with open(local_path, "wb") as f:
            for chunk in response.iter_content(1024):
                f.write(chunk)

        print(f"✅ File downloaded to: {local_path}")
        return local_path

    except Exception as e:
        print(f"❌ Failed to download file: {e}")
        return None


def login_to_icegate(driver, wait, username, password, child_window):
    """Perform IceGate login."""
    try:
        driver.switch_to.window(child_window)
        time.sleep(3)
        # Remove blocking popup
        try:
            popup = WebDriverWait(driver, 5).until(
                EC.presence_of_element_located((By.ID, "ym-auto-pop-up-content"))
            )
            driver.execute_script("arguments[0].remove();", popup)
        except TimeoutException:
            pass

        icegate_element = WebDriverWait(driver, 30).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, "#icegateId"))
        )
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
        print("Login completed.")
    except Exception as e:
        print(f"[ERROR] IceGate login failed: {e}")
        raise



def update_icegate_status(session_data, status="success"):
    """Update ICEGATE upload status after successful upload."""
    api_url = "http://192.168.1.33:8000/api/v1/reconciliation/transfer-letter/update-icegate-status"
    payload = {
        "session_id": session_data["session_id"],
        "process_type": session_data["process_type"],
        "status": status,
    }
    try:
        print("📤 Updating ICEGATE upload status...")
        response = requests.post(api_url, json=payload, timeout=10)
        response.raise_for_status()
        data = response.json()
        print(f"✅ ICEGATE status updated: {data.get('message')}")
    except requests.exceptions.RequestException as e:
        print(f"⚠️ Failed to update ICEGATE status: {e}")


# ------------------ MAIN AUTOMATION ------------------
def navigate_and_upload_esanchit(driver, wait, local_file_path, session_data):
    try:
        print("2️⃣ Opening 'Services' menu...")
        services_card = wait.until(EC.element_to_be_clickable((By.XPATH, SERVICES_CARD_XPATH)))
        services_card.click()
        print("✅ 'Services' clicked. Waiting for menu...")
        time.sleep(2)

        driver.execute_script("window.scrollBy(0, 300);")
        print("⬇️ Scrolled to make eSANCHIT visible.")
        time.sleep(1)

        # --- eSANCHIT MENU CLICK ---
        print("3️⃣ Clicking 'eSANCHIT' menu option...")
        dropdown_clicked = False
        for xpath in ESANCHIT_XPATH_OPTIONS:
            try:
                element = wait.until(EC.presence_of_element_located((By.XPATH, xpath)))
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
                driver.execute_script("arguments[0].click();", element)
                time.sleep(1)
                if driver.find_elements(By.XPATH, ESANCHIT_APP_LINK_XPATH):
                    dropdown_clicked = True
                    break
            except Exception:
                continue

        if not dropdown_clicked:
            print("⚠️ Fallback JS click for eSANCHIT...")
            dropdown = driver.execute_script("""
                return Array.from(document.querySelectorAll('a.mat-tree-node span'))
                .find(el => el.textContent.trim() === 'eSANCHIT')?.closest('a');
            """)
            if dropdown:
                driver.execute_script("arguments[0].click();", dropdown)
            else:
                raise Exception("❌ eSANCHIT element not found.")

        # --- CLICK eSANCHIT LINK ---
        esanchit_links = driver.find_elements(By.XPATH, ESANCHIT_APP_LINK_XPATH)
        if not esanchit_links:
            raise Exception("No eSANCHIT app link found.")
        esanchit_link = esanchit_links[0]
        driver.execute_script("arguments[0].removeAttribute('target')", esanchit_link)
        driver.execute_script("arguments[0].click();", esanchit_link)
        print("✅ eSANCHIT app link clicked.")
        time.sleep(5)

        # --- SWITCH WINDOW ---
        for handle in driver.window_handles:
            driver.switch_to.window(handle)
            if "icegate.gov.in/esanchit/home" in driver.current_url:
                print("✅ Switched to eSANCHIT portal.")
                break

        # --- UPLOAD FILE ---
        print("5️⃣ Clicking 'Upload Documents'...")
        upload_btn = wait.until(EC.element_to_be_clickable((By.XPATH, UPLOAD_DOC_BUTTON_XPATH)))
        upload_btn.click()
        print("✅ 'Upload Documents' dialog opened.")

        file_input = wait.until(EC.presence_of_element_located((By.XPATH, FILE_INPUT_FIELD_XPATH)))
        file_input.send_keys(local_file_path)
        print(f"📤 File selected: {os.path.basename(local_file_path)}")
        time.sleep(3)  # Let browser process the selection

        # ✅ SEND SUCCESS STATUS TO API (without clicking submit)
        update_icegate_status(session_data, status="success")
        print("✅ Success status sent to API (file selected, not submitted).")

    except Exception as e:
        print(f"❌ Upload failed: {e}")



# ------------------ ENTRY POINT ------------------
if __name__ == "__main__":
    driver = None
    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()))
        driver.maximize_window()
        wait = WebDriverWait(driver, 30)

        driver.get("http://192.168.1.14:3000")
        parent_window = driver.current_window_handle

        session_data = wait_for_session_details(driver)
        if not session_data:
            exit()

        api_data = fetch_credentials(session_data)
        if not api_data:
            exit()

        username = api_data["credentials"]["username"]
        password = api_data["credentials"]["password"]

        # Switch to IceGate tab and login
        child_window = None
        for handle in driver.window_handles:
            if handle != parent_window:
                child_window = handle
                break

        if child_window:
            login_to_icegate(driver, wait, username, password, child_window)
        else:
            print("[ERROR] IceGate tab not found.")

        # Get file URL + download
        file_data = fetch_transfer_letter_file(session_data)
        if not file_data:
            print("❌ File fetch failed.")
            exit()

        local_file_path = download_temp_file(file_data["file_url"])
        if not local_file_path:
            print("❌ File download failed.")
            exit()

        # ✅ Upload file on eSANCHIT (and send success to API automatically)
        navigate_and_upload_esanchit(driver, wait, local_file_path, session_data)

    except Exception as e:
        print(f"[CRITICAL] Error occurred: {e}")
    finally:
        if driver:
            driver.quit()
