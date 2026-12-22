import logging
import time

from app.core.config import settings
from app.worker import ingestion, scheduler, sender

logger = logging.getLogger("app.worker")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logger.info(
        "%s worker %s starting (timezone %s)",
        settings.app_name,
        settings.app_version,
        settings.app_timezone,
    )
    scheduler.start()
    sender.start()
    ingestion.start()
    logger.info("worker running, press Ctrl+C to stop")
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        logger.info("worker stopped")


if __name__ == "__main__":
    main()
