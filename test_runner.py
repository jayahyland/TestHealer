import logging
import os
import subprocess
from dataclasses import dataclass, field

import config
import utils

logger = logging.getLogger("testhealer")

# Playwright error patterns that indicate element-not-found / selector issues
_ELEMENT_NOT_FOUND_PATTERNS = [
    "TimeoutError",
    "waiting for selector",
    "Locator.click: Error",
    "Locator.fill: Error",
    "locator.click: Error",
    "locator.fill: Error",
    "page.wait_for_selector: Timeout",
    "Element is not attached to the DOM",
    "strict mode violation",
    "waiting for locator",
    "Timeout exceeded",
]


@dataclass
class TestResult:
    passed: bool
    stdout: str
    stderr: str
    return_code: int
    screenshot_path: str = ""
    is_element_not_found: bool = False
    script_path: str = ""
    script_content: str = ""
    healed: bool = False
    heal_attempts: int = 0


def _is_element_not_found(stderr):
    """Check if the error indicates a missing element / selector issue."""
    stderr_lower = stderr.lower()
    for pattern in _ELEMENT_NOT_FOUND_PATTERNS:
        if pattern.lower() in stderr_lower:
            return True
    return False


def _find_screenshot():
    """Look for the failure screenshot saved by the test script."""
    screenshot_path = os.path.join(utils.SCREENSHOTS_DIR, "failure.png")
    if os.path.exists(screenshot_path):
        return screenshot_path
    return ""


def run(script):
    """Execute a generated Python test script and capture the result.

    Args:
        script: The Python source code to execute.

    Returns:
        TestResult with all execution details.
    """
    utils.ensure_output_dir()
    script_path = utils.save_script(script, prefix="run")
    logger.info("Executing script: %s", script_path)

    project_root = os.path.dirname(os.path.abspath(__file__))

    # Build subprocess environment from config — ensures config.py is the
    # single source of truth rather than relying on implicit env inheritance.
    env = os.environ.copy()
    env["APP_LOGIN_URL"] = config.APP_LOGIN_URL
    env["APP_URL"] = config.APP_URL
    env["APP_USERNAME"] = config.APP_USERNAME
    env["APP_PASSWORD"] = config.APP_PASSWORD
    env["HEADLESS"] = str(config.HEADLESS).lower()

    try:
        result = subprocess.run(
            ["python", script_path],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=project_root,
            env=env,
        )
    except subprocess.TimeoutExpired:
        logger.error("Script timed out after 120 seconds")
        return TestResult(
            passed=False,
            stdout="",
            stderr="Script execution timed out after 120 seconds",
            return_code=-1,
            script_path=script_path,
            script_content=script,
            is_element_not_found=False,
        )

    passed = result.returncode == 0 and "TEST PASSED" in result.stdout
    is_enf = _is_element_not_found(result.stderr) if not passed else False
    screenshot_path = _find_screenshot() if not passed else ""

    logger.info("Exit code: %d | Passed: %s", result.returncode, passed)
    if result.stdout.strip():
        logger.debug("STDOUT: %s", result.stdout.strip())
    if result.stderr.strip():
        logger.debug("STDERR: %s", result.stderr.strip())

    return TestResult(
        passed=passed,
        stdout=result.stdout,
        stderr=result.stderr,
        return_code=result.returncode,
        screenshot_path=screenshot_path,
        is_element_not_found=is_enf,
        script_path=script_path,
        script_content=script,
    )
