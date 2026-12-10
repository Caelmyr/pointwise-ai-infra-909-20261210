from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from .counter import Market


def pin(serial, vendor, marked, minimum, name):
    raw = name.encode('utf-8')
    return b'I' + pack('>BBHHB', serial, vendor, marked, minimum, len(raw)) + raw


def ribbon(pins, messages=()):
    markings = [text.encode('utf-8') for text in messages]
    caption = b''.join(b'M' + bytes([len(line)]) + line for line in markings)
    return b'PN1' + b''.join(pins) + caption + b'Z' + bytes([len(pins), 0])


def demo():
    with TemporaryDirectory(prefix='pin-counter-') as dirname:
        path = Path(dirname) / 'demo.sqlite'
        market = Market(path)
        market.dispatch('seller', {'vendor': 1, 'name': '林摊', 'counter': 'East', 'opens': 10, 'closes': 90})
        data = ribbon([pin(17, 1, 600, 450, '青枝')], ('桌面登记',))
        market.dispatch('ribbon', {'ribbon': 'Tour', 'counter': 'East', 'minute': 20,
                                   'chunks': [bytes([value]).hex() for value in data]})
        market.dispatch('offer', {'offer': 'Single', 'ribbon': 'Tour', 'kind': 'single', 'authority': 'Clerk',
                                  'built': 21, 'closes': 75, 'lines': [{'pin': 17, 'payout': 600}]})
        board = market.dispatch('board', {'board': 'Front', 'ribbon': 'Tour', 'offers': ['Single'],
                                         'mode': 'single', 'begins': 22, 'steward': 'Clerk'})
        sale = market.dispatch('sale', {'payment': 'Walkup', 'board': 'Front', 'code': board['labels'][0]['code'],
                                        'minute': 23, 'buyer': 'Guest', 'cash': 600, 'clerk': 'Clerk'})
        reopened = Market(path)
        slip = reopened.report('slip', {'code': sale['receipt']})
        owner = reopened.report('statement', {'vendor': 1, 'through': 30})
        return {'slip': slip, 'seller_due': owner['outstanding'], 'receipt': sale['receipt'],
                'reopened': slip['receipt'] == sale['receipt']}
