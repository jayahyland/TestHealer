import logging

import ai_client
import prompts

logger = logging.getLogger("testhealer")

VALID_CATEGORIES = {"ui_test", "security", "dependency"}


def classify(ticket):
    """Classify a Jira ticket into one of: ui_test, security, dependency.

    Args:
        ticket: dict with keys id, summary, description, labels, issue_type.

    Returns:
        One of "ui_test", "security", "dependency".
    """
    user_message = prompts.CLASSIFICATION_PROMPT.format(
        summary=ticket["summary"],
        description=ticket["description"],
        labels=", ".join(ticket["labels"]),
        issue_type=ticket["issue_type"],
    )

    logger.info("Classifying ticket %s...", ticket["id"])

    result = ai_client.ask(
        system=prompts.CLASSIFICATION_SYSTEM,
        user_message=user_message,
        max_tokens=50,
    )

    category = result.strip().lower()

    if category not in VALID_CATEGORIES:
        logger.warning(
            "Unexpected classification '%s', defaulting to ui_test", category
        )
        category = "ui_test"

    logger.info("Ticket %s classified as: %s", ticket["id"], category)
    return category
