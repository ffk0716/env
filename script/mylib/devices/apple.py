"""Apple videos, and videos encoded by mp4.convert, which get the same tags."""
from mylib.devices.common import make_info

TAGS = ['QuickTime:Make', 'QuickTime:Model', 'QuickTime:CreateDate', 'QuickTime:CreationDate']


def read(fname, values, default_timezone):
    model = values.get('QuickTime:Model')
    if not model:
        return None
    make = values.get('QuickTime:Make')
    make = str(make) if make else None  # e.g. encodes made before Make was written
    # keep the model as written, so an encode with an old model (e.g. DJI OsmoAction4) differs and gets updated
    return make_info(make,
                     str(model),
                     values.get('QuickTime:CreationDate'),
                     values.get('QuickTime:CreateDate'),
                     default_timezone,
                     strip_make=False)
