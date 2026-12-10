from collections import Counter

from ..consignors import form, ident, number
from .papers import Paper, Share


class PriceBook:
    def __init__(self, state, pins, vendors):
        self.offers = state['offers']
        self.pins = pins
        self.vendors = vendors

    def draft(self, form):
        request = Paper.parse(form)
        ribbon = self.pins.ribbon(request.ribbon)
        return self.keep(request, ribbon)

    def quote(self, body):
        form(body, 'offer ribbon proposal authority built closes')
        tape = self.pins.ribbon(ident(body['ribbon'], 'ribbon'))
        wanted = number(body['proposal'], 'proposal', 0, 255)
        found = next((row for row in tape['proposals'] if row['proposal'] == wanted), None)
        if found is None:
            raise LookupError('no such proposal on this ribbon')
        if found['status'] != 'consented':
            raise ValueError('proposal was withdrawn and cannot be priced')
        built = number(body['built'], 'offer built minute')
        request = Paper(ident(body['offer'], 'offer'), tape['ribbon'], 'paired',
                        ident(body['authority'], 'authorization'), built,
                        number(body['closes'], 'offer closing', built),
                        tuple(Share(line['pin'], line['payout']) for line in found['lines']))
        return self.keep(request, tape)

    def keep(self, request, ribbon):
        prior = self.offers.get(request.offer)
        if prior:
            if prior['paper'] == request.terms():
                return prior
            raise ValueError('offer number already names different price terms')
        if request.built < ribbon['minute']:
            raise ValueError('offer predates ribbon intake')
        lines = [self.valid_share(ribbon, request, line) for line in request.lines]
        price = sum(row['payout'] for row in lines)
        saved = {'offer': request.offer, 'ribbon': request.ribbon, 'counter': ribbon['counter'], 'kind': request.kind,
                 'price': price, 'lines': lines, 'paper': request.terms(), 'from': request.built, 'through': request.closes}
        self.offers[request.offer] = saved
        return saved

    def valid_share(self, ribbon, request, share):
        pin = self.pins.pin(share.pin)
        if pin['ribbon'] != ribbon['ribbon']:
            raise ValueError('price line belongs to a different physical packet')
        if self.pins.taken(share.pin):
            raise ValueError('cannot price a pin already sold')
        owner = self.vendors.vendor(pin['vendor'])
        owner.verify(ribbon['counter'], request.built)
        owner.verify(ribbon['counter'], request.closes)
        if share.payout < pin['floor']:
            raise ValueError('price share is below the seller floor')
        if request.kind == 'single' and share.payout != pin['retail']:
            raise ValueError('single offer must use the printed retail amount')
        return {'pin': share.pin, 'payout': share.payout, 'vendor': pin['vendor'], 'label': pin['label'], 'origin': pin['span']}

    def offer(self, code):
        return self.offers[ident(code, 'offer')]

    def bound(self, code, minute):
        details = self.offer(code)
        number(minute, 'offer time', details['from'], details['through'])
        return details

    def proposals(self, ribbon, minute):
        self.pins.ribbon(ribbon)
        number(minute, 'snapshot minute')
        status = Counter()
        stream = []
        for offer in self.offers.values():
            if offer['ribbon'] != ribbon or offer['from'] > minute:
                continue
            current = 'expired' if offer['through'] < minute else 'ready'
            status[current] += 1
            stream.append({'offer': offer['offer'], 'state': current, 'kind': offer['kind'], 'price': offer['price'],
                           'pins': [entry['pin'] for entry in offer['lines']]})
        return {'ribbon': ribbon, 'at': minute, 'offers': sorted(stream, key=lambda row: row['offer']), 'by_state': dict(status)}

    def price_comparison(self, code):
        selected = self.offer(code)
        old = [self.pins.pin(line['pin']) for line in selected['lines']]
        declared = sum(row['retail'] for row in old)
        floors = sum(row['floor'] for row in old)
        return {'offer': code, 'printed_total': selected['price'], 'single_total': declared, 'floor_total': floors,
                'saving': declared - selected['price'], 'list_margin': selected['price'] - floors,
                'lines': [{'pin': row['pin'], 'price_before': source['retail'], 'payout': row['payout'], 'minimum': source['floor']}
                          for row, source in zip(selected['lines'], old)]}

    def seller_offer(self, vendor, counter, at):
        self.vendors.vendor(vendor)
        ident(counter, 'counter')
        number(at, 'quote cutoff')
        proposals = []
        for offer in self.offers.values():
            if offer['counter'] != counter or not offer['from'] <= at <= offer['through']:
                continue
            owned = [line for line in offer['lines'] if line['vendor'] == vendor]
            if owned:
                proposals.append({'offer': offer['offer'], 'kind': offer['kind'], 'quoted_to_seller': sum(row['payout'] for row in owned),
                                  'pins': sorted(line['pin'] for line in owned), 'expires': offer['through']})
        return {'counter': counter, 'vendor': vendor, 'at': at, 'open_quotes': sorted(proposals, key=lambda row: row['offer'])}

    def quote_audit(self, ribbon, first, last):
        self.pins.ribbon(ribbon)
        number(first, 'first print minute')
        number(last, 'last print minute', first)
        rows = [offer for offer in self.offers.values() if offer['ribbon'] == ribbon and first <= offer['from'] <= last]
        rows.sort(key=lambda row: (row['from'], row['offer']))
        chips = []
        for row in rows:
            quick = self.price_comparison(row['offer'])
            chips.append({'offer': row['offer'], 'by': row['paper']['authority'], 'minute': row['from'],
                          'saving': quick['saving'], 'payout': quick['printed_total'], 'kind': row['kind']})
        return {'ribbon': ribbon, 'window': [first, last], 'quote_pages': chips}

    def transfer_quote(self, code, vendor):
        self.vendors.vendor(vendor)
        offer = self.offer(code)
        shares = [row for row in offer['lines'] if row['vendor'] == vendor]
        total = sum(row['payout'] for row in shares)
        source = [self.pins.pin(row['pin']) for row in shares]
        retail = sum(row['retail'] for row in source)
        minimum = sum(row['floor'] for row in source)
        return {'offer': code, 'vendor': vendor, 'planned': total, 'printed_single': retail,
                'protected_floor': minimum, 'pieces': [row['pin'] for row in shares]}
