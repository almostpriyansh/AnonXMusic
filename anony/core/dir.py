# Copyright (c) 2025 AnonymousX1025
# Licensed under the MIT License.
# This file is part of AnonXMusic


import shutil
from pathlib import Path

from anony import logger


def ensure_dirs():
    """
    Ensure that the necessary directories exist.
    """
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg must be installed and accessible in the system PATH.")
    if not shutil.which("deno"):
        logger.warning("Deno was not found. YouTube downloads may fail until Deno is installed.")

    for directory in ["cache", "downloads", "anony/cookies"]:
        Path(directory).mkdir(parents=True, exist_ok=True)
    logger.info("Cache directories updated.")
