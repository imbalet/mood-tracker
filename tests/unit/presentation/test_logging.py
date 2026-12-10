import logging
from unittest.mock import Mock, patch

from aiohttp.web_log import AccessLogger

from mood_tracker.healthcheck import HealthAccessLogger
from mood_tracker.logger import setup_logging


def test_health_access_log_suppresses_only_successful_probe() -> None:
    logger = HealthAccessLogger(logging.getLogger("test.health"), "%s")
    with patch.object(AccessLogger, "log") as access_log:
        logger.log(Mock(path="/health"), Mock(status=200), 0.1)
        access_log.assert_not_called()
        logger.log(Mock(path="/health"), Mock(status=500), 0.1)
        logger.log(Mock(path="/other"), Mock(status=200), 0.1)
        assert access_log.call_count == 2


def test_logging_quiets_aiogram_update_info() -> None:
    with (
        patch("mood_tracker.logger.logging.basicConfig"),
        patch("mood_tracker.logger.logging.getLogger") as get_logger,
    ):
        setup_logging("INFO")
    get_logger.assert_called_once_with("aiogram.event")
    get_logger.return_value.setLevel.assert_called_once_with(logging.WARNING)
