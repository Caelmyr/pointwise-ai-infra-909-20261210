from ..consignors import ident, number
from .panels import Panel, barcode


class Showcase:
    def __init__(self, state, prices, trays):
        self.panels = state['panels']
        self.receipts = state['receipts']
        self.prices = prices
        self.trays = trays

    def publish(self, body):
        panel = Panel.parse(body)
        pinned = self.panels.get(panel.board)
        if pinned:
            if pinned['form'] == panel.raw():
                return pinned
            raise ValueError('board already published with different offer terms')
        tape = self.trays.ribbon(panel.ribbon)
        if any(row['ribbon'] == panel.ribbon for row in self.panels.values()):
            raise ValueError('another mode has already taken this ribbon to the counter')
        embodied = set()
        items = []
        for code in panel.offers:
            offer = self.prices.bound(code, panel.begins)
            if offer['ribbon'] != panel.ribbon or offer['kind'] != panel.mode:
                raise ValueError('listed offer does not belong to this ribbon and format')
            listing = {payload['pin'] for payload in offer['lines']}
            if embodied.intersection(listing) or any(self.trays.taken(pin) for pin in listing):
                raise ValueError('a physical pin cannot be offered twice')
            embodied.update(listing)
            items.append({'offer': code, 'code': barcode(panel.board, code, offer['price']), 'price': offer['price'],
                          'pins': sorted(listing), 'through': offer['through']})
        if embodied != {row['pin'] for row in tape['pins']}:
            raise ValueError('published board must account for every pin on the ribbon')
        signed = {'board': panel.board, 'ribbon': panel.ribbon, 'mode': panel.mode, 'from': panel.begins,
                  'counter': tape['counter'], 'labels': items, 'form': panel.raw()}
        self.panels[panel.board] = signed
        return signed

    def board(self, name):
        return self.panels[ident(name, 'board')]

    def label(self, board, code, minute):
        active = self.board(board)
        number(minute, 'sale minute', active['from'])
        tag = next((item for item in active['labels'] if item['code'] == code), None)
        if tag is None:
            raise LookupError('scan is not on this price board')
        offer = self.prices.bound(tag['offer'], minute)
        return active, tag, offer

    def open_labels(self, board, now):
        active = self.board(board)
        number(now, 'minute')
        used = {sale['code'] for sale in self.receipts.values() if sale['minute'] <= now}
        tags = []
        for entry in active['labels']:
            state = 'sold' if entry['code'] in used else 'pending' if now < active['from'] else 'expired' if now > entry['through'] else 'on_sale'
            tags.append(entry | {'state': state})
        return {'board': board, 'mode': active['mode'], 'minute': now, 'tags': tags}

    def display_sheet(self, board, now):
        active = self.open_labels(board, now)
        rows = []
        for tag in active['tags']:
            if tag['state'] != 'on_sale':
                continue
            description = ' + '.join(self.trays.pin(pin)['label'] for pin in tag['pins'])
            rows.append({'code': tag['code'], 'price': tag['price'], 'straight_text': f"{description} | {tag['price']} cents"})
        return {'board': board, 'at': now, 'printable': rows}

    def budget_cards(self, board, now, maximum):
        number(maximum, 'buyer budget')
        labels = self.open_labels(board, now)['tags']
        affordable, high = [], []
        for label in labels:
            if label['state'] != 'on_sale':
                continue
            target = affordable if label['price'] <= maximum else high
            target.append({'code': label['code'], 'pins': label['pins'], 'price': label['price'],
                           'balance': maximum - label['price']})
        return {'board': board, 'at': now, 'budget': maximum, 'affordable': affordable, 'too_expensive': high}

    def board_summary(self, counter, at):
        ident(counter, 'counter')
        number(at, 'snapshot minute')
        groups = []
        for active in sorted(self.panels.values(), key=lambda row: row['board']):
            if active['counter'] != counter or active['from'] > at:
                continue
            active_states = self.open_labels(active['board'], at)['tags']
            inventory = [row for row in active_states if row['state'] == 'on_sale']
            groups.append({'board': active['board'], 'style': active['mode'], 'ribbon': active['ribbon'],
                           'sellable': len(inventory), 'unsold_pins': sum(len(row['pins']) for row in inventory),
                           'listed_total': sum(row['price'] for row in inventory)})
        return {'counter': counter, 'at': at, 'stands': groups}

    def sticker(self, board, code):
        active = self.board(board)
        listing = next((row for row in active['labels'] if row['code'] == code), None)
        if listing is None:
            raise LookupError('label not printed at this board')
        offer = self.prices.offer(listing['offer'])
        return {'board': board, 'scan': code, 'title': ' + '.join(row['label'] for row in offer['lines']),
                'lines': [f"{line['pin']} / {line['label']}" for line in offer['lines']],
                'sale': offer['price'], 'displayed_from': active['from'], 'displayed_until': listing['through']}

    def find_pin(self, board, pin, now):
        self.trays.pin(pin)
        panel = self.open_labels(board, now)
        price_tags = []
        for tag in panel['tags']:
            if pin in tag['pins']:
                price_tags.append({'scan': tag['code'], 'status': tag['state'], 'total': tag['price'],
                                   'included': tag['pins'], 'available_alone': tag['pins'] == [pin] and tag['state'] == 'on_sale'})
        return {'board': board, 'pin': pin, 'at': now, 'listings': price_tags}
