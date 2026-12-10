"""
Avvio del container: prepara le dipendenze UNA volta in un ambiente virtuale persistente
(/venv, su volume) e poi lancia l'app.

Prima le dipendenze venivano reinstallate da internet a ogni avvio: due minuti senza hub a ogni
riavvio e, dopo un blackout con la rete non ancora su, hub fermo e letture perse. Ora si
reinstallano solo quando cambia requirements.txt; se l'installazione fallisce ma esiste già un
ambiente funzionante, l'app parte con quello.
"""
import hashlib
import os
import subprocess
import sys
import time

REQUIREMENTS = os.getenv("REQUIREMENTS_FILE", "/app/backend/requirements.txt")
VENV_DIR = os.getenv("VENV_DIR", "/venv")
STAMP = os.path.join(VENV_DIR, ".requirements.sha256")
VENV_PYTHON = os.path.join(VENV_DIR, "bin", "python")
APP_ARGS = ["-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8080"]
RETRY_SEC = 30


def log(msg: str) -> None:
    print(f"[BOOTSTRAP] {msg}", flush=True)


def wanted_stamp() -> str:
    with open(REQUIREMENTS, "rb") as f:
        digest = hashlib.sha256(f.read())
    digest.update(f"py{sys.version_info[0]}.{sys.version_info[1]}".encode())
    return digest.hexdigest()


def current_stamp() -> str:
    try:
        with open(STAMP, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def venv_works() -> bool:
    if not os.path.exists(VENV_PYTHON):
        return False
    return subprocess.run([VENV_PYTHON, "-c", "import fastapi, uvicorn, jinja2, requests"],
                          capture_output=True).returncode == 0


def install() -> bool:
    if not os.path.exists(VENV_PYTHON):
        if subprocess.run([sys.executable, "-m", "venv", VENV_DIR]).returncode != 0:
            return False
    result = subprocess.run([VENV_PYTHON, "-m", "pip", "install", "--no-cache-dir",
                             "--disable-pip-version-check", "-r", REQUIREMENTS])
    return result.returncode == 0


def main() -> None:
    wanted = wanted_stamp()
    if current_stamp() == wanted and venv_works():
        log("Dipendenze già pronte: avvio immediato.")
    else:
        log("Dipendenze da installare o aggiornare...")
        while True:
            if install() and venv_works():
                with open(STAMP, "w", encoding="utf-8") as f:
                    f.write(wanted)
                log("Dipendenze installate.")
                break
            if venv_works():
                log("ATTENZIONE: installazione fallita (rete assente?). Avvio con le dipendenze già presenti.")
                break
            log(f"Installazione fallita e nessun ambiente utilizzabile: nuovo tentativo tra {RETRY_SEC}s.")
            time.sleep(RETRY_SEC)
    os.execv(VENV_PYTHON, [VENV_PYTHON] + APP_ARGS)


if __name__ == "__main__":
    main()
