"""Trusted staging-directory guardian: clean on EOF, including owner SIGKILL.

The owner starts this before writing credentials and keeps the private stdin
pipe open. Agents never inherit the write end. No parent PID polling or secrets
in command-line arguments; only an exact, inode-checked staging directory.
"""

import os
import shutil
import sys
from pathlib import Path


def main():
    root = Path(sys.argv[1])
    if root.is_symlink() or not root.name.startswith(".ue-auth-"):
        raise SystemExit("unsafe authentication staging directory")
    stat = root.stat()
    if stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise SystemExit("authentication staging directory must be private")
    print("ready", flush=True)
    sys.stdin.buffer.read()
    if root.exists() and not root.is_symlink():
        current = root.stat()
        if (current.st_dev, current.st_ino) == (stat.st_dev, stat.st_ino):
            shutil.rmtree(root)


if __name__ == "__main__":
    main()
