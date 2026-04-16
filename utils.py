import base64
import logging
import os
from datetime import datetime

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
SCREENSHOTS_DIR = os.path.join(OUTPUT_DIR, "screenshots")


def ensure_output_dir():
    """Create output/ and output/screenshots/ if they don't exist."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)


def timestamp():
    """Return a filename-safe timestamp string."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def save_script(script, prefix="test"):
    """Save a Python script to output/ with timestamp. Returns the file path."""
    ensure_output_dir()
    filename = f"{prefix}_{timestamp()}.py"
    filepath = os.path.join(OUTPUT_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(script)
    return filepath


def save_report(content, prefix="report"):
    """Save a report to output/ with timestamp. Returns the file path."""
    ensure_output_dir()
    filename = f"{prefix}_{timestamp()}.txt"
    filepath = os.path.join(OUTPUT_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return filepath


def read_image_as_base64(path):
    """Read an image file and return its base64-encoded string."""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def setup_logging():
    """Configure logging: INFO to console, DEBUG to output/testhealer.log."""
    ensure_output_dir()
    logger = logging.getLogger("testhealer")
    logger.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    logger.addHandler(console)

    logfile = os.path.join(OUTPUT_DIR, "testhealer.log")
    file_handler = logging.FileHandler(logfile, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    )
    logger.addHandler(file_handler)

    return logger
