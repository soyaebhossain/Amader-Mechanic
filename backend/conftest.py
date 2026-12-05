import pytest
from unittest.mock import patch


@pytest.fixture(autouse=True)
def _clear_cache():
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def sms_outbox():
    """Captures SMS sends instead of calling a real gateway."""
    with patch('apps.notifications.tasks.send_transactional_sms_task.delay') as mocked:
        yield mocked
