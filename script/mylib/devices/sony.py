from mylib.devices.common import make_info

TAGS = ['XML:DeviceModelName', 'XML:CreationDateValue', 'QuickTime:CreateDate']
MODELS = ['DSC-RX10M5', 'FDR-AX43A', 'ILCE-6700']


def read(fname, values, default_timezone):
    model = str(values.get('XML:DeviceModelName', ''))
    if model not in MODELS:
        return None
    return make_info('Sony', model, values.get('XML:CreationDateValue'), values.get('QuickTime:CreateDate'),
                     default_timezone)
