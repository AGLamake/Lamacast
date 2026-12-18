"""Забирает папку с данными сборщика с сервера по SFTP (докачивает только новое).

Нужен paramiko (pip install paramiko). Доступ берётся из файла .env: SSH_HOST, SSH_USER, SSH_PASSWORD.
Запуск: python pull_data.py --env .env --remote /opt/lamacast-collector/data --local data_copy
"""

from __future__ import annotations

import argparse
import os
import stat
from typing import Dict

import paramiko


def read_env(path: str) -> Dict[str, str]:
    with open(path, encoding="utf-8") as f:
        return dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))


def pull(sftp: paramiko.SFTPClient, remote: str, local: str) -> int:
    os.makedirs(local, exist_ok=True)
    fetched = 0
    for item in sftp.listdir_attr(remote):
        rpath = remote.rstrip("/") + "/" + item.filename
        lpath = os.path.join(local, item.filename)
        if stat.S_ISDIR(item.st_mode or 0):
            fetched += pull(sftp, rpath, lpath)
        elif not os.path.exists(lpath) or os.path.getsize(lpath) != item.st_size:
            sftp.get(rpath, lpath)
            fetched += 1
    return fetched


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--env", default=".env")
    p.add_argument("--remote", default="/opt/lamacast-collector/data")
    p.add_argument("--local", default="data_copy")
    args = p.parse_args()
    env = read_env(args.env)
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(env["SSH_HOST"], username=env["SSH_USER"], password=env["SSH_PASSWORD"],
                   timeout=30, allow_agent=False, look_for_keys=False)
    print("скачано файлов: %d" % pull(client.open_sftp(), args.remote, args.local))


if __name__ == "__main__":
    main()
