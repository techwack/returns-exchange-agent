from datetime import date

import pytest

from returns_agent.db import connect, seed

TODAY = date(2026, 12, 23)


@pytest.fixture
def conn():
    """A fresh in-memory database for each test."""
    connection = connect()
    seed(connection, today=TODAY)
    yield connection
    connection.close()
