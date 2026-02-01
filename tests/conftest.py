"""Pytest configuration for async tests."""
import pytest

# Configure pytest-asyncio to use auto mode for async tests
pytest_plugins = ('pytest_asyncio',)

def pytest_configure(config):
    config.addinivalue_line("markers", "anyio: mark test as async")
