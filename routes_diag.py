# -*- coding: utf-8 -*-
"""AI分析・チャット・レポート・利用量・決済のエンドポイント。"""
import json

import db
import diagnosis_engine as eng
import services as svc
from core import (route, Ctx, ApiError, iid, require_admin,
                  own_client, plan_of, client_row, years_in_business)


@route("POST", "/api/analysis/start")
def analysis_start(ctx: Ctx):
    b = ctx.body
    raw = b.get("financials") or {}
    if not isinstance(raw, dict):
        raise ApiError(400, "financials はオブジェクトで指定してください")
    conn = db.get_conn()
    c = own_client(conn, ctx, b.get("client_id"))
    cid = c["id"]
    plan = plan_of(conn, ctx.firm_id)
    if db.monthly_usage(conn, ctx.firm_id, "diagnosis") >= plan["diagnoses"]:
        conn.close()
        raise ApiError(403, f"今月の診断回数が上限({plan['diagnoses']}件)に達しています。追加診断をご購入ください")

    flags = json.loads(c["flags"] or "{}")
    flags.setdefault("small", (c["employees_count"] or 0) <= 20)
    ctx_score = {"has_growth": bool(flags.get("new_business") or flags.get("sales_channel")),
                 "years_in_business": years_in_business(c["founded_date"]),
                 "docs_ready": b.get("docs_ready", 75), "rep_credit": b.get("rep_credit", 70)}
    metrics = eng.calc_metrics(raw)
    score = eng.calc_bank_score(metrics, ctx_score)
    subsidies = eng.diagnose_subsidies(flags)
    issues = eng.build_issues(metrics)
    comment = eng.generate_comment(dict(c), metrics, score)

    conn.execute("INSERT INTO financial_data(client_id,period,raw,metrics,created_at) VALUES(?,?,?,?,?)",
                 (cid, b.get("period", db.month_prefix()), json.dumps(raw, ensure_ascii=False),
                  json.dumps(metrics, ensure_ascii=False), db.now()))
    s = score["summary"]
    sid = conn.execute(
        "INSERT INTO financial_scores(client_id,profitability_score,safety_score,repayment_score,"
        "cashflow_score,equity_score,growth_score,bank_score,total_score,rank,detail,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (cid, s["profitability"], s["safety"], s["repayment"], s["cashflow"], s["equity"],
         s["growth"], score["total_score"], score["total_score"], score["rank"],
         json.dumps(score["items"], ensure_ascii=False), db.now())).lastrowid
    for sub in subsidies:
        conn.execute("INSERT INTO subsidy_diagnoses(client_id,subsidy_name,suitability_score,suitability_label,reason,required_actions,created_at)"
                     " VALUES(?,?,?,?,?,?,?)",
                     (cid, sub["subsidy_name"], sub["suitability_score"], sub["suitability_label"],
                      sub["reason"], sub["required_actions"], db.now()))
    conn.execute("INSERT INTO usage_logs(accounting_firm_id,user_id,client_id,usage_type,count,created_at) VALUES(?,?,?,?,1,?)",
                 (ctx.firm_id, ctx.user["id"], cid, "diagnosis", db.now()))
    conn.commit()
    conn.close()
    return {"analysis_id": sid, "client_id": cid, "metrics": metrics, "score": score,
            "subsidies": subsidies, "issues": issues, "comment": comment}


@route("GET", "/api/analysis/{client_id}/result")
def analysis_result(ctx: Ctx):
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.params["client_id"])
    cid = c["id"]
    fd = conn.execute("SELECT metrics FROM financial_data WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    sc = conn.execute("SELECT * FROM financial_scores WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    subs = conn.execute("SELECT subsidy_name,suitability_score,suitability_label,reason,required_actions FROM subsidy_diagnoses WHERE client_id=? ORDER BY id DESC LIMIT 9", (cid,)).fetchall()
    subs = sorted([dict(x) for x in subs], key=lambda r: -r["suitability_score"])  # 最新バッチを適性スコア降順に
    conn.close()
    if not sc:
        raise ApiError(404, "診断結果がありません。先に分析を実行してください")
    metrics = json.loads(fd["metrics"]) if fd else {}
    comment = eng.generate_comment(dict(c), metrics, {"rank": sc["rank"], "total_score": sc["total_score"]})
    return {"client": client_row(c), "metrics": metrics, "issues": eng.build_issues(metrics),
            "score": {"total_score": sc["total_score"], "rank": sc["rank"],
                      "items": json.loads(sc["detail"] or "{}"),
                      "summary": {"profitability": sc["profitability_score"], "safety": sc["safety_score"],
                                  "repayment": sc["repayment_score"], "cashflow": sc["cashflow_score"],
                                  "equity": sc["equity_score"], "growth": sc["growth_score"]}},
            "subsidies": subs, "comment": comment}


def _chat_reply(q, c, metrics, sc):
    rank = sc["rank"] if sc else "—"
    total = sc["total_score"] if sc else "—"
    if "融資" in q:
        t = ("良好な水準で追加融資も前向きに検討できる可能性があります" if isinstance(total, int) and total >= 75
             else "標準的な水準です。改善余地を示せれば交渉しやすくなります" if isinstance(total, int) and total >= 60
             else "やや厳しい状況のため、まず改善計画の提示が前提になります")
        return f"現在の銀行評価は{rank}ランク（{total}点）です。{t}。融資可否は金融機関の判断によるため断定はできません。"
    if "評価" in q:
        return f"評価向上には、営業利益率({metrics.get('operating_margin')}%)・自己資本比率({metrics.get('equity_ratio')}%)の改善が効果的です。3ヶ月ごとに再診断し推移を銀行に示すと信用力アップにつながります。"
    if "補助金" in q or "助成" in q:
        return "適性が高いのは「小規模事業者持続化補助金」「IT導入補助金」等です。最終的な要件は公式公募要領と専門家確認が必要です。"
    if "説明" in q or "文" in q:
        return f"（顧問先説明用ドラフト）御社の今期財務は{rank}ランク・{total}点です。営業利益率{metrics.get('operating_margin')}%、自己資本比率{metrics.get('equity_ratio')}%。優先度の高い改善から着手しましょう。"
    return f"{c.get('company_name','')}の診断データ（評価{rank}・{total}点）に基づき回答します。「融資」「評価」「補助金」「説明文」等を含めるとより具体的にお答えできます。"


@route("POST", "/api/chat")
def chat(ctx: Ctx):
    q = (ctx.body.get("message") or "").strip()
    if not q:
        raise ApiError(400, "message は必須です")
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.body.get("client_id"))
    cid = c["id"]
    sc = conn.execute("SELECT total_score,rank FROM financial_scores WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    fd = conn.execute("SELECT metrics FROM financial_data WHERE client_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    reply = _chat_reply(q, dict(c), json.loads(fd["metrics"]) if fd else {}, sc)
    conn.execute("INSERT INTO chat_messages(client_id,role,content,created_at) VALUES(?,?,?,?)", (cid, "user", q, db.now()))
    conn.execute("INSERT INTO chat_messages(client_id,role,content,created_at) VALUES(?,?,?,?)", (cid, "assistant", reply, db.now()))
    conn.commit()
    conn.close()
    return {"reply": reply}


@route("GET", "/api/chat/history/{client_id}")
def chat_history(ctx: Ctx):
    conn = db.get_conn()
    c = own_client(conn, ctx, ctx.params["client_id"])
    rows = conn.execute("SELECT role,content,created_at FROM chat_messages WHERE client_id=? ORDER BY id", (c["id"],)).fetchall()
    conn.close()
    return {"messages": [dict(x) for x in rows]}


@route("POST", "/api/reports/generate")
def gen_report(ctx: Ctx):
    b = ctx.body
    rtype = b.get("report_type", "client")
    conn = db.get_conn()
    c = own_client(conn, ctx, b.get("client_id"))
    cid = c["id"]
    f = conn.execute("SELECT firm_name FROM accounting_firms WHERE id=?", (ctx.firm_id,)).fetchone()
    res = analysis_result(Ctx({}, {"client_id": cid}, ctx.user))  # 診断結果が無ければ404
    html = svc.build_report_html(dict(f), client_row(c), res["metrics"], res["score"],
                                 res["subsidies"], res["issues"], res["comment"], rtype)
    rid = conn.execute("INSERT INTO reports(client_id,report_type,report_title,body,created_by_user_id,created_at) VALUES(?,?,?,?,?,?)",
                       (cid, rtype, f"財務診断レポート_{c['company_name']}", html, ctx.user["id"], db.now())).lastrowid
    conn.execute("INSERT INTO usage_logs(accounting_firm_id,user_id,client_id,usage_type,count,created_at) VALUES(?,?,?,?,1,?)",
                 (ctx.firm_id, ctx.user["id"], cid, "report", db.now()))
    conn.commit()
    conn.close()
    return {"report_id": rid, "report_url": f"/api/reports/{rid}", "report_type": rtype}


@route("GET", "/api/reports/{id}")
def get_report(ctx: Ctx):
    rid = iid(ctx.params["id"])
    conn = db.get_conn()
    r = conn.execute("SELECT r.* FROM reports r JOIN clients c ON r.client_id=c.id "
                     "WHERE r.id=? AND c.accounting_firm_id=?", (rid, ctx.firm_id)).fetchone()
    conn.close()
    if not r:
        raise ApiError(404, "レポートが見つかりません")
    return {"_html": r["body"]}


@route("GET", "/api/usage/current")
def usage_current(ctx: Ctx):
    conn = db.get_conn()
    plan = plan_of(conn, ctx.firm_id)
    diag = db.monthly_usage(conn, ctx.firm_id, "diagnosis")
    rep = db.monthly_usage(conn, ctx.firm_id, "report")
    clients = conn.execute("SELECT COUNT(*) c FROM clients WHERE accounting_firm_id=?", (ctx.firm_id,)).fetchone()["c"]
    staff = conn.execute("SELECT COUNT(*) c FROM users WHERE accounting_firm_id=? AND status='active'", (ctx.firm_id,)).fetchone()["c"]
    conn.close()
    return {"plan": plan, "usage": {"diagnoses": diag, "reports": rep, "clients": clients, "staff": staff},
            "remaining": {"diagnoses": max(0, plan["diagnoses"] - diag), "clients": max(0, plan["clients"] - clients)}}


@route("POST", "/api/payments/checkout")
def checkout(ctx: Ctx):
    require_admin(ctx)
    plan_id = ctx.body.get("plan_id", "standard")
    plan = db.PLANS.get(plan_id, db.PLANS["standard"])
    return svc.create_checkout_session(ctx.firm_id, plan_id, plan["price"])


@route("POST", "/api/payments/webhook", auth=False)
def webhook(ctx: Ctx):
    # 本番では Stripe-Signature の検証が必須
    return svc.handle_webhook(ctx.body)
