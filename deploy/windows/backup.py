"""Create an authenticated, consistent daily MySQL backup for StockFlow."""

import argparse
import gzip
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"STOCKFLOW-BACKUP-1\n"
NONCE_SIZE = 12
TAG_SIZE = 16
BLOCK_SIZE = 1024 * 1024


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, data: dict) -> None:
    partial = path.with_suffix(path.suffix + ".partial")
    partial.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    partial.replace(path)


def file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def encrypt(source: Path, destination: Path, key: bytes) -> None:
    nonce = os.urandom(NONCE_SIZE)
    cipher = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    cipher.authenticate_additional_data(MAGIC)
    with source.open("rb") as data, destination.open("xb") as output:
        output.write(MAGIC + nonce)
        while block := data.read(BLOCK_SIZE):
            output.write(cipher.update(block))
        output.write(cipher.finalize())
        output.write(cipher.tag)


def decrypt(source: Path, destination: Path, key: bytes) -> None:
    with source.open("rb") as data:
        if data.read(len(MAGIC)) != MAGIC:
            raise ValueError("Unrecognized StockFlow backup format")
        nonce = data.read(NONCE_SIZE)
        data.seek(-TAG_SIZE, os.SEEK_END)
        payload_end = data.tell()
        cipher = Cipher(algorithms.AES(key), modes.GCM(nonce, data.read(TAG_SIZE))).decryptor()
        cipher.authenticate_additional_data(MAGIC)
        data.seek(len(MAGIC) + NONCE_SIZE)
        with destination.open("xb") as output:
            while data.tell() < payload_end:
                output.write(cipher.update(data.read(min(BLOCK_SIZE, payload_end - data.tell()))))
            output.write(cipher.finalize())


def run_backup(config: dict) -> dict:
    output = Path(config["backup_dir"])
    start = timestamp()
    key = Path(config["key_file"]).read_bytes()
    if len(key) != 32:
        raise ValueError("The backup key must be 32 bytes")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    destination = output / f'{config["database"]}-{stamp}.sql.gz.enc'
    partial = destination.with_suffix(".enc.partial")
    with TemporaryDirectory(dir=config["scratch_dir"]) as scratch:
        raw = Path(scratch) / "snapshot.sql"
        compressed = Path(scratch) / "snapshot.sql.gz"
        dump_start = timestamp()
        result = subprocess.run([
            config["mysqldump"], f'--defaults-extra-file={config["login_file"]}',
            "--protocol=TCP", "--host=127.0.0.1", f'--port={config["port"]}',
            "--default-character-set=utf8mb4", "--single-transaction", "--quick", "--skip-lock-tables",
            "--no-tablespaces", "--set-gtid-purged=OFF", "--skip-add-drop-table", "--hex-blob",
            "--skip-triggers", f"--result-file={raw}", config["database"],
        ], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False, timeout=900)
        dump_end = timestamp()
        if result.returncode or not raw.is_file() or raw.stat().st_size == 0:
            raise RuntimeError(f"mysqldump failed with exit code {result.returncode}")
        with raw.open("rb") as data, gzip.open(compressed, "wb") as zipped:
            shutil.copyfileobj(data, zipped, length=BLOCK_SIZE)
        try:
            encrypt(compressed, partial, key)
            checksum = file_hash(partial)
            partial.replace(destination)
        finally:
            partial.unlink(missing_ok=True)
    metadata = {
        "status": "ok", "database": config["database"], "file": destination.name, "ciphertext_sha256": checksum,
        "bytes": destination.stat().st_size, "job_started_at_utc": start,
        "snapshot_started_at_utc": dump_start, "dump_completed_at_utc": dump_end, "completed_at_utc": timestamp(),
    }
    write_json(destination.with_suffix(".json"), metadata)
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    status_path = Path(config["backup_dir"]) / "latest-status.json"
    try:
        metadata = run_backup(config)
        write_json(status_path, metadata)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        # Keep connection details and database output out of the job status.
        write_json(status_path, {"status": "error", "error_type": type(error).__name__, "failed_at_utc": timestamp()})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
