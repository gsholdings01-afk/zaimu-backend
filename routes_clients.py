# -*- coding: utf-8 -*-
"""顧問先CRUD・資料アップロードのエンドポイント。"""
import json

import db
import services as svc
from core import route, Ctx, ApiError, own_client, plan_of, client_row


@route("POST", "/api/clients")
def create_client(ctx: Ctx):
    b = ctx.body
    if not b.get("company_name"):
        raise ApiError(400, "company_name は必須です")
    conn = db.get_conn()
    plan = plan_of(conn, ctx.firm_id)
    cnt = conn.execute("SELECT COUNT(*) c FROM clients WHERE accounting_firm_id=?", (ctx.firm_id,)).fetchone()["c"]
    if cnt >= plan["clients"]:
        conn.close()
        raise ApiError(403, f"顧問先登録数が上限({plan['clients']}社)に達しています")
    cid = conn.execute(
        "INSERT INTO clients(accounting_firm_id,assigned_user_id,company_name,representative_name,"
        "industry,location,business_description,founded_date,annual_sales,employees_count,capital,flags,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (ctx.firm_id, b.get("assigned_user_id", ctx.user["id"]), b["company_name"],
         b.get("representative_name"), b.get("industry"), b.get("location"),
         b.get("business_description"), b.get("founded_date"), b.get("annual_sales"),
         b.get("employees_count"), b.get("capital"), json.dumps(b.get("flags", {}), ensure_ascii=False),
         db.now(), db.now())).lastrowid
    conn.commit()
    conn.close()
    return {"id": cid, "company_name": b["company_name"]}


@route("GET", "/api/clients")
def list_clients(ctx: Ctx):
    conn = db.get_conn()
    rows = conn.execute(
        "SELECT c.*, "
        "(SELECT rank FROM financial_scores s WHERE s.client_id=c.id ORDER BY id DESC LIMIT 1) rank, "
        "(SELECT total_score FROM financial_scores s WHERE s.client_id=c.id ORDER BY id DESC LIMIT 1) score "
        "FROM clients c WHERE c.accounting_firm_id=? ORDER BY c.id", (ctx.firm_id,)).fetchall()
    conn.close()
    return {"clients": [client_row(r) for r in rows]}


@route("GET", "/api/clients/{id}")
def get_client(ctx: Ctx):
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.params["id"])
    files = conn.execute("SELECT id,file_name,file_type,status,uploaded_at FROM uploaded_files WHERE client_id=? ORDER BY id DESC", (c["id"],)).fetchall()
    hist = conn.execute("SELECT total_score,rank,created_at FROM financial_scores WHERE client_id=? ORDER BY id DESC", (c["id"],)).fetchall()
    conn.close()
    out = client_row(c)
    out["files"] = [dict(x) for x in files]
    out["score_history"] = [dict(x) for x in hist]
    return out


@route("PUT", "/api/clients/{id}")
def update_client(ctx: Ctx):
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.params["id"])
    b = ctx.body
    fields = ["company_name", "representative_name", "industry", "location",
              "business_description", "founded_date", "annual_sales",
              "employees_count", "capital", "assigned_user_id"]
    sets, vals = [], []
    for k in fields:
        if k in b:
            sets.append(f"{k}=?")
            vals.append(b[k])
    if "flags" in b:
        sets.append("flags=?")
        vals.append(json.dumps(b["flags"], ensure_ascii=False))
    if not sets:
        conn.close()
        raise ApiError(400, "更新項目がありません")
    vals += [db.now(), c["id"], ctx.firm_id]
    conn.execute(f"UPDATE clients SET {','.join(sets)},updated_at=? WHERE id=? AND accounting_firm_id=?", vals)
    conn.commit()
    conn.close()
    return {"updated": True}


@route("DELETE", "/api/clients/{id}")
def delete_client(ctx: Ctx):
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.params["id"])
    cid = c["id"]
    for tbl in ("chat_messages", "subsidy_diagnoses", "financial_scores",
                "financial_data", "uploaded_files", "reports"):
        conn.execute(f"DELETE FROM {tbl} WHERE client_id=?", (cid,))
    conn.execute("DELETE FROM clients WHERE id=? AND accounting_firm_id=?", (cid, ctx.firm_id))
    conn.commit()
    conn.close()
    return {"deleted": True}


@route("POST", "/api/files/upload")
def upload(ctx: Ctx):
    b = ctx.body
    conn = db.get_conn()
    c = own_client(conn, ctx, b.get("client_id"))
    fid = conn.execute(
        "INSERT INTO uploaded_files(accounting_firm_id,client_id,uploaded_by_user_id,file_name,file_type,file_url,status,uploaded_at)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (ctx.firm_id, c["id"], ctx.user["id"], b.get("file_name"), b.get("file_type"),
         b.get("file_url"), "extracted", db.now())).lastrowid
    conn.commit()
    conn.close()
    return {"file_id": fid, "status": "extracted", "extracted": svc.extract_financials(b)}
