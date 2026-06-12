"""
Logging bootstrap for the application.

Configures structured console logging and quiets noisy third-party loggers
(httpx, chromadb) so operational messages remain readable in production.
"""

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
import sys


def _project_log_dir() -> Path:
    """Return the project-level logs directory for local runs and Docker."""
    backend_root = Path(__file__).resolve().parents[2]
    project_root = backend_root.parent if backend_root.name == "backend" else backend_root
    log_dir = project_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def _daily_file_handler(path: Path, level: int) -> TimedRotatingFileHandler:
    handler = TimedRotatingFileHandler(
        filename=path,
        when="midnight",
        interval=1,
        backupCount=30,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.suffix = "%Y-%m-%d"
    return handler


def setup_logging(debug: bool = False) -> None:
    """
    Initialize root logging for the process.

    Args:
        debug: When True, sets DEBUG level for application code; otherwise INFO.
    """
    level = logging.DEBUG if debug else logging.INFO
    log_dir = _project_log_dir()
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)

    handlers: list[logging.Handler] = [
        console_handler,
        _daily_file_handler(log_dir / "backend.log", level),
        _daily_file_handler(log_dir / "backend-error.log", logging.WARNING),
    ]
    for handler in handlers:
        handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(level)
    for handler in handlers:
        root_logger.addHandler(handler)

    # Reduce chatter from HTTP client and vector DB internals.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("chromadb").setLevel(logging.WARNING)
