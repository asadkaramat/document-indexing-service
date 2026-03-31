import asyncio
import logging
import sys
from pythonjsonlogger import jsonlogger
from worker.database import get_pool
from worker.embedder import get_model
from worker.consumer import run


def _configure_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"
    ))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


_configure_logging()
logger = logging.getLogger(__name__)


async def main():
    logger.info("Initializing indexing worker", extra={"service": "indexing-worker"})
    await get_pool()
    get_model()  # warm up model at startup
    logger.info("Model loaded. Starting consumer loop.", extra={"service": "indexing-worker"})
    await run()


if __name__ == "__main__":
    asyncio.run(main())
