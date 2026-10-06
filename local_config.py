"""Load local app settings without requiring shell exports or extra packages."""
import os
from pathlib import Path
import tomllib


SETTINGS_PATH = Path(__file__).with_name("local_settings.toml")


def carto_api_key(settings_path=SETTINGS_PATH):
    # Explicit environment configuration (including blank) takes precedence.
    if "CARTO_BASEMAP_API_KEY" in os.environ:
        return os.environ["CARTO_BASEMAP_API_KEY"].strip()
    if not settings_path.exists():
        return ""
    with settings_path.open("rb") as settings_file:
        settings = tomllib.load(settings_file)
    key = settings.get("CARTO_BASEMAP_API_KEY", "")
    if not isinstance(key, str):
        raise ValueError("CARTO_BASEMAP_API_KEY in local_settings.toml must be a quoted string")
    return key.strip()
