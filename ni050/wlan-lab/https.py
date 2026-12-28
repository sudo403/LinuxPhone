"""One-response fixture. Bound only inside the AP namespace of the VM."""
import http.server
import ssl
from pathlib import Path

if "ni050_hwsim" not in Path("/proc/cmdline").read_text().split():
    raise SystemExit("not the isolated guest")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "6")
        self.end_headers()
        self.wfile.write(b"NI050\n")


ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/run/test.crt", "/run/test.key")
server = http.server.HTTPServer(("192.0.2.1", 443), Handler)
server.socket = ctx.wrap_socket(server.socket, server_side=True)
server.serve_forever()
