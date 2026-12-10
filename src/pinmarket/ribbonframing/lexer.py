from hashlib import sha256

from .frames import ARGUMENTS, LENGTH_FIELDS, MARKER, Frame, RibbonError


class Ribbon:
    def __init__(self, capacity=65536):
        self.capacity = capacity
        self.absolute = 0
        self.frames = []
        self.digest = sha256()
        self.op = None
        self.first = 0
        self.needed = 0
        self.body = bytearray()
        self.length_seen = False
        self.sealed = False
        self.fault = None

    def feed(self, data):
        if self.fault is not None:
            raise self.fault
        if not isinstance(data, bytes):
            raise TypeError('ribbon chunk must be immutable bytes')
        try:
            if len(data) + self.absolute > self.capacity:
                raise RibbonError(self.capacity, 'ribbon exceeds the counter input limit')
            self.digest.update(data)
            for value in data:
                self._visit(value)
        except RibbonError as error:
            self.fault = error
            raise

    def _visit(self, value):
        position = self.absolute
        self.absolute += 1
        if position < len(MARKER):
            if value != MARKER[position]:
                raise RibbonError(position, 'bad PN1 leader')
            return
        if self.sealed:
            raise RibbonError(position, 'bytes behind seal')
        if self.op is None:
            if value not in ARGUMENTS:
                raise RibbonError(position, 'unknown ribbon opcode')
            self.op = value
            self.first = position
            self.needed = ARGUMENTS[value]
            self.length_seen = False
            return
        self.body.append(value)
        if len(self.body) != self.needed:
            return
        if self.op in LENGTH_FIELDS and not self.length_seen:
            if not 1 <= value <= 96:
                raise RibbonError(position, 'variable text length outside 1 to 96 bytes')
            self.needed += value
            self.length_seen = True
            return
        frame = Frame(self.op, bytes(self.body), self.first, self.absolute).unpack()
        self.frames.append(frame)
        self.sealed = self.op == ord('Z')
        self.op = None
        self.body.clear()

    def progress(self):
        remain = max(0, len(MARKER) - self.absolute)
        if self.op is not None:
            remain = self.needed - len(self.body)
        expected = chr(self.op) if self.op is not None else None
        return {'offset': self.absolute, 'sealed': self.sealed, 'remaining_field': remain, 'part': expected,
                'complete_records': len(self.frames), 'fault': str(self.fault) if self.fault else None}

    def finish(self):
        if self.fault is not None:
            raise self.fault
        if not self.sealed:
            raise RibbonError(self.absolute, 'missing seal or unfinished frame')
        pins, other, closes, proposals = {}, [], 0, []
        draft = None
        for drawing in self.frames[:-1]:
            command = drawing['command']
            if command == 'I':
                if draft is not None:
                    raise RibbonError(drawing['span'][0], 'physical print inside an open proposal')
                key = drawing['pin']
                if key in pins:
                    raise RibbonError(drawing['span'][0], 'pin already printed on this ribbon')
                pins[key] = drawing
                continue
            other.append(drawing)
            if command == 'M':
                continue
            if command == 'B':
                if draft is not None:
                    raise RibbonError(drawing['span'][0], 'proposal opens before the current one closes')
                if any(row['proposal'] == drawing['proposal'] for row in proposals):
                    raise RibbonError(drawing['span'][0], 'proposal number already used on this ribbon')
                draft = {'proposal': drawing['proposal'], 'opened': drawing['span'], 'lines': []}
                continue
            if command == 'Q':
                if draft is None:
                    raise RibbonError(drawing['span'][0], 'payout line outside an open proposal')
                if drawing['pin'] not in pins:
                    raise RibbonError(drawing['span'][0], 'payout line names an unregistered pin')
                if any(line['pin'] == drawing['pin'] for line in draft['lines']):
                    raise RibbonError(drawing['span'][0], 'pin repeats inside one proposal')
                draft['lines'].append({'pin': drawing['pin'], 'payout': drawing['payout'], 'span': drawing['span']})
                continue
            if draft is None:
                raise RibbonError(drawing['span'][0], 'endorsement without an open proposal')
            if drawing['proposal'] != draft['proposal']:
                raise RibbonError(drawing['span'][0], 'endorsement names a different proposal')
            total = sum(line['payout'] for line in draft['lines'])
            if drawing['total'] != total:
                raise RibbonError(drawing['span'][0], 'endorsement total differs from the payout lines')
            if len(draft['lines']) < 2:
                raise RibbonError(drawing['span'][0], 'proposal needs at least two distinct registered pins')
            closes += 1
            proposals.append({'proposal': draft['proposal'], 'status': 'consented' if command == 'K' else 'withdrawn',
                              'total': total, 'lines': draft['lines'], 'span': [draft['opened'][0], drawing['span'][1]]})
            draft = None
        if draft is not None:
            raise RibbonError(draft['opened'][0], 'proposal never closed by an endorsement')
        final = self.frames[-1]
        if final['items'] != len(pins) or final['closes'] != closes or not pins:
            raise RibbonError(final['span'][0], 'physical declarations and seal totals differ')
        return {'sha256': self.digest.hexdigest(), 'octets': self.absolute, 'pins': list(pins.values()),
                'annotations': other, 'proposals': proposals, 'seal': final, 'record_count': len(self.frames)}


def scan(chunks):
    reader = Ribbon()
    for chunk in chunks:
        reader.feed(chunk)
    return reader.finish()
