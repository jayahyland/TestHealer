import json
import logging
import os
import re
import shutil

import ai_client
import config
import prompts
import test_runner
import utils

logger = logging.getLogger("testhealer")



def _extract_failing_selector(stderr):
    """Parse the failing selector from Playwright's error message."""
    # Playwright errors look like: waiting for locator("...") to be visible
    match = re.search(r'waiting for locator\("(.+?)"\)', stderr)
    if match:
        return match.group(1)
    # Also try: waiting for selector "..."
    match = re.search(r'waiting for selector "(.+?)"', stderr)
    if match:
        return match.group(1)
    return ""


def _get_fix_from_claude(script, failure):
    """Send screenshot + failing selector to Claude, get corrected selector,
    then do str.replace() on the original script."""
    if not failure.screenshot_path or not os.path.exists(failure.screenshot_path):
        logger.warning("No screenshot available for healing")
        return script

    failing_selector = _extract_failing_selector(failure.stderr)
    if not failing_selector:
        logger.warning("Could not extract failing selector from error")
        return script

    image_b64 = utils.read_image_as_base64(failure.screenshot_path)

    # Read DOM info if available (dumped by the test script on failure)
    dom_info = ""
    dom_info_path = os.path.join(utils.SCREENSHOTS_DIR, "dom_info.txt")
    if os.path.exists(dom_info_path):
        with open(dom_info_path, "r", encoding="utf-8") as f:
            dom_info = f.read()
        logger.info("[HEAL] DOM info loaded (%d chars)", len(dom_info))

    user_message = prompts.SELF_HEAL_PROMPT.format(
        error=failure.stderr[:500],
        failing_selector=failing_selector,
        dom_info=dom_info,
    )

    logger.info("Sending screenshot to Claude for selector fix...")
    logger.info("[HEAL] Failing selector: %s", failing_selector)

    raw = ai_client.ask_with_image(
        system=prompts.SELF_HEAL_SYSTEM,
        text=user_message,
        image_b64=image_b64,
        max_tokens=256,
    )

    # Claude returns just the corrected selector string
    corrected_selector = raw.strip().strip('"').strip("'").strip('`')

    # The script uses double-quoted strings: page.wait_for_selector("...")
    # So the selector MUST use single quotes internally to avoid syntax errors.
    corrected_selector = corrected_selector.replace('"', "'")

    logger.info("[HEAL] Corrected selector: %s", corrected_selector)

    if not corrected_selector or corrected_selector == failing_selector:
        logger.info("[HEAL] No usable correction returned")
        return script

    # Surgical replacement: swap ONLY the failing selector in the original script
    fixed_script = script.replace(failing_selector, corrected_selector)
    return fixed_script


def _archive_screenshot(failure, attempt):
    """Rename the failure screenshot to include the attempt number."""
    if failure.screenshot_path and os.path.exists(failure.screenshot_path):
        base, ext = os.path.splitext(failure.screenshot_path)
        archived = f"{base}_heal{attempt}{ext}"
        shutil.move(failure.screenshot_path, archived)
        logger.debug("Archived screenshot to %s", archived)
        return archived
    return ""


def _extract_selector_changes(original_script, fixed_script):
    """Ask Claude to identify which selectors changed between scripts.

    Returns a list of dicts: [{"old": "...", "new": "..."}, ...]
    """
    user_message = _SELECTOR_EXTRACT_PROMPT.format(
        original=original_script,
        fixed=fixed_script,
    )

    logger.info("[HEAL] Extracting selector changes for auto-update...")
    raw = ai_client.ask(
        system=_SELECTOR_EXTRACT_SYSTEM,
        user_message=user_message,
        max_tokens=1024,
    )

    # Strip markdown fences if Claude wraps the JSON
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)
        raw = raw.strip()

    try:
        changes = json.loads(raw)
        if isinstance(changes, list):
            return changes
    except json.JSONDecodeError:
        logger.warning("[HEAL] Could not parse selector changes: %s", raw[:200])

    return []


def _update_selectors_file(changes):
    """Write corrected selectors back to selectors.py.

    For each {old, new} pair, find the old value in selectors.py
    and replace it with the new one.
    """
    selectors_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selectors.py")

    with open(selectors_path, "r", encoding="utf-8") as f:
        content = f.read()

    updated = False
    for change in changes:
        old_sel = change.get("old", "")
        new_sel = change.get("new", "")
        if not old_sel or not new_sel or old_sel == new_sel:
            continue
        if old_sel in content:
            # Replace the selector value and remove TODO marker if present
            old_line_pattern = f'"{old_sel}"'
            new_line_value = f'"{new_sel}"'
            if old_line_pattern in content:
                content = content.replace(old_line_pattern, new_line_value)
                updated = True
                logger.info("[HEAL] Updated selector: %s -> %s", old_sel, new_sel)
            # Also try single quotes
            old_line_pattern = f"'{old_sel}'"
            new_line_value = f"'{new_sel}'"
            if old_line_pattern in content:
                content = content.replace(old_line_pattern, new_line_value)
                updated = True

    if updated:
        # Remove TODO comments from lines that were updated
        lines = content.split("\n")
        cleaned = []
        for line in lines:
            for change in changes:
                new_sel = change.get("new", "")
                if new_sel and new_sel in line and "# TODO" in line:
                    line = line.split("# TODO")[0].rstrip()
            cleaned.append(line)
        content = "\n".join(cleaned)

        with open(selectors_path, "w", encoding="utf-8") as f:
            f.write(content)
        logger.info("[HEAL] selectors.py updated with %d corrected selector(s)", len(changes))
    else:
        logger.info("[HEAL] No matching selectors found in selectors.py to update")


def _learn_from_heal(original_script, fixed_script):
    """After a successful heal, extract selector changes and persist them."""
    try:
        changes = _extract_selector_changes(original_script, fixed_script)
        if changes:
            _update_selectors_file(changes)
        else:
            logger.info("[HEAL] No selector changes to persist")
    except Exception as e:
        # Learning is best-effort — never let it break the main flow
        logger.warning("[HEAL] Failed to persist selector changes: %s", e)


def heal_and_retry(original_script, failure):
    """Attempt to fix a failing test up to MAX_HEAL_RETRIES times.

    Args:
        original_script: The Python source that failed.
        failure: TestResult from the failed execution.

    Returns:
        TestResult — either a passing result with healed=True,
        or the last failure after exhausting retries.
    """
    # Save the original script as a backup
    utils.save_script(original_script, prefix="test_original_backup")

    current_script = original_script
    current_failure = failure
    # Track all selector replacements made across attempts
    all_selector_changes = []

    for attempt in range(1, config.MAX_HEAL_RETRIES + 1):
        logger.info(
            "[HEAL] Attempt %d/%d", attempt, config.MAX_HEAL_RETRIES
        )

        # Extract what failed before calling Claude
        failing_selector = _extract_failing_selector(current_failure.stderr)

        fixed_script = _get_fix_from_claude(current_script, current_failure)

        if fixed_script == current_script:
            logger.info("[HEAL] Claude returned identical script, stopping.")
            current_failure.heal_attempts = attempt - 1
            return current_failure

        # Track the selector change we just made
        corrected_selector = _extract_failing_selector_replacement(
            current_script, fixed_script, failing_selector
        )
        if failing_selector and corrected_selector:
            all_selector_changes.append({
                "old": failing_selector,
                "new": corrected_selector,
            })

        # Save the fixed script
        utils.save_script(fixed_script, prefix=f"test_heal_attempt_{attempt}")

        # Archive the current screenshot before re-running
        _archive_screenshot(current_failure, attempt)

        # Execute the fixed script
        result = test_runner.run(fixed_script)

        if result.passed:
            logger.info(
                "[HEAL] Test PASSED after %d healing attempt(s).", attempt
            )
            result.healed = True
            result.heal_attempts = attempt

            # Persist all selector changes to selectors.py
            if all_selector_changes:
                _update_selectors_file(all_selector_changes)

            return result

        if not result.is_element_not_found:
            logger.info(
                "[HEAL] Failure is not element-not-found (likely a real bug), "
                "stopping healing."
            )
            result.heal_attempts = attempt
            return result

        # Continue with the new failure for the next iteration
        current_script = fixed_script
        current_failure = result

    logger.info(
        "[HEAL] Exhausted %d retries. Returning last failure.",
        config.MAX_HEAL_RETRIES,
    )
    current_failure.heal_attempts = config.MAX_HEAL_RETRIES
    return current_failure


def _extract_failing_selector_replacement(old_script, new_script, failing_selector):
    """Figure out what the failing selector was replaced with."""
    if not failing_selector:
        return ""
    # The new script has the failing_selector replaced with something else.
    # Find what's different by checking what's in new_script where failing_selector was.
    # Since we did str.replace(), the corrected selector is whatever is NOT in old_script.
    # Simplest approach: we know the old selector, find what replaced it.
    import difflib
    old_lines = old_script.splitlines()
    new_lines = new_script.splitlines()
    for old_line, new_line in zip(old_lines, new_lines):
        if old_line != new_line and failing_selector in old_line:
            # Extract the replacement from the new line
            # The new line has the corrected selector in place of the old one
            corrected = new_line.replace(old_line.replace(failing_selector, ""), "")
            # Simpler: just find what's between the same surrounding text
            prefix = old_line.split(failing_selector)[0]
            suffix = old_line.split(failing_selector)[-1]
            candidate = new_line
            if prefix and candidate.startswith(prefix):
                candidate = candidate[len(prefix):]
            if suffix and candidate.endswith(suffix):
                candidate = candidate[:-len(suffix)]
            if candidate and candidate != failing_selector:
                return candidate
    return ""
