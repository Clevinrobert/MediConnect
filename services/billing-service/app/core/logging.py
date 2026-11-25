"""Secure logging configuration with cardholder and financial data masking."""

import logging
import re
import sys

# Mask patterns for credit card numbers and CVV
CC_PATTERN = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
CVV_PATTERN = re.compile(r"\b\d{3,4}\b")


class FinancialMaskingFormatter(logging.Formatter):
    """Custom logging formatter that masks sensitive credit card numbers."""

    def format(self, record: logging.LogRecord) -> str:
        orig = super().format(record)
        # Redact candidate card sequences to keep last 4 digits
        masked = CC_PATTERN.sub(lambda m: "************" + m.group(0).replace(" ", "").replace("-", "")[-4:], orig)
        return masked


def setup_logging():
    logger = logging.getLogger("billing_service")
    logger.setLevel(logging.INFO)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = FinancialMaskingFormatter(
            "%(asctime)s [%(levelname)s] %(name)s (%(filename)s:%(lineno)d): %(message)s"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


logger = setup_logging()

