import functools
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mylib.exif import tag_agent

CONFIG_PATH = Path(__file__).resolve().parent.parent / 'video_devices.toml'


@dataclass
class VideoInfo:
    make: str | None = None  # brand, e.g. Apple; None if not in the file and no device in the config matches
    model: str | None = None
    time: datetime | None = None  # local time with time zone, or UTC if has_timezone is False
    has_timezone: bool = False
    timezone_from_option: bool = False  # True if the time zone comes from -z instead of the file

    def __eq__(self, other):
        """Same device, model, time and time zone, wherever the time zone comes from."""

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
        if self.timezone_from_option:
            time += ' (time zone from -z)'
        return ', '.join(s for s in [self.make, self.model or 'no model', time] if s)


@functools.cache
def _config():
    path = CONFIG_PATH
    with open(path, 'rb') as f:
        config = tomllib.load(f)
    for name, d in config.items():
        for key in ['model', 'match', 'time']:
            if key not in d:
                raise ValueError(f'{path}: [{name}] has no "{key}"')
    return config


def parse_time(value, fmt):
    """None if value is missing, 0000:00:00 00:00:00 or not in the format."""
    try:
        return datetime.strptime(str(value), fmt)
    except ValueError:
        return None


APPLE_MAKE = 'QuickTime:Make'
APPLE_MODEL = 'QuickTime:Model'
APPLE_TIME = 'QuickTime:CreateDate'  # UTC
APPLE_TIMEZONE = 'QuickTime:CreationDate'  # local time with time zone


def make_info(make, model, local_value, utc_value, default_timezone):
    local_time = parse_time(local_value, '%Y:%m:%d %H:%M:%S%z')
    if local_time:
        return VideoInfo(make, model, local_time, has_timezone=True)
    utc_time = parse_time(utc_value, '%Y:%m:%d %H:%M:%S')
    if utc_time:
        utc_time = utc_time.replace(tzinfo=timezone.utc)
        if default_timezone is not None:
            local_time = utc_time.astimezone(timezone(timedelta(hours=default_timezone)))
            return VideoInfo(make, model, local_time, has_timezone=True, timezone_from_option=True)
    return VideoInfo(make, model, utc_time)


def read_model_tag(fname, tag):
    """Read a tag with -ee, which is slow, so only for devices that need it."""
    value = tag_agent.get_et().get_tags(str(fname), [tag], params=['-ee'])[0].get(tag)
    return str(value) if value else None


def read_info(fname, default_timezone=None):
    """Read model and time of a video.

    Apple tags are tried first: Apple videos and videos encoded by mp4.convert have them.
    If there is no model in them, the tags listed in video_devices.toml are used.
    default_timezone: hours from UTC, used if the video does not record a time zone.
    """
    config = _config()
    tags = {APPLE_MAKE, APPLE_MODEL, APPLE_TIME, APPLE_TIMEZONE}
    for d in config.values():
        tags.update(d['model'])
        tags.add(d['time'])
        if 'timezone' in d:
            tags.add(d['timezone'])
    # -u: Insta360 is only recognizable by a tag unknown to exiftool
    values = tag_agent.get_et().get_tags(str(fname), sorted(tags), params=['-u'])[0]

    model = values.get(APPLE_MODEL)
    if model:
        model = str(model)
        make = values.get(APPLE_MAKE)
        make = str(make) if make else None
        return make_info(make, model, values.get(APPLE_TIMEZONE), values.get(APPLE_TIME), default_timezone)

    for name, d in config.items():
        for tag in d['model']:
            model = str(values.get(tag, ''))
            if not model.startswith(tuple(d['match'])):
                continue
            if 'model_tag' in d:  # e.g. Insta360, whose model is only in the trailer
                model = read_model_tag(fname, d['model_tag']) or name
            return make_info(name, model, values.get(d.get('timezone')), values.get(d['time']), default_timezone)
    return VideoInfo()
