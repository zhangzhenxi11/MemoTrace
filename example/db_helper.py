#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
db_helper.py — 导出工具共用的数据库辅助函数

核心功能：ensure_info_json(db_dir)
    确保数据库目录下存在 info.json，且其中 wx_dir 指向真实的微信数据目录。

背景
----
MemoTrace 依赖 db_dir/info.json 中的 wx_dir 字段定位微信本地媒体文件
（图片/视频/语音/文件位于 wx_dir/msg/attach、msg/video、msg/file）。
若该文件缺失（例如数据库由外部工具解密后未生成），Me().wx_dir 会保持为
空字符串，导致所有媒体文件路径退化为相对路径而找不到，
最终导出结果"只剩文字，没有图片/视频/语音/文件"。

本模块会自动探测微信数据目录并补写 info.json。
"""

import json
import os


def _scan_xwechat(base):
    """扫描某个 xwechat_files（或 WeChat Files）目录下的所有账号数据目录"""
    out = []
    if not os.path.isdir(base):
        return out
    for d in os.listdir(base):
        p = os.path.join(base, d)
        if d.startswith("wxid_") and os.path.isdir(os.path.join(p, "msg")):
            out.append(p)
    return out


def _wxid_from_dirname(dirname):
    """wxid_4t7v4nvgtczg22_2c8d → wxid_4t7v4nvgtczg22"""
    if dirname.startswith("wxid_") and dirname.count("_") >= 2:
        return dirname.rsplit("_", 1)[0]
    return dirname


def ensure_info_json(db_dir):
    """
    确保 db_dir/info.json 存在且 wx_dir 有效。
    返回 (ok: bool, message: str)
    """
    db_dir = os.path.normpath(db_dir)
    info_path = os.path.join(db_dir, "info.json")

    # ---- 1. 已存在且有效 → 直接通过 ----
    if os.path.exists(info_path):
        try:
            with open(info_path, "r", encoding="utf-8") as f:
                dic = json.load(f)
            wx_dir = dic.get("wx_dir", "")
            if wx_dir and os.path.isdir(os.path.join(wx_dir, "msg")):
                return True, f"info.json 已存在且有效：{wx_dir}"
            if wx_dir and os.path.isdir(wx_dir):
                return True, f"info.json 已存在：{wx_dir}"
        except Exception:
            pass  # 损坏则重建

    # ---- 2. 探测微信数据目录（必须含 msg 子目录）----
    probe_roots = []

    # a) db_dir 的上级（wxid_xxx_xxxx/db_storage → 上级就是数据目录）
    parent = os.path.dirname(db_dir)
    if os.path.isdir(os.path.join(parent, "msg")):
        probe_roots.append(parent)

    # a2) 冻结(exe)场景：exe 同级 decrypted 目录的父级也可能有 wxid_*
    # b) 同盘根目录下的 xwechat_files / WeChat Files
    drive = os.path.splitdrive(db_dir)[0]
    if drive:
        probe_roots += _scan_xwechat(os.path.join(drive + os.sep, "xwechat_files"))
        probe_roots += _scan_xwechat(os.path.join(drive + os.sep, "WeChat Files"))

    # c) 用户目录下的 Documents / OneDrive
    home = os.path.expanduser("~")
    for base in (
        os.path.join(home, "Documents", "xwechat_files"),
        os.path.join(home, "OneDrive", "Documents", "xwechat_files"),
        os.path.join(home, "OneDrive", "xwechat_files"),
        os.path.join(home, "Documents", "WeChat Files"),
    ):
        probe_roots += _scan_xwechat(base)

    if not probe_roots:
        return False, ("未能自动找到微信数据目录（含 msg 子目录），"
                       "图片/视频/语音将无法导出。请手动在数据库目录创建 info.json "
                       '并设置 "wx_dir" 为微信数据目录。')

    # ---- 3. 多个候选时，用 message 库大小匹配，选最可能的账号 ----
    chosen = None
    try:
        dec_msg = os.path.join(db_dir, "message", "message_0.db")
        dec_size = os.path.getsize(dec_msg) if os.path.exists(dec_msg) else -1
        if dec_size > 0:
            best = None
            for p in probe_roots:
                m0 = os.path.join(p, "db_storage", "message", "message_0.db")
                if os.path.exists(m0):
                    diff = abs(os.path.getsize(m0) - dec_size)
                    if best is None or diff < best[0]:
                        best = (diff, p)
            if best is not None:
                chosen = best[1]
    except Exception:
        pass
    if chosen is None:
        chosen = probe_roots[0]

    # ---- 4. 写入 info.json ----
    dir_name = os.path.basename(os.path.normpath(chosen))
    info = {
        "username": _wxid_from_dirname(dir_name),
        "nickname": "",
        "wx_dir": chosen,
        "xor_key": 0,
    }
    try:
        with open(info_path, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=4)
        return True, f"已自动生成 info.json → wx_dir = {chosen}"
    except Exception as e:
        return False, f"写入 info.json 失败：{e}"


def reload_me(db_dir):
    """连接数据库后重新加载 Me() 单例（确保 wx_dir 等生效）"""
    try:
        from wxManager import Me
        p = os.path.join(os.path.normpath(db_dir), "info.json")
        if os.path.exists(p):
            Me().load_from_json(p)
            return True
    except Exception:
        pass
    return False


def setup_image_key(db_dir):
    """
    为当前账号派生正确的 V2 图片解密密钥（离线，无需管理员/微信运行）。

    V2 密钥是【账号级】的，MemoTrace 内置的 V2 密钥是写死的兜底值，
    对绝大多数账号都不正确，会导致图片解密出 dc01c17f... 乱码（.bin）。
    这里从 kvcomm 读取 code 并派生真实密钥，同时把 xor_key 写回 Me()。

    返回 (ok: bool, message: str)
    """
    try:
        from wxManager import Me
        from wxManager.decrypt.decrypt_dat import resolve_account_v2_key

        wx_dir = Me().wx_dir or ""
        if not wx_dir or not os.path.isdir(wx_dir):
            return False, "wx_dir 未设置，无法定位图片样本"

        # 账号目录名（含 _后缀），用于派生；样本取该账号 msg/attach 下任一 V2 .dat
        account_dir = os.path.basename(os.path.normpath(wx_dir))

        sample = None
        attach = os.path.join(wx_dir, "msg", "attach")
        if os.path.isdir(attach):
            import glob
            for pat in ("**/Img/*_t.dat", "**/Img/*.dat"):
                found = glob.glob(os.path.join(attach, pat), recursive=True)
                if found:
                    sample = found[0]
                    break

        got = resolve_account_v2_key(account_dir, sample)
        if not got:
            return False, ("未能派生 V2 图片密钥（未找到 kvcomm code 或校验不通过）。"
                           "图片可能仍解不出。")

        aes_key, xor_key = got
        Me().xor_key = xor_key          # 写回内存，供本次会话使用
        # 关键：也持久化到 info.json。因为 MemoTrace 在 init_database 时会
        # 用 info.json 覆盖 Me()，若 info.json 里 xor_key 为 0，
        # 之后任一 get_messages/重新初始化都会把 xor_key 重置为 0，
        # 导致图片 XOR 段用 0 异或（=未解密），解出 be98 之类的坏数据。
        try:
            p = os.path.join(os.path.normpath(db_dir), "info.json")
            with open(p, "r", encoding="utf-8") as f:
                dic = json.load(f)
            dic["xor_key"] = xor_key
            with open(p, "w", encoding="utf-8") as f:
                json.dump(dic, f, ensure_ascii=False, indent=4)
        except Exception:
            pass
        return True, (f"已派生账号级 V2 图片密钥：aes={aes_key.decode()} "
                      f"xor=0x{xor_key:02x}")
    except Exception as e:
        return False, f"派生图片密钥失败：{e}"
