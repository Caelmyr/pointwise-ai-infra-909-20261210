from dataclasses import dataclass
from struct import unpack


MARKER = b'PN1'
ARGUMENTS = {ord('I'): 7, ord('M'): 1, ord('B'): 1, ord('Q'): 3,
             ord('K'): 3, ord('X'): 3, ord('Z'): 2}
LENGTH_FIELDS = {ord('I'), ord('M')}


class RibbonError(ValueError):
    def __init__(self, offset, reason):
        self.offset = offset
        super().__init__(f'at byte {offset}: {reason}')


def word(chars):
    return int.from_bytes(chars, 'big')


@dataclass(frozen=True, slots=True)
class Frame:
    op: int
    payload: bytes
    start: int
    stop: int

    def unpack(self):
        field = self.payload
        command = chr(self.op)
        common = {'command': command, 'span': [self.start, self.stop]}
        if command == 'I':
            serial, owner, retail, floor, count = unpack('>BBHHB', field[:7])
            name = self.title(field[7:])
            if serial == 0 or owner == 0 or not 1 <= floor <= retail:
                raise RibbonError(self.start, 'invalid pin account or price')
            return common | {'pin': serial, 'vendor': owner, 'retail': retail, 'floor': floor, 'label': name}
        if command == 'M':
            return common | {'message': self.title(field[1:])}
        if command == 'Q':
            return common | {'pin': field[0], 'payout': word(field[1:])}
        if command == 'B':
            return common | {'proposal': field[0]}
        if command in ('K', 'X'):
            return common | {'proposal': field[0], 'total': word(field[1:])}
        return common | {'items': field[0], 'closes': field[1]}

    def title(self, content):
        try:
            decoded = content.decode('utf-8')
        except UnicodeDecodeError as error:
            raise RibbonError(self.stop - len(content) + error.start, 'invalid UTF-8') from error
        if not decoded or any(not char.isprintable() for char in decoded):
            raise RibbonError(self.stop - len(content), 'empty or nonprintable line')
        return decoded
