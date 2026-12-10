from collections import Counter

from ..consignors import ident, number
from ..ribbonframing import scan
from .arrival import grouping, unpack_parts


class Trays:
    def __init__(self, state, owners):
        self.trays = state['ribbons']
        self.pins = state['pins']
        self.sales = state['receipts']
        self.owners = owners

    def register(self, body):
        form = scan(unpack_parts(body))
        ribbon = ident(body['ribbon'], 'ribbon name')
        minutes = number(body['minute'], 'arrival minute')
        counter = ident(body['counter'], 'counter')
        accepted = form | {'ribbon': ribbon, 'counter': counter, 'minute': minutes}
        earlier = self.trays.get(ribbon)
        if earlier is not None:
            if earlier != accepted:
                raise ValueError('ribbon name already stands for another intake')
            return earlier
        for row in form['pins']:
            if str(row['pin']) in self.pins:
                raise ValueError('pin is already present on a registered tray')
            self.owners.vendor(row['vendor']).verify(counter, minutes)
        for row in form['pins']:
            self.pins[str(row['pin'])] = row | {'ribbon': ribbon, 'counter': counter, 'arrived': minutes}
        self.trays[ribbon] = accepted
        return accepted

    def ribbon(self, code):
        return self.trays[ident(code, 'ribbon')]

    def pin(self, pin):
        token = str(number(pin, 'pin number', 1, 255))
        return self.pins[token]

    def taken(self, pin):
        return any(line['pin'] == pin for receipt in self.sales.values() for line in receipt['lines'])

    def inventory(self, counter, at):
        ident(counter, 'counter')
        number(at, 'view minute')
        entries = [row for row in self.pins.values() if row['counter'] == counter and row['arrived'] <= at]
        consumed = {line['pin'] for receipt in self.sales.values() if receipt['minute'] <= at for line in receipt['lines']}
        counts = Counter('sold' if row['pin'] in consumed else 'present' for row in entries)
        return {'counter': counter, 'as_of': at, 'counts': dict(counts), 'by_vendor': grouping(entries),
                'pins': [row | {'state': 'sold' if row['pin'] in consumed else 'present'} for row in sorted(entries, key=lambda e: e['pin'])]}

    def supplier_tray(self, code, vendor):
        tray = self.ribbon(code)
        self.owners.vendor(vendor)
        chosen = [row for row in tray['pins'] if row['vendor'] == vendor]
        return {'ribbon': code, 'vendor': vendor, 'lines': chosen, 'ticket_value': sum(row['retail'] for row in chosen),
                'reserve_total': sum(row['floor'] for row in chosen)}

    def tape_marks(self, code):
        tape = self.ribbon(code)
        ranks = Counter(row['command'] for row in tape['annotations'])
        return {'ribbon': code, 'sha256': tape['sha256'], 'length': tape['octets'], 'seal': tape['seal']['span'],
                'parts': tape['record_count'], 'quote_paper': dict(sorted(ranks.items())),
                'pins': [{'pin': row['pin'], 'label': row['label'], 'span': row['span']} for row in tape['pins']]}

    def endorsements(self, code):
        tape = self.ribbon(code)
        printed = {row['pin']: row for row in tape['pins']}
        proposals = []
        for found in tape['proposals']:
            lines = []
            floors_met = True
            for line in found['lines']:
                pin = printed[line['pin']]
                met = line['payout'] >= pin['floor']
                floors_met = floors_met and met
                lines.append({'pin': line['pin'], 'vendor': pin['vendor'], 'payout': line['payout'],
                              'floor': pin['floor'], 'meets_floor': met, 'span': line['span']})
            reason = 'withdrawn' if found['status'] != 'consented' else 'ok' if floors_met else 'below_floor'
            proposals.append({'proposal': found['proposal'], 'status': found['status'], 'total': found['total'],
                              'span': found['span'], 'sellable': reason == 'ok', 'verdict': reason, 'lines': lines})
        return {'ribbon': code, 'sha256': tape['sha256'], 'proposals': proposals}

    def annotation_strip(self, code, start, end):
        tape = self.ribbon(code)
        number(start, 'first byte', 0, tape['octets'])
        number(end, 'last byte', start, tape['octets'])
        booked = []
        counted = Counter()
        for row in tape['annotations']:
            left, right = row['span']
            if right <= start or end <= left:
                continue
            complete = start <= left and right <= end
            counted['whole' if complete else 'edge'] += 1
            booked.append({'record': row, 'whole': complete})
        return {'ribbon': code, 'span': [start, end], 'records': booked, 'counts': dict(counted)}

    def cargo_receiving(self, counter, since, until):
        ident(counter, 'counter')
        number(since, 'first minute')
        number(until, 'last minute', since)
        arrived = [row for row in self.trays.values() if row['counter'] == counter and since <= row['minute'] <= until]
        arrived.sort(key=lambda row: (row['minute'], row['ribbon']))
        result = []
        for tape in arrived:
            result.append({'ribbon': tape['ribbon'], 'minute': tape['minute'], 'pins': len(tape['pins']),
                           'closed_notes': tape['seal']['closes'], 'retail': sum(row['retail'] for row in tape['pins'])})
        return {'counter': counter, 'window': [since, until], 'arrivals': result}

    def holder_stock(self, vendor, at):
        owner = self.owners.vendor(vendor)
        read = self.inventory(owner.counter, at)
        owned = [row for row in read['pins'] if row['vendor'] == vendor]
        left, sold = [], []
        for row in owned:
            portion = left if row['state'] == 'present' else sold
            portion.append({'pin': row['pin'], 'name': row['label'], 'price': row['retail'], 'ribbon': row['ribbon']})
        return {'vendor': vendor, 'at': at, 'remaining': left, 'sold': sold,
                'remaining_retail': sum(row['price'] for row in left)}

    def search(self, counter, phrase, at):
        if not isinstance(phrase, str) or not phrase.strip() or len(phrase) > 40:
            raise ValueError('search requires a name of up to 40 characters')
        available = self.inventory(counter, at)['pins']
        found = [row for row in available if phrase.casefold() in row['label'].casefold() and row['state'] == 'present']
        return {'counter': counter, 'at': at, 'matches': [{'pin': row['pin'], 'name': row['label'], 'vendor': row['vendor'],
                                                         'retail': row['retail']} for row in found]}

    def title_index(self, code):
        tape = self.ribbon(code)
        index = {}
        for row in tape['pins']:
            group = index.setdefault(row['label'].casefold(), {'title': row['label'], 'pieces': []})
            group['pieces'].append({'pin': row['pin'], 'owner': row['vendor'], 'span': row['span']})
        names = [index[title] for title in sorted(index)]
        for group in names:
            group['pieces'].sort(key=lambda row: row['pin'])
        return {'ribbon': code, 'names': names, 'distinct_titles': len(names)}
