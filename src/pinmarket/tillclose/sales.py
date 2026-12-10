from collections import Counter

from ..consignors import ident, number
from .scans import Tender, hexcode, stamp


class Till:
    def __init__(self, state, boards, trays):
        self.receipts = state['receipts']
        self.boards = boards
        self.trays = trays

    def charge(self, body):
        request = Tender.read(body)
        earlier = self.receipts.get(request.payment)
        if earlier:
            if earlier['request'] == request.fields():
                return earlier
            raise ValueError('payment identity belongs to a different cash intake')
        board, tag, offer = self.boards.label(request.board, request.code, request.minute)
        if any(self.trays.taken(line['pin']) for line in offer['lines']):
            raise ValueError('price tag includes a pin already given to a buyer')
        if request.cash < offer['price']:
            raise ValueError('cash received must be at least the printed price')
        settled = {'board': board['board'], 'counter': board['counter'], 'code': tag['code'], 'offer': offer['offer'],
                   'kind': offer['kind'], 'minute': request.minute, 'cash': request.cash,
                   'change': request.cash - offer['price'],
                   'price': offer['price'], 'clerk': request.clerk, 'buyer': request.buyer,
                   'lines': offer['lines'], 'request': request.fields()}
        settled['receipt'] = stamp(settled)
        self.receipts[request.payment] = settled
        return settled

    def receipt(self, code):
        hexcode(code, 32)
        for row in self.receipts.values():
            if row['receipt'] == code:
                return row
        raise LookupError('no sale from receipt scan')

    def slip(self, code):
        row = self.receipt(code)
        lines = [f"{line['label']} / #{line['pin']} / {line['payout']} cents" for line in row['lines']]
        numbers = [f"PRICE {row['price']}", f"TENDER {row['cash']}", f"CHANGE {row['change']}"]
        return {'receipt': code, 'customer': row['buyer'], 'lines': lines + numbers}

    def day(self, counter, first, last):
        ident(counter, 'counter')
        number(first, 'first minute')
        number(last, 'last minute', first)
        material = [sale for sale in self.receipts.values() if sale['counter'] == counter and first <= sale['minute'] <= last]
        kinds, clerks = Counter(), Counter()
        for row in material:
            kinds[row['kind']] += 1
            clerks[row['clerk']] += row['price']
        return {'counter': counter, 'minutes': [first, last], 'sales': len(material),
                'gross': sum(row['price'] for row in material), 'by_kind': dict(kinds), 'by_clerk': dict(clerks),
                'change': sum(row['change'] for row in material), 'pieces': sum(len(row['lines']) for row in material)}

    def customer_sales(self, buyer, until):
        ident(buyer, 'buyer')
        number(until, 'buyer query minute')
        individual = [row for row in self.receipts.values() if row['buyer'] == buyer and row['minute'] <= until]
        ordered = sorted(individual, key=lambda row: (row['minute'], row['receipt']))
        return {'buyer': buyer, 'until': until, 'paid': sum(row['price'] for row in ordered),
                'purchased': [{'receipt': row['receipt'], 'pins': [p['pin'] for p in row['lines']], 'at': row['minute']}
                              for row in ordered]}

    def from_tape(self, board, through):
        self.boards.board(board)
        number(through, 'sale query minute')
        lines, payouts = [], Counter()
        for sale in self.receipts.values():
            if sale['board'] != board or sale['minute'] > through:
                continue
            for bought in sale['lines']:
                payouts[bought['vendor']] += bought['payout']
            lines.append({'receipt': sale['receipt'], 'paid': sale['price'], 'at': sale['minute'],
                          'pins': sorted(part['pin'] for part in sale['lines']), 'scan': sale['code']})
        return {'board': board, 'through': through, 'seller_due': dict(sorted(payouts.items())),
                'sales': sorted(lines, key=lambda row: (row['at'], row['receipt']))}

    def cashier(self, clerk, day_start, day_end):
        ident(clerk, 'clerk')
        number(day_start, 'day start')
        number(day_end, 'day end', day_start)
        opening = {}
        for row in self.receipts.values():
            if row['clerk'] != clerk or not day_start <= row['minute'] <= day_end:
                continue
            account = opening.setdefault(row['counter'], {'cash': 0, 'change': 0, 'net': 0, 'receipts': []})
            account['cash'] += row['cash']
            account['change'] += row['change']
            account['net'] += row['price']
            account['receipts'].append(row['receipt'])
        for account in opening.values():
            account['receipts'].sort()
        return {'clerk': clerk, 'window': [day_start, day_end], 'drawers': dict(sorted(opening.items()))}

    def tender_book(self, counter, through):
        ident(counter, 'counter')
        number(through, 'latest minute')
        lines = []
        for row in self.receipts.values():
            if row['counter'] != counter or row['minute'] > through:
                continue
            lines.append({'reference': row['receipt'], 'minute': row['minute'], 'cash': row['cash'], 'charge': row['price'],
                          'change': row['change'], 'matches': row['cash'] - row['change'] == row['price']})
        return {'counter': counter, 'through': through, 'tenders': sorted(lines, key=lambda row: (row['minute'], row['reference']))}

    def sale_status(self, payment):
        code = ident(payment, 'payment')
        recorded = self.receipts.get(code)
        if recorded is None:
            return {'payment': payment, 'settled': False, 'receipt': None}
        return {'payment': payment, 'settled': True, 'receipt': recorded['receipt'],
                'booked': recorded['minute'], 'amount': recorded['price'], 'pins': [line['pin'] for line in recorded['lines']]}

    def sale_by_pin(self, pin):
        piece = self.trays.pin(pin)
        for sale in self.receipts.values():
            if any(row['pin'] == pin for row in sale['lines']):
                return {'pin': pin, 'label': piece['label'], 'state': 'sold', 'receipt': sale['receipt'], 'minute': sale['minute']}
        return {'pin': pin, 'label': piece['label'], 'state': 'on_hand', 'receipt': None}
