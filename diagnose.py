"""Quick diagnostic: inspect the login page DOM to find correct selectors."""
import os
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    page = browser.new_page()
    page.set_viewport_size({"width": 1920, "height": 1080})

    print("Navigating to login page...")
    page.goto(os.environ["APP_LOGIN_URL"])

    # Wait for page to visually load
    page.wait_for_timeout(10000)

    print("\n=== ALL INPUT ELEMENTS ===")
    inputs = page.query_selector_all("input")
    for i, el in enumerate(inputs):
        print(f"\nInput #{i}:")
        print(f"  tag:         {el.evaluate('e => e.tagName')}")
        print(f"  type:        {el.get_attribute('type')}")
        print(f"  placeholder: {el.get_attribute('placeholder')}")
        print(f"  name:        {el.get_attribute('name')}")
        print(f"  id:          {el.get_attribute('id')}")
        print(f"  class:       {el.get_attribute('class')}")
        print(f"  aria-label:  {el.get_attribute('aria-label')}")
        print(f"  visible:     {el.is_visible()}")

    print("\n=== ALL BUTTON ELEMENTS ===")
    buttons = page.query_selector_all("button")
    for i, el in enumerate(buttons):
        print(f"\nButton #{i}:")
        print(f"  text:        {el.inner_text()}")
        print(f"  type:        {el.get_attribute('type')}")
        print(f"  id:          {el.get_attribute('id')}")
        print(f"  class:       {el.get_attribute('class')}")
        print(f"  visible:     {el.is_visible()}")

    print("\n=== TRYING KNOWN SELECTORS ===")
    selectors_to_test = [
        "input[placeholder*='Username']",
        "input[placeholder*='email']",
        "input[placeholder*='Password']",
        "input[type='text']",
        "input[type='password']",
        "input[type='email']",
        "//input[@placeholder]",
        "//button[contains(text(),'Sign')]",
        "button:has-text('Sign in')",
    ]
    for sel in selectors_to_test:
        try:
            el = page.query_selector(sel)
            print(f"  {sel:50s} -> {'FOUND' if el else 'NOT FOUND'}")
        except Exception as e:
            print(f"  {sel:50s} -> ERROR: {e}")

    page.screenshot(path="output/screenshots/diagnose.png", full_page=True)
    print("\nScreenshot saved to output/screenshots/diagnose.png")
    browser.close()
