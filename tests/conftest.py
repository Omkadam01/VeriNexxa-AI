"""Shared pytest fixtures for test isolation."""
import pytest

from claimguard import ai


@pytest.fixture(autouse=True)
def reset_ai_circuit_breaker():
    ai.CIRCUIT_BREAKER.reset()
    yield
    ai.CIRCUIT_BREAKER.reset()
