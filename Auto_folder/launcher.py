# import time
# from selenium import webdriver
# from selenium.webdriver.chrome.service import Service
# from selenium.webdriver.chrome.options import Options
# from selenium.webdriver.support.ui import WebDriverWait
# from selenium.webdriver.support import expected_conditions as EC
# from selenium.webdriver.common.by import By
# from selenium.common.exceptions import TimeoutException
# from webdriver_manager.chrome import ChromeDriverManager
# import chromedriver_autoinstaller
#
# from Auto_folder import first_icegate, second_icegate, Third_ebrc
#
# from Auto_folder.first_icegate import run_first_icegate_automation
# from Auto_folder.second_icegate import run_second_icegate_automation
# from Auto_folder.Third_ebrc import run_third_ebrc_automation
#
# chromedriver_autoinstaller.install()
#
# def wait_for_session_data(driver, timeout=600):
#     """Waits for session_id and process_type in localStorage"""
#     print("🔎 Waiting for session data from Preface portal...")
#     start = time.time()
#     while time.time() - start < timeout:
#         session_id = driver.execute_script("return window.localStorage.getItem('session_id')")
#         process_type = driver.execute_script("return window.localStorage.getItem('process_type')")
#         if session_id and process_type:
#             print("\n✅ Session data found!")
#             print(f"Session ID: {session_id}")
#             print(f"Process Type: {process_type}")
#             return {"session_id": session_id, "process_type": process_type}
#         time.sleep(1)
#     raise TimeoutException("⏰ session_id and process_type not found within timeout")
#
# def main():
#     print("🚀 Launching Preface Portal to detect process type...\n")
#
#     chrome_opts = Options()
#     chrome_opts.add_argument("--incognito")
#
#     driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_opts)
#     driver.maximize_window()
#     driver.get("http://192.168.1.14:3000")
#
#     try:
#         session_data = wait_for_session_data(driver)
#         driver.quit()  # close the initial browser after reading data
#
#         process_type = session_data["process_type"].upper().strip()
#
#         print(f"\n🔧 Detected Process Type → {process_type}")
#
#         # Launch the corresponding automation
#         if process_type == "ICEHATE":
#             print("▶ Starting first automation:icegate table fetching")
#             run_first_icegate_automation()
#
#         elif process_type == "ICEGATE":
#             print("▶ Starting second automation:scrip generation")
#             run_second_icegate_automation()
#
#         elif process_type == "DGFT":
#             print("▶ Starting third automation:ebrc details fetching")
#             run_third_ebrc_automation()
#
#         else:
#             print(f"❌ Unknown process type: {process_type}")
#
#     except TimeoutException:
#         print("❌ Could not detect session data in time.")
#         driver.quit()
#     except Exception as e:
#         print(f"❌ Unexpected error: {e}")
#         driver.quit()
#
# if __name__ == "__main__":
#     main()

import time
import json
import websocket  # pip install websocket-client
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
import chromedriver_autoinstaller

from Auto_folder.first_icegate import run_first_icegate_automation
from Auto_folder.second_icegate import run_second_icegate_automation
from Auto_folder.Third_ebrc import run_third_ebrc_automation


chromedriver_autoinstaller.install()

# --------------------------------------------------------------------
# NEW SOCKET-BASED SESSION FETCH
# --------------------------------------------------------------------
def get_session_data_from_socket(ws_url, timeout=60):
    """Connects to the WebSocket and waits for session_id and process_type."""
    session_data = {}

    def on_message(ws, message):
        print("📩 Message from server:", message)
        try:
            data = json.loads(message)
            if "session_id" in data and "process_type" in data:
                session_data.update(data)
                ws.close()
        except json.JSONDecodeError:
            print("⚠️ Non-JSON message received:", message)

    def on_error(ws, error):
        print("❌ WebSocket error:", error)

    def on_close(ws, close_status_code, close_msg):
        print("🔌 WebSocket closed.")

    print(f"🔗 Connecting to WebSocket → {ws_url}")
    ws = websocket.WebSocketApp(ws_url, on_message=on_message, on_error=on_error, on_close=on_close)

    # Run WebSocket client in blocking mode for a fixed timeout
    start = time.time()
    while not session_data and (time.time() - start < timeout):
        ws.run_forever()
        time.sleep(1)

    if not session_data:
        raise TimeoutException("⏰ No session data received from socket in time.")

    print("✅ Session data received from socket:", session_data)
    return session_data


# --------------------------------------------------------------------
# MAIN
# --------------------------------------------------------------------
def main():
    print("🚀 Launching Preface Portal to detect process type via socket...\n")

    chrome_opts = Options()
    chrome_opts.add_argument("--incognito")

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_opts)
    driver.maximize_window()
    driver.get("http://192.168.1.14:3000")

    try:
        # 👇 Update this URL to match your backend WebSocket endpoint
        ws_url = "ws://192.168.1.14:3000/ws/session"
        session_data = get_session_data_from_socket(ws_url)

        driver.quit()  # close browser after we get data

        process_type = session_data["process_type"].upper().strip()
        print(f"\n🔧 Detected Process Type → {process_type}")

        # Launch the corresponding automation
        if process_type == "ICEHATE":
            print("▶ Starting first automation: icegate table fetching")
            run_first_icegate_automation()

        elif process_type == "ICEGATE":
            print("▶ Starting second automation: scrip generation")
            run_second_icegate_automation()

        elif process_type == "DGFT":
            print("▶ Starting third automation: ebrc details fetching")
            run_third_ebrc_automation()

        else:
            print(f"❌ Unknown process type: {process_type}")

    except TimeoutException as e:
        print(str(e))
        driver.quit()
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        driver.quit()


if __name__ == "__main__":
    main()
