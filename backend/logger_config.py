# backend/logger_config.py
import logging

logger = logging.getLogger(__name__)

def configure_logger():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    return logger