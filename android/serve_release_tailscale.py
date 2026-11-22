from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
FILE=Path(r"D:\Projects\Android-Studio\Simmu-Android\app\build\outputs\apk\release\app-release.apk")
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if urlsplit(self.path).path not in ("/simmu-0.6.1.apk", "/simmu-0.6.2.apk") or not FILE.is_file():
            self.send_error(404); return
        self.send_response(200)
        self.send_header("Content-Type","application/vnd.android.package-archive")
        self.send_header("Content-Length",str(FILE.stat().st_size))
        self.send_header("Content-Disposition",'attachment; filename="simmu-0.6.2.apk"')
        self.end_headers()
        with FILE.open("rb") as f:
            while True:
                chunk=f.read(1024*1024)
                if not chunk: break
                self.wfile.write(chunk)
    def log_message(self,*args): pass
ThreadingHTTPServer(("100.98.67.23",8790),H).serve_forever()
