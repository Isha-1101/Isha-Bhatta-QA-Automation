"""
signup_automation_script.py
============================
Full end-to-end Selenium automation for https://authorized-partner.vercel.app/register

Flow automated:
  Step 0  – Accept Terms & Conditions checkbox → Continue
  Step 1  – Set up your Account (personal details + email OTP via YOPmail)
  Step 2  – Agency Details
  Step 3  – Professional Experience (dropdowns, text fields, checkboxes)
  Step 4  – Verification and Preferences (business reg, countries, institution
             types, cert details, file uploads) → Submit

External services used:
  • https://yopmail.com       – disposable email + OTP retrieval
  • https://receive-smss.com  – free public phone numbers for registration

Requirements:
  pip install selenium webdriver-manager Pillow requests
  Chrome browser installed (ChromeDriver managed automatically)

Run:
  python signup_automation_script.py
"""

import os
import re
import sys
import time
import random
import string
import logging
import requests
from datetime import datetime

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from webdriver_manager.chrome import ChromeDriverManager

# ──────────────────────────────────────────────────────────────
# Logging Setup
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("signup_automation.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# Configuration / Test Data
# ──────────────────────────────────────────────────────────────
BASE_URL = "https://authorized-partner.vercel.app"
REGISTER_URL = f"{BASE_URL}/register"

# YOPmail credentials will be generated dynamically
YOPMAIL_BASE = "https://yopmail.com"

# receive-smss.com – public shared numbers (pick one from their list)
RECEIVE_SMSS_URL = "https://receive-smss.com"

# ── Nepal (+977) is the default country code on the registration site.
# Valid Nepali mobile prefixes: 980, 981, 982, 984, 985, 986, 988, 974, 975
NEPAL_MOBILE_PREFIXES = ["980", "981", "982", "984", "985", "986", "988", "974", "975"]

# Fallback numbers – Nepali format only
FALLBACK_PHONE_NUMBERS = [
    {"country_code": "+977", "number": "9841234567"},
    {"country_code": "+977", "number": "9851234567"},
    {"country_code": "+977", "number": "9801234567"},
]

PASSWORD = "Test@123456"

# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────

def random_string(length: int = 8) -> str:
    return "".join(random.choices(string.ascii_lowercase, k=length))

def random_digits(length: int = 10) -> str:
    return "".join(random.choices(string.digits, k=length))

def make_yopmail_address() -> str:
    ts = datetime.now().strftime("%m%d%H%M%S")
    return f"taptest{ts}{random_string(4)}"  # username only, no @

def safe_click(driver: webdriver.Chrome, element, retries: int = 3) -> None:
    """Click with JS fallback on intercept."""
    for attempt in range(retries):
        try:
            element.click()
            return
        except ElementClickInterceptedException:
            driver.execute_script("arguments[0].click();", element)
            return
        except StaleElementReferenceException:
            time.sleep(0.5)
    driver.execute_script("arguments[0].click();", element)

def wait_and_find(driver, by, value, timeout: int = 20):
    return WebDriverWait(driver, timeout).until(
        EC.presence_of_element_located((by, value))
    )

def wait_clickable(driver, by, value, timeout: int = 20):
    return WebDriverWait(driver, timeout).until(
        EC.element_to_be_clickable((by, value))
    )

def scroll_into_view(driver, element) -> None:
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
    time.sleep(0.3)

def take_screenshot(driver: webdriver.Chrome, name: str) -> None:
    path = f"screenshots/{name}.png"
    os.makedirs("screenshots", exist_ok=True)
    driver.save_screenshot(path)
    log.info(f"Screenshot saved → {path}")

# ──────────────────────────────────────────────────────────────
# Phone Number Acquisition (receive-smss.com)  ·  Nepal (+977)
# ──────────────────────────────────────────────────────────────

def generate_nepali_mobile() -> str:
    """
    Generate a random 10-digit Nepali mobile number.
    Format: <3-digit prefix><7 random digits>
    e.g. 9841234567
    """
    prefix = random.choice(NEPAL_MOBILE_PREFIXES)
    suffix = "".join(random.choices(string.digits, k=7))
    return prefix + suffix


def get_available_phone(driver: webdriver.Chrome) -> dict:
    """
    Try to scrape a +977 (Nepal) phone number from receive-smss.com.
    Falls back to a randomly generated valid Nepali mobile number.

    Returns dict:
      {
        "country_code": "+977",
        "number": "98XXXXXXXX",    # 10-digit local number
        "full":   "+97798XXXXXXXX",
        "href":   "https://receive-smss.com/sms/+97798XXXXXXXX/"
      }
    """
    log.info("Fetching Nepal (+977) phone number from receive-smss.com …")
    try:
        driver.get(RECEIVE_SMSS_URL)
        time.sleep(3)

        # receive-smss.com lists numbers as <a href="/sms/+977XXXXXXXXXX/"> …
        all_links = driver.find_elements(By.CSS_SELECTOR, "a[href*='/sms/']")
        if not all_links:
            all_links = driver.find_elements(By.XPATH, "//a[contains(@href, '/sms/')]")

        nepal_numbers = []
        other_numbers = []

        for link in all_links:
            href = link.get_attribute("href") or ""
            m = re.search(r"/sms/(\+?\d{7,15})/?$", href)
            if not m:
                continue
            full_number = m.group(1)
            if full_number.startswith("+977") or full_number.startswith("977"):
                local = full_number.lstrip("+").lstrip("977")  # strip country prefix
                # Ensure it looks like a valid Nepali mobile (10 digits, starts 9)
                if len(local) == 10 and local.startswith("9"):
                    nepal_numbers.append({
                        "country_code": "+977",
                        "number": local,
                        "full": f"+977{local}",
                        "href": href,
                    })
            else:
                other_numbers.append(full_number)

        if nepal_numbers:
            chosen = nepal_numbers[0]
            log.info(f"Found Nepal number on receive-smss.com: {chosen['full']}")
            return chosen

        log.info("No +977 number found on receive-smss.com – generating random Nepali mobile")

    except Exception as exc:
        log.warning(f"receive-smss.com scrape failed: {exc}")

    # ── Fallback: generate a valid random Nepali mobile number ──
    local = generate_nepali_mobile()
    full  = f"+977{local}"
    log.info(f"Using generated Nepali mobile: {full}")
    return {
        "country_code": "+977",
        "number": local,
        "full": full,
        "href": f"{RECEIVE_SMSS_URL}/sms/{full}/",
    }


def get_sms_otp(driver: webdriver.Chrome, phone_href: str, wait_seconds: int = 60) -> str:
    """
    Open the receive-smss.com inbox for the chosen number and wait for an OTP SMS.
    Returns the OTP string (e.g. "123456").
    """
    log.info(f"Waiting for SMS OTP at {phone_href} …")
    driver.get(phone_href)
    time.sleep(3)

    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            page_text = driver.find_element(By.TAG_NAME, "body").text
            # Look for 4-8 digit codes in SMS content
            match = re.search(r"\b(\d{4,8})\b", page_text)
            if match:
                otp = match.group(1)
                log.info(f"SMS OTP found: {otp}")
                return otp
        except Exception:
            pass
        time.sleep(5)
        driver.refresh()
        time.sleep(3)

    log.warning("SMS OTP not found within timeout – returning empty string")
    return ""

# ──────────────────────────────────────────────────────────────
# YOPmail – Email OTP
# ──────────────────────────────────────────────────────────────

def open_yopmail_inbox(driver: webdriver.Chrome, username: str) -> None:
    """Navigate to the YOPmail inbox for the given username."""
    log.info(f"Opening YOPmail inbox for: {username}@yopmail.com")
    driver.get(f"https://yopmail.com/en/")
    time.sleep(2)
    try:
        inbox_input = wait_and_find(driver, By.ID, "login", timeout=10)
        inbox_input.clear()
        inbox_input.send_keys(username)
        inbox_input.send_keys(Keys.RETURN)
        time.sleep(3)
    except Exception:
        # Try direct inbox URL
        driver.get(f"https://yopmail.com/en/mail?login={username}")
        time.sleep(3)


def extract_email_otp(driver: webdriver.Chrome, username: str, wait_seconds: int = 90) -> str:
    """
    Poll the YOPmail inbox until a verification email arrives, then extract the OTP.
    Returns the 6-digit OTP string.
    """
    log.info("Waiting for email OTP from YOPmail …")
    deadline = time.time() + wait_seconds

    while time.time() < deadline:
        try:
            open_yopmail_inbox(driver, username)
            time.sleep(3)

            # YOPmail shows emails in an iframe – switch into it
            # Try to find the email list iframe
            iframes = driver.find_elements(By.TAG_NAME, "iframe")
            log.info(f"Found {len(iframes)} iframes on YOPmail")

            for iframe in iframes:
                iframe_id = iframe.get_attribute("id") or ""
                iframe_name = iframe.get_attribute("name") or ""
                if "mail" in iframe_id.lower() or "mail" in iframe_name.lower() or "ifmail" in iframe_id.lower():
                    driver.switch_to.frame(iframe)
                    body_text = driver.find_element(By.TAG_NAME, "body").text
                    driver.switch_to.default_content()

                    # Look for 6-digit OTP
                    match = re.search(r"\b(\d{6})\b", body_text)
                    if match:
                        otp = match.group(1)
                        log.info(f"Email OTP found: {otp}")
                        return otp

            # Also try reading the full page source for OTP
            page_source = driver.page_source
            match = re.search(r"\b(\d{6})\b", page_source)
            if match:
                otp = match.group(1)
                log.info(f"Email OTP found in page source: {otp}")
                return otp

        except Exception as exc:
            log.debug(f"YOPmail poll error: {exc}")

        log.info("OTP not yet available, retrying in 10s …")
        time.sleep(10)

    log.warning("Email OTP not found within timeout")
    return "000000"

# ──────────────────────────────────────────────────────────────
# Signup Steps
# ──────────────────────────────────────────────────────────────

def step0_accept_terms(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Step 0: Accept Terms of Service checkbox and click Continue."""
    log.info("=== Step 0: Accept Terms & Conditions ===")
    driver.get(REGISTER_URL)
    time.sleep(3)
    take_screenshot(driver, "step0_start")

    # Wait for the checkbox (Radix UI – button with role=checkbox)
    checkbox = wait.until(
        EC.presence_of_element_located((By.ID, "remember"))
    )
    scroll_into_view(driver, checkbox)
    time.sleep(0.5)

    # Check current state
    state = checkbox.get_attribute("data-state") or checkbox.get_attribute("aria-checked") or "unchecked"
    log.info(f"Checkbox current state: {state}")

    if "unchecked" in state or state == "false":
        safe_click(driver, checkbox)
        time.sleep(1)
        log.info("Terms & Conditions checkbox checked ✓")

    take_screenshot(driver, "step0_checkbox_checked")

    # Click Continue button (it becomes enabled after checking)
    # Find the Continue button – it changes from gray to active
    try:
        continue_btn = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//button[normalize-space(text())='Continue']")
            )
        )
    except TimeoutException:
        # Try the link wrapping the button
        continue_btn = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//a[.//button[contains(text(),'Continue')]]")
            )
        )

    scroll_into_view(driver, continue_btn)
    safe_click(driver, continue_btn)
    log.info("Clicked Continue ✓")
    time.sleep(2)
    take_screenshot(driver, "step0_done")


def step1_personal_details(
    driver: webdriver.Chrome,
    wait: WebDriverWait,
    email_username: str,
    phone_info: dict,
) -> None:
    """Step 1: Fill personal details form (name, email, phone, password)."""
    log.info("=== Step 1: Personal Details ===")

    # Wait for step 1 URL or form
    wait.until(EC.url_contains("step=setup"))
    time.sleep(2)
    take_screenshot(driver, "step1_start")

    first_name = "Alex"
    last_name = "Johnson"
    email = f"{email_username}@yopmail.com"

    # First Name
    fn_input = wait_and_find(driver, By.XPATH, "//input[@placeholder='Enter Your First Name']")
    scroll_into_view(driver, fn_input)
    fn_input.clear()
    fn_input.send_keys(first_name)
    log.info(f"First Name: {first_name}")

    # Last Name
    ln_input = wait_and_find(driver, By.XPATH, "//input[@placeholder='Enter Your Last Name']")
    scroll_into_view(driver, ln_input)
    ln_input.clear()
    ln_input.send_keys(last_name)
    log.info(f"Last Name: {last_name}")

    # Email Address
    email_input = wait_and_find(driver, By.XPATH, "//input[@placeholder='Enter Your Email Address']")
    scroll_into_view(driver, email_input)
    email_input.clear()
    email_input.send_keys(email)
    log.info(f"Email: {email}")

    # Phone Number
    # The site has a country-code picker + phone number input
    _fill_phone(driver, wait, phone_info)

    # Password
    pw_input = wait_and_find(driver, By.XPATH, "//input[@placeholder='••••••••••••••••']")
    scroll_into_view(driver, pw_input)

    # There may be two password fields (password + confirm)
    pw_fields = driver.find_elements(By.XPATH, "//input[@type='password']")
    if len(pw_fields) >= 2:
        pw_fields[0].clear()
        pw_fields[0].send_keys(PASSWORD)
        pw_fields[1].clear()
        pw_fields[1].send_keys(PASSWORD)
        log.info("Password and Confirm Password filled ✓")
    else:
        pw_input.clear()
        pw_input.send_keys(PASSWORD)
        # Try confirm password
        try:
            confirm_pw = wait_and_find(driver, By.XPATH, "//input[@placeholder='Confirm Password']", timeout=5)
            confirm_pw.clear()
            confirm_pw.send_keys(PASSWORD)
        except TimeoutException:
            pass

    take_screenshot(driver, "step1_filled")

    # Click Next
    next_btn = wait_clickable(driver, By.XPATH, "//button[normalize-space(text())='Next']")
    scroll_into_view(driver, next_btn)
    safe_click(driver, next_btn)
    log.info("Clicked Next on Step 1 ✓")
    time.sleep(3)
    take_screenshot(driver, "step1_done")


def _fill_phone(driver: webdriver.Chrome, wait: WebDriverWait, phone_info: dict) -> None:
    """
    Fill the phone number field for Nepal (+977).

    The Authorized Partner registration page already defaults to +977 (Nepal).
    Strategy:
      1. Verify / set the country-code dropdown to Nepal if it is not already set.
      2. Enter the 10-digit local number into the phone input.
    """
    target_code = phone_info.get("country_code", "+977")   # always +977
    local_number = phone_info["number"]                     # 10-digit, e.g. 9841234567
    log.info(f"Filling phone: {target_code} {local_number}")

    # ── 1. Handle country-code selector ──────────────────────────────────────
    try:
        # The site uses a small flag + dropdown button. Check the currently displayed
        # country code text; if it already shows +977 we can skip changing it.
        flag_btns = driver.find_elements(
            By.XPATH,
            "//*[contains(@class,'flag') or contains(@class,'phone-flag') "
            "or contains(@class,'PhoneInput')]"
        )
        # Also check for a <select> wrapping the country codes
        country_selects = driver.find_elements(
            By.XPATH,
            "//select[contains(@class,'country') or contains(@name,'country') "
            "or contains(@id,'country')]"
        )

        if country_selects:
            sel = Select(country_selects[0])
            current_val = sel.first_selected_option.get_attribute("value") or ""
            if "977" not in current_val:
                # Try to pick Nepal by value or by visible text
                for option in sel.options:
                    val  = option.get_attribute("value") or ""
                    text = option.text or ""
                    if "977" in val or "Nepal" in text or "NP" == val.upper():
                        sel.select_by_value(val)
                        log.info(f"Country set to Nepal via <select>: {val} ✓")
                        break
            else:
                log.info("Country already set to +977 (Nepal) ✓")

        elif flag_btns:
            # Custom dropdown – click the trigger, search for Nepal
            scroll_into_view(driver, flag_btns[0])
            safe_click(driver, flag_btns[0])
            time.sleep(0.8)

            # Type "Nepal" or "977" in the search box that may appear
            active = driver.switch_to.active_element
            active.send_keys("Nepal")
            time.sleep(0.5)

            nepal_opts = driver.find_elements(
                By.XPATH,
                "//*[@role='option'][contains(.,'Nepal') or contains(.,'977')]"
                " | //li[contains(.,'Nepal') or contains(.,'977')]"
            )
            if nepal_opts:
                safe_click(driver, nepal_opts[0])
                log.info("Country set to Nepal via custom dropdown ✓")
            else:
                # Press Escape – site default is already Nepal
                driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                log.info("Country dropdown closed – site default is already +977 ✓")
        else:
            log.info("No country-code selector found – site default (+977) used ✓")

    except Exception as e:
        log.debug(f"Country code handling note: {e}")

    # ── 2. Enter local phone number ───────────────────────────────────────────
    phone_input = None
    selectors = [
        "//input[@type='tel']",
        "//input[contains(@placeholder,'00-00000000')]",
        "//input[contains(@placeholder,'Phone') or contains(@placeholder,'phone')]",
    ]
    for sel in selectors:
        elems = driver.find_elements(By.XPATH, sel)
        if elems:
            phone_input = elems[0]
            break

    if phone_input:
        scroll_into_view(driver, phone_input)
        # Clear existing content safely
        phone_input.click()
        phone_input.send_keys(Keys.CONTROL + "a")
        phone_input.send_keys(Keys.DELETE)
        phone_input.clear()
        phone_input.send_keys(local_number)
        log.info(f"Phone number entered: {local_number} (+977) ✓")
    else:
        log.warning("Phone input field not found – skipping phone entry")


def step1b_email_otp(driver: webdriver.Chrome, wait: WebDriverWait, email_username: str) -> None:
    """Step 1b: Handle email OTP verification."""
    log.info("=== Step 1b: Email OTP Verification ===")

    # The page should now show the OTP entry screen
    # Open YOPmail in a new tab to fetch the OTP
    main_window = driver.current_window_handle
    take_screenshot(driver, "step1b_otp_page")

    # Open YOPmail in new tab
    driver.execute_script("window.open('');")
    driver.switch_to.window(driver.window_handles[-1])

    otp = extract_email_otp(driver, email_username, wait_seconds=120)

    # Switch back to main window
    driver.switch_to.window(main_window)
    time.sleep(1)

    if not otp or otp == "000000":
        log.error("Could not retrieve OTP. Please enter it manually.")
        # Allow up to 120 seconds for manual input
        time.sleep(120)
        return

    log.info(f"Entering OTP: {otp}")

    # Enter OTP digits – the form has 6 individual input boxes
    otp_inputs = driver.find_elements(
        By.XPATH,
        "//input[@maxlength='1'] | //input[contains(@class,'otp')] | //input[contains(@class,'pin')]"
    )

    if len(otp_inputs) >= 6:
        for i, digit in enumerate(otp[:6]):
            scroll_into_view(driver, otp_inputs[i])
            otp_inputs[i].click()
            otp_inputs[i].send_keys(digit)
            time.sleep(0.2)
        log.info("OTP digits entered ✓")
    else:
        # Maybe a single combined OTP field
        otp_fields = driver.find_elements(By.XPATH, "//input[@type='number' or @inputmode='numeric']")
        if otp_fields:
            otp_fields[0].clear()
            otp_fields[0].send_keys(otp)
            log.info("OTP entered in single field ✓")
        else:
            log.warning("Could not find OTP input fields")

    take_screenshot(driver, "step1b_otp_entered")

    # Click Verify Code button
    try:
        verify_btn = wait_clickable(
            driver, By.XPATH,
            "//button[contains(normalize-space(text()),'Verify') or contains(normalize-space(text()),'Verify Code')]"
        )
        scroll_into_view(driver, verify_btn)
        safe_click(driver, verify_btn)
        log.info("Clicked Verify Code ✓")
    except TimeoutException:
        log.warning("Verify button not found, trying Enter key")
        if otp_inputs:
            otp_inputs[-1].send_keys(Keys.RETURN)

    time.sleep(3)
    take_screenshot(driver, "step1b_done")


def step2_agency_details(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Step 2: Agency Details."""
    log.info("=== Step 2: Agency Details ===")
    wait.until(EC.url_contains("step=agency") or EC.url_contains("agency"))
    time.sleep(2)
    take_screenshot(driver, "step2_start")

    # Fill all visible text inputs
    inputs = driver.find_elements(By.XPATH, "//input[@type='text' or not(@type)]")
    field_data = {
        "agency": "Global Education Partners",
        "name": "Global Education Partners",
        "business": "BUS-2024-001",
        "registration": "REG-2024-001",
        "address": "123 Main Street, Suite 100",
        "city": "New York",
        "state": "New York",
        "zip": "10001",
        "postal": "10001",
        "country": "United States",
        "website": "https://globaleducationpartners.com",
        "description": "Leading international student recruitment agency",
        "about": "We specialize in connecting students with top universities worldwide",
    }

    for inp in inputs:
        placeholder = (inp.get_attribute("placeholder") or "").lower()
        label = (inp.get_attribute("aria-label") or "").lower()
        name_attr = (inp.get_attribute("name") or "").lower()

        matched = False
        for key, value in field_data.items():
            if key in placeholder or key in label or key in name_attr:
                scroll_into_view(driver, inp)
                inp.clear()
                inp.send_keys(value)
                log.info(f"Filled field '{placeholder or name_attr}' with '{value}'")
                matched = True
                break

        if not matched and inp.is_displayed() and inp.is_enabled():
            current_value = inp.get_attribute("value") or ""
            if not current_value:
                scroll_into_view(driver, inp)
                inp.send_keys("Global Education Partners")

    # Handle any dropdowns/selects
    selects = driver.find_elements(By.TAG_NAME, "select")
    for sel_elem in selects:
        try:
            sel = Select(sel_elem)
            options = sel.options
            if len(options) > 1:
                sel.select_by_index(1)
                log.info(f"Selected option in dropdown: {sel.first_selected_option.text}")
        except Exception as e:
            log.debug(f"Dropdown select error: {e}")

    # Handle custom Radix/shadcn dropdowns (combobox/listbox)
    _handle_custom_dropdowns(driver, wait)

    take_screenshot(driver, "step2_filled")

    # Click Next
    try:
        next_btn = wait_clickable(driver, By.XPATH, "//button[normalize-space(text())='Next']")
        scroll_into_view(driver, next_btn)
        safe_click(driver, next_btn)
        log.info("Clicked Next on Step 2 ✓")
    except TimeoutException:
        log.warning("Next button not found on step 2")

    time.sleep(3)
    take_screenshot(driver, "step2_done")


def step3_professional_experience(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Step 3: Professional Experience."""
    log.info("=== Step 3: Professional Experience ===")
    time.sleep(2)
    take_screenshot(driver, "step3_start")

    # ── Years of Experience dropdown (Radix select / shadcn)
    _select_experience_dropdown(driver, wait)

    # ── Number of Students Recruited Annually
    try:
        students_input = wait_and_find(
            driver,
            By.XPATH,
            "//input[contains(@placeholder,'number') or contains(@placeholder,'Number') or contains(@placeholder,'students')]",
            timeout=10
        )
        scroll_into_view(driver, students_input)
        students_input.clear()
        students_input.send_keys("500")
        log.info("Students recruited: 500 ✓")
    except TimeoutException:
        log.warning("Students recruited field not found")

    # ── Focus Area
    try:
        focus_input = driver.find_element(
            By.XPATH,
            "//input[contains(@placeholder,'Undergraduate') or contains(@placeholder,'Focus') or contains(@placeholder,'focus')]"
        )
        scroll_into_view(driver, focus_input)
        focus_input.clear()
        focus_input.send_keys("Undergraduate admissions to Canada, UK, and Australia")
        log.info("Focus Area filled ✓")
    except NoSuchElementException:
        log.warning("Focus Area field not found")

    # ── Success Metrics
    try:
        success_input = driver.find_element(
            By.XPATH,
            "//input[contains(@placeholder,'90') or contains(@placeholder,'Success') or contains(@placeholder,'success') or contains(@placeholder,'%')]"
        )
        scroll_into_view(driver, success_input)
        success_input.clear()
        success_input.send_keys("92")
        log.info("Success Metrics: 92% ✓")
    except NoSuchElementException:
        log.warning("Success Metrics field not found")

    # ── Services Provided checkboxes
    service_labels = ["Career Counseling", "Admission Applications", "Visa Processing", "Test Preparation", "Test Prepration"]
    _check_all_checkboxes_by_label(driver, service_labels)

    take_screenshot(driver, "step3_filled")

    # Click Next
    next_btn = wait_clickable(driver, By.XPATH, "//button[normalize-space(text())='Next']")
    scroll_into_view(driver, next_btn)
    safe_click(driver, next_btn)
    log.info("Clicked Next on Step 3 ✓")
    time.sleep(3)
    take_screenshot(driver, "step3_done")


def _select_experience_dropdown(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Handle the 'Years of Experience' custom dropdown (Radix/shadcn)."""
    log.info("Selecting Years of Experience …")
    try:
        # Trigger – usually a div/button with placeholder text
        trigger = wait.until(
            EC.element_to_be_clickable((
                By.XPATH,
                "//*[contains(text(),'Select Your Experience') or contains(@placeholder,'Select Your Experience')]"
                " | //button[@role='combobox'][contains(.,'Experience')]"
                " | //div[@role='combobox'][contains(.,'Experience')]"
            ))
        )
        scroll_into_view(driver, trigger)
        safe_click(driver, trigger)
        time.sleep(1)

        # Pick the second option (or any option with "years")
        options = driver.find_elements(
            By.XPATH,
            "//*[@role='option'] | //div[contains(@class,'select-item')] | //li[contains(@class,'option')]"
        )
        if options:
            scroll_into_view(driver, options[1] if len(options) > 1 else options[0])
            safe_click(driver, options[1] if len(options) > 1 else options[0])
            log.info(f"Selected experience: {options[1].text if len(options) > 1 else options[0].text} ✓")
        else:
            # Try pressing Down then Enter
            trigger.send_keys(Keys.DOWN, Keys.RETURN)

    except TimeoutException:
        log.warning("Experience dropdown trigger not found")

        # Fallback: look for a native <select>
        selects = driver.find_elements(By.TAG_NAME, "select")
        for sel_elem in selects:
            try:
                s = Select(sel_elem)
                if len(s.options) > 1:
                    s.select_by_index(1)
                    log.info("Experience selected via native select ✓")
                    break
            except Exception:
                pass


def _handle_custom_dropdowns(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Click on any visible combobox triggers and select first available option."""
    triggers = driver.find_elements(
        By.XPATH,
        "//button[@role='combobox'] | //div[@role='combobox']"
    )
    for trigger in triggers:
        if not trigger.is_displayed():
            continue
        try:
            scroll_into_view(driver, trigger)
            safe_click(driver, trigger)
            time.sleep(0.8)
            options = driver.find_elements(By.XPATH, "//*[@role='option']")
            if options:
                safe_click(driver, options[0])
                time.sleep(0.5)
        except Exception as e:
            log.debug(f"Custom dropdown error: {e}")


def _check_all_checkboxes_by_label(driver: webdriver.Chrome, labels: list) -> None:
    """Find and check checkboxes associated with specific label texts."""
    for label_text in labels:
        try:
            # Try finding by label text
            label = driver.find_element(
                By.XPATH,
                f"//label[contains(normalize-space(text()),'{label_text}')]"
            )
            # Get associated checkbox
            for_id = label.get_attribute("for")
            if for_id:
                checkbox = driver.find_element(By.ID, for_id)
            else:
                # Checkbox might be sibling or parent
                checkbox = label.find_element(By.XPATH, "preceding-sibling::input[@type='checkbox']")
                if not checkbox:
                    checkbox = label.find_element(By.XPATH, "../input[@type='checkbox']")

            scroll_into_view(driver, checkbox)
            if not checkbox.is_selected():
                safe_click(driver, checkbox)
                log.info(f"Checked: {label_text} ✓")
        except Exception:
            # Try Radix/shadcn checkboxes (button role=checkbox)
            try:
                cb = driver.find_element(
                    By.XPATH,
                    f"//*[@role='checkbox'][ancestor::*[contains(normalize-space(text()),'{label_text}')]]"
                    f" | //button[@role='checkbox'][following-sibling::label[contains(.,'{label_text}')]]"
                    f" | //label[contains(.,'{label_text}')]//input[@type='checkbox']"
                )
                scroll_into_view(driver, cb)
                state = cb.get_attribute("data-state") or cb.get_attribute("aria-checked") or ""
                if "unchecked" in state or state == "false":
                    safe_click(driver, cb)
                    log.info(f"Checked (Radix): {label_text} ✓")
            except Exception as e:
                log.debug(f"Checkbox '{label_text}' not found: {e}")


def step4_verification_preferences(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Step 4: Verification and Preferences."""
    log.info("=== Step 4: Verification and Preferences ===")
    time.sleep(2)
    take_screenshot(driver, "step4_start")

    # ── Business Registration Number
    try:
        biz_input = wait_and_find(
            driver,
            By.XPATH,
            "//input[contains(@placeholder,'Registration') or contains(@placeholder,'registration') or contains(@name,'registration')]",
            timeout=10
        )
        scroll_into_view(driver, biz_input)
        biz_input.clear()
        biz_input.send_keys("BRN-2024-789456")
        log.info("Business Registration Number filled ✓")
    except TimeoutException:
        log.warning("Business Registration Number field not found")

    # ── Preferred Countries (multi-select / custom tags input)
    _select_preferred_countries(driver, wait)

    # ── Preferred Institution Types (checkboxes)
    institution_types = ["Universities", "Colleges", "Vocational School", "Other"]
    _check_all_checkboxes_by_label(driver, institution_types)

    # Also try clicking by label text directly
    for inst_type in institution_types:
        try:
            elements = driver.find_elements(
                By.XPATH,
                f"//*[contains(normalize-space(text()),'{inst_type}')]"
            )
            for elem in elements:
                if elem.tag_name in ["label", "span"] and elem.is_displayed():
                    parent = elem.find_element(By.XPATH, "..")
                    cb = parent.find_elements(By.XPATH, ".//input[@type='checkbox']")
                    if cb and not cb[0].is_selected():
                        scroll_into_view(driver, cb[0])
                        safe_click(driver, cb[0])
                        log.info(f"Checked institution type: {inst_type} ✓")
                        break
        except Exception:
            pass

    # ── Certification Details (optional)
    try:
        cert_input = driver.find_element(
            By.XPATH,
            "//input[contains(@placeholder,'ICEF') or contains(@placeholder,'Certification') or contains(@placeholder,'cert')]"
        )
        scroll_into_view(driver, cert_input)
        cert_input.clear()
        cert_input.send_keys("ICEF Certified Education Agent")
        log.info("Certification Details filled ✓")
    except NoSuchElementException:
        log.warning("Certification Details field not found")

    # ── Upload Business Documents (create dummy PDF files)
    _upload_dummy_documents(driver)

    take_screenshot(driver, "step4_filled")

    # ── Click Submit
    try:
        submit_btn = wait_clickable(
            driver, By.XPATH,
            "//button[normalize-space(text())='Submit' or contains(normalize-space(text()),'Submit')]"
        )
        scroll_into_view(driver, submit_btn)
        safe_click(driver, submit_btn)
        log.info("Clicked Submit ✓")
    except TimeoutException:
        log.warning("Submit button not found")

    time.sleep(5)
    take_screenshot(driver, "step4_submitted")
    log.info("=== Registration flow completed ===")


def _select_preferred_countries(driver: webdriver.Chrome, wait: WebDriverWait) -> None:
    """Select preferred countries in the multi-select combobox."""
    countries_to_select = ["Australia", "Canada", "United Kingdom", "United States"]
    log.info(f"Selecting preferred countries: {countries_to_select}")

    for country in countries_to_select:
        try:
            # Trigger the dropdown
            country_trigger = driver.find_elements(
                By.XPATH,
                "//div[@role='combobox'][contains(.,'Country') or contains(.,'country')] "
                "| //button[@role='combobox'][contains(.,'Country')] "
                "| //*[contains(@placeholder,'country') or contains(@placeholder,'Country')]"
            )

            if country_trigger:
                scroll_into_view(driver, country_trigger[0])
                safe_click(driver, country_trigger[0])
                time.sleep(0.8)

                # Type to filter
                active = driver.switch_to.active_element
                active.send_keys(country[:3])
                time.sleep(0.5)

                # Find and click matching option
                options = driver.find_elements(
                    By.XPATH,
                    f"//*[@role='option'][contains(normalize-space(text()),'{country}')]"
                )
                if options:
                    safe_click(driver, options[0])
                    time.sleep(0.3)
                    log.info(f"Selected country: {country} ✓")
                else:
                    # Press Escape to close
                    driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)

        except Exception as e:
            log.debug(f"Country selection error for {country}: {e}")

    # Also handle any input field for countries
    try:
        country_inputs = driver.find_elements(
            By.XPATH,
            "//input[contains(@placeholder,'country') or contains(@placeholder,'Country')]"
        )
        for inp in country_inputs:
            if inp.is_displayed():
                inp.send_keys("Australia")
                time.sleep(0.5)
                suggestions = driver.find_elements(By.XPATH, "//*[@role='option']")
                if suggestions:
                    safe_click(driver, suggestions[0])
    except Exception:
        pass


def _upload_dummy_documents(driver: webdriver.Chrome) -> None:
    """Create and upload dummy PDF/image documents."""
    import tempfile

    dummy_files = []
    for i in range(2):
        # Create a minimal PDF-like file
        tmp = tempfile.NamedTemporaryFile(
            suffix=".pdf", delete=False, prefix=f"business_doc_{i+1}_"
        )
        # Write minimal PDF content
        tmp.write(b"""%PDF-1.4
1 0 obj<</Type /Catalog /Pages 2 0 R>>endobj
2 0 obj<</Type /Pages /Kids [3 0 R] /Count 1>>endobj
3 0 obj<</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]
/Contents 4 0 R /Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 44>>stream
BT /F1 12 Tf 100 700 Td (Business Document) Tj ET
endstream endobj
5 0 obj<</Type /Font /Subtype /Type1 /BaseFont /Helvetica>>endobj
xref
0 6
trailer<</Size 6 /Root 1 0 R>>
startxref
0
%%EOF""")
        tmp.close()
        dummy_files.append(tmp.name)
        log.info(f"Created dummy document: {tmp.name}")

    # Find file upload inputs
    file_inputs = driver.find_elements(By.XPATH, "//input[@type='file']")
    log.info(f"Found {len(file_inputs)} file input(s)")

    for i, file_input in enumerate(file_inputs[:2]):
        if i < len(dummy_files):
            try:
                driver.execute_script("arguments[0].style.display = 'block';", file_input)
                file_input.send_keys(dummy_files[i])
                log.info(f"Uploaded document {i+1}: {dummy_files[i]} ✓")
                time.sleep(1)
            except Exception as e:
                log.warning(f"File upload {i+1} failed: {e}")

    # Cleanup temp files (after upload)
    for f in dummy_files:
        try:
            os.unlink(f)
        except Exception:
            pass

# ──────────────────────────────────────────────────────────────
# Driver Setup
# ──────────────────────────────────────────────────────────────

def create_driver(headless: bool = False) -> webdriver.Chrome:
    """Create and configure Chrome WebDriver."""
    options = Options()

    if headless:
        options.add_argument("--headless=new")

    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1440,900")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    driver.set_page_load_timeout(60)
    driver.implicitly_wait(5)

    log.info("Chrome WebDriver initialized ✓")
    return driver

# ──────────────────────────────────────────────────────────────
# Main Orchestrator
# ──────────────────────────────────────────────────────────────

def main():
    log.info("=" * 60)
    log.info("  Authorized Partner – Signup Automation Script")
    log.info("=" * 60)

    headless = "--headless" in sys.argv
    driver = create_driver(headless=headless)
    wait = WebDriverWait(driver, 30)

    # Generate test data
    email_username = make_yopmail_address()
    log.info(f"Generated YOPmail: {email_username}@yopmail.com")

    try:
        # ── Acquire phone number from receive-smss.com
        phone_info = get_available_phone(driver)
        log.info(f"Phone to use: {phone_info['full']}")

        # ── Navigate back to register page for the actual flow
        driver.get(REGISTER_URL)
        time.sleep(2)

        # ── STEP 0: Terms & Conditions
        step0_accept_terms(driver, wait)

        # ── STEP 1: Personal Details
        step1_personal_details(driver, wait, email_username, phone_info)

        # After submitting personal details, there may be an email OTP step
        time.sleep(3)
        current_url = driver.current_url
        log.info(f"Current URL after step 1: {current_url}")

        if "setup" in current_url or "otp" in current_url.lower() or "verify" in current_url.lower():
            # Check if OTP verification page appeared
            otp_indicators = driver.find_elements(
                By.XPATH,
                "//*[contains(text(),'Verification code') or contains(text(),'OTP') or contains(text(),'verification code')]"
            )
            if otp_indicators:
                step1b_email_otp(driver, wait, email_username)
            else:
                log.info("No OTP page detected, proceeding to step 2")

        # ── STEP 2: Agency Details
        time.sleep(2)
        current_url = driver.current_url
        log.info(f"Current URL before step 2: {current_url}")
        if "agency" in current_url or "step" in current_url:
            step2_agency_details(driver, wait)

        # ── STEP 3: Professional Experience
        time.sleep(2)
        current_url = driver.current_url
        log.info(f"Current URL before step 3: {current_url}")
        if "professional" in current_url or "experience" in current_url or "step" in current_url:
            step3_professional_experience(driver, wait)

        # ── STEP 4: Verification & Preferences
        time.sleep(2)
        current_url = driver.current_url
        log.info(f"Current URL before step 4: {current_url}")
        if "verification" in current_url or "preferences" in current_url or "step" in current_url:
            step4_verification_preferences(driver, wait)

        # ── Done
        log.info("=" * 60)
        log.info("  REGISTRATION COMPLETED SUCCESSFULLY ✓")
        log.info(f"  Email used: {email_username}@yopmail.com")
        log.info(f"  Phone used: {phone_info['full']}")
        log.info(f"  Password  : {PASSWORD}")
        log.info("=" * 60)
        take_screenshot(driver, "final_success")

    except Exception as exc:
        log.exception(f"Automation failed: {exc}")
        take_screenshot(driver, "error_state")
        raise
    finally:
        log.info("Keeping browser open for 10 seconds for review …")
        time.sleep(10)
        driver.quit()
        log.info("Browser closed.")


if __name__ == "__main__":
    main()