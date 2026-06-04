# -*- coding: utf-8 -*-
"""認証・事務所・職員アカウントのエンドポイント。"""
import sqlite3

import db
import security as sec
from core import route, Ctx, ApiError, iid, require_admin, plan_of


@route("POST", "/api/auth/register", auth=False)
def register(ctx: Ctx):
    b = ctx.body
    for k in ("firm_name", "email", "password"):
        if not b.get(k):
            raise ApiError(400, f"{k} は必須です")
    if "@" not in str(b.get("email", "")):
        raise ApiError(400, "メールアドレスの形式が正しくありません")
    if len(str(b.get("password"))) < 8:
        raise ApiError(400, "パスワードは8文字以上にしてください")
    plan = b.get("plan_id", "standard")
    if plan not in db.PLANS:
        plan = "standard"
    conn = db.get_conn()
    try:
        firm_id = conn.execute(
            "INSERT INTO accounting_firms(firm_name,representative_name,contact_name,"
            "email,phone,address,tax_accountant_number,website_url,plan_id,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (b["firm_name"], b.get("representative_name"), b.get("contact_name"),
             b["email"], b.get("phone"), b.get("address"),
             b.get("tax_accountant_number"), b.get("website_url"), plan, db.now(), db.now())).lastrowid
        uid = conn.execute(
            "INSERT INTO users(accounting_firm_id,name,email,password_hash,role,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (firm_id, b.get("contact_name", "管理者"), b["email"],
             sec.hash_password(b["password"]), "admin", "active", db.now(), db.now())).lastrowid
        conn.execute("INSERT INTO subscriptions(accounting_firm_id,plan_id,status,created_at,updated_at)"
                     " VALUES(?,?,?,?,?)", (firm_id, plan, "active", db.now(), db.now()))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ApiError(409, "このメールアドレスは既に登録されています")
    finally:
        conn.close()
    return {"token": sec.create_token(uid, firm_id, "admin"),
            "firm_id": firm_id, "user_id": uid, "plan_id": plan}


@route("POST", "/api/auth/login", auth=False)
def login(ctx: Ctx):
    b = ctx.body
    conn = db.get_conn()
    u = conn.execute("SELECT * FROM users WHERE email=?", (b.get("email"),)).fetchone()
    conn.close()
    if not u or u["status"] != "active" or not sec.verify_password(b.get("password", ""), u["password_hash"]):
        raise ApiError(401, "メールアドレスまたはパスワードが正しくありません")
    return {"token": sec.create_token(u["id"], u["accounting_firm_id"], u["role"]),
            "user_id": u["id"], "firm_id": u["accounting_firm_id"], "role": u["role"]}


@route("GET", "/api/auth/me")
def me(ctx: Ctx):
    conn = db.get_conn()
    u = conn.execute("SELECT id,name,email,role FROM users WHERE id=?", (ctx.user["id"],)).fetchone()
    f = conn.execute("SELECT firm_name,plan_id FROM accounting_firms WHERE id=?", (ctx.firm_id,)).fetchone()
    conn.close()
    if not u or not f:
        raise ApiError(404, "ユーザーまたは事務所が見つかりません")
    return {"user": dict(u), "firm": dict(f), "plan": db.PLANS.get(f["plan_id"], db.PLANS["standard"])}


@route("GET", "/api/firms/{id}")
def get_firm(ctx: Ctx):
    if iid(ctx.params["id"]) != ctx.firm_id:
        raise ApiError(403, "他テナントの情報にはアクセスできません")
    conn = db.get_conn()
    f = conn.execute("SELECT * FROM accounting_firms WHERE id=?", (ctx.firm_id,)).fetchone()
    conn.close()
    if not f:
        raise ApiError(404, "事務所が見つかりません")
    return dict(f)


@route("PUT", "/api/firms/{id}")
def update_firm(ctx: Ctx):
    require_admin(ctx)
    if iid(ctx.params["id"]) != ctx.firm_id:
        raise ApiError(403, "他テナントの情報は更新できません")
    b = ctx.body
    fields = ["firm_name", "representative_name", "contact_name", "phone",
              "address", "tax_accountant_number", "website_url"]
    sets = [f"{k}=?" for k in fields if k in b]
    if not sets:
        raise ApiError(400, "更新項目がありません")
    vals = [b[k] for k in fields if k in b] + [db.now(), ctx.firm_id]
    conn = db.get_conn()
    conn.execute(f"UPDATE accounting_firms SET {','.join(sets)},updated_at=? WHERE id=?", vals)
    conn.commit()
    conn.close()
    return {"updated": True}


@route("POST", "/api/users")
def create_user(ctx: Ctx):
    require_admin(ctx)
    b = ctx.body
    for k in ("name", "email", "password"):
        if not b.get(k):
            raise ApiError(400, f"{k} は必須です")
    if len(str(b["password"])) < 8:
        raise ApiError(400, "パスワードは8文字以上にしてください")
    role = b.get("role", "staff")
    if role not in ("admin", "staff", "viewer"):
        role = "staff"
    conn = db.get_conn()
    plan = plan_of(conn, ctx.firm_id)
    cnt = conn.execute("SELECT COUNT(*) c FROM users WHERE accounting_firm_id=? AND status='active'",
                       (ctx.firm_id,)).fetchone()["c"]
    if cnt >= plan["staff"]:
        conn.close()
        raise ApiError(403, f"職員アカウント数が上限({plan['staff']}名)に達しています")
    try:
        uid = conn.execute(
            "INSERT INTO users(accounting_firm_id,name,email,password_hash,role,status,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (ctx.firm_id, b["name"], b["email"], sec.hash_password(b["password"]),
             role, "active", db.now(), db.now())).lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        raise ApiError(409, "このメールアドレスは既に使われています")
    finally:
        conn.close()
    return {"id": uid, "email": b["email"], "role": role}


@route("GET", "/api/users")
def list_users(ctx: Ctx):
    conn = db.get_conn()
    rows = conn.execute("SELECT id,name,email,role,status,created_at FROM users "
                        "WHERE accounting_firm_id=? ORDER BY id", (ctx.firm_id,)).fetchall()
    conn.close()
    return {"users": [dict(r) for r in rows]}


@route("DELETE", "/api/users/{id}")
def delete_user(ctx: Ctx):
    require_admin(ctx)
    uid = iid(ctx.params["id"])
    if uid == ctx.user["id"]:
        raise ApiError(400, "自分自身は削除できません")
    conn = db.get_conn()
    u = conn.execute("SELECT id,role FROM users WHERE id=? AND accounting_firm_id=?", (uid, ctx.firm_id)).fetchone()
    if not u:
        conn.close()
        raise ApiError(404, "職員が見つかりません")
    if u["role"] == "admin":
        admins = conn.execute("SELECT COUNT(*) c FROM users WHERE accounting_firm_id=? AND role='admin' AND status='active'",
                              (ctx.firm_id,)).fetchone()["c"]
        if admins <= 1:
            conn.close()
            raise ApiError(400, "最後の管理者は削除できません")
    conn.execute("DELETE FROM users WHERE id=? AND accounting_firm_id=?", (uid, ctx.firm_id))
    conn.commit()
    conn.close()
    return {"deleted": True}
