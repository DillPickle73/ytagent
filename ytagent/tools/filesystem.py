from pathlib import Path

CHANNEL_SUBDIRS = ["scripts", "renders", "thumbnails", "metadata", "logs", "audio"]


def ensure_channel_dirs(channel_id: str, base: str = "data") -> dict[str, Path]:
    dirs = {}
    for subdir in CHANNEL_SUBDIRS:
        p = Path(base) / channel_id / subdir
        p.mkdir(parents=True, exist_ok=True)
        dirs[subdir] = p
    return dirs
