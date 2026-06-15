#!/usr/bin/env python3
"""
AgileAI — Lanceur + Proxy CORS
Sert agile-agents.html sur http://localhost:8085
Proxy: POST /proxy/* → http://localhost:3001/v1/chat/completions
"""
import http.server, socketserver, http.client
import os, sys, json, threading, webbrowser, socket

PORT     = 8085
LLM_HOST = "localhost"
LLM_PORT = 3001
DIR      = os.path.dirname(os.path.abspath(__file__))
HTML     = os.path.join(DIR, "agile-agents.html")

if not os.path.exists(HTML):
    print(f"\nERREUR: 'agile-agents.html' introuvable dans: {DIR}\n")
    sys.exit(1)

def find_free_port(start):
    for p in range(start, start + 20):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind(("", p))
                return p
        except OSError:
            continue
    return start

PORT = find_free_port(PORT)

CORS_HEADERS = [
    ("Access-Control-Allow-Origin",  "*"),
    ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
    ("Access-Control-Allow-Headers", "Content-Type, Authorization, x-api-key"),
]

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIR, **kwargs)

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in CORS_HEADERS:
            self.send_header(k, v)
        self.end_headers()

    def do_POST(self):
        if not self.path.startswith("/proxy"):
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        body   = self.rfile.read(length) if length else b""
        auth   = self.headers.get("Authorization", "")

        target = "/v1/chat/completions"
        print(f"  PROXY → POST http://{LLM_HOST}:{LLM_PORT}{target}  ({len(body)}B)")

        try:
            conn = http.client.HTTPConnection(LLM_HOST, LLM_PORT, timeout=120)
            conn.request("POST", target, body=body, headers={
                "Content-Type":  "application/json",
                "Content-Length": str(len(body)),
                "Authorization":  auth,
            })
            resp      = conn.getresponse()
            resp_body = resp.read()
            conn.close()
            print(f"  ✓ {resp.status}  ({len(resp_body)}B)")

            self.send_response(resp.status)
            self.send_header("Content-Type",   "application/json")
            self.send_header("Content-Length", str(len(resp_body)))
            for k, v in CORS_HEADERS:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(resp_body)

        except ConnectionRefusedError:
            self._error(502, f"FreeLLMAPI inaccessible sur {LLM_HOST}:{LLM_PORT}. Vérifie que le service tourne.")
        except Exception as e:
            self._error(500, f"Proxy error: {e}")

    def _error(self, code, msg):
        print(f"  ✗ {msg}")
        body = json.dumps({"error": {"message": msg}}).encode()
        self.send_response(code)
        self.send_header("Content-Type",   "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in CORS_HEADERS:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        code = str(args[1]) if len(args) > 1 else "?"
        req  = str(args[0]) if args else ""
        path = req.split()[1] if len(req.split()) > 1 else req
        if not any(path.endswith(x) for x in (".ico", ".map", ".css", ".png", ".woff")):
            print(f"  [{code}] {path}")


APP_URL = f"http://localhost:{PORT}/agile-agents.html"
PROXY   = f"http://localhost:{PORT}/proxy"

print(f"\n{'='*55}")
print(f"  AgileAI  →  {APP_URL}")
print(f"  Proxy    →  {PROXY}  →  localhost:{LLM_PORT}")
print(f"{'='*55}")
print(f"  Config app:")
print(f"    URL de base  →  {PROXY}")
print(f"    Clé API      →  freellmapi-xxxx...")
print(f"\n  Ctrl+C pour arrêter\n")

threading.Thread(
    target=lambda: (__import__("time").sleep(1.2), webbrowser.open(APP_URL)),
    daemon=True
).start()

socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(("", PORT), Handler) as httpd:
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Arrêté.")
