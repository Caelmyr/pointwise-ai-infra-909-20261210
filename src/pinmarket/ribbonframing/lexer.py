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
        pins, other, closes = {}, [], 0
        for drawing in self.frames[:-1]:
            if drawing['command'] == 'I':
                key = drawing['pin']
                if key in pins:
                    raise RibbonError(drawing['span'][0], 'pin already printed on this ribbon')
                pins[key] = drawing
            else:
                other.append(drawing)
                closes += drawing['command'] in ('K', 'X')
        final = self.frames[-1]
        if final['items'] != len(pins) or final['closes'] != closes or not pins:
            raise RibbonError(final['span'][0], 'physical declarations and seal totals differ')
        return {'sha256': self.digest.hexdigest(), 'octets': self.absolute, 'pins': list(pins.values()),
                'annotations': other, 'seal': final, 'record_count': len(self.frames)}


def scan(chunks):
    reader = Ribbon()
    for chunk in chunks:
        reader.feed(chunk)
    return reader.finish()
