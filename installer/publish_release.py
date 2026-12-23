#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
创建 GitHub Release 并上传安装包附件。

用法:
    python publish_release.py --token <TOKEN>

依赖: 仅标准库（urllib）
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

OWNER = "zhangzhenxi11"
REPO = "MemoTrace"
TAG = "v1.0.0"
RELEASE_NAME = "MemoTrace v1.0.0 — 微信聊天记录导出工具（Windows）"
ASSET = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "Output", "MemoTrace-Setup-1.0.0.exe")
NOTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "RELEASE_NOTES.md")
API = "https://api.github.com"


def api(method, path, token, data=None, content_type="application/json", raw=False):
    url = path if path.startswith("http") else f"{API}{path}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "MemoTrace-Publisher",
    }
    body = None
    if data is not None:
        if raw:
            body = data
            headers["Content-Type"] = content_type
        else:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            txt = r.read().decode("utf-8")
            return r.status, (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
        try:
            return e.code, json.loads(txt)
        except Exception:
            return e.code, {"raw": txt}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", required=True)
    ap.add_argument("--tag", default=TAG)
    args = ap.parse_args()
    token = args.token
    tag = args.tag

    if not os.path.exists(ASSET):
        print(f"[X] 找不到安装包: {ASSET}")
        return 1
    size_mb = os.path.getsize(ASSET) / 1048576.0
    print(f"[i] 安装包: {ASSET}  ({size_mb:.1f} MB)")

    with open(NOTES, encoding="utf-8") as f:
        body = f.read()

    # ---- 1. 创建 Release ----
    print(f"\n[1] 创建 Release {tag} …")
    st, res = api("POST", f"/repos/{OWNER}/{REPO}/releases", token, {
        "tag_name": tag,
        "name": RELEASE_NAME,
        "body": body,
        "draft": False,
        "prerelease": False,
        "target_commitish": "main",
    })
    if st not in (200, 201):
        # 若已存在，尝试获取
        if st == 422:
            print("    Release 已存在，改为获取现有 Release")
            st2, res2 = api("GET", f"/repos/{OWNER}/{REPO}/releases/tags/{tag}", token)
            if st2 == 200:
                res = res2
            else:
                print(f"[X] 获取失败: {st2} {res2}")
                return 1
        else:
            print(f"[X] 创建失败 ({st}): {res}")
            return 1
    rel_id = res["id"]
    upload_url = res["upload_url"].split("{")[0]
    print(f"[OK] Release 就绪 (id={rel_id})")
    print(f"     页面: {res.get('html_url')}")

    # ---- 2. 检查是否已有同名附件 ----
    print(f"\n[2] 检查已有附件 …")
    st, assets = api("GET", f"/repos/{OWNER}/{REPO}/releases/{rel_id}/assets", token)
    asset_name = os.path.basename(ASSET)
    for a in (assets if isinstance(assets, list) else []):
        if a.get("name") == asset_name:
            print(f"    已存在同名附件，先删除 (id={a['id']})")
            api("DELETE", f"/repos/{OWNER}/{REPO}/releases/assets/{a['id']}", token)

    # ---- 3. 上传附件 ----
    print(f"\n[3] 上传 {asset_name} …")
    with open(ASSET, "rb") as f:
        content = f.read()

    # GitHub 要求 Content-Type: application/octet-stream（或 .exe 对应类型）
    st, res = api("POST", f"{upload_url}?name={urllib.parse.quote(asset_name)}",
                  token, data=content, content_type="application/octet-stream", raw=True)
    if st not in (200, 201):
        print(f"[X] 上传失败 ({st}): {res}")
        return 1
    print(f"[OK] 上传成功!")
    print(f"     下载地址: {res.get('browser_download_url')}")
    print(f"     大小: {res.get('size', 0)/1048576:.1f} MB")

    # ---- 4. 验证 ----
    print(f"\n[4] 验证 Release …")
    st, final = api("GET", f"/repos/{OWNER}/{REPO}/releases/tags/{tag}", token)
    if st == 200:
        print(f"    tag: {final.get('tag_name')}")
        print(f"    名称: {final.get('name')}")
        print(f"    附件数: {len(final.get('assets', []))}")
        for a in final.get("assets", []):
            print(f"      - {a['name']}  ({a['size']/1048576:.1f} MB)")
            print(f"        {a['browser_download_url']}")
        print(f"    发布页: {final.get('html_url')}")
    print("\n[完成]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
