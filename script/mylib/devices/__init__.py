"""Read the make, model and time of a video; each brand has its own module."""
from mylib.devices import apple, dji, insta360, sony
from mylib.devices.common import VideoInfo, read_tags

BRANDS = [apple, sony, dji, insta360]  # apple first: it also reads videos encoded by mp4.convert


def read_info(fname, default_timezone=None):
    """default_timezone: hours from UTC, used if the video does not record a time zone."""
    tags = sorted({tag for brand in BRANDS for tag in brand.TAGS})
    values = read_tags(fname, tags, '-u')  # one exiftool call for all brands
    for brand in BRANDS:
        info = brand.read(fname, values, default_timezone)
        if info:
            return info
    return VideoInfo()
