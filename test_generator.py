import logging
import re

import ai_client
import config
import prompts
import selectors as sel
import utils

logger = logging.getLogger("testhealer")


# ---------------------------------------------------------------------------
# Script template — login uses EXACT selectors from selectors.py.
# Placeholders __USERNAME_SEL__, __PASSWORD_SEL__, __BUTTON_SEL__ are
# replaced with the literal values from selectors.py via str.replace().
# Claude generates ONLY the __TEST_LOGIC__ portion.
# ---------------------------------------------------------------------------
_SCRIPT_TEMPLATE = """\
import os
import sys
from playwright.sync_api import sync_playwright

def run_test():
    with sync_playwright() as p:
        headless = os.environ.get("HEADLESS", "true").lower() == "true"
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page()
        page.set_viewport_size({"width": 1920, "height": 1080})
        try:
            # Step 1: Navigate to login page and log in
            page.goto(os.environ["APP_LOGIN_URL"])
            page.wait_for_selector("__USERNAME_SEL__", timeout=30000)
            page.fill("__USERNAME_SEL__", os.environ["APP_USERNAME"])
            page.fill("__PASSWORD_SEL__", os.environ["APP_PASSWORD"])
            page.wait_for_selector("__BUTTON_SEL__", timeout=10000)
            page.click("__BUTTON_SEL__")
            page.wait_for_load_state("networkidle")

            # Step 2: Test verification
__TEST_LOGIC__

            print("TEST PASSED")
        except Exception as e:
            page.screenshot(path="output/screenshots/failure.png", full_page=True)
            # Dump DOM info so the healer knows actual element attributes
            try:
                lines = []
                for inp in page.query_selector_all("input"):
                    lines.append(f"input name={inp.get_attribute('name')} type={inp.get_attribute('type')} id={inp.get_attribute('id')} placeholder={inp.get_attribute('placeholder')}")
                for btn in page.query_selector_all("button"):
                    lines.append(f"button text={btn.inner_text()} id={btn.get_attribute('id')} type={btn.get_attribute('type')}")
                with open("output/screenshots/dom_info.txt", "w") as f:
                    f.write("\\n".join(lines))
            except Exception:
                pass
            print(f"TEST FAILED: {e}", file=sys.stderr)
            raise
        finally:
            browser.close()

if __name__ == "__main__":
    run_test()
"""


def _build_script(test_logic):
    """Build complete script from template, substituting selectors from selectors.py."""
    script = _SCRIPT_TEMPLATE
    script = script.replace("__USERNAME_SEL__", sel.LOGIN_USERNAME)
    script = script.replace("__PASSWORD_SEL__", sel.LOGIN_PASSWORD)
    script = script.replace("__BUTTON_SEL__", sel.LOGIN_BUTTON)
    script = script.replace("__TEST_LOGIC__", test_logic)
    return script


def _extract_python_code(response):
    """Strip markdown code fences if Claude wraps the code."""
    match = re.search(r"```python\s*\n(.*?)```", response, re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r"```\s*\n(.*?)```", response, re.DOTALL)
    if match:
        return match.group(1).strip()
    return response.strip()


def _indent_test_logic(code):
    """Ensure test logic has proper 12-space base indentation (preserving relative indent)."""
    lines = code.split("\n")
    # Find minimum indentation (ignoring blank lines)
    min_indent = float("inf")
    for line in lines:
        if line.strip():
            indent = len(line) - len(line.lstrip())
            min_indent = min(min_indent, indent)
    if min_indent == float("inf"):
        min_indent = 0

    # Re-indent with 12-space base, preserving relative indentation
    result = []
    for line in lines:
        if line.strip():
            relative_indent = len(line) - len(line.lstrip()) - min_indent
            result.append(" " * 12 + " " * relative_indent + line.lstrip())
        else:
            result.append("")
    return "\n".join(result)


def generate_ui_test(description, ticket=None):
    """Generate a Playwright test script.

    Login portion is built from selectors.py (exact match guaranteed).
    Claude generates ONLY the test verification logic.
    """
    selector_block = sel.format_for_prompt()
    system = prompts.UI_TEST_LOGIC_SYSTEM.format(selector_block=selector_block)

    ticket_context = ""
    if ticket:
        ticket_context = (
            f"Jira Ticket: {ticket['id']}\n"
            f"Summary: {ticket['summary']}\n"
            f"Description: {ticket['description']}"
        )
    else:
        ticket_context = "No Jira ticket. Use the description only."

    user_message = prompts.UI_TEST_LOGIC_PROMPT.format(
        description=description,
        ticket_context=ticket_context,
    )

    logger.info("Generating test verification logic...")
    raw = ai_client.ask(system=system, user_message=user_message, max_tokens=4096)
    test_logic = _extract_python_code(raw)
    test_logic = _indent_test_logic(test_logic)

    script = _build_script(test_logic)

    filepath = utils.save_script(script, prefix="test_ui")
    logger.info("Script saved to %s", filepath)

    return script


def generate_security_test(ticket):
    """Generate a security test script from a Jira ticket (Phase 2)."""
    system = prompts.SECURITY_TEST_SYSTEM.format(app_url=config.APP_URL)

    user_message = prompts.SECURITY_TEST_PROMPT.format(
        summary=ticket["summary"],
        description=ticket["description"],
    )

    logger.info("Generating security test script...")
    raw = ai_client.ask(system=system, user_message=user_message, max_tokens=8192)
    script = _extract_python_code(raw)

    filepath = utils.save_script(script, prefix="test_security")
    logger.info("Script saved to %s", filepath)

    return script


def generate_dependency_report(ticket):
    """Generate a plain English dependency impact report (Phase 2)."""
    user_message = prompts.DEPENDENCY_REPORT_PROMPT.format(
        summary=ticket["summary"],
        description=ticket["description"],
    )

    logger.info("Generating dependency impact report...")
    report = ai_client.ask(
        system=prompts.DEPENDENCY_REPORT_SYSTEM,
        user_message=user_message,
        max_tokens=4096,
    )

    filepath = utils.save_report(report, prefix="report_dependency")
    logger.info("Report saved to %s", filepath)

    return report
