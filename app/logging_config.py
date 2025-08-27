import logging
from app.config import LOG_LEVEL, DISABLE_ACCESS_LOG

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.DEBUG),
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("doh")
logger.setLevel(getattr(logging, LOG_LEVEL, logging.DEBUG))
if DISABLE_ACCESS_LOG:
    logging.getLogger("uvicorn.access").disabled = True
logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
