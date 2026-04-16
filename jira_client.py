import logging

import requests

import config

logger = logging.getLogger("testhealer")


def _extract_text(adf_node):
    """Recursively extract plain text from Jira's Atlassian Document Format.

    ADF is a nested JSON structure. We walk all nodes, pulling text from
    nodes where type == "text" and joining with newlines at paragraph
    boundaries.
    """
    if adf_node is None:
        return ""
    if isinstance(adf_node, str):
        return adf_node

    text_parts = []

    if isinstance(adf_node, dict):
        if adf_node.get("type") == "text":
            text_parts.append(adf_node.get("text", ""))
        for child in adf_node.get("content", []):
            text_parts.append(_extract_text(child))

    if isinstance(adf_node, list):
        for item in adf_node:
            text_parts.append(_extract_text(item))

    return "\n".join(part for part in text_parts if part)


def fetch_ticket(ticket_id):
    """Fetch a Jira ticket and return structured data.

    Args:
        ticket_id: Jira issue key (e.g. "RPAHXP-1110").

    Returns:
        dict with keys: id, summary, description, labels, issue_type.

    Raises:
        requests.HTTPError: If the Jira API call fails.
    """
    if not config.JIRA_BASE_URL:
        raise RuntimeError("JIRA_BASE_URL is not set in .env")
    if not config.JIRA_API_TOKEN:
        raise RuntimeError("JIRA_API_TOKEN is not set in .env")

    url = f"{config.JIRA_BASE_URL}/rest/api/3/issue/{ticket_id}"
    logger.info("Fetching Jira ticket: %s", url)

    response = requests.get(
        url,
        auth=(config.JIRA_USER_EMAIL, config.JIRA_API_TOKEN),
        headers={"Accept": "application/json"},
        timeout=30,
    )
    response.raise_for_status()

    data = response.json()
    fields = data.get("fields", {})

    description_raw = fields.get("description")
    if isinstance(description_raw, dict):
        description = _extract_text(description_raw)
    elif isinstance(description_raw, str):
        description = description_raw
    else:
        description = ""

    ticket = {
        "id": ticket_id,
        "summary": fields.get("summary", ""),
        "description": description,
        "labels": fields.get("labels", []),
        "issue_type": fields.get("issuetype", {}).get("name", ""),
    }

    logger.info("Ticket fetched: %s — %s", ticket["id"], ticket["summary"])
    logger.debug("Description: %s", ticket["description"][:300])

    return ticket
