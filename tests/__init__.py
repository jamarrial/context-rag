"""Tests run with the Hugging Face Hub switched off.

Every model a test loads must already be in the local cache, which
``uv run poe models`` fills. A test that passes proves that command downloads
what the application needs. This runs before any test module is imported.
"""

import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
