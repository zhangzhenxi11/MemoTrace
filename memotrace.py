#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
MemoTrace 一体化导出工具（打包 exe 的主入口）

把两个项目的功能串成一次启动：
  1. 内置 wcdb-key-tool 的密钥提取与数据库解密
  2. 内置 MemoTrace 的聊天记录导出（GUI）

注意：打包为 PyInstaller onefile 后，sys.executable 是 exe 自身而非 Python，
      因此【不能】用 subprocess 再启动脚本；必须直接 import 调用。
"""

import os
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    # 打包后数据目录放在 exe 同级，便于持久化与用户查看
    DATA_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = BASE_DIR

os.environ.setdefault("PYTHONIOENCODING", "utf-8")

for p in (BASE_DIR,
          os.path.join(BASE_DIR, "example"),
          os.path.join(BASE_DIR, "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)


def run_decrypt(db_dir=None):
    """调用内置 wcdb-key-tool 完成密钥提取 + 数据库解密。

    只有在【完整性校验通过】时才会跳过解密；否则重新解密，
    避免误用"解密到一半"的半成品数据（会读到 0 条消息）。

    返回解密输出目录（成功时）或 None。
    """
    out_dir = os.path.join(DATA_DIR, "decrypted")

    # ---- 完整性校验：决定是否可跳过解密 ----
    try:
        import decrypt_state as DS
    except Exception:
        # 校验模块不可用时退回目录存在性判断（保守）
        DS = None

    if DS and os.path.isdir(out_dir):
        ok, why = DS.validate(out_dir, strict=True)
        if ok:
            print(f"[i] 已解密数据校验通过，跳过解密。（{why}）", flush=True)
            return out_dir
        print(f"[!] 已解密数据校验未通过：{why}", flush=True)
        print("[i] 将重新解密以获取完整数据…", flush=True)
    elif os.path.isdir(os.path.join(out_dir, "message")):
        # 无校验模块时的旧逻辑
        print("[i] 检测到已解密数据（未校验），跳过解密。", flush=True)
        return out_dir

    print("=" * 60, flush=True)
    print("  正在解密微信数据库（内置 wcdb-key-tool）", flush=True)
    print("=" * 60, flush=True)

    try:
        import wcdb_key_tool_windows as T
    except Exception as e:
        print(f"[ERROR] 无法加载解密模块：{e}", flush=True)
        return None

    db_dir = db_dir or T.auto_detect_db_dir()
    if not db_dir:
        print("[ERROR] 未找到微信数据库目录，请稍后在界面上手动选择。", flush=True)
        return None
    print(f"[*] 微信数据库目录: {db_dir}", flush=True)

    # ---- 重新解密前，清掉旧的（可能是半成品）输出，避免混入旧文件 ----
    if os.path.isdir(out_dir):
        import shutil
        try:
            # 只删 .db 与标记，保留目录（避免误删用户放的其他东西）
            for root, dirs, files in os.walk(out_dir):
                for fn in files:
                    if fn.lower().endswith(".db") or fn == getattr(DS, "MARKER_NAME", ".decrypt_complete"):
                        try:
                            os.remove(os.path.join(root, fn))
                        except OSError:
                            pass
            print("[i] 已清理旧的解密产物，准备重新解密。", flush=True)
        except Exception:
            pass

    try:
        db_files, salt_to_dbs = T.collect_db_files(db_dir)
        if not db_files:
            print(f"[ERROR] 在 {db_dir} 未找到可解密的 .db 文件", flush=True)
            return None

        keys_file = os.path.join(DATA_DIR, "all_keys.json")
        # 第 1 级：已保存的 passphrase（若有）
        passphrase_hex = T.load_passphrase()
        key_map = None
        if passphrase_hex:
            print("[*] 尝试用已保存的 passphrase 派生密钥…", flush=True)
            key_map = T._derive_keys_from_passphrase(
                bytes.fromhex(passphrase_hex), db_files, salt_to_dbs)

        # 第 2 级：内存扫描 / Config.Cipher 扫描
        if not key_map:
            # _scan_memory_raw_key 会写入 keys_file
            T._scan_memory_raw_key(db_dir, keys_file, legacy_only=False)

        # 解密
        print("[*] 开始解密数据库…", flush=True)
        T.decrypt_all(db_dir, out_dir, keys_file)

        # ---- 解密完成 → 校验（此时标记尚未写，故不要求标记）----
        if DS:
            ok, why = DS.validate(out_dir, strict=True, require_marker=False)
            if ok:
                DS.write_marker(out_dir)
                print(f"[OK] 解密完成并已标记完整性 → {out_dir}", flush=True)
            else:
                print(f"[!] 解密后校验失败：{why}", flush=True)
                print("[!] 数据可能不完整，本次不写完成标记（下次会重新解密）。", flush=True)
        else:
            print(f"[OK] 解密完成 → {out_dir}", flush=True)
        return out_dir
    except Exception as e:
        import traceback
        print("[ERROR] 解密过程出错：", flush=True)
        traceback.print_exc()
        return None


def main():
    from multiprocessing import freeze_support
    freeze_support()

    # 简单的命令行参数处理
    db_dir = None
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a in ("-h", "--help"):
            print(__doc__)
            print("用法: MemoTrace.exe [--db-dir <微信db_storage路径>] "
                  "[--skip-decrypt]")
            return 0
        if a == "--db-dir" and i + 1 < len(argv):
            db_dir = argv[i + 1]
    skip_decrypt = "--skip-decrypt" in argv

    dec_dir = None
    if not skip_decrypt:
        dec_dir = run_decrypt(db_dir)
    else:
        candidate = os.path.join(DATA_DIR, "decrypted")
        if os.path.isdir(os.path.join(candidate, "message")):
            dec_dir = candidate

    # 启动 GUI（同一进程内 import 调用）
    os.chdir(os.path.join(BASE_DIR, "example"))
    if dec_dir and os.path.isdir(dec_dir):
        os.environ["MT_DB_DIR"] = dec_dir
        os.environ["MT_DB_VERSION"] = "4"
        # 只把 db-dir 传给 GUI，并清掉本入口自己的参数（如 --skip-decrypt）
        sys.argv = [sys.argv[0], "--db-dir", dec_dir, "--db-version", "4"]
    else:
        # 无解密数据时也不要把本入口的参数透传给 GUI
        sys.argv = [sys.argv[0]]

    try:
        import gui_exporter
        gui_exporter.main()
    except Exception:
        import traceback
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
