import logging
import time

from app.core import logs
from app.core.config import settings
from app.worker import scheduler

logger = logging.getLogger("app.worker")


def main() -> None:
    logs.setup()
    logger.info("worker started", extra={"timezone": settings.app_timezone})
    try:
        next_minute = next_quarter = 0.0
        while True:
            if time.monotonic() >= next_minute:
                next_minute = time.monotonic() + 60
                scheduler.run(scheduler.EVERY_MINUTE)
            if time.monotonic() >= next_quarter:
                next_quarter = time.monotonic() + 900
                scheduler.run(scheduler.EVERY_QUARTER)
            scheduler.run(scheduler.OFTEN)
            time.sleep(5)
    except KeyboardInterrupt:
        logger.info("worker stopped")


if __name__ == "__main__":
    main()
