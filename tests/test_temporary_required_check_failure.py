"""Temporary negative control for the master required-check ruleset."""

import os
import platform

import pytest


def test_intentional_amd64_failure():
    if os.environ.get("GITHUB_EVENT_NAME") == "pull_request" and platform.machine() == "x86_64":
        pytest.fail("Intentional AMD64 failure to verify master merge protection")
