import http.server
import json
import os
import subprocess
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT / "dashboard"
OUTPUTS_DIR = ROOT / "03-outputs"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/previabilitat":
            qs = urllib.parse.parse_qs(parsed.query)
            kwh = qs.get("kwh", ["50000"])[0]
            preu = qs.get("preu", ["115"])[0]
            res = subprocess.run(
                ["python", str(ROOT / "scripts" / "previabilitat_cae.py"), "--kwh", kwh, "--preu", preu],
                capture_output=True,
                text=True,
            )
            self._send_json({"output": res.stdout.strip(), "code": res.returncode})
            return

        if parsed.path == "/api/outputs":
            files = [f.name for f in sorted(OUTPUTS_DIR.iterdir()) if f.is_file()]
            self._send_json({"files": files})
            return

        if parsed.path.startswith("/outputs/"):
            fname = urllib.parse.unquote(parsed.path.replace("/outputs/", "", 1))
            fpath = OUTPUTS_DIR / fname
            if fpath.exists() and fpath.is_file():
                self.send_response(200)
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.end_headers()
                self.wfile.write(fpath.read_bytes())
                return
            self.send_error(404)
            return

        super().do_GET()

    def _send_json(self, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Dashboard actiu al port {port}")
    server.serve_forever()
