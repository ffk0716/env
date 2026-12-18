"""Insta360 writes no time zone, and the model only in its trailer."""
from mylib.devices.common import make_info, read_tags

TAGS = ['QuickTime:UUID-Unknown', 'QuickTime:CreateDate']  # UUID-Unknown needs exiftool -u


def read(fname, values, default_timezone):
    if not str(values.get('QuickTime:UUID-Unknown', '')).startswith('INSTA360'):
        return None
    # -ee reads the trailer, which is slow, so only here
    model = read_tags(fname, ['Trailer:Model'], '-ee').get('Trailer:Model')
    model = str(model).removeprefix('Insta360 ') if model else 'Insta360'  # Insta360 Luna Ultra -> Luna Ultra
    return make_info('Insta360', model, None, values.get('QuickTime:CreateDate'), default_timezone)
