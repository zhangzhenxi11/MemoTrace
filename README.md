# MemoTrace — 微信聊天记录导出工具

<h3 align="center">我的数据我做主 · 一键导出并分析微信聊天记录</h3>

<div align="center">

[![Release](https://img.shields.io/github/v/release/zhangzhenxi11/MemoTrace?color=blue&label=下载)](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)
[![Stars](https://img.shields.io/github/stars/zhangzhenxi11/MemoTrace?color=eb6ea5)](https://github.com/zhangzhenxi11/MemoTrace/stargazers)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](./LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-blue)](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)
[![WeChat](https://img.shields.io/badge/WeChat-4.0%20%7C%204.1%2B%20%7C%204.2-brightgreen)](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)

**[⬇️ 下载最新版安装包](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)** ·
[使用说明](#-使用) ·
[常见问题](#-常见问题) ·
[从源码构建](#-从源码构建)

</div>

---

## 这是什么

把 [MemoTrace / WeChatMsg](https://github.com/LC044/WeChatMsg)（聊天记录导出）
与 [wcdb-key-tool](https://gitcode.com/gh_mirrors/wc/wcdb-key-tool)（微信 4.1+ 数据库密钥提取）
**合并为一个图形界面程序**，并针对 **微信 4.2** 做了完整适配修复。

目标只有一个：**导出的数据，完全属于你自己。**

---

## 功能

- 🔑 **自动提取数据库密钥并解密** — 支持微信 **4.0.x / 4.1+ / 4.2.x**
- 🖥️ **图形界面**选择聊天对象（好友 / 群聊 / 公众号），支持关键词搜索
- 📄 **多种导出格式** — HTML（还原微信界面）/ Word / Excel / TXT / Markdown / AI 文本
- 🖼️ **图片正确解密** — 账号级 V2 密钥离线推导，可打开率 **100%**
- 📦 **视频 / 文件 / 语音 / 表情包**一并导出
- ✅ **导出前完整性校验** — 绝不使用"解密到一半"的半成品数据

---

## 下载

前往 **[Releases](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)** 下载：

| 文件 | 说明 |
|---|---|
| `MemoTrace-Setup-x.x.x.exe` | **安装包（推荐）** — 双击安装，自动创建快捷方式与卸载项 |

---

## 系统要求

| 项 | 要求 |
|---|---|
| 操作系统 | Windows 10 / 11（64 位） |
| 微信 | PC 版微信已**登录并保持运行** |
| 权限 | **管理员权限**（读取微信进程内存以提取密钥） |
| 磁盘 | 建议 3 GB 以上可用空间 |

> **隐私说明**：本工具只读取**本机**微信的本地数据库并解密，
> 用于导出**你自己电脑上**的聊天记录。**无任何云端上传行为。**

---

## 使用

### 1. 安装

双击 `MemoTrace-Setup-x.x.x.exe` → 选择目录 → 安装完成。
开始菜单与桌面会出现 `MemoTrace` 快捷方式。

**卸载**：控制面板 → 程序和功能 → `MemoTrace`。
卸载时会询问是否一并删除解密数据（默认保留）。

### 2. 运行

1. 确保 **PC 微信已登录**并保持运行
2. 双击 `MemoTrace` 快捷方式 —— 会请求管理员权限，点「是」
3. 首次启动自动解密数据库（约 1–5 分钟，视数据量而定）
4. 解密完成后自动打开导出界面：

```
┌─ MemoTrace 聊天记录导出工具 ─────────────────────────────┐
│ 搜索: [__________]        │  一键预设：                  │
│ 类型: ⊙全部 ○好友 ○群聊    │   [看聊天记录 (HTML)]        │
│ ┌────────────────────────┐│   [全部格式]                 │
│ │☑│好友│张三            ││   [仅文字 (TXT+Markdown)]    │
│ │☐│群聊│项目交流群      ││   ☑html ☐docx ☐xlsx ...     │
│ └────────────────────────┘│   消息类型 / 时间范围         │
│                            │                              │
│  ────────── 进度条 ──────────                            │
│         [中止]  [▶ 开始导出]                             │
└──────────────────────────────────────────────────────────┘
```

5. 勾选聊天对象 → 选格式 → 点「**▶ 开始导出**」
6. 导出结果位于程序目录的 `data/` 文件夹

> **完整性校验**：解密成功后写入 `decrypted/.decrypt_complete` 标记。
> 再次启动时若校验通过则跳过解密；若发现数据不完整（如上次被中断），
> **会自动重新解密**，绝不使用半成品。
>
> 强制重新解密：删除 `decrypted/` 目录后重启。

---

## 命令行参数

```powershell
MemoTrace.exe                       # 全自动：解密 + 打开界面
MemoTrace.exe --skip-decrypt        # 跳过解密，直接用已有 decrypted/
MemoTrace.exe --db-dir <路径>       # 指定微信 db_storage 目录
MemoTrace.exe --help
```

---

## 常见问题

<details>
<summary><b>提示"未找到 key" / 解密失败？</b></summary>

按顺序排查：
1. **是否以管理员身份运行** —— 这是最高频原因（密钥提取需读微信进程内存）
2. 微信是否**已完全登录**（不要处于启动/更新状态）
3. 安全软件是否拦截内存读取 —— 将本程序加入白名单
4. 重启微信（必要时重启电脑）后重试
</details>

<details>
<summary><b>导出后图片是 .bin 打不开？</b></summary>

v1.0.0 已修复此问题（账号级 V2 密钥离线推导）。
若仍出现，请确认：
- 使用最新版（[Releases](https://github.com/zhangzhenxi11/MemoTrace/releases/latest)）
- 导出目录里的旧 `.bin` 是修复前的残留文件，重新导出即可
</details>

<details>
<summary><b>导出的聊天记录是 0 条？</b></summary>

可能是**时间范围过滤**把消息筛掉了，或上次解密被中断。
v1.0.0 增加了完整性校验：数据不完整会自动重新解密。
先检查左侧「时间范围」是否留空（留空 = 全部）。
</details>

<details>
<summary><b>Windows 提示"未知发布者"？</b></summary>

安装包未做代码签名，属正常现象。点「更多信息」→「仍要运行」即可。
</details>

<details>
<summary><b>可以导出别人的聊天记录吗？</b></summary>

**不可以。** 本工具读取的是**本机已登录微信**的本地数据。
它只能导出你当前电脑、当前账号自己的聊天记录。
</details>

---

## 工作原理要点

1. **数据库密钥**
   微信 4.1+ 不再在内存缓存明文密钥。本工具使用 `Config.Cipher`
   只读运行时扫描（需管理员权限，因要读微信进程内存）。

2. **图片解密**（v1.0.0 关键修复）
   V2 图片的 AES 密钥是**账号级**的，可**离线推导**：
   ```
   code    ← %APPDATA%\Tencent\xwechat\{net,net_1,ilink}\kvcomm\key_<code>_*.statistic
   wxid    ← 账号目录名去掉 _ 后缀
   aes_key = MD5(f"{code}{wxid}").hexdigest()[:16]
   xor_key = code & 0xFF
   ```
   因此图片解密**不需要**管理员权限，也不需要微信运行。

3. **媒体路径**
   导出引擎依赖 `decrypted/info.json` 里的 `wx_dir` 定位本地微信媒体目录；
   本工具会自动探测并生成该文件。

4. **解密完整性校验**
   只看"目录是否存在"会误用**解密到一半的半成品数据**
   （表现为 `0.11s / 0 条消息` —— 因为 `.db` 还在写入）。
   本工具用「完成标记 + 指纹校验」保证只用完整数据：
   - 解密**成功后才**写入 `decrypted/.decrypt_complete`
     （含每个 `.db` 的相对路径、大小、修改时间、数量）
   - 使用前校验：标记存在 + 关键库（`message_0` / `contact` / `session`）
     可正常打开 + 所有 `.db` 大小与指纹一致
   - **校验失败 → 自动清理旧产物并重新解密**
   - 导出前再复核一次；不完整时弹窗警告

---

## 目录结构

```
MemoTrace/
├─ memotrace.py            # 一体化主入口（先解密、再调 GUI）
├─ memotrace.spec          # PyInstaller 打包配置
├─ installer/
│   ├─ MemoTrace.nsi       # NSIS 安装脚本
│   ├─ RELEASE_NOTES.md    # 发布说明
│   └─ publish_release.py  # 自动创建 Release 并上传附件
├─ example/
│   ├─ gui_exporter.py     # 图形界面导出（核心）
│   ├─ db_helper.py        # info.json 生成 + 图片密钥派生
│   ├─ decrypt_state.py    # 解密完整性校验
│   └─ 3-exporter-interactive.py   # 命令行版导出（备用）
├─ exporter/               # 导出引擎（HTML / DOCX / XLSX / TXT / MD / AI）
├─ wxManager/              # 微信数据库读取与解析
├─ tools/                  # wcdb-key-tool（密钥提取与解密）
└─ requirements.txt
```

**运行后自动生成**（不纳入版本控制）：
```
decrypted/          # 解密后的数据库
all_keys.json       # 提取到的数据库密钥
data/               # 导出的聊天记录
```

---

## 从源码构建

```bash
# 1. 安装依赖
pip install -r requirements.txt pyinstaller

# 2. 直接运行（不打包）
python memotrace.py

# 3. 打包主程序
pyinstaller --clean memotrace.spec
# 产物: dist/MemoTrace.exe

# 4. 生成安装包（需已安装 NSIS: winget install NSIS.NSIS）
makensis installer/MemoTrace.nsi
# 产物: installer/Output/MemoTrace-Setup-1.0.0.exe
```

---

## 已知限制

- 仅支持 **Windows**（不支持 Win7 / macOS）
- 微信必须已登录，且与本机为同一账号
- 部分「原图」为微信 **WxAM/wxgf** 私有压缩格式，需二次解码（后续优化）
- 头像（`avatar`）目录在微信未缓存时可能为空
- 安装包**未做代码签名**，系统可能提示"未知发布者"

---

## 版权与声明

- 本项目仅为「**留痕**」——导出**用户自己账号**的聊天记录。
- 合并自两个开源项目，各自遵循其原始许可证：
  - [MemoTrace / WeChatMsg](https://github.com/LC044/WeChatMsg) — 见 [`LICENSE`](./LICENSE)
  - [wcdb-key-tool](https://gitcode.com/gh_mirrors/wc/wcdb-key-tool) — MIT，见 [`tools/LICENSE`](./tools/LICENSE)
- 上游原始说明见 [`doc/upstream-readme-WeChatMsg.md`](./doc/upstream-readme-WeChatMsg.md)。
- 请勿用于任何非法用途。使用者需自行承担合规责任。

<div align="center">
<br>
<b>如果这个项目对你有帮助，欢迎点一个 ⭐ Star</b>
</div>
