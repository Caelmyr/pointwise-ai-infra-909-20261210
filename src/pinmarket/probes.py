from random import Random
from statistics import median
from time import perf_counter_ns
from tracemalloc import get_traced_memory, start, stop

from .consignors import number
from .examples import pin, ribbon
from .ribbonframing import scan


def data(rows, seed):
    number(rows, 'pins per tape', 1, 255)
    rand = Random(seed)
    return ribbon([pin(i, rand.randrange(1, 6), rand.randrange(60, 1000), 50, f'徽章-{i}')
                   for i in range(1, rows + 1)], ('一号质检台',))


def pieces(raw, step):
    number(step, 'chunk size', 1, 65536)
    for cursor in range(0, len(raw), step):
        yield raw[cursor:cursor + step]


def timing(rows, width, loops):
    number(loops, 'rounds', 1, 70)
    raw = data(rows, 62)
    times = []
    start()
    try:
        for _ in range(loops):
            before = perf_counter_ns()
            observed = scan(pieces(raw, width))
            times.append(perf_counter_ns() - before)
        _, peak = get_traced_memory()
    finally:
        stop()
    return {'bytes': len(raw), 'pins': len(observed['pins']), 'passes': loops, 'chunk': width,
            'median_ms': median(times) / 1e6, 'peak_bytes': peak}


def replay(rows, loops, seed):
    number(loops, 'tries', 1, 200)
    original = data(rows, seed)
    target = scan([original])
    randomness = Random(seed + 1)
    cases = [1] + [randomness.randint(2, 80) for _ in range(loops - 1)]
    agree = sum(scan(pieces(original, width)) == target for width in cases)
    return {'trials': loops, 'identical': agree, 'seed': seed, 'bytes': len(original), 'pins': len(target['pins'])}
