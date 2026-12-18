"""Global redaction filter: no mobiles, long digit runs, emails or card numbers in logs."""
import logging
import re

_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"), "[card]"),
    (re.compile(r"(?<!\d)\d{9,18}(?!\d)"), "[num]"),
    (re.compile(r"(?<!\d)[6-9]\d{4}[ -]?\d{5}(?!\d)"), "[mobile]"),
]


def redact(text: str) -> str:
    for rx, rep in _PATTERNS:
        text = rx.sub(rep, text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.name == "uvicorn.access" and isinstance(record.args, tuple):
            # uvicorn's AccessFormatter unpacks the 5 args itself; redact them in place instead of flattening
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        else:
            record.msg = redact(record.getMessage())
            record.args = ()
        if record.exc_info:  # tracebacks may embed values
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
            record.exc_info = None
        return True


def install() -> None:
    root = logging.getLogger()
    if not root.handlers:  # logger-level filters skip child loggers; handler filters see every propagated record
        root.addHandler(logging.StreamHandler())
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for h in logging.getLogger(name).handlers:
            h.addFilter(RedactFilter())
