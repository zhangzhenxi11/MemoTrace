#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
decrypt_state.py — 解密完整性校验

背景
----
跳过解密的条件如果只看"目录是否存在"，会误用【半成品】数据：
解密进行到一半时 message/ 目录已存在，但 .db 还在写入，
此时读取会得到 0 条或部分消息（表现为 "0.11s/0条消息"）。

本模块用「完成标记 + 指纹校验」保证只有【完整解密】的数据才被使用：
  1. 解密成功后才写入标记文件 decrypted/.decrypt_complete
     （含每个 .db 的相对路径、大小、修改时间、数量）
  2. 使用前校验：
     - 标记存在
     - 所有 .db 都在且大小一致（大小变了说明被重写/正在写）
     - message/ 下关键库可被 sqlite 正常打开
  3. 校验失败 → 视为不可用，触发重新解密（或提示用户）
"""

import hashlib
import json
import os
import sqlite3
import time

MARKER_NAME = ".decrypt_complete"
# 校验时必须存在且可打开的库（相对 decrypted 根目录）
KEY_DBS = [
    "message/message_0.db",
    "contact/contact.db",
    "session/session.db",
]
# 运行时才生成、不属于"解密产物"的库：指纹与比对时都忽略，
# 否则导出语音时生成的 Audio2Text.db 会被误判为"数据已变化"。
RUNTIME_DBS = {
    "Audio2Text.db",
}


def marker_path(dec_dir):
    return os.path.join(dec_dir, MARKER_NAME)


def _fingerprint(dec_dir):
    """生成解密结果指纹：{相对路径: (大小, mtime)}
    忽略".decrypt_complete"与运行时生成的库（RUNTIME_DBS）。
    """
    fp = {}
    for root, _dirs, files in os.walk(dec_dir):
        for fn in files:
            if not fn.lower().endswith(".db"):
                continue
            if fn in RUNTIME_DBS:
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, dec_dir).replace("\\", "/")
            try:
                st = os.stat(full)
                fp[rel] = [st.st_size, int(st.st_mtime)]
            except OSError:
                continue
    fp.pop(MARKER_NAME, None)
    return fp


def write_marker(dec_dir):
    """解密完成后写入标记（只在全部完成后调用）"""
    fp = _fingerprint(dec_dir)
    payload = {
        "version": 1,
        "finished_at": int(time.time()),
        "finished_readable": time.strftime("%Y-%m-%d %H:%M:%S"),
        "db_count": len(fp),
        "fingerprint": fp,
    }
    p = marker_path(dec_dir)
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def _can_open(path):
    """能否用 sqlite 正常打开并读表（判断文件非半成品/非锁定）"""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            cur = con.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' LIMIT 1")
            cur.fetchall()
        finally:
            con.close()
        return True
    except Exception:
        return False


def validate(dec_dir, strict=True, require_marker=True):
    """
    校验解密数据是否完整可用。

    strict=True         要求所有 .db 大小与指纹一致
    require_marker=True 要求存在完成标记（判断"是否可信"）
                        False 时用于【刚解完密、标记尚未写入】的场景，
                        只检查关键库是否存在且可打开。
    """
    if not dec_dir or not os.path.isdir(dec_dir):
        return False, "目录不存在"

    # 1. 完成标记（可选要求）
    p = marker_path(dec_dir)
    recorded = None
    if require_marker:
        if not os.path.exists(p):
            return False, "缺少完成标记（可能是未完成/被中断的解密）"
        try:
            with open(p, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            return False, "标记文件损坏，无法解析"
        recorded = meta.get("fingerprint")
        if not recorded:
            return False, "标记无指纹信息"
    else:
        # 尽力读取已有指纹（用于 strict 比对），没有则跳过指纹比对
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    recorded = json.load(f).get("fingerprint")
            except Exception:
                recorded = None

    # 2. 关键库必须存在且可打开
    for rel in KEY_DBS:
        full = os.path.join(dec_dir, *rel.split("/"))
        if not os.path.exists(full):
            return False, f"缺少关键库 {rel}"
        if not _can_open(full):
            return False, f"关键库无法打开或损坏：{rel}"

    # 3. 指纹比对（仅在有指纹且 strict 时）
    if strict and recorded:
        current = _fingerprint(dec_dir)
        missing = [k for k in recorded if k not in current]
        if missing:
            return False, f"有 {len(missing)} 个库缺失（如 {missing[0]}）"
        for rel, (size, mtime) in recorded.items():
            cur = current.get(rel)
            if not cur:
                return False, f"库缺失：{rel}"
            if cur[0] != size:
                return False, f"库大小不符（可能仍在写入）：{rel}"
        extra = [k for k in current if k not in recorded]
        if extra:
            return False, f"发现 {len(extra)} 个指纹外的新库（数据已变化）"

    return True, "校验通过"


def looks_incomplete(dec_dir):
    """轻量判断：目录存在但数据明显不完整（用于提示）"""
    if not os.path.isdir(dec_dir):
        return True
    for rel in KEY_DBS:
        full = os.path.join(dec_dir, *rel.split("/"))
        if not os.path.exists(full) or os.path.getsize(full) < 4096:
            return True
    return False
