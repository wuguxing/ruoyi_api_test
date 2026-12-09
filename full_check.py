#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
RuoYi-Vue 全链路自检脚本 (2026-11-26)
覆盖: 服务端口 -> 前端页面 -> dev-api代理 -> 验证码登录 -> getInfo/getRouters
      -> 11个列表接口 -> 公告CRUD闭环(自动清理)
运行:
  /home/ldl/ruoyi_api_test/venv/bin/python /home/ldl/ruoyi_api_test/full_check.py
"""
import socket
import subprocess
import sys
import time

import requests

BASE = "http://127.0.0.1:8081"   # 后端
FRONT = "http://127.0.0.1:1081"  # 前端 dev server
PROXY = "http://127.0.0.1:1081/dev-api"

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + f"{name}  {detail}")


def port_open(host, port):
    try:
        s = socket.create_connection((host, port), timeout=3)
        s.close()
        return True
    except Exception:
        return False


# ============ 1. 服务端口 ============
print("---- 1. 服务端口 ----")
check("后端 8081", port_open("127.0.0.1", 8081))
check("前端 1081", port_open("127.0.0.1", 1081))
check("MySQL 3306", port_open("127.0.0.1", 3306))
check("Redis 6379", port_open("127.0.0.1", 6379))

# ============ 2. 前端页面与代理 ============
print("---- 2. 前端页面与代理 ----")
try:
    r = requests.get(FRONT + "/", timeout=5)
    check("前端首页 HTML", r.status_code == 200 and 'id="app"' in r.text, f"HTTP {r.status_code}")
except Exception as e:
    check("前端首页 HTML", False, str(e))
try:
    r = requests.get(PROXY + "/captchaImage", timeout=5)
    check("前端代理 /dev-api -> 后端", r.status_code == 200 and r.json().get("code") == 200)
except Exception as e:
    check("前端代理 /dev-api -> 后端", False, str(e))

# ============ 3. 验证码登录 ============
print("---- 3. 登录 ----")
token = None
try:
    cap = requests.get(BASE + "/captchaImage", timeout=5).json()
    check("验证码接口", cap.get("code") == 200 and bool(cap.get("uuid")))
    uuid_val = cap["uuid"]
    # RuoYi 把验证码答案存 Redis: captcha_codes:<uuid>, 值带 JSON 引号
    ans = subprocess.run(
        ["redis-cli", "GET", f"captcha_codes:{uuid_val}"],
        capture_output=True, text=True, timeout=5,
    ).stdout.strip().strip('"')
    check("Redis 验证码答案可读取", bool(ans), f"answer={ans!r}")
    login = requests.post(BASE + "/login", json={
        "username": "admin", "password": "admin123",
        "code": ans, "uuid": uuid_val,
    }, timeout=5).json()
    check("登录接口", login.get("code") == 200, login.get("msg", ""))
    token = login.get("token") or (login.get("data") or {}).get("token")
except Exception as e:
    check("登录流程", False, repr(e))

headers = {"Authorization": f"Bearer {token}"} if token else {}

# ============ 4. 用户信息与动态路由 ============
print("---- 4. 用户信息与动态路由 ----")
if token:
    try:
        info = requests.get(BASE + "/getInfo", headers=headers, timeout=5).json()
        check("getInfo 用户信息", info.get("code") == 200
              and (info.get("user") or {}).get("userName") == "admin",
              f"roles={info.get('roles')} perms数={len(info.get('permissions') or [])}")
    except Exception as e:
        check("getInfo 用户信息", False, repr(e))
    try:
        routers = requests.get(BASE + "/getRouters", headers=headers, timeout=5).json()
        data = routers.get("data") or []
        n_children = sum(len(r.get("children") or []) for r in data)
        check("getRouters 动态路由", routers.get("code") == 200 and len(data) >= 4 and n_children >= 15,
              f"顶级路由 {len(data)} 条, 子路由 {n_children} 条")
    except Exception as e:
        check("getRouters 动态路由", False, repr(e))
else:
    print("(跳过: 未取得 token)")

# ============ 5. 列表接口 ============
print("---- 5. 列表接口 ----")
LISTS = [
    ("用户列表",   "/system/user/list",         "rows"),
    ("角色列表",   "/system/role/list",         "rows"),
    ("部门列表",   "/system/dept/list",         "data"),
    ("岗位列表",   "/system/post/list",         "rows"),
    ("菜单列表",   "/system/menu/list",         "data"),
    ("字典类型",   "/system/dict/type/list",    "rows"),
    ("参数配置",   "/system/config/list",       "rows"),
    ("通知公告",   "/system/notice/list",       "rows"),
    ("操作日志",   "/monitor/operlog/list",     "rows"),
    ("登录日志",   "/monitor/logininfor/list",  "rows"),
    ("在线用户",   "/monitor/online/list",      "rows"),
]
if token:
    for name, path, key in LISTS:
        try:
            r = requests.get(BASE + path, headers=headers,
                             params={"pageNum": 1, "pageSize": 10}, timeout=5).json()
            check(name, r.get("code") == 200, f"{key}={len(r.get(key) or [])} total={r.get('total')}")
        except Exception as e:
            check(name, False, repr(e))
else:
    print("(跳过: 未取得 token)")

# ============ 6. 公告 CRUD 闭环 (自清理, 不留测试数据) ============
print("---- 6. 公告 CRUD 闭环 ----")
if token:
    try:
        marker = f"自检临时公告{int(time.time())}"
        add = requests.post(BASE + "/system/notice", headers=headers, json={
            "noticeTitle": marker, "noticeType": "1", "noticeContent": "<p>全链路自检</p>",
        }, timeout=5).json()
        lst = requests.get(BASE + "/system/notice/list", headers=headers,
                           params={"pageNum": 1, "pageSize": 50}, timeout=5).json()
        nid = next((r_.get("noticeId") for r_ in lst.get("rows") or []
                    if r_.get("noticeTitle") == marker), None)
        check("公告-新增", add.get("code") == 200 and nid,
              f"resp={add} id={nid}"
              + ("" if nid else f" 列表标题={[r_.get('noticeTitle') for r_ in (lst.get('rows') or [])][:5]}"))
        if nid:
            upd = requests.put(BASE + "/system/notice", headers=headers, json={
                "noticeId": nid, "noticeTitle": marker + "-改", "noticeType": "2",
                "noticeContent": "<p>改</p>",
            }, timeout=5).json()
            check("公告-修改", upd.get("code") == 200)
            dele = requests.delete(BASE + f"/system/notice/{nid}", headers=headers, timeout=5).json()
            check("公告-删除", dele.get("code") == 200)
            lst2 = requests.get(BASE + "/system/notice/list", headers=headers,
                                params={"pageNum": 1, "pageSize": 50}, timeout=5).json()
            gone = next((r_ for r_ in lst2.get("rows") or []
                         if r_.get("noticeId") == nid), None) is None
            check("公告-删除后确认不存在", gone)
    except Exception as e:
        check("公告 CRUD", False, repr(e))
else:
    print("(跳过: 未取得 token)")

# ============ 7. 汇总 ============
print("\n========== 汇总 ==========")
fails = [r_ for r_ in results if not r_[1]]
print(f"共 {len(results)} 项, 通过 {len(results) - len(fails)}, 失败 {len(fails)}")
for name, ok, detail in fails:
    print(f"  FAIL {name}: {detail}")
sys.exit(1 if fails else 0)
