"""Load configuration and secrets.

Settings live in config.yaml (checked into version control, no secrets). The API key is read
from the GEMINI_API_KEY environment variable and is never written to a file.
"""

import os
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def load_config(path: Path | str = DEFAULT_CONFIG_PATH) -> dict:
    """Load settings from a YAML file.

    Args:
        path: Path to the YAML config file. Defaults to config.yaml in the project root.

    Returns:
        The settings as a dictionary.

    Raises:
        FileNotFoundError: If the config file does not exist.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_api_key() -> str | None:
    """Return the Gemini API key from the environment, or None if it is not set.

    Returning None (rather than raising) lets the pipeline degrade gracefully: local detection
    still runs and the model review step is skipped with a clear notice.
    """
    return os.environ.get("GEMINI_API_KEY")
