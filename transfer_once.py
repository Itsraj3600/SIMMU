from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
class H(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.client_address[0] != '10.0.0.30':
   self.send_error(403); return
  if self.path != '/simmu_sugar_images.tar.gz':
   self.send_error(404); return
  p=Path('/opt/homelab/compose/simmu/simmu_sugar_images.tar.gz')
  self.send_response(200); self.send_header('Content-Type','application/gzip'); self.send_header('Content-Length',str(p.stat().st_size)); self.end_headers()
  with p.open('rb') as f:
   while b:=f.read(1024*1024): self.wfile.write(b)
HTTPServer(('10.0.0.248',8789),H).serve_forever()
