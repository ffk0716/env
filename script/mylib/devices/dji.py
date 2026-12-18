"""DJI writes the model in Encoder and no time zone."""
from mylib.devices.common import make_info

TAGS = ['QuickTime:Encoder', 'QuickTime:CreateDate']
MODELS = ['DJIAction2', 'DJI OsmoAction4', 'DJI OsmoAction6']


def read(fname, values, default_timezone):
    model = str(values.get('QuickTime:Encoder', ''))
    if model not in MODELS:
        return None
    return make_info('DJI', model, None, values.get('QuickTime:CreateDate'), default_timezone)
