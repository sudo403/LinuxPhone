"""TLS-only test service inside the isolated ARM64 VM."""
import http.server as h
from pathlib import Path
import ssl


class Reply(h.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.client_address[0]!='192.0.2.1':return self.send_error(403)
        body=self.client_address[0].encode()
        if self.path=='/browser':
            print('NET50 Firefox HTTPS request',flush=True)
            body=b'<html><body>Nura test<script>document.write("Nura");fetch("/browser-ready")</script></body></html>'
        if self.path=='/browser-ready':
            print('NET50 Firefox JS callback',flush=True)
            Path('/run/js.ready').touch()
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self,*args):
        pass


if __name__=='__main__':
    if Path('/sys/block/vda/serial').read_text().strip()!='nura050net':raise SystemExit('VM only')
    srv=h.ThreadingHTTPServer(('192.0.2.2',8443),Reply)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain('/run/tls.cert','/run/tls.local')
    srv.socket=context.wrap_socket(srv.socket,server_side=True)
    Path('/run/tls.ready').touch()
    srv.serve_forever()
