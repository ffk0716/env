from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mylib.exif import tag_agent


@dataclass
class VideoInfo:
    make: str | None = None  # brand, e.g. Apple; None if no brand module recognizes the video
    model: str | None = None
    time: datetime | None = None  # local time with time zone, or UTC if has_timezone is False
    has_timezone: bool = False
    timezone_from_config: bool = False  # True if the time zone comes from timezone.txt instead of the file

    def __eq__(self, other):
        """Same make, model, time and time zone, wherever the time zone comes from."""

        def key(info):
            offset = info.time.utcoffset() if info.time else None
            return info.make, info.model, info.time, info.has_timezone, offset

        return key(self) == key(other)

    def __str__(self):
        """e.g. Apple, iPhone Duo, 2026:12:16 23:58:55-09:00"""
        if self.time is None:
            time = 'no time'
        elif self.has_timezone:
            time = self.time.strftime('%Y:%m:%d %H:%M:%S%:z')
        else:
            time = self.time.strftime('%Y:%m:%d %H:%M:%S') + ' UTC (no time zone)'
        if self.timezone_from_config:
            time += ' (time zone from timezone.txt)'
        return ', '.join(s for s in [self.make, self.model or 'no model', time] if s)


def read_tags(fname, tags, *params):
    """Tag values of fname, e.g. {'QuickTime:Model': 'iPhone Duo'}; tag names are group 0 (pyexiftool -G)."""
    return tag_agent.get_et().get_tags(str(fname), list(tags), params=list(params))[0]


def parse_time(value, fmt):
    """None if value is missing, 0000:00:00 00:00:00 or not in the format."""
    try:
        return datetime.strptime(str(value), fmt)
    except ValueError:
        return None


def make_info(make, model, local_value, utc_value, default_timezone, strip_make=True):
    """local_value: local time with time zone, e.g. 2026:12:16 23:58:55-09:00; utc_value: UTC time.

    strip_make: remove the make from the model, False to keep the model as written in the file.
    """
    if strip_make and make and model:
        model = model.replace(make, '').strip() or model  # e.g. DJI OsmoAction4 -> OsmoAction4
    local_time = parse_time(local_value, '%Y:%m:%d %H:%M:%S%z')
    if local_time:
        return VideoInfo(make, model, local_time, has_timezone=True)
    utc_time = parse_time(utc_value, '%Y:%m:%d %H:%M:%S')
    if utc_time:
        utc_time = utc_time.replace(tzinfo=timezone.utc)
        if default_timezone is not None:
            local_time = utc_time.astimezone(timezone(timedelta(hours=default_timezone)))
            return VideoInfo(make, model, local_time, has_timezone=True, timezone_from_config=True)
    return VideoInfo(make, model, utc_time)
