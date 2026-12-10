from collections import defaultdict

from .details import Consignor, form, ident, number


def freeze(rows, key, record):
    old = rows.get(key)
    if old is None:
        rows[key] = record
    elif old != record:
        raise ValueError(f'identity {key} already names different terms')
    return rows[key]


class Consignments:
    def __init__(self, state):
        self.vendors = state['vendors']
        self.receipts = state['receipts']
        self.transfers = state['transfers']

    def open(self, names):
        vendor = Consignor.parse(names)
        return freeze(self.vendors, str(vendor.vendor), vendor.json())

    def vendor(self, number_):
        key = str(number(number_, 'seller number', 1, 255))
        return Consignor(**self.vendors[key])

    def counters(self, counter, minute):
        ident(counter, 'counter')
        number(minute, 'minute')
        current = [row for row in self.vendors.values() if row['counter'] == counter and row['opens'] <= minute <= row['closes']]
        current.sort(key=lambda row: row['vendor'])
        return {'counter': counter, 'minute': minute, 'open_sellers': current}

    def statement(self, vendor, through):
        registered = self.vendor(vendor)
        number(through, 'statement minute')
        sold = []
        for receipt in self.receipts.values():
            if receipt['minute'] > through:
                continue
            for entry in receipt['lines']:
                if entry['vendor'] == vendor:
                    sold.append({'receipt': receipt['receipt'], 'pin': entry['pin'], 'due': entry['payout'], 'at': receipt['minute']})
        paid = [row for row in self.transfers.values() if row['vendor'] == vendor and row['at'] <= through]
        credits, remits = sum(row['due'] for row in sold), sum(row['amount'] for row in paid)
        return {'vendor': registered.json(), 'through': through, 'gross': credits, 'remitted': remits,
                'outstanding': credits - remits, 'sales': sorted(sold, key=lambda row: (row['at'], row['pin'])),
                'remittances': sorted(paid, key=lambda row: (row['at'], row['transfer']))}

    def pay(self, body):
        form(body, 'transfer vendor amount at steward')
        current = {'transfer': ident(body['transfer'], 'transfer'), 'vendor': self.vendor(body['vendor']).vendor,
                   'amount': number(body['amount'], 'remittance amount', 1), 'at': number(body['at'], 'remittance minute'),
                   'steward': ident(body['steward'], 'settlement steward')}
        mark = current['transfer']
        if mark in self.transfers:
            return freeze(self.transfers, mark, current)
        existing = [row['at'] for row in self.transfers.values() if row['vendor'] == current['vendor']]
        if existing and current['at'] < max(existing):
            raise ValueError('remittance precedes a closed settlement minute')
        if current['amount'] > self.statement(current['vendor'], current['at'])['outstanding']:
            raise ValueError('remittance exceeds recorded earnings')
        return freeze(self.transfers, mark, current)

    def split_day(self, counter, start, end):
        ident(counter, 'counter')
        number(start, 'first minute')
        number(end, 'last minute', start)
        register = defaultdict(lambda: {'net': 0, 'pins': [], 'receipts': set()})
        for sale in self.receipts.values():
            if sale['counter'] != counter or not start <= sale['minute'] <= end:
                continue
            for line in sale['lines']:
                row = register[line['vendor']]
                row['net'] += line['payout']
                row['pins'].append(line['pin'])
                row['receipts'].add(sale['receipt'])
        return {'counter': counter, 'window': [start, end], 'accounts': [
            {'vendor': vendor, 'net': body['net'], 'pins': sorted(body['pins']), 'receipts': sorted(body['receipts'])}
            for vendor, body in sorted(register.items())]}

    def payable(self, counter, at):
        active = self.counters(counter, at)['open_sellers']
        accounts = []
        for item in active:
            name = item['vendor']
            running = self.statement(name, at)
            accounts.append({'vendor': name, 'name': item['name'], 'unpaid': running['outstanding'],
                             'gross': running['gross'], 'sent': running['remitted']})
        return {'counter': counter, 'at': at, 'accounts': accounts,
                'total_payable': sum(item['unpaid'] for item in accounts)}

    def clerk_register(self, steward, first, through):
        ident(steward, 'settlement steward')
        number(first, 'first minute')
        number(through, 'last minute', first)
        current = [row for row in self.transfers.values() if row['steward'] == steward and first <= row['at'] <= through]
        output = sorted(current, key=lambda row: (row['at'], row['transfer']))
        centres = defaultdict(int)
        for row in output:
            city = self.vendor(row['vendor']).counter
            centres[city] += row['amount']
        return {'steward': steward, 'window': [first, through], 'actions': output,
                'remitted': sum(centres.values()), 'by_counter': dict(sorted(centres.items()))}

    def buyer_pins(self, vendor, start, through):
        holder = self.vendor(vendor)
        number(start, 'first minute')
        number(through, 'last minute', start)
        receipts = {}
        for receipt in self.receipts.values():
            if not start <= receipt['minute'] <= through:
                continue
            owned = [row for row in receipt['lines'] if row['vendor'] == holder.vendor]
            if owned:
                current = receipts.setdefault(receipt['buyer'], {'pieces': 0, 'payable': 0})
                current['pieces'] += len(owned)
                current['payable'] += sum(row['payout'] for row in owned)
        return {'vendor': vendor, 'from': start, 'through': through, 'buyers': dict(sorted(receipts.items()))}
