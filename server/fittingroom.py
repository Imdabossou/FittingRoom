"""Run the FittingRoom server.

    python fittingroom.py --data ~/fittingroom-data --models ~/fittingroom-models

On first run it makes a self-signed HTTPS certificate and a passcode in the data folder. The phone
app asks for the address and passcode, then shows the certificate fingerprint so you can check it
matches the one printed here before it trusts the server.
"""
import argparse
import hashlib
import os
import shutil
import socket
import ssl
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def lan_addresses():
    addrs = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # no packet is sent; this just picks the outgoing interface
        addrs.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(addrs) or ["127.0.0.1"]


def ensure_cert(tls: Path, names):
    key, cert = tls / "key.pem", tls / "cert.pem"
    if not cert.exists() or not key.exists():
        if not shutil.which("openssl"):
            sys.exit("FittingRoom needs the openssl program to make its HTTPS certificate. Install it and start again.")
        tls.mkdir(parents=True, exist_ok=True)
        san = ",".join([f"IP:{n}" if n.replace(".", "").isdigit() else f"DNS:{n}" for n in names])
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-days", "3650", "-keyout", str(key), "-out", str(cert), "-subj", "/CN=FittingRoom",
                        "-addext", f"subjectAltName={san}"], check=True, capture_output=True)
        os.chmod(key, 0o600)
    der = ssl.PEM_cert_to_DER_cert(cert.read_text())
    fp = hashlib.sha256(der).hexdigest().upper()
    return key, cert, ":".join(fp[i:i + 2] for i in range(0, len(fp), 2))


def main():
    ap = argparse.ArgumentParser(description="FittingRoom try-on server")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8720)
    ap.add_argument("--data", default=str(HERE.parent / "data"), help="photos, clothes, database, passcode, certificate")
    ap.add_argument("--models", default=str(HERE.parent / "models"), help="downloaded model weights")
    ap.add_argument("--web", action="store_true", help="also serve the browser test UI")
    ap.add_argument("--llm-device", help="llama.cpp device for the language model, e.g. Vulkan1 (see llama-server --list-devices)")
    a = ap.parse_args()

    os.umask(0o077)  # photos, passcode and keys are for this user account only
    data = Path(a.data).expanduser().resolve()
    data.mkdir(parents=True, exist_ok=True)
    os.environ["FITTINGROOM_DATA"] = str(data)
    os.environ["FITTINGROOM_MODELS"] = str(Path(a.models).expanduser().resolve())
    if a.web:
        os.environ["FITTINGROOM_WEB"] = "1"
    if a.llm_device:
        os.environ["FITTINGROOM_LLM_DEVICE"] = a.llm_device
    # AMD: use the discrete GPU's memory-efficient attention (otherwise it falls back to a 36 GB path)
    os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

    addrs = lan_addresses()
    key, cert, fp = ensure_cert(data / "tls", addrs + [socket.gethostname(), "localhost", "127.0.0.1"])
    sys.path.insert(0, str(HERE))
    import app  # creates the passcode on first run
    passcode = (data / "passcode.txt").read_text().strip()
    print("FittingRoom server", app.VERSION)
    for ad in addrs:
        print(f"  Address:     https://{ad}:{a.port}")
    print(f"  Passcode:    {passcode}")
    print(f"  Fingerprint: {fp}")
    print("Enter the address and passcode in the phone app, and check it shows this fingerprint.", flush=True)
    app.resume()

    import uvicorn
    uvicorn.run(app.app, host=a.host, port=a.port, ssl_keyfile=str(key), ssl_certfile=str(cert), log_level="warning",
                timeout_graceful_shutdown=3)  # or a phone's idle connection holds up stopping for 30 seconds


if __name__ == "__main__":
    main()
