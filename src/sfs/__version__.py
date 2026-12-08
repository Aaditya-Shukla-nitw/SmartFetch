r"""Single source of truth for application identity, version, and release URLs.

Change APP_NAME, APP_EXE_NAME, APP_MOTTO, PUBLISHER_NAME, GITHUB_REPO, or the
icon source in `packaging/assets/app_icon.svg` (then run `.\dev.ps1 icons`)
to rebrand the desktop app, installer, and Microsoft Store package in one place.
"""

from __future__ import annotations

__version__ = "1.0.0"

APP_NAME = "Smart Fetch"
APP_EXE_NAME = "SmartFetch"
APP_SLUG = "smartfetch"
APP_MOTTO = "Find your Files at the Speed of Thought."
APP_DESCRIPTION = "Find your Files at the Speed of Thought. Local, privacy-first semantic search for your photos, PDFs, and documents."
APP_USER_MODEL_ID = "SmartFetch.Desktop.App"

# Update these before publishing publicly to GitHub / Microsoft Partner Center
PUBLISHER_NAME = "Smart Fetch"
GITHUB_REPO = ""  # e.g. "your-username/SmartFetch" — enables GitHub Releases update checks
WEBSITE_URL = ""  # e.g. "https://smartfetch.example.com"
PRIVACY_URL = ""  # e.g. "https://smartfetch.example.com/privacy"
