from dotenv import load_dotenv
import os

load_dotenv()

# AWS / Bedrock
AWS_PROFILE = os.environ.get("AWS_PROFILE", "AWSPowerUserAccess-445316526014")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-2")
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-opus-4-5-20251101-v1:0")

# Jira (Phase 2)
JIRA_BASE_URL = os.environ.get("JIRA_BASE_URL", "")
JIRA_USER_EMAIL = os.environ.get("JIRA_USER_EMAIL", "")
JIRA_API_TOKEN = os.environ.get("JIRA_API_TOKEN", "")

# App under test
APP_LOGIN_URL = os.environ.get("APP_LOGIN_URL", "https://identity.platform.anothermonday.com/app/#/auth/login")
APP_URL = os.environ.get("APP_URL", "https://configuration.platform.anothermonday.com")
APP_USERNAME = os.environ.get("APP_USERNAME", "")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")

# Settings
MAX_HEAL_RETRIES = int(os.environ.get("MAX_HEAL_RETRIES", "3"))
HEADLESS = os.environ.get("HEADLESS", "true").lower() == "true"
