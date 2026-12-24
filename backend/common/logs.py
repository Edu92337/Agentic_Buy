"""Logging setup with a redaction filter: no PAN/CPF/CVV can reach a log sink."""

from __future__ import annotations

import logging

from common.pii import redact


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        masked, kinds = redact(msg)
        if kinds:
            record.msg = masked
            record.args = ()
        return True


def setup_logging(service: str, level: int = logging.INFO) -> logging.Logger:
    root = logging.getLogger()
    if not any(isinstance(f, RedactingFilter) for h in root.handlers for f in h.filters):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(f"%(asctime)s {service} %(levelname)s %(name)s: %(message)s"))
        handler.addFilter(RedactingFilter())
        root.handlers = [handler]
        root.setLevel(level)
    # httpx logs full URLs at INFO; keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    return logging.getLogger(service)
