"""Cover pictures: the one inside the audio file, else the one in its folder."""

import os
import struct
import subprocess
from dataclasses import dataclass

NAMES = ("cover", "folder", "front")
KINDS = (".jpg", ".jpeg", ".png", ".webp")


@dataclass(eq=False)
class Cover:
    path: str  # the audio file it belongs to
    png: bytes = b""  # empty when there is no picture
    width: int = 0
    height: int = 0


def read(path):
    png = _png(path)
    if not png:
        image = _in_folder(os.path.dirname(path))
        png = _png(image) if image else b""
    if not png:
        return Cover(path)
    return Cover(path, png, *struct.unpack(">II", png[16:24]))


def _in_folder(folder):
    try:
        files = {name.lower(): name for name in os.listdir(folder)}
    except OSError:
        return None
    wanted = (name + kind for name in NAMES for kind in KINDS)
    return next((os.path.join(folder, files[name]) for name in wanted if name in files), None)


def _png(path):
    """First picture of a file, at most 1024x512."""
    try:
        out = subprocess.run(
            [
                "ffmpeg", "-v", "error", "-i", "file:" + path, "-map", "0:v:0", "-frames:v", "1",
                "-vf", "scale='min(1024,iw)':'min(512,ih)':force_original_aspect_ratio=decrease",
                "-c:v", "png", "-f", "image2pipe", "-",
            ],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return b""
    return out if out.startswith(b"\x89PNG") else b""
