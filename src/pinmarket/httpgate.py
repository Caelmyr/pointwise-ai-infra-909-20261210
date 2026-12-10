from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from json import dumps, loads
from urllib.parse import parse_qsl, urlsplit


def handler(market):
    class CounterHandler(BaseHTTPRequestHandler):
        def reply(self, status, payload):
            output = dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(output)))
            self.end_headers()
            self.wfile.write(output)

        def handle_counter(self, write):
            try:
                uri = urlsplit(self.path)
                if write:
                    if not uri.path.startswith('/intake/') or uri.query:
                        raise LookupError('unknown intake path')
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 500000:
                        self.reply(413, {'error': 'empty or large market intake'})
                        return
                    data = loads(self.rfile.read(size))
                    result = market.dispatch(uri.path.split('/')[-1], data)
                else:
                    if uri.path in ('/healthz', '/menu'):
                        view = uri.path[1:]
                    elif uri.path.startswith('/report/'):
                        view = uri.path.split('/')[-1]
                    else:
                        raise LookupError('unknown report path')
                    pairs = parse_qsl(uri.query, keep_blank_values=True, strict_parsing=True, max_num_fields=8)
                    arguments = dict(pairs)
                    if len(arguments) != len(pairs):
                        raise ValueError('query field arrives twice')
                    result = market.report(view, arguments)
            except (ValueError, TypeError) as error:
                self.reply(400, {'error': str(error)})
            except LookupError as error:
                self.reply(404, {'error': str(error)})
            except OSError as error:
                self.reply(503, {'error': str(error)})
            else:
                self.reply(200, result)

        def do_GET(self):
            self.handle_counter(False)

        def do_POST(self):
            self.handle_counter(True)
    return CounterHandler


def run(market, listen, port):
    with ThreadingHTTPServer((listen, port), handler(market)) as httpd:
        httpd.serve_forever()
