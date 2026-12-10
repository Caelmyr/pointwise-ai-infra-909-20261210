from collections import Counter

from ..consignors import ident, number


class Audit:
    def __init__(self, shelf):
        self.shelf = shelf

    def trace(self, pin):
        token = str(number(pin, 'pin', 1, 255))
        current = self.shelf['pins'][token]
        owner = self.shelf['vendors'][str(current['vendor'])]
        source = self.shelf['ribbons'][current['ribbon']]
        prices = [offer['offer'] for offer in self.shelf['offers'].values() if any(line['pin'] == pin for line in offer['lines'])]
        sales = [row for row in self.shelf['receipts'].values() if any(line['pin'] == pin for line in row['lines'])]
        return {'pin': current, 'vendor': owner, 'tape_hash': source['sha256'], 'offer_codes': sorted(prices),
                'sales': [{'at': row['minute'], 'receipt': row['receipt'], 'offer': row['offer']} for row in sales]}

    def reconcile(self, counter, at):
        ident(counter, 'counter')
        number(at, 'reconciliation minute')
        seen, alerts = Counter(), []
        gross, satchel, returned = 0, 0, 0
        for receipt in self.shelf['receipts'].values():
            if receipt['counter'] != counter or receipt['minute'] > at:
                continue
            pins = [line['pin'] for line in receipt['lines']]
            seen.update(pins)
            if any(str(pin) not in self.shelf['pins'] for pin in pins):
                alerts.append({'receipt': receipt['receipt'], 'problem': 'unknown piece'})
            if sum(line['payout'] for line in receipt['lines']) != receipt['price']:
                alerts.append({'receipt': receipt['receipt'], 'problem': 'seller share total'})
            if receipt['cash'] - receipt['change'] != receipt['price']:
                alerts.append({'receipt': receipt['receipt'], 'problem': 'tender balance'})
            gross += receipt['price']
            satchel += receipt['cash']
            returned += receipt['change']
        return {'counter': counter, 'as_of': at, 'gross': gross, 'cash_received': satchel, 'cash_returned': returned,
                'twice_sold': sorted(pin for pin, count in seen.items() if count > 1), 'alerts': alerts}

    def fiscal_chain(self, board):
        key = ident(board, 'board')
        displayed = self.shelf['panels'][key]
        current = self.shelf['ribbons'][displayed['ribbon']]
        offers = [self.shelf['offers'][label['offer']] for label in displayed['labels']]
        sold = [sale for sale in self.shelf['receipts'].values() if sale['board'] == key]
        seller = Counter()
        for receipt in sold:
            for entry in receipt['lines']:
                seller[entry['vendor']] += entry['payout']
        return {'board': key, 'source_hash': current['sha256'], 'printed': [row['offer'] for row in offers],
                'receipts': sorted(receipt['receipt'] for receipt in sold), 'seller_payouts': dict(sorted(seller.items()))}

    def unaccounted(self, counter, at):
        ident(counter, 'counter')
        number(at, 'intake cutoff')
        tracked = {pane['ribbon'] for pane in self.shelf['panels'].values() if pane['from'] <= at}
        rows = []
        for tape in self.shelf['ribbons'].values():
            if tape['counter'] != counter or tape['minute'] > at or tape['ribbon'] in tracked:
                continue
            rows.append({'ribbon': tape['ribbon'], 'at': tape['minute'], 'pieces': len(tape['pins']), 'since': at - tape['minute']})
        return {'counter': counter, 'at': at, 'not_displayed': sorted(rows, key=lambda row: (row['at'], row['ribbon']))}

    def sale_exposures(self, counter, at):
        ident(counter, 'counter')
        number(at, 'exposure cutoff')
        shelves = [row for row in self.shelf['panels'].values() if row['counter'] == counter and row['from'] <= at]
        stock = Counter(pin for board in shelves for card in board['labels'] for pin in card['pins'] if card['through'] >= at)
        return {'counter': counter, 'at': at, 'boards': len(shelves), 'pins_listed': len(stock),
                'duplicated_pins': sorted(pin for pin, count in stock.items() if count > 1)}
