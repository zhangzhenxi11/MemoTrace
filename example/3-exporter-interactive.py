#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
MemoTrace 交互式聊天记录导出工具（增强版）

核心交互流程（菜单式，无需手动改代码）：
    1. 自动定位已解密的数据库（环境变量 MT_DB_DIR / 自动扫描 / --db-dir）
    2. 选择导出对象：支持【序号多选】【关键词搜索】【all 全部】【仅好友/仅群聊】
       联系人较多时按页展示，避免刷屏
    3. 选择导出格式：菜单式勾选，可多选（HTML / DOCX / XLSX / TXT / MARKDOWN / AI_TXT）
    4. 选择消息类型（可选，默认全部）
    5. 选择时间范围（可选，默认全部）
    6. 导出前显示确认摘要

用法：
    E:\\githubprj\\MemoTrace\\venv\\Scripts\\python.exe example\\3-exporter-interactive.py
    python 3-exporter-interactive.py --db-dir "..." --db-version 4
    python 3-exporter-interactive.py --no-prompt --targets wxid_xxx --formats html,txt
"""

import argparse
import os
import sys
import time
from multiprocessing import freeze_support

# 确保能从项目根目录导入 wxManager / exporter
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from exporter.config import FileType
from exporter import (
    HtmlExporter, TxtExporter, AiTxtExporter, DocxExporter,
    MarkdownExporter, ExcelExporter,
)
from wxManager import DatabaseConnection, MessageType

# 媒体路径修复：确保 info.json 存在并正确设置 Me().wx_dir，
# 否则图片/视频/语音/文件无法导出（只剩文字）。
from db_helper import ensure_info_json, reload_me, setup_image_key


# ===========================================================================
# 映射表
# ===========================================================================
# 格式：序号 -> (标识名, FileType, 导出类, 中文说明)
FORMAT_CHOICES = [
    ("html",     FileType.HTML,     HtmlExporter,     "网页（还原微信界面，含图片/视频/语音）"),
    ("docx",     FileType.DOCX,     DocxExporter,     "Word 文档"),
    ("xlsx",     FileType.XLSX,     ExcelExporter,    "Excel 表格（适合数据分析）"),
    ("txt",      FileType.TXT,      TxtExporter,      "纯文本"),
    ("markdown", FileType.MARKDOWN, MarkdownExporter, "Markdown 笔记"),
    ("ai_txt",   FileType.AI_TXT,   AiTxtExporter,    "AI 训练用文本"),
]
FORMAT_MAP = {c[0]: (c[1], c[2]) for c in FORMAT_CHOICES}

# 消息类型：序号 -> (标识名, MessageType, 中文说明)
MSG_CHOICES = [
    ("text",     MessageType.Text,           "文本"),
    ("image",    MessageType.Image,          "图片"),
    ("audio",    MessageType.Audio,          "语音"),
    ("video",    MessageType.Video,          "视频"),
    ("emoji",    MessageType.Emoji,          "表情包"),
    ("file",     MessageType.File,           "文件"),
    ("link",     MessageType.LinkMessage,    "分享链接"),
    ("quote",    MessageType.Quote,          "引用消息"),
    ("merged",   MessageType.MergedMessages, "合并转发记录"),
    ("transfer", MessageType.Transfer,       "转账"),
    ("system",   MessageType.System,         "系统消息"),
]
MSG_MAP = {c[0]: c[1] for c in MSG_CHOICES}


# ===========================================================================
# 联系人辅助
# ===========================================================================
def _is_chatroom(contact):
    """
    安全判断是否群聊。

    注意：wxManager 的 Contact.is_chatroom 是一个【方法】而非属性，
    直接 getattr() 会拿到 bound method（恒为真），导致所有联系人都被误判成群聊。
    这里同时兼容方法与属性的两种写法。
    """
    attr = getattr(contact, "is_chatroom", None)
    if callable(attr):
        try:
            return bool(attr())
        except Exception:
            pass
    # 兜底：直接按 wxid 后缀判断
    return str(getattr(contact, "wxid", "")).endswith("@chatroom")


def contact_name(contact):
    """取联系人显示名（备注优先）"""
    return (getattr(contact, "remark", "") or
            getattr(contact, "nickname", "") or "").strip() or "(无名)"


def contact_wxid(contact):
    return str(getattr(contact, "wxid", ""))


def format_contact(contact):
    """格式化联系人显示信息（含类型标签）"""
    kind = "群聊" if _is_chatroom(contact) else "好友"
    name = contact_name(contact)
    wxid = contact_wxid(contact)
    idn = (getattr(contact, "alias", "") or "").strip()
    extra = f" ({idn})" if idn else ""
    return f"[{kind}] {name}{extra}  wxid={wxid}"


def list_contacts(database):
    """列出全部联系人，返回 (好友列表, 群聊列表)"""
    contacts = database.get_contacts()
    friends = [c for c in contacts if not _is_chatroom(c)]
    groups = [c for c in contacts if _is_chatroom(c)]
    return friends, groups


# ===========================================================================
# 数据库定位
# ===========================================================================
def detect_db_from_env():
    """从环境变量读取数据库路径与版本"""
    db_dir = os.environ.get("MT_DB_DIR", "").strip()
    db_version = os.environ.get("MT_DB_VERSION", "").strip()
    if db_dir and db_version:
        try:
            return db_dir, int(db_version)
        except ValueError:
            return db_dir, None
    return db_dir or None, None


def auto_find_db():
    """
    自动查找已解密数据库：
      1. 项目根目录下的 wxid_*/db_storage（或 Msg）
      2. wcdb-key-tool/decrypted（微信 4.1+ 的解密输出目录）
    """
    candidates = []

    if os.path.isdir(_PROJECT_ROOT):
        for name in os.listdir(_PROJECT_ROOT):
            if name.startswith("wxid_"):
                base = os.path.join(_PROJECT_ROOT, name)
                candidates.append((os.path.join(base, "db_storage"), 4))
                candidates.append((os.path.join(base, "Msg"), 3))

    wcdb_out = os.path.join(os.path.dirname(_PROJECT_ROOT), "wcdb-key-tool", "decrypted")
    candidates.append((wcdb_out, 4))

    for path, ver in candidates:
        if path and os.path.isdir(path):
            if os.path.isdir(os.path.join(path, "message")) or os.path.basename(path) == "Msg":
                return path, ver
    return None, None


def resolve_db(cli_db, cli_ver):
    """按优先级确定 db_dir / db_version：命令行 > 环境变量 > 自动扫描"""
    db_dir, db_version = cli_db, cli_ver

    if not db_dir:
        env_dir, env_ver = detect_db_from_env()
        if env_dir:
            db_dir = env_dir
            if db_version is None:
                db_version = env_ver
            print(f"[i] 从环境变量读取数据库: {db_dir}")

    if not db_dir:
        auto_dir, auto_ver = auto_find_db()
        if auto_dir:
            db_dir = auto_dir
            if db_version is None:
                db_version = auto_ver
            print(f"[i] 自动定位到数据库: {db_dir}")

    if not db_dir:
        print("[X] 未找到已解密的数据库路径。")
        print("    请先用 wcdb-key-tool/extract.bat 解密，")
        print("    或用 --db-dir 手动指定数据库目录。")
        sys.exit(1)

    if db_version is None:
        base = os.path.basename(db_dir.rstrip("/\\"))
        db_version = 4 if base == "db_storage" else 3
        print(f"[i] 依据路径推断数据库版本: {db_version}")

    return db_dir, db_version


# ===========================================================================
# 交互工具
# ===========================================================================
def _ask(prompt):
    """带异常保护的输入"""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)


def choose_from_menu(title, choices, allow_all=True):
    """
    菜单式多选。
    choices: [(key, 说明), ...]
    返回：选中的 key 列表；None 表示使用默认。
    """
    print("\n" + "=" * 68)
    print(f"  {title}")
    print("=" * 68)
    for i, (key, desc) in enumerate(choices, 1):
        print(f"  {i:>2}. {key:<10} - {desc}")

    hint = "序号多选（逗号分隔，如 1,3,5）"
    if allow_all:
        hint += " / all 全选 / 直接回车用默认"
    raw = _ask(f"  请输入 > ")

    if not raw:
        return None
    if raw.lower() == "all":
        return [c[0] for c in choices]

    selected = []
    valid_keys = [c[0] for c in choices]
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            n = int(part)
            if 1 <= n <= len(choices):
                selected.append(choices[n - 1][0])
            else:
                print(f"  [!] 序号越界: {n}（已忽略）")
        elif part:
            if part.lower() in valid_keys:
                selected.append(part.lower())
            else:
                print(f"  [!] 无法识别: {part}（已忽略）")
    return selected or None


def browse_and_select(contacts, page_size=30):
    """
    分页浏览联系人并选择。返回选中的联系人列表。
    序号为全量稳定编号（跨页一致）。
    """
    total = len(contacts)
    if total == 0:
        print("  (无联系人)")
        return []

    pages = (total - 1) // page_size + 1
    page = 0
    index = {i: c for i, c in enumerate(contacts, 1)}

    while True:
        start = page * page_size + 1
        end = min(start + page_size - 1, total)
        print("\n" + "-" * 68)
        print(f"  第 {page + 1}/{pages} 页  （共 {total} 项，本页 {start}-{end}）")
        print("-" * 68)
        for n in range(start, end + 1):
            print(f"  {n:>4}. {format_contact(index[n])}")
        print("-" * 68)
        print("  next/回车=下一页 | prev=上一页 | 输入序号=选择 | done=结束浏览")

        cmd = _ask("  > ").lower()
        if cmd in ("", "n", "next"):
            page = (page + 1) % pages
        elif cmd in ("p", "prev"):
            page = (page - 1) % pages
        elif cmd in ("done", "d", "q"):
            break
        else:
            break

    raw = _ask("\n  输入要导出的序号（逗号分隔）/ all 全选 > ")
    if raw.lower() == "all":
        return contacts
    selected = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit() and int(part) in index:
            selected.append(index[int(part)])
    return selected


def search_select(all_contacts):
    """按关键词搜索并选择，支持多轮。返回选中的联系人列表"""
    picked = []
    while True:
        kw = _ask("\n  输入关键词（匹配备注/昵称/wxid/微信号）> ")
        if not kw:
            break
        kw_l = kw.lower()
        matches = []
        for c in all_contacts:
            hay = " ".join([
                contact_name(c), contact_wxid(c),
                str(getattr(c, "alias", "") or ""),
                str(getattr(c, "nickname", "") or ""),
            ]).lower()
            if kw_l in hay:
                matches.append(c)

        if not matches:
            print("  [!] 未找到匹配的联系人。")
        else:
            print(f"\n  匹配到 {len(matches)} 个：")
            m_index = {}
            for i, c in enumerate(matches, 1):
                m_index[i] = c
                print(f"  {i:>4}. {format_contact(c)}")
            raw = _ask("\n  输入序号（逗号分隔）/ all 全选 / 回车跳过 > ")
            if raw.lower() == "all":
                picked.extend(matches)
                print(f"  已加入 {len(matches)} 个")
            else:
                cnt = 0
                for part in raw.split(","):
                    part = part.strip()
                    if part.isdigit() and int(part) in m_index:
                        picked.append(m_index[int(part)])
                        cnt += 1
                if cnt:
                    print(f"  已加入 {cnt} 个")

        if _ask("  继续搜索？(y/n，默认 n) > ").lower() not in ("y", "yes"):
            break
    return picked


def pick_contacts(friends, groups, all_contacts):
    """联系人选择主入口。返回 (选中的联系人列表, 是否全选)"""
    print("\n" + "=" * 68)
    print("  第 1 步：选择要导出的聊天对象")
    print("=" * 68)
    print(f"  共 {len(friends)} 个好友、{len(groups)} 个群聊")
    print("\n  选择方式：")
    print("    all      - 导出全部好友和群聊")
    print("    friends  - 仅导出全部好友")
    print("    groups   - 仅导出全部群聊")
    print("    search   - 按关键词搜索选择（推荐）")
    print("    list     - 分页浏览列表按序号选择")

    choice = _ask("\n  请输入（默认 list）> ").lower()

    if choice == "all":
        return all_contacts, True
    if choice == "friends":
        return friends, True
    if choice == "groups":
        return groups, True
    if choice == "search":
        return search_select(all_contacts), False

    # list：按名称排序，便于查找
    listed = sorted(groups, key=contact_name) + sorted(friends, key=contact_name)
    return browse_and_select(listed), False


# ===========================================================================
# 导出
# ===========================================================================
def build_message_types(keys):
    if not keys:
        return None
    result = set()
    for k in keys:
        if k in MSG_MAP:
            result.add(MSG_MAP[k])
    return result or None


def export_one(database, contact, formats, output_dir, message_types, time_range):
    """对单个联系人，按所选格式逐个导出"""
    for fmt_name in formats:
        if fmt_name not in FORMAT_MAP:
            print(f"    [!] 未知导出格式: {fmt_name}（已忽略）")
            continue
        file_type, exporter_cls = FORMAT_MAP[fmt_name]
        st = time.time()
        try:
            exporter = exporter_cls(
                database,
                contact,
                output_dir=output_dir,
                type_=file_type,
                message_types=message_types,
                time_range=time_range,
                group_members=None,
            )
            exporter.start()
            print(f"    [OK] {fmt_name:<9} 完成，耗时 {time.time() - st:.2f}s")
        except Exception as e:
            print(f"    [X]  {fmt_name:<9} 失败: {e}")


# ===========================================================================
# 主流程
# ===========================================================================
def main():
    parser = argparse.ArgumentParser(description="MemoTrace 交互式聊天记录导出工具")
    parser.add_argument("--db-dir", default=None, help="解密后的数据库目录")
    parser.add_argument("--db-version", type=int, default=None, choices=[3, 4])
    parser.add_argument("--formats", default=None,
                        help="导出格式，逗号分隔，如 html,txt,docx；默认交互选择")
    parser.add_argument("--output", default=None, help="输出目录，默认 ./data/")
    parser.add_argument("--no-prompt", action="store_true",
                        help="非交互模式，需配合 --targets")
    parser.add_argument("--targets", default=None,
                        help="要导出的 wxid 列表，逗号分隔")
    args = parser.parse_args()

    print("=" * 68)
    print("  MemoTrace 交互式聊天记录导出")
    print("=" * 68)

    # ---- 1. 数据库 ----
    db_dir, db_version = resolve_db(args.db_dir, args.db_version)
    print(f"[i] 数据库: {db_dir}  (版本 {db_version})")

    # 确保 info.json 存在（媒体文件路径依赖它）
    ok, msg = ensure_info_json(db_dir)
    print(f"[i] {msg}")

    print("\n[i] 正在连接数据库...")
    database = DatabaseConnection(db_dir, db_version).get_interface()
    if database is None:
        print("[X] 数据库连接失败，请检查路径与版本。")
        sys.exit(1)
    reload_me(db_dir)   # 重新加载 wx_dir 等，媒体才能定位
    ok_key, msg_key = setup_image_key(db_dir)   # 派生账号级 V2 图片密钥
    print(f"[i] {msg_key}")
    print("[OK] 数据库连接成功")

    friends, groups = list_contacts(database)
    all_contacts = friends + groups

    # ---- 2. 选择联系人 ----
    if args.no_prompt:
        if not args.targets:
            print("[X] 非交互模式必须提供 --targets")
            sys.exit(1)
        targets = []
        for wxid in [x.strip() for x in args.targets.split(",") if x.strip()]:
            c = database.get_contact_by_username(wxid)
            if c:
                targets.append(c)
            else:
                print(f"[!] 未找到联系人: {wxid}（已忽略）")
    else:
        targets, _ = pick_contacts(friends, groups, all_contacts)

    if not targets:
        print("\n[X] 未选择任何联系人，已退出。")
        sys.exit(1)
    print(f"\n[i] 已选择 {len(targets)} 个导出对象")

    # ---- 3. 选择格式 ----
    if args.formats:
        formats = [f.strip().lower() for f in args.formats.split(",") if f.strip()]
        formats = [f for f in formats if f in FORMAT_MAP] or ["html"]
    else:
        fmt_choices = [(c[0], c[3]) for c in FORMAT_CHOICES]
        picked = choose_from_menu("第 2 步：选择导出格式（可多选）", fmt_choices)
        formats = picked if picked else ["html"]
    print(f"[i] 导出格式: {', '.join(formats)}")

    # ---- 4. 消息类型 ----
    message_types = None
    if not args.no_prompt:
        msg_choices = [(c[0], c[2]) for c in MSG_CHOICES]
        picked_msg = choose_from_menu(
            "第 3 步：选择要包含的消息类型（直接回车=全部）", msg_choices)
        message_types = build_message_types(picked_msg)

    # ---- 5. 时间范围 ----
    time_range = None
    if not args.no_prompt:
        raw_time = _ask(
            "\n  时间范围（回车=全部；或输入 起始~结束，如 2023-01-01~2024-12-31）> ")
        if raw_time and "~" in raw_time:
            a, b = raw_time.split("~", 1)
            time_range = [a.strip() + " 00:00:00", b.strip() + " 23:59:59"]
            print(f"[i] 时间范围: {time_range}")

    # ---- 6. 输出目录 ----
    output_dir = args.output or os.path.join(_PROJECT_ROOT, "data")
    os.makedirs(output_dir, exist_ok=True)

    # ---- 7. 确认摘要 ----
    print("\n" + "=" * 68)
    print("  确认导出信息")
    print("=" * 68)
    print(f"  导出对象 : {len(targets)} 个")
    for c in targets[:5]:
        print(f"             {format_contact(c)}")
    if len(targets) > 5:
        print(f"             ... 其余 {len(targets) - 5} 个")
    msg_label = '全部'
    if message_types:
        msg_label = ', '.join(k for k, v in MSG_MAP.items() if v in message_types)
    print(f"  导出格式 : {', '.join(formats)}")
    print(f"  消息类型 : {msg_label}")
    print(f"  时间范围 : {time_range or '全部'}")
    print(f"  输出目录 : {output_dir}")

    if not args.no_prompt:
        if _ask("\n  确认开始导出？(y/n，默认 y) > ").lower() in ("n", "no"):
            print("已取消。")
            sys.exit(0)

    # ---- 8. 执行导出 ----
    print("\n" + "=" * 68)
    print("  开始导出")
    print("=" * 68)
    total_start = time.time()
    success = 0
    for i, contact in enumerate(targets, 1):
        print(f"\n[{i}/{len(targets)}] {format_contact(contact)}")
        try:
            export_one(database, contact, formats, output_dir, message_types, time_range)
            success += 1
        except Exception as e:
            print(f"  [X] 导出失败: {e}")

    print("\n" + "=" * 68)
    print(f"  导出结束：成功 {success}/{len(targets)}，总耗时 {time.time() - total_start:.2f}s")
    print(f"  输出目录: {output_dir}")
    print("=" * 68)


if __name__ == "__main__":
    freeze_support()
    main()
