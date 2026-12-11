"""Verify and restore a StockFlow backup into a separately created empty MySQL schema."""

import argparse
import gzip
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from backup import BLOCK_SIZE, decrypt, file_hash


def restore(
    manifest_path: Path, key_path: Path, mysql: str, login: Path,
    port: int, schema: str, scratch_dir: Path,
) -> float:
    if not re.fullmatch(r"stockflow_restore_[a-z0-9_]+", schema):
        raise ValueError("The destination must be an isolated stockflow_restore_* schema")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    filename = manifest["file"]
    if Path(filename).name != filename or not filename.endswith(".sql.gz.enc"):
        raise ValueError("Invalid backup filename")
    archive = manifest_path.parent / filename
    started = perf_counter()
    if file_hash(archive) != manifest["ciphertext_sha256"]:
        raise ValueError("Backup checksum mismatch")
    args = [
        mysql, f"--defaults-extra-file={login}", "--host=127.0.0.1", "--protocol=TCP", f"--port={port}",
        "--default-character-set=utf8mb4", f"--database={schema}",
    ]
    empty = subprocess.run(args + [
        "--batch", "--skip-column-names", "--execute",
        "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()",
    ], capture_output=True, check=True, timeout=15)
    if empty.stdout.strip() != b"0":
        raise ValueError("Restore destination must be empty")
    with TemporaryDirectory(dir=scratch_dir) as scratch:
        compressed = Path(scratch) / "verified.sql.gz"
        raw = Path(scratch) / "verified.sql"
        decrypt(archive, compressed, key_path.read_bytes())
        with gzip.open(compressed, "rb") as zipped, raw.open("xb") as output:
            shutil.copyfileobj(zipped, output, length=BLOCK_SIZE)
        with raw.open("rb") as data:
            subprocess.run(args, stdin=data, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=900)
    return perf_counter() - started


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--mysql", required=True)
    parser.add_argument("--login-file", required=True, type=Path)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--scratch", required=True, type=Path)
    args = parser.parse_args()
    elapsed = restore(args.manifest, args.key, args.mysql, args.login_file, args.port, args.schema, args.scratch)
    print(f"Verified and restored in {elapsed:.3f} seconds.")


if __name__ == "__main__":
    main()
