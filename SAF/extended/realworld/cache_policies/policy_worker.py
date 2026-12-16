"""Launch the Linux native policy adapter, using WSL from a Windows client."""
import os
from pathlib import Path
import subprocess
import sys


def command(args):
    binary = os.environ.get("SAF_CACHE_POLICY_BINARY")
    suffix = ".cache/saf-libcachesim-9fb64eff/policy_native"
    if os.name == "nt":
        if binary:
            return ["wsl.exe", "--exec", binary, *args]
        return ["wsl.exe", "--exec", "sh", "-c",
                f'exec "$HOME/{suffix}" "$@"', "sh", *args]
    return [binary or str(Path.home() / suffix), *args]


if __name__ == "__main__":
    sys.exit(subprocess.call(command(sys.argv[1:])))
