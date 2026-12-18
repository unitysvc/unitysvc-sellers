#!/usr/bin/env python3
"""Pass (exit 0) only if the app answers."""

import urllib.request

APP_URL = "https://consulting.example.com/health"

# Raises, and so exits non-zero, on no answer or an HTTP error status.
urllib.request.urlopen(APP_URL, timeout=15)
