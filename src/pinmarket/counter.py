from .consignors import Consignments
from .lotcards import PriceBook
from .marketbook import Audit, Book
from .pintrays import Trays
from .showcase import Showcase
from .tillclose import Till


INTAKE = {'seller': ('owners', 'open'), 'ribbon': ('trays', 'register'), 'offer': ('price', 'draft'),
          'quote': ('price', 'quote'), 'board': ('boards', 'publish'), 'sale': ('till', 'charge'),
          'remittance': ('owners', 'pay')}
VIEWS = {
    'title-index': ('trays', 'title_index', 'code'), 'seller-quote': ('price', 'transfer_quote', 'code', '#vendor'),
    'listed-pin': ('boards', 'find_pin', 'board', '#pin', '#now'), 'pin-sale': ('till', 'sale_by_pin', '#pin'),
    'exposures': ('audit', 'sale_exposures', 'counter', '#at'),
    'payable': ('owners', 'payable', 'counter', '#at'), 'remit-register': ('owners', 'clerk_register', 'steward', '#first', '#through'),
    'buyer-pins': ('owners', 'buyer_pins', '#vendor', '#start', '#through'), 'annotation-strip': ('trays', 'annotation_strip', 'code', '#start', '#end'),
    'receiving': ('trays', 'cargo_receiving', 'counter', '#since', '#until'), 'vendor-stock': ('trays', 'holder_stock', '#vendor', '#at'),
    'search': ('trays', 'search', 'counter', 'phrase', '#at'), 'price-compare': ('price', 'price_comparison', 'code'),
    'seller-offers': ('price', 'seller_offer', '#vendor', 'counter', '#at'), 'quote-audit': ('price', 'quote_audit', 'ribbon', '#first', '#last'),
    'budget': ('boards', 'budget_cards', 'board', '#now', '#maximum'), 'stands': ('boards', 'board_summary', 'counter', '#at'),
    'sticker': ('boards', 'sticker', 'board', 'code'), 'board-sales': ('till', 'from_tape', 'board', '#through'),
    'cashier': ('till', 'cashier', 'clerk', '#day_start', '#day_end'), 'tender-book': ('till', 'tender_book', 'counter', '#through'),
    'sale-status': ('till', 'sale_status', 'payment'), 'fiscal-chain': ('audit', 'fiscal_chain', 'board'),
    'unaccounted': ('audit', 'unaccounted', 'counter', '#at'),
    'vendors': ('owners', 'counters', 'counter', '#minute'), 'statement': ('owners', 'statement', '#vendor', '#through'),
    'seller-totals': ('owners', 'split_day', 'counter', '#start', '#end'),
    'ribbon': ('trays', 'ribbon', 'code'), 'pin': ('trays', 'pin', '#pin'),
    'stock': ('trays', 'inventory', 'counter', '#at'), 'supplier-tray': ('trays', 'supplier_tray', 'code', '#vendor'),
    'ribbon-marks': ('trays', 'tape_marks', 'code'), 'endorsements': ('trays', 'endorsements', 'code'),
    'offer': ('price', 'offer', 'code'),
    'ribbon-prices': ('price', 'proposals', 'ribbon', '#minute'),
    'board': ('boards', 'board', 'name'), 'labels': ('boards', 'open_labels', 'board', '#now'),
    'signs': ('boards', 'display_sheet', 'board', '#now'),
    'receipt': ('till', 'receipt', 'code'), 'slip': ('till', 'slip', 'code'),
    'drawer': ('till', 'day', 'counter', '#first', '#last'), 'buyer': ('till', 'customer_sales', 'buyer', '#until'),
    'pin-trace': ('audit', 'trace', '#pin'), 'reconcile': ('audit', 'reconcile', 'counter', '#at'),
}


def counter_roles(state):
    owners = Consignments(state)
    trays = Trays(state, owners)
    price = PriceBook(state, trays, owners)
    boards = Showcase(state, price, trays)
    return {'owners': owners, 'trays': trays, 'price': price, 'boards': boards,
            'till': Till(state, boards, trays), 'audit': Audit(state)}


class Market:
    def __init__(self, file):
        self.book = Book(file)

    def dispatch(self, form, body):
        section, use = INTAKE[form]
        with self.book.sheet(writing=True) as (state, _):
            return getattr(counter_roles(state)[section], use)(body)

    def report(self, name, values):
        if name == 'menu' and not values:
            return {'intake': sorted(INTAKE), 'reports': {key: [v.lstrip('#') for v in row[2:]] for key, row in VIEWS.items()}}
        with self.book.sheet() as (state, revision):
            if name == 'healthz' and not values:
                return {'up': True, 'events': revision, 'display_boards': len(state['panels'])}
            role, action, *params = VIEWS[name]
            if set(values) != {field.lstrip('#') for field in params}:
                raise ValueError('query expects ' + ', '.join(field.lstrip('#') for field in params))
            wire = [int(values[key[1:]]) if key.startswith('#') else values[key] for key in params]
            return getattr(counter_roles(state)[role], action)(*wire)
