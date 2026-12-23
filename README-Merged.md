# MemoTrace 一体化导出工具（打包版）

把 [MemoTrace / WeChatMsg](https://github.com/LC044/WeChatMsg)（微信聊天记录导出）
与 [wcdb-key-tool](https://gitcode.com/gh_mirrors/wc/wcdb-key-tool)（微信 4.1+ 数据库密钥提取）
合并为一个 GUI 程序，双击即用。

## 功能

- 自动提取微信数据库密钥并解密（支持微信 4.0.x / 4.1+ / 4.2.x）
- 图形界面选择聊天对象（好友 / 群聊 / 公众号），支持搜索
- 导出格式：HTML（还原微信界面）/ Word / Excel / TXT / Markdown / AI 文本
- **图片自动解密**（账号级 V2 密钥离线推导，无需管理员权限）
- 视频 / 文件 / 语音 / 表情包一并导出

## 安装（安装包版）

1. 下载 `MemoTrace-Setup-1.0.0.exe`
2. 双击安装 → 选择安装目录 → 完成
3. 开始菜单与桌面会生成 `MemoTrace` 快捷方式
4. 双击快捷方式运行（会自动请求管理员权限）

**卸载**：控制面板 → 程序和功能 → MemoTrace；或开始菜单 → 卸载 MemoTrace。
卸载时会询问是否一并删除解密数据（默认保留）。

## 使用

1. 双击 `MemoTrace`
2. 首次启动自动解密微信数据库（**必须管理员权限**，密钥提取需读微信进程内存）
3. 解密完成后自动打开导出界面：
   - 左侧勾选要导出的聊天对象（可按名称搜索）
   - 右侧选择导出格式与消息类型
   - 点击右下角「▶ 开始导出」
4. 导出结果在程序目录的 `data/` 子目录下

> **完整性校验**：解密完成后会写入 `decrypted/.decrypt_complete` 标记。
> 再次启动时若校验通过则跳过解密；若发现数据不完整（如上次解密被中断），
> **会自动重新解密**，绝不会使用"半成品"数据。
>
> 需要强制重新解密：删除 `decrypted/` 目录后重启。

## 命令行参数

```
MemoTrace.exe                       # 全自动：解密 + 打开界面
MemoTrace.exe --skip-decrypt        # 跳过解密，直接用已有 decrypted/
MemoTrace.exe --db-dir <路径>       # 指定微信 db_storage 目录
MemoTrace.exe --help
```

## 目录说明

```
MemoTrace-Combined/
├─ MemoTrace.exe          # 打包产物（单文件）
├─ decrypted/             # 解密后的数据库（首次运行自动生成）
├─ all_keys.json          # 提取到的数据库密钥
├─ data/                  # 导出的聊天记录
│   └─ 聊天记录/<联系人>/...
├─ memotrace.py           # 主入口（源码）
├─ memotrace.spec         # PyInstaller 打包配置
├─ example/
│   ├─ gui_exporter.py    # 图形界面导出（核心）
│   ├─ db_helper.py       # info.json 生成 + 图片密钥派生
│   └─ 3-exporter-interactive.py   # 命令行版导出（备用）
├─ exporter/              # 导出引擎（HTML/DOCX/XLSX/TXT/MD/AI）
├─ wxManager/             # 微信数据库读取与解析
└─ tools/                 # wcdb-key-tool（密钥提取与解密）
```

## 从源码运行 / 重新打包

```bash
pip install -r requirements.txt pyinstaller
python memotrace.py                 # 直接运行（不打包）
pyinstaller --clean memotrace.spec  # 重新打包 → dist/MemoTrace.exe
```

## 工作原理要点

1. **数据库密钥**：微信 4.1+ 不再在内存缓存明文密钥，本工具用
   `Config.Cipher` 只读运行时扫描（需管理员权限，因要读微信进程内存）。
2. **图片解密**：V2 图片的 AES 密钥是**账号级**的，可**离线推导**：
   ```
   code    ← %APPDATA%\Tencent\xwechat\{net,net_1,ilink}\kvcomm\key_<code>_*.statistic
   wxid    ← 账号目录名去掉 _后缀
   aes_key = MD5(f"{code}{wxid}").hexdigest()[:16]
   xor_key = code & 0xFF
   ```
   因此图片解密**不需要**管理员权限，也不需要微信运行。
3. **媒体路径**：MemoTrace 依赖 `decrypted/info.json` 里的 `wx_dir` 定位
   本地微信媒体目录；本工具会自动探测并生成该文件。
4. **解密完整性校验**（重要）：
   只看"目录是否存在"会误用**解密到一半的半成品数据**（表现为
   `0.11s/0条消息` —— 因为 .db 还在写入）。
   本工具用「完成标记 + 指纹校验」保证只用完整数据：
   - 解密**成功后才**写入 `decrypted/.decrypt_complete`
     （含每个 .db 的相对路径、大小、修改时间、数量）
   - 使用前校验：标记存在 + 关键库（message_0/contact/session）可正常打开
     + 所有 .db 大小与指纹一致
   - **校验失败 → 自动清理旧产物并重新解密**，绝不使用半成品
   - 导出前会再复核一次；数据不完整时弹窗警告（可强制继续或取消）

## 已知限制

- 仅支持 **Windows**（不支持 Win7 / Mac）
- 微信必须已登录且与本机同一账号
- 部分「原图」为微信 WxAM/wxgf 私有压缩格式，需二次解码（后续优化）
- 头像（avatar）目录可能为空（微信未缓存时）

## 版权与声明

- 本项目仅为「留痕」——导出**用户自己账号**的聊天记录。
- 合并自两个开源项目，各自遵循其原始许可证：
  - MemoTrace / WeChatMsg：见 `LICENSE`
  - wcdb-key-tool：MIT（见 `tools/LICENSE`）
- 请勿用于非法用途。
