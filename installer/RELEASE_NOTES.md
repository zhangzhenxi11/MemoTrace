# MemoTrace v1.0.0 — 微信聊天记录导出工具（Windows）

把 [MemoTrace / WeChatMsg](https://github.com/LC044/WeChatMsg) 与
[wcdb-key-tool](https://gitcode.com/gh_mirrors/wc/wcdb-key-tool) 合并为一个图形界面程序，
支持 **微信 4.0.x / 4.1+ / 4.2.x**，双击即用。

---

## 下载

| 文件 | 说明 |
|---|---|
| **`MemoTrace-Setup-1.0.0.exe`** | **安装包（推荐）** — 双击安装，自动创建快捷方式与卸载项 |

**SHA256 校验值**

```
90661C71D2E580DD4268CB2BAD0EFE464C8A134808897AE95104A15C98CF79DD
```

校验方法（PowerShell）：
```powershell
Get-FileHash .\MemoTrace-Setup-1.0.0.exe -Algorithm SHA256
```

---

## 功能

- **自动提取微信数据库密钥并解密**（支持微信 4.0.x / 4.1+ / 4.2.x）
- 图形界面选择聊天对象（好友 / 群聊 / 公众号），支持关键词搜索
- 导出格式：**HTML**（还原微信界面）/ Word / Excel / TXT / Markdown / AI 文本
- **图片自动正确解密**（账号级 V2 密钥离线推导，无需管理员权限）
- 视频 / 文件 / 语音 / 表情包一并导出
- 导出前**完整性校验**，避免使用"解密到一半"的数据

---

## 系统要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11（64 位） |
| 微信 | PC 版微信已**登录并保持运行** |
| 权限 | **管理员权限**（读取微信进程内存提取密钥） |
| 磁盘 | 至少 3 GB 可用空间（解密数据约 1.2 GB） |

> **说明**：本工具读取**本机**微信的本地数据库并解密。
> 它用于导出你自己电脑上的聊天记录，不含任何云端上传行为。

---

## 安装与使用

1. 下载 `MemoTrace-Setup-1.0.0.exe`，双击安装
2. 确保 **PC 微信已登录**并保持运行
3. 双击开始菜单或桌面的 `MemoTrace`（会请求管理员权限，点「是」）
4. 首次运行自动解密数据库（约 1–5 分钟，视数据量而定）
5. 解密完成后进入导出界面：勾选对象 → 选格式 → 点「开始导出」
6. 导出结果在程序目录的 `data/` 下

---

## 本版本修复（微信 4.2 适配）

| 缺陷 | 现象 | 修复 |
|---|---|---|
| 图片解密密钥硬编码 | 图片导出为 `.bin`（可打开率仅 7%） | 账号级 V2 密钥**离线推导** → 可打开率 **100%** |
| XOR 段只异或最后 1MB | 图片数据流损坏 | 改为**整段**异或 |
| `hardlink` 表名固定 `_v3` | 消息解析中断，HTML 空白 | 运行时**自适应** `_v4` / `_v3` |
| `xor_key` 被重置 | 单测通过、完整导出失败 | 持久化到 `info.json` |
| emoji 解析器变量未赋值 | 崩溃 | 初始化 `xml_dict` |
| 依赖冲突 `Crypto` 空壳包 | 解密直接崩溃 | 移除冲突包 |

---

## 已知限制

- **原图（大尺寸）** 部分仍需微信 `VoipEngine.dll` 二次解码（`WxAM` 格式），暂未支持
- 成员头像（`avatar`）部分场景未抓取
- 安装包**未做代码签名**，Windows 可能提示"未知发布者"，选择"仍要运行"即可

---

## 从源码构建

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 打包主程序
pyinstaller --clean memotrace.spec
# 产物: dist/MemoTrace.exe

# 3. 生成安装包（需已安装 NSIS）
makensis installer/MemoTrace.nsi
# 产物: installer/Output/MemoTrace-Setup-1.0.0.exe
```

---

## 致谢

- [LC044/WeChatMsg](https://github.com/LC044/WeChatMsg) — MemoTrace 聊天记录导出
- [wcdb-key-tool](https://gitcode.com/gh_mirrors/wc/wcdb-key-tool) — 微信 4.1+ 数据库密钥提取

## 许可

MIT License（详见仓库 `LICENSE`）
