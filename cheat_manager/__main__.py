"""Source and packaged entry points."""

import argparse
import json
import msvcrt
from pathlib import Path

from cheat_manager.audit import save_audit
from cheat_manager.model import DATA


def main():
    args = argparse.ArgumentParser(description="HOI4 Cheat Manager")
    args.add_argument("--audit", metavar="JSON", type=Path, help="运行本机离线命令审计")
    args.add_argument("--background", action="store_true", help="等待游戏中的 F6 打开管理器")
    options = args.parse_args()
    if options.audit:
        info = save_audit(options.audit)
        print(json.dumps({"version": info["version"], "build": info["build"],
                          "documented": sum(row["documented"] for row in info["presets"])}, ensure_ascii=False))
        return
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "instance.lock").open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            from tkinter import messagebox
            messagebox.showinfo("已在运行", "请切换到现有的 HOI4 Cheat Manager 窗口。")
            return
        from cheat_manager.app import main as open_app
        open_app(options.background)


if __name__ == "__main__":
    main()
