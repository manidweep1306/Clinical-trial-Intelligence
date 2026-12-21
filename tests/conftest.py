"""Shared pytest setup for the TrialGuard test suite.

The settings object is built at import time from the environment and .env.
These values are set before any project module is imported, so the tests
never need a real database or a real API key.
"""

import os

os.environ["DB_HOST"] = "127.0.0.1"
os.environ["DB_PORT"] = "5432"
os.environ["DB_NAME"] = "test_db"
os.environ["DB_USER"] = "test_user"
os.environ["DB_PASSWORD"] = "test_password"

os.environ["GOOGLE_API_KEY"] = "test-key"
os.environ["GEMINI_API_KEYS"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["TRIALGUARD_API_TOKEN"] = ""

# Keep every agent on the cloud path so the failover chain is testable.
os.environ["USE_LOCAL_WORKERS"] = "false"
os.environ["USE_NEURO_SYMBOLIC"] = "true"

import pytest


@pytest.fixture(autouse=True)
def disable_rate_limit():
    """Turn off slowapi so repeated requests in one test are not throttled."""
    from api.rate_limit import limiter

    previous = limiter.enabled
    limiter.enabled = False
    try:
        yield
    finally:
        limiter.enabled = previous
