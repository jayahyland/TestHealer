import argparse
import sys

import classifier
import config
import jira_client
import self_healer
import test_generator
import test_runner
import utils

logger = None


def _build_report(result, mode, description=""):
    """Build a human-readable report string from a TestResult."""
    lines = []
    lines.append("=" * 60)
    lines.append("TESTHEALER REPORT")
    lines.append("=" * 60)
    lines.append(f"Mode:        {mode}")
    if description:
        lines.append(f"Description: {description}")
    lines.append(f"Result:      {'PASS' if result.passed else 'FAIL'}")

    if result.healed:
        lines.append(f"Healed:      Yes (after {result.heal_attempts} attempt(s))")
    elif result.heal_attempts > 0:
        lines.append(f"Heal attempts: {result.heal_attempts} (healing failed)")

    if result.script_path:
        lines.append(f"Script:      {result.script_path}")
    if result.screenshot_path:
        lines.append(f"Screenshot:  {result.screenshot_path}")

    if not result.passed and result.stderr:
        lines.append("")
        lines.append("Error output:")
        lines.append(result.stderr[:2000])

    lines.append("=" * 60)
    return "\n".join(lines)


def run_nl_mode(description):
    """Run a test from a natural language description.

    Flow: generate UI test → execute → self-heal if needed → report.
    """
    logger.info("Mode: Natural Language")
    logger.info("Description: %s", description)

    # Generate the test script
    script = test_generator.generate_ui_test(description)

    # Execute it
    result = test_runner.run(script)

    # Self-heal if element not found
    if not result.passed and result.is_element_not_found:
        logger.info("Element not found — entering self-healing loop...")
        result = self_healer.heal_and_retry(script, result)

    # Report
    report = _build_report(result, mode="Natural Language", description=description)
    print(report)
    utils.save_report(report, prefix="report")

    return result


def run_ticket_mode(ticket_id):
    """Run from a Jira ticket ID.

    Flow: fetch ticket → classify → route to handler → execute → report.
    """
    logger.info("Mode: Jira Ticket")
    logger.info("Ticket: %s", ticket_id)

    # Fetch the ticket
    ticket = jira_client.fetch_ticket(ticket_id)

    # Classify it
    category = classifier.classify(ticket)
    logger.info("Category: %s", category)

    if category == "ui_test":
        description = f"{ticket['summary']}\n\n{ticket['description']}"
        script = test_generator.generate_ui_test(description, ticket=ticket)
        result = test_runner.run(script)

        if not result.passed and result.is_element_not_found:
            logger.info("Element not found — entering self-healing loop...")
            result = self_healer.heal_and_retry(script, result)

        report = _build_report(
            result,
            mode=f"Jira Ticket ({ticket_id}) → ui_test",
            description=ticket["summary"],
        )
        print(report)
        utils.save_report(report, prefix="report")
        return result

    elif category == "security":
        script = test_generator.generate_security_test(ticket)
        result = test_runner.run(script)

        report = _build_report(
            result,
            mode=f"Jira Ticket ({ticket_id}) → security",
            description=ticket["summary"],
        )
        print(report)
        utils.save_report(report, prefix="report_security")
        return result

    elif category == "dependency":
        report_text = test_generator.generate_dependency_report(ticket)

        print("=" * 60)
        print("TESTHEALER — DEPENDENCY IMPACT REPORT")
        print(f"Ticket: {ticket_id} — {ticket['summary']}")
        print("=" * 60)
        print(report_text)
        print("=" * 60)

        utils.save_report(report_text, prefix="report_dependency")
        return None


def main():
    parser = argparse.ArgumentParser(
        description="TestHealer — AI-powered autonomous testing agent",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--nl",
        type=str,
        help="Natural language test description",
    )
    group.add_argument(
        "--ticket",
        type=str,
        help="Jira ticket ID (e.g. RPAHXP-1110)",
    )

    args = parser.parse_args()

    global logger
    logger = utils.setup_logging()

    logger.info("TestHealer starting...")

    try:
        if args.nl:
            result = run_nl_mode(args.nl)
        else:
            result = run_ticket_mode(args.ticket)

        # Exit code
        if result is None:
            sys.exit(0)  # dependency report, no test to pass/fail
        sys.exit(0 if result.passed else 1)

    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
        sys.exit(130)
    except Exception as e:
        logger.error("Fatal error: %s", e, exc_info=True)
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
