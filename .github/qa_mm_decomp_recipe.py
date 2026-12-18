#!/usr/bin/env python3
"""Build zeldaret/mm's pinned n64-us reference; called by the engine cache.

Requires x86-64 Linux, or WSL on Windows, with build-essential,
binutils-mips-linux-gnu, gcc-multilib and python3-venv. Package caches stay
beside the source. TMPDIR may select a shorter temporary path for Unix sockets.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CONSTRAINTS = """argcomplete==3.8.0
certifi==2026.11.20
charset-normalizer==3.5.3
colorama==0.4.6
crunch64==0.6.2
cxxfilt==0.3.0
decomp_settings==0.0.10
idna==3.20
ipl3checksum==1.3.1
Levenshtein==0.27.5
mapfile-parser==2.13.2
pycparser==3.12
pyelftools==0.33
PyYAML==6.0.4
rabbitizer==1.16.2
RapidFuzz==3.14.6
requests==2.34.2
spimdisasm==1.43.0
toml==0.10.2
urllib3==2.8.0
watchdog==7.1.1
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--jobs", required=True, type=int)
    args = parser.parse_args()
    source = args.source.resolve()
    if os.name == "nt":
        wsl = [str(Path(os.environ["SystemRoot"]) / "System32/wsl.exe")]
        if os.environ.get("N64LLR_DECOMP_WSL_DISTRO"):
            wsl += ["--distribution", os.environ["N64LLR_DECOMP_WSL_DISTRO"]]
        def linux(path):
            return subprocess.check_output(wsl + ["--exec", "wslpath", "-u", str(path)], text=True).strip()
        result = subprocess.run(wsl + ["--exec", "python3", linux(Path(__file__).resolve()),
                                      "--source", linux(source), "--jobs", str(args.jobs)])
        return result.returncode
    tools = ("make", "gcc", "g++", "mips-linux-gnu-as", "mips-linux-gnu-ld", "mips-linux-gnu-objcopy")
    missing = [tool for tool in tools if not shutil.which(tool)]
    if missing:
        parser.error("install build-essential binutils-mips-linux-gnu gcc-multilib python3-venv; missing "
                     + ", ".join(missing))
    state = source / ".n64llr-recipe"
    state.mkdir(exist_ok=True)
    for name in ("tmp", "cache"):
        (state / name).mkdir(exist_ok=True)
    # multiprocessing's manager uses a Unix socket beneath TMPDIR. A deeply
    # nested source cache exceeds its address limit; honor the caller's short
    # scratch path (WSLENV translates it on Windows).
    env = dict(os.environ, TMPDIR=os.environ.get("TMPDIR", str(state / "tmp")), PIP_CACHE_DIR=str(state / "cache"),
               XDG_CACHE_HOME=str(state / "cache"),
               PIP_DISABLE_PIP_VERSION_CHECK="1")
    constraints = state / "constraints.txt"
    constraints.write_text(CONSTRAINTS, encoding="ascii")
    def run(*command, temporary=None):
        print("MM reference:", *map(str, command), flush=True)
        command_env = dict(env, TMPDIR=temporary) if temporary else env
        subprocess.run(list(map(str, command)), cwd=source, env=command_env, check=True)
    python = source / ".venv/bin/python3"
    if not python.is_file():
        run(sys.executable, "-m", "venv", source / ".venv")
    stamp = state / "setup-v1.ok"
    identity = hashlib.sha256(CONSTRAINTS.encode()).hexdigest()
    if not stamp.is_file() or stamp.read_text() != identity:
        run(python, "-m", "pip", "install", "-r", "requirements.txt", "-c", constraints)
        # Upstream init begins by deleting outputs. Its actual setup targets
        # are independently repeatable, so incremental recipes never clean.
        for target in ("setup", "assets", "disasm"):
            command = ("make", target, "VERSION=n64-us", f"N_THREADS={args.jobs}", f"-j{args.jobs}")
            if target == "assets" and Path("/dev/shm").is_dir():
                # WSL's Windows-drive filesystem cannot host Unix sockets.
                # The asset tool's multiprocessing manager needs one; put its
                # temporary nodes on RAM tmpfs, never the WSL backing disk.
                # Extracted assets and all build outputs still use source/.
                with tempfile.TemporaryDirectory(prefix="mm-assets-", dir="/dev/shm") as temporary:
                    run(*command, temporary=temporary)
            else:
                run(*command)
        stamp.write_text(identity, encoding="ascii")
    run("make", "all", "VERSION=n64-us", f"N_THREADS={args.jobs}", f"-j{args.jobs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
