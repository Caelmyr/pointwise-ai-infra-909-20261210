from collections import defaultdict

from ..consignors import form


def unpack_parts(body):
    form(body, 'ribbon counter minute chunks')
    parts = body['chunks']
    if not isinstance(parts, list) or not 1 <= len(parts) <= 65536:
        raise ValueError('provide 1 to 65536 chunks')
    total = 0
    for part in parts:
        if not isinstance(part, str):
            raise ValueError('chunk uses hexadecimal string')
        length = len(part)
        total += length
        if total > 131072 or length % 2:
            raise ValueError('invalid chunk length')
        try:
            data = bytes.fromhex(part)
        except ValueError as error:
            raise ValueError('chunk has nonhex characters') from error
        if len(data) * 2 != length:
            raise ValueError('chunk must not embed whitespace')
        yield data


def grouping(entries):
    result = defaultdict(lambda: {'pins': [], 'retail': 0, 'floor': 0})
    for pin in entries:
        bucket = result[pin['vendor']]
        bucket['pins'].append(pin['pin'])
        bucket['retail'] += pin['retail']
        bucket['floor'] += pin['floor']
    return [{'vendor': vendor, 'pins': sorted(bucket['pins']), 'retail': bucket['retail'], 'floor': bucket['floor']}
            for vendor, bucket in sorted(result.items())]
