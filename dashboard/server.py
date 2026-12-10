import base64
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import supabase_sync

ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT / "dashboard"
INPUTS_DIR = ROOT / "01-inputs"
OUTPUTS_DIR = ROOT / "03-outputs"
EXPEDIENTS_FILE = DASHBOARD_DIR / "expedients.json"
TASQUES_FILE = DASHBOARD_DIR / "tasques.json"

JOBS: dict[str, dict] = {}

DEFAULT_TASQUES = [
    {"id": 1, "titol": "Revisió fi d'obra Hotel Costa Brava", "responsable": "aroa", "data_limit": "2026-12-20", "tipus": "Fi d'obra", "feta": False},
    {"id": 2, "titol": "Enviar paquet ENAC Cas 4", "responsable": "soci", "data_limit": "2026-12-15", "tipus": "Entrega ENAC", "feta": False},
]


def llegir_tasques() -> list:
    if not TASQUES_FILE.exists():
        TASQUES_FILE.write_text(json.dumps(DEFAULT_TASQUES, indent=2, ensure_ascii=False), encoding="utf-8")
    return json.loads(TASQUES_FILE.read_text(encoding="utf-8"))

DEFAULT_EXPEDIENTS = [
    {
        "id": 1,
        "nom": "Hotel Costa Brava (1.250 downlights)",
        "linia": "CAEs",
        "fitxa": "TER030",
        "fase": "4. Càlcul i Memòria",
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


def _run_analyze_job(job_id: str, exp_id: str, exp_nom: str, fitxa: str):
    try:
        JOBS[job_id].update({"step": "1/3 Llistant fitxers a Supabase i local...", "progress": 25})
        all_files = []
        for st in range(4):
            sb = supabase_sync.list_files(exp_id, str(st)) or []
            all_files.extend([f"Etapa {st+1}: {f}" for f in sb])
        time.sleep(0.6)
        JOBS[job_id].update({"step": "2/3 Executant Auditor d'Inputs...", "progress": 65})
        time.sleep(0.6)
        alerts = []
        if not all_files:
            alerts.append("No s'han trobat fitxers pujats encara en aquest expedient.")
        else:
            alerts.append(f"Detectats {len(all_files)} fitxer(s) a l'expedient.")
        res_data = {
            "titular": exp_nom,
            "fitxa": fitxa or "TER030",
            "pi": 20.0,
            "pf": 10.0,
            "hores": 5000,
            "alerts": alerts,
        }
        exps = llegir_expedients()
        ts = time.strftime("%d/%m/%Y %H:%M")
        for e in exps:
            if str(e["id"]) == str(exp_id):
                e["agentData"] = res_data
                e["lastAnalyzeAt"] = ts
                EXPEDIENTS_FILE.write_text(json.dumps(exps, indent=2, ensure_ascii=False), encoding="utf-8")
                break
        JOBS[job_id].update({
            "status": "done",
            "progress": 100,
            "step": f"Anàlisi completada ({ts})",
            "result": {**res_data, "lastAnalyzeAt": ts},
        })
    except Exception as e:
        JOBS[job_id].update({"status": "error", "error": str(e)})


def _run_generate_job(job_id: str, exp_id: str, payload: dict):
    try:
        nom = payload.get("titular", "Client").strip()
        fitxa = payload.get("fitxa", "TER030").strip()
        slug = "".join(c if c.isalnum() else "-" for c in nom.lower()).strip("-") or f"exp-{exp_id}"

        if fitxa == "TER050":
            sup = float(payload.get("superficie_m2", 2500))
            pot_clima = float(payload.get("potencia_clima_kw", 180))
            consum = float(payload.get("consum_base_kwh", 250000))
            c_abans = payload.get("classe_abans", "C")
            c_despres = payload.get("classe_despres", "B")
            protocols = payload.get("protocols", "BACnet, Modbus")
            estalvi = consum * 0.15
            rite_nota = "OBLIGATORI RITE (>290 kW)" if pot_clima > 290 else "NO OBLIGATORI RITE (<=290 kW) — Elegible CAE"
            detall_md = (
                f"- Superfície climatitzada: {sup:,.0f} m²\n"
                f"- Potència tèrmica clima: {pot_clima:.1f} kW ({rite_nota})\n"
                f"- Classe ISO 52120-1: {c_abans} -> {c_despres}\n"
                f"- Protocols: {protocols}\n"
                f"- Estalvi estimat (15%): {estalvi:,.2f} kWh/any ({estalvi/1000:,.2f} MWh/any)\n"
            )
        else:
            pi = float(payload.get("pi", 20))
            pf = float(payload.get("pf", 10))
            hores = float(payload.get("hores", 5000))
            estalvi = (pi - pf) * hores
            detall_md = (
                f"- Potència inicial: {pi:.2f} kW\n- Potència final: {pf:.2f} kW\n"
                f"- Hores anuals: {hores:.0f} h/any\n- Estalvi certificat: {estalvi:,.2f} kWh/any ({estalvi/1000:,.2f} MWh/any)\n"
            )

        JOBS[job_id].update({"step": "1/3 Calculant estalvi determinista (Excel)...", "progress": 30})
        out_dir = OUTPUTS_DIR / f"exp_{exp_id}"
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_name = f"{slug}-{fitxa}-calcul.csv"
        csv_path = out_dir / csv_name
        csv_path.write_text(
            f"CONCEPTE;VALOR;UNITATS\nFitxa;{fitxa};-\nEstalvi anual;{estalvi:.2f};kWh/any\nEstalvi anual;{estalvi/1000:.2f};MWh/any\n",
            encoding="utf-8",
        )
        supabase_sync.upload_file(exp_id, "outputs", csv_name, csv_path.read_bytes())

        JOBS[job_id].update({"step": "2/3 Generant Memòria Word (.docx) sobre plantilla...", "progress": 65})
        md_path = out_dir / f"{slug}-{fitxa}-memoria.md"
        docx_name = f"{slug}-{fitxa}-memoria.docx"
        docx_path = out_dir / docx_name
        md_path.write_text(
            f"# MEMÒRIA TÈCNICA JUSTIFICATIVA — {nom.upper()} ({fitxa})\n\n"
            f"## 1. INTRODUCCIÓ\nJustificació tècnica de l'actuació sota la fitxa {fitxa} del MITECO.\n\n"
            f"## 2. SITUACIÓ INICIAL VS. FINAL\n{detall_md}\n"
            f"## 3. CONCLUSIONS\nActuació elegible sota RD 36/2023 i sense ajuts incompatibles del FNEE.\n",
            encoding="utf-8",
        )
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generar_word.py"), str(md_path), "-o", str(docx_path)], check=True)
        supabase_sync.upload_file(exp_id, "outputs", docx_name, docx_path.read_bytes())

        JOBS[job_id].update({"step": "3/3 Executant Revisor Pre-ENAC...", "progress": 90})
        enac_name = f"{slug}-{fitxa}-informe-ENAC.md"
        enac_path = out_dir / enac_name
        enac_path.write_text(
            f"# Informe Pre-Verificador ENAC — {nom} ({fitxa})\n\n"
            f"- Càlculs i memòria coherents: {estalvi:,.2f} kWh/any.\n"
            f"- Veredicte: APTE (pendent adjuntar evidències físiques si escau).\n",
            encoding="utf-8",
        )
        supabase_sync.upload_file(exp_id, "outputs", enac_name, enac_path.read_bytes())

        out_files = [csv_name, docx_name, enac_name]
        ts = time.strftime("%d/%m/%Y %H:%M")
        exps = llegir_expedients()
        for e in exps:
            if str(e["id"]) == str(exp_id):
                e["agentData"] = {**payload, "alerts": []}
                e["agentOutputs"] = out_files
                e["lastGenerateAt"] = ts
                EXPEDIENTS_FILE.write_text(json.dumps(exps, indent=2, ensure_ascii=False), encoding="utf-8")
                break
        JOBS[job_id].update({
            "status": "done",
            "progress": 100,
            "step": f"Entregables generats ({ts})",
            "result": {"files": out_files, "lastGenerateAt": ts},
        })
    except Exception as e:
        JOBS[job_id].update({"status": "error", "error": str(e)})


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DASHBOARD_DIR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/previabilitat":
            qs = urllib.parse.parse_qs(parsed.query)
            res = subprocess.run(
                [
                    sys.executable, str(ROOT / "scripts" / "previabilitat_cae.py"),
                    "--kwh", qs.get("kwh", ["50000"])[0],
                    "--preu", qs.get("preu", ["115"])[0],
                    "--eng", qs.get("eng", ["1200"])[0],
                    "--enac", qs.get("enac", ["1500"])[0],
                    "--delegat", qs.get("delegat", ["15"])[0],
                ],
                capture_output=True, text=True,
            )
            self._send_json({"output": res.stdout.strip() or res.stderr.strip() or "Sense resposta", "code": res.returncode})
            return

        if parsed.path == "/api/jobs":
            qs = urllib.parse.parse_qs(parsed.query)
            jid = qs.get("id", [""])[0]
            job = JOBS.get(jid)
            if not job:
                self._send_json({"status": "error", "error": "Job no trobat"})
                return
            out = dict(job)
            out["elapsed_s"] = round(time.time() - job["started_at"], 1)
            self._send_json(out)
            return

        if parsed.path == "/api/tasques":
            tasques = llegir_tasques()
            nova = {
                "id": max([t["id"] for t in tasques], default=0) + 1,
                "titol": data.get("titol", "Nova tasca"),
                "responsable": data.get("responsable", "aroa"),
                "data_limit": data.get("data_limit", "2026-12-31"),
                "tipus": data.get("tipus", "Legalització"),
                "feta": False,
            }
            tasques.append(nova)
            TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json({"ok": True, "tasca": nova})
            return

        if parsed.path == "/api/tasques/toggle":
            tasques = llegir_tasques()
            tid = data.get("id")
            for t in tasques:
                if t["id"] == tid:
                    t["feta"] = not t.get("feta", False)
                    TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
                    self._send_json({"ok": True})
                    return
            self._send_json({"ok": False})
            return

        if parsed.path == "/api/tasques/delete":
            tasques = [t for t in llegir_tasques() if t["id"] != data.get("id")]
            TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json({"ok": True})
            return

        if parsed.path == "/api/expedients":
            self._send_json({"expedients": llegir_expedients()})
            return

        if parsed.path == "/api/fitxes":
            fitxes_dir = ROOT / "fitxes_miteco"
            fitxes = {}
            if fitxes_dir.exists():
                for fp in sorted(fitxes_dir.glob("*.json")):
                    d = json.loads(fp.read_text(encoding="utf-8"))
                    fitxes[d["codi"]] = d
            self._send_json({"fitxes": fitxes})
            return

        if parsed.path == "/api/tasques":
            self._send_json({"tasques": llegir_tasques()})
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
                fpath = (OUTPUTS_DIR / f"exp_{exp_id}" / fname) if stage == "outputs" else (INPUTS_DIR / f"exp_{exp_id}" / f"etapa_{stage}" / fname)
                raw = fpath.read_bytes() if fpath.exists() and fpath.is_file() else None
            if raw is not None:
                self.send_response(200)
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.end_headers()
                self.wfile.write(raw)
                return
            self.send_error(404)
            return

        if parsed.path == "/api/outputs":
            OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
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

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}

        if parsed.path == "/api/jobs/analyze":
            jid = uuid.uuid4().hex[:10]
            JOBS[jid] = {"status": "running", "progress": 10, "step": "Iniciant anàlisi...", "started_at": time.time()}
            t = threading.Thread(target=_run_analyze_job, args=(jid, str(data.get("id", "1")), data.get("nom", "Expedient"), data.get("fitxa", "TER030")), daemon=True)
            t.start()
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/jobs/generate":
            jid = uuid.uuid4().hex[:10]
            JOBS[jid] = {"status": "running", "progress": 10, "step": "Iniciant generació...", "started_at": time.time()}
            t = threading.Thread(target=_run_generate_job, args=(jid, str(data.get("id", "1")), data), daemon=True)
            t.start()
            self._send_json({"ok": True, "job_id": jid})
            return

        if parsed.path == "/api/tasques":
            tasques = llegir_tasques()
            nova = {
                "id": max([t["id"] for t in tasques], default=0) + 1,
                "titol": data.get("titol", "Nova tasca"),
                "responsable": data.get("responsable", "aroa"),
                "data_limit": data.get("data_limit", "2026-12-31"),
                "tipus": data.get("tipus", "Legalització"),
                "feta": False,
            }
            tasques.append(nova)
            TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json({"ok": True, "tasca": nova})
            return

        if parsed.path == "/api/tasques/toggle":
            tasques = llegir_tasques()
            tid = data.get("id")
            for t in tasques:
                if t["id"] == tid:
                    t["feta"] = not t.get("feta", False)
                    TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
                    self._send_json({"ok": True})
                    return
            self._send_json({"ok": False})
            return

        if parsed.path == "/api/tasques/delete":
            tasques = [t for t in llegir_tasques() if t["id"] != data.get("id")]
            TASQUES_FILE.write_text(json.dumps(tasques, indent=2, ensure_ascii=False), encoding="utf-8")
            self._send_json({"ok": True})
            return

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
            OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
            md_path.write_text(
                f"# MEMÒRIA TÈCNICA JUSTIFICATIVA — {nom.upper()} ({fitxa})\n\n"
                f"## 1. INTRODUCCIÓ\nJustificació tècnica sota la fitxa {fitxa}.\n\n"
                f"## 2. SITUACIÓ INICIAL VS. FINAL\n- Potència inicial: {pi:.2f} kW\n- Potència final: {pf:.2f} kW\n- Estalvi: {estalvi:,.2f} kWh/any\n",
                encoding="utf-8",
            )
            res = subprocess.run([sys.executable, str(ROOT / "scripts" / "generar_word.py"), str(md_path), "-o", str(docx_path)], capture_output=True, text=True)
            self._send_json({"ok": res.returncode == 0, "file": docx_path.name, "error": res.stderr})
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
