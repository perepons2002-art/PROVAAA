import base64
import http.server
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import drive_sync
import supabase_sync

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT / "dashboard"
INPUTS_DIR = ROOT / "01-inputs"
OUTPUTS_DIR = ROOT / "03-outputs"
EXPEDIENTS_FILE = DASHBOARD_DIR / "expedients.json"

DEFAULT_EXPEDIENTS = [
    {
        "id": 1,
        "nom": "Hotel Costa Brava (1.250 downlights)",
        "linia": "CAEs",
        "fitxa": "TER030",
        "fase": "Fase 4 — Càlcul i Memòria",
        "semafor": "APTE",
        "notes": "Simulació completa validada (210 MWh/any)",
        "stage": 3,
        "checkedDocs": {},
    },
    {
        "id": 2,
        "nom": "Cas 4 Referència (20 kW -> 10 kW)",
        "linia": "CAEs",
        "fitxa": "TER030",
        "fase": "1. Pre-viabilitat",
        "semafor": "PENDENT",
        "notes": "Falten factura, datasheet i fotos GPS",
        "stage": 0,
        "checkedDocs": {},
    },
]


def llegir_expedients() -> list:
    if not EXPEDIENTS_FILE.exists():
        EXPEDIENTS_FILE.write_text(json.dumps(DEFAULT_EXPEDIENTS, indent=2, ensure_ascii=False), encoding="utf-8")
    return json.loads(EXPEDIENTS_FILE.read_text(encoding="utf-8"))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/previabilitat":
            qs = urllib.parse.parse_qs(parsed.query)
            kwh = qs.get("kwh", ["50000"])[0]
            preu = qs.get("preu", ["115"])[0]
            eng = qs.get("eng", ["1200"])[0]
            enac = qs.get("enac", ["1500"])[0]
            delegat = qs.get("delegat", ["15"])[0]
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "previabilitat_cae.py"), "--kwh", kwh, "--preu", preu, "--eng", eng, "--enac", enac, "--delegat", delegat],
                capture_output=True,
                text=True,
            )
            out = res.stdout.strip() or res.stderr.strip() or "Sense resposta"
            self._send_json({"output": out, "code": res.returncode})
            return

        if parsed.path == "/api/expedients":
            self._send_json({"expedients": llegir_expedients()})
            return

        if parsed.path == "/api/outputs":
            OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
            files = [f.name for f in sorted(OUTPUTS_DIR.iterdir()) if f.is_file()]
            self._send_json({"files": files})
            return

        if parsed.path == "/api/files":
            qs = urllib.parse.parse_qs(parsed.query)
            exp_id = qs.get("expedient", ["general"])[0]
            stage = qs.get("stage", ["0"])[0]
            sb_files = supabase_sync.list_files(exp_id, stage)
            if sb_files is not None:
                self._send_json({"files": sb_files, "storage": "supabase"})
                return
            target_dir = INPUTS_DIR / f"exp_{exp_id}" / f"etapa_{stage}"
            files = [f.name for f in sorted(target_dir.iterdir()) if f.is_file()] if target_dir.exists() else []
            self._send_json({"files": files, "storage": "local"})
            return

        if parsed.path == "/api/download":
            qs = urllib.parse.parse_qs(parsed.query)
            exp_id = qs.get("expedient", ["general"])[0]
            stage = qs.get("stage", ["0"])[0]
            fname = Path(qs.get("filename", [""])[0]).name
            raw = supabase_sync.download_file(exp_id, stage, fname)
            if raw is None:
                fpath = INPUTS_DIR / f"exp_{exp_id}" / f"etapa_{stage}" / fname
                raw = fpath.read_bytes() if fpath.exists() and fpath.is_file() else None
            if raw is not None:
                self.send_response(200)
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_error(404)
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

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if parsed.path == "/api/expedients":
            exps = llegir_expedients()
            nou = {
                "id": max([e["id"] for e in exps], default=0) + 1,
                "nom": data.get("nom", "Nou Expedient"),
                "linia": data.get("linia", "CAEs"),
                "fitxa": data.get("fitxa", "TER030"),
                "fase": data.get("fase", "1. Pre-viabilitat"),
                "semafor": data.get("semafor", "PENDENT"),
                "notes": data.get("notes", ""),
                "stage": 0,
                "checkedDocs": {},
            }
            exps.append(nou)
            EXPEDIENTS_FILE.write_text(json.dumps(exps, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json({"ok": True, "expedient": nou})
            return

        if parsed.path == "/api/expedients/update":
            exps = llegir_expedients()
            exp_id = data.get("id")
            for e in exps:
                if e["id"] == exp_id:
                    for k in ("stage", "checkedDocs", "fase", "semafor", "notes", "linia"):
                        if k in data:
                            e[k] = data[k]
                    EXPEDIENTS_FILE.write_text(json.dumps(exps, indent=2, ensure_ascii=False), encoding="utf-8")
                    self._send_json({"ok": True, "expedient": e})
                    return
            self._send_json({"ok": False, "error": "Expedient no trobat"})
            return

        if parsed.path == "/api/files/delete":
            exp_id = str(data.get("expedient", "general"))
            stage = str(data.get("stage", "0"))
            filename = Path(data.get("filename", "")).name
            ok_sb = supabase_sync.delete_file(exp_id, stage, filename)
            target = INPUTS_DIR / f"exp_{exp_id}" / f"etapa_{stage}" / filename
            ok_loc = False
            if target.exists() and target.is_file():
                target.unlink()
                ok_loc = True
            self._send_json({"ok": ok_sb or ok_loc})
            return

        if parsed.path == "/api/upload":
            exp_id = str(data.get("expedient", "general"))
            stage = str(data.get("stage", "0"))
            filename = Path(data.get("filename", "document.bin")).name
            b64 = data.get("content_base64", "")
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            raw_bytes = base64.b64decode(b64)
            ok_sb = supabase_sync.upload_file(exp_id, stage, filename, raw_bytes)
            dest_dir = INPUTS_DIR / f"exp_{exp_id}" / f"etapa_{stage}"
            dest_dir.mkdir(parents=True, exist_ok=True)
            (dest_dir / filename).write_bytes(raw_bytes)
            self._send_json({"ok": True, "saved": f"exp_{exp_id}/etapa_{stage}/{filename}", "supabase": ok_sb})
            return

        if parsed.path == "/api/generar-memoria":
            nom = data.get("nom", "Hotel Exemple").strip()
            fitxa = data.get("fitxa", "TER030").strip()
            pi = float(data.get("pi", 20))
            pf = float(data.get("pf", 10))
            hores = float(data.get("hores", 5000))
            estalvi = (pi - pf) * hores
            slug = "".join(c if c.isalnum() else "-" for c in nom.lower()).strip("-")
            md_path = OUTPUTS_DIR / f"{slug}-{fitxa}.md"
            docx_path = OUTPUTS_DIR / f"{slug}-{fitxa}.docx"

            md_text = f"""# MEMÒRIA TÈCNICA JUSTIFICATIVA — {nom.upper()} ({fitxa})

## 1. INTRODUCCIÓ
### 1.1. Objecte
Justificació tècnica de l'actuació d'eficiència energètica sota la fitxa **{fitxa}** del MITECO per a **{nom}**.

## 2. SITUACIÓ INICIAL VS. FINAL
- **Potència inicial:** {pi:.2f} kW
- **Potència final:** {pf:.2f} kW
- **Hores anuals:** {hores:.0f} h/any
- **Estalvi energètic anual certificat:** {estalvi:,.2f} kWh/any ({estalvi/1000:,.2f} MWh/any)

## 3. CONCLUSIONS
Actuació elegible sota el RD 36/2023 (posterior al 26/01/2023) i sense ajuts incompatibles del FNEE.
"""
            OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
            md_path.write_text(md_text, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "generar_word.py"), str(md_path), "-o", str(docx_path)],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0:
                self._send_json({"ok": True, "file": docx_path.name})
            else:
                self._send_json({"ok": False, "error": res.stderr or res.stdout})
            return

        self.send_error(404)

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
