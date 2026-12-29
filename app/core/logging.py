import logging

logger = logging.getLogger("uvicorn.error")

def add_log(message: str) -> None:
    logger.info(message)