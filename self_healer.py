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

# Prompt used to extract selector changes after a successful heal
_SELECTOR_EXTRACT_SYSTEM = """\
You compare two Playwright test scripts — an original that failed and a fixed
version that passed — and extract ONLY the selector changes.

Return a JSON array of objects. Each object has:
  "old": the selector string from the original script
  "new": the selector string from the fixed script

Only include selectors that actually changed. If no selectors changed, return [].
Return ONLY valid JSON, nothing else."""

_SELECTOR_EXTRACT_PROMPT = """\
ORIGINAL (failed):
{original}

FIXED (passed):
{fixed}

Return the selector changes as a JSON array."""


def _extract_python_code(raw):
    """Strip markdown fences if present."""
    match = re.search(r"```python\s*\n(.*?)```", raw, re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r"```\s*\n(.*?)```", raw, re.DOTALL)
    if match:
        return match.group(1).strip()
    return raw.strip()


def _get_fix_from_claude(script, failure):
    """Send screenshot + error + script to Claude and get a fixed script."""
    if not failure.screenshot_path or not os.path.exists(failure.screenshot_path):
        logger.warning("No screenshot available for healing")
        return script

    image_b64 = utils.read_image_as_base64(failure.screenshot_path)

    user_message = prompts.SELF_HEAL_PROMPT.format(
        error=failure.stderr,
        script=failure.script_content,
    )

    logger.info("Sending screenshot + error to Claude for healing...")
    logger.debug("Error: %s", failure.stderr[:500])

    raw = ai_client.ask_with_image(
        system=prompts.SELF_HEAL_SYSTEM,
        text=user_message,
        image_b64=image_b64,
        max_tokens=8192,
    )

    return _extract_python_code(raw)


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

    for attempt in range(1, config.MAX_HEAL_RETRIES + 1):
        logger.info(
            "[HEAL] Attempt %d/%d", attempt, config.MAX_HEAL_RETRIES
        )

        fixed_script = _get_fix_from_claude(current_script, current_failure)

        if fixed_script == current_script:
            logger.info("[HEAL] Claude returned identical script, stopping.")
            break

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

            # Learn: extract corrected selectors and update selectors.py
            _learn_from_heal(original_script, fixed_script)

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
