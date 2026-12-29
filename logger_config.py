from datetime import datetime
import os
import sys
from pathlib import Path

from loguru import logger

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = Path(os.getenv("LOG_DIR") or (BASE_DIR / "logs"))
LOG_FILE = LOG_DIR / f"app_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log"

_CONFIGURED = False


def setup_logging() -> None:
    """Configure loguru console and rotating file sinks once per process."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger.remove()

    logger.add(
        sys.stderr,
        level=os.getenv("LOG_LEVEL", "INFO"),
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        colorize=True,
    )

    logger.add(
        LOG_FILE,
        level="DEBUG",
        # rotation="10 MB",
        retention=5,
        enqueue=True,
        encoding="utf-8",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {name}:{function}:{line} - {message}",
    )

    _CONFIGURED = True


def read_recent_logs(max_lines: int = 150) -> str:
    """Return the last max_lines lines from the rotating pipeline log file."""
    if not LOG_FILE.exists():
        return "No logs recorded yet."
    try:
        lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:]) if lines else "Log file is empty."
    except Exception as exc:
        return f"Unable to read log file: {exc}"


setup_logging()
