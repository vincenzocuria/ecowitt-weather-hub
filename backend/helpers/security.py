"""Piccoli aiuti di sicurezza: cookie solo-HTTPS e token mascherato nei log di accesso."""
import logging
import re

_TOKEN_IN_URL = re.compile(r"([?&](?:token|key|auth)=)[^&\s\"']+", re.IGNORECASE)


def redact_token(text: str) -> str:
    """Sostituisce con *** il valore di ?token= / ?key= / ?auth= in un indirizzo."""
    return _TOKEN_IN_URL.sub(r"\1***", text)


class _RedactTokenFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.args, tuple):
                record.args = tuple(redact_token(a) if isinstance(a, str) else a for a in record.args)
            if isinstance(record.msg, str):
                record.msg = redact_token(record.msg)
        except Exception:
            pass
        return True


def install_token_redaction() -> None:
    """Il token passato nell'indirizzo non deve restare leggibile nei log di accesso."""
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _RedactTokenFilter) for f in access.filters):
        access.addFilter(_RedactTokenFilter())


def request_is_https(request) -> bool:
    """Vero se il browser è arrivato in HTTPS, anche attraverso il tunnel (X-Forwarded-Proto)."""
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"
