"""Phone ping. Phase 2 swaps this for your own push app; for now it only logs."""
import logging

log = logging.getLogger(__name__)


def notify(channel: str, payload: dict) -> None:
    log.info("notify[%s] %s", channel, payload)
