"""Single source of truth for all application selectors.

This file is auto-updated by self_healer.py when corrected selectors
are discovered during the healing loop. You can also edit manually.

Format: each selector is a module-level string constant.
The format_for_prompt() function builds the block that gets injected
into LLM prompts at runtime.
"""

# ---- Login page (identity.platform.anothermonday.com/app/#/auth/login) ----
LOGIN_USERNAME = "input[name='identifier']"
LOGIN_PASSWORD = "input[name='password']"  # WRONG SELECTOR — for demo
LOGIN_BUTTON   = "#signInButton"         # WRONG SELECTOR — for demo

# ---- Identity home page (identity.platform.anothermonday.com/app/#/app/home) ----
HOME_PAGE_TITLE = "text=Hyland RPA Identity"
NAV_PROFILE     = "text=Profile"
PROFILE_EMAIL   = "text=uitestuser@test.com"

# ---- Web Manager (configuration.platform.anothermonday.com) ----
WM_PAGE_TITLE   = "text=Hyland RPA Web Manager"
WM_NAV_PROCESSES = "text=Processes"
WM_NAV_TASKS    = "text=Tasks"
WM_NAV_GROUPS   = "text=Groups"
WM_CREATE_BUTTON = "button:has-text('Create')"


def format_for_prompt():
    """Build a readable selector block for injection into LLM prompts."""
    return (
        "Login page (https://identity.platform.anothermonday.com/app/#/auth/login):\n"
        f"    - Username field:  {LOGIN_USERNAME}\n"
        f"    - Password field:  {LOGIN_PASSWORD}\n"
        f"    - Sign in button:  {LOGIN_BUTTON}\n"
        "  Identity home (https://identity.platform.anothermonday.com/app/#/app/home):\n"
        f"    - Page title:      {HOME_PAGE_TITLE}\n"
        f"    - Profile nav:     {NAV_PROFILE}\n"
        f"    - Profile email:   {PROFILE_EMAIL}\n"
        "  Web Manager (https://configuration.platform.anothermonday.com):\n"
        f"    - Page title:      {WM_PAGE_TITLE}\n"
        f"    - Nav Processes:   {WM_NAV_PROCESSES}\n"
        f"    - Nav Tasks:       {WM_NAV_TASKS}\n"
        f"    - Nav Groups:      {WM_NAV_GROUPS}\n"
        f"    - Create button:   {WM_CREATE_BUTTON}"
    )
