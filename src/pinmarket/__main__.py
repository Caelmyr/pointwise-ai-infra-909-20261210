from argparse import ArgumentParser
from json import dump, load
from pathlib import Path
import sys

from .counter import Market
from .examples import demo
from .httpgate import run
from .probes import replay, timing


def arguments():
    cli = ArgumentParser(description='Pin consignment price ribbons and counter')
    cli.add_argument('--market', type=Path, default=Path('var/market.sqlite'))
    commands = cli.add_subparsers(dest='operation', required=True)
    add = commands.add_parser('post', help='submit one counter form')
    add.add_argument('form')
    add.add_argument('source', type=Path)
    take = commands.add_parser('get', help='print a register')
    take.add_argument('report')
    take.add_argument('query', nargs='*')
    load_ribbon = commands.add_parser('load-ribbon', help='read a PN1 from disk with byte slicing')
    load_ribbon.add_argument('ribbon')
    load_ribbon.add_argument('source', type=Path)
    load_ribbon.add_argument('--counter', default='East')
    load_ribbon.add_argument('--minute', type=int, default=20)
    load_ribbon.add_argument('--chunk', type=int, default=7)
    commands.add_parser('demo', help='record a normal purchase and reopen its receipt')
    bench = commands.add_parser('bench', help='measure repeated binary ribbon scanning')
    bench.add_argument('--rows', type=int, default=185)
    bench.add_argument('--chunk', type=int, default=13)
    bench.add_argument('--loops', type=int, default=5)
    fuzz = commands.add_parser('fuzz', help='compare parser output under different chunk sizes')
    fuzz.add_argument('--rows', type=int, default=141)
    fuzz.add_argument('--loops', type=int, default=35)
    fuzz.add_argument('--seed', type=int, default=42)
    server = commands.add_parser('serve', help='start local HTTP counter')
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=8080)
    return cli


def query(fields):
    result = {}
    for field in fields:
        name, sep, value = field.partition('=')
        if not sep or not name or name in result:
            raise ValueError('register fields use distinct name=value pairs')
        result[name] = value
    return result


def perform(args):
    match args.operation:
        case 'demo': return demo()
        case 'bench': return timing(args.rows, args.chunk, args.loops)
        case 'fuzz':
            result = replay(args.rows, args.loops, args.seed)
            if result['trials'] != result['identical']:
                raise ValueError('ribbon replay changed with chunking')
            return result
    market = Market(args.market)
    if args.operation == 'serve':
        run(market, args.host, args.port)
        return None
    if args.operation == 'get':
        return market.report(args.report, query(args.query))
    if args.operation == 'load-ribbon':
        if not 1 <= args.chunk <= 65536:
            raise ValueError('chunk outside 1 to 65536')
        with args.source.open('rb') as incoming:
            byte_stream = incoming.read(65537)
        if len(byte_stream) > 65536:
            raise ValueError('ribbon exceeds the counter input limit')
        cuts = [byte_stream[start:start + args.chunk].hex() for start in range(0, len(byte_stream), args.chunk)]
        return market.dispatch('ribbon', {'ribbon': args.ribbon, 'counter': args.counter, 'minute': args.minute, 'chunks': cuts})
    with args.source.open(encoding='utf-8') as stream:
        return market.dispatch(args.form, load(stream))


def main(argv=None):
    try:
        result = perform(arguments().parse_args(argv))
    except (OSError, ValueError, TypeError, LookupError) as error:
        dump({'error': str(error)}, sys.stderr, ensure_ascii=False)
        sys.stderr.write('\n')
        return 2
    if result is not None:
        dump(result, sys.stdout, ensure_ascii=False, sort_keys=True)
        sys.stdout.write('\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
