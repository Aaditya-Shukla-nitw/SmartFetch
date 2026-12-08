"""Single source of truth for application identity, version, and release URLs.

Change APP_NAME, PUBLISHER_NAME, GITHUB_REPO, or the icon source in
`packaging/assets/app_icon.svg` (then run `scripts/generate_icons.py`)
to rebrand the desktop app, installer, and Microsoft Store package in one place.
"""

from __future__ import annotations

__version__ = "1.0.0"

APP_NAME = "SmartVault"
APP_SLUG = "smartvault"
APP_DESCRIPTION = "Local, privacy-first semantic search for your photos, PDFs, and documents"
APP_USER_MODEL_ID = "SmartVault.Desktop.App"

# Update these before publishing publicly to GitHub / Microsoft Partner Center
PUBLISHER_NAME = "SmartVault"
GITHUB_REPO = ""  # e.g. "your-username/SmartVault" — enables GitHub Releases update checks
WEBSITE_URL = ""  # e.g. "https://smartvault.example.com"
PRIVACY_URL = ""  # e.g. "https://smartvault.example.com/privacy"
