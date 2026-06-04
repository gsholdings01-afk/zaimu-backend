# -*- coding: utf-8 -*-
"""ルーティング基盤・共通ヘルパー（全ハンドラから利用）。"""
import json
import re

import db

ROUTES = []  # (method, regex, handler, auth_required)


def route(method, pattern, auth=True):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn, auth))
        return fn
    return deco


class ApiError(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


class Ctx:
    """リクエストコンテキスト（認証済みユーザ・テナント情報を保持）。"""
    def __init__(self, body, params, user):
        self.body = body if isinstance(body, dict) else {}
        self.params = params
        self.user = user  # {"id","firm","role"} or None

    @property
    def firm_id(self):
        return self.user["firm"]


def iid(v):
    """ID を安全に int 化（DB移行時の型不一致・不正入力を防止）。"""
    try:
        return int(v)
    except (TypeError, ValueError):
        raise ApiError(400, "IDの形式が正しくありません")


def require_admin(ctx):
    if ctx.user.get("role") != "admin":
        raise ApiError(403, "この操作には管理者権限が必要です")


def plan_of(conn, firm_id):
    f = conn.execute("SELECT plan_id FROM accounting_firms WHERE id=?", (firm_id,)).fetchone()
    return db.PLANS.get(f["plan_id"] if f else "standard", db.PLANS["standard"])


def own_client(conn, ctx, cid):
    """テナント内の顧問先のみ取得。範囲外は404（情報漏えい防止）。"""
    cid = iid(cid)
    c = conn.execute("SELECT * FROM clients WHERE id=? AND accounting_firm_id=?",
                     (cid, ctx.firm_id)).fetchone()
    if not c:
        raise ApiError(404, "顧問先が見つかりません（テナント外アクセスは拒否されます）")
    return c


def client_row(r):
    keys = r.keys()
    d = {k: r[k] for k in keys if k != "flags"}
    if "flags" in keys and r["flags"]:
        try:
            d["flags"] = json.loads(r["flags"])
        except (ValueError, TypeError):
            d["flags"] = {}
    return d


def years_in_business(founded):
    if not founded:
        return 10
    try:
        import datetime
        return max(0, datetime.date.today().year - int(str(founded)[:4]))
    except (ValueError, TypeError):
        return 10
