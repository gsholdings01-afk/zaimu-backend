# -*- coding: utf-8 -*-
"""APIスモークテスト（起動中サーバに対しHTTPで主要フローを検証）。"""
import json
import urllib.request as u

BASE = "http://localhost:8000"


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = u.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with u.urlopen(req) as r:
            ct = r.headers.get("Content-Type", "")
            raw = r.read().decode()
            return r.status, (json.loads(raw) if "json" in ct else raw)
    except u.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


ok = 0
fail = 0
def check(name, cond):
    global ok, fail
    print(("  ✓ " if cond else "  ✗ ") + name)
    ok += cond; fail += (not cond)


print("=== 認証 ===")
s, r = call("POST", "/api/auth/login", {"email": "admin@sample-tax.jp", "password": "password123"})
check(f"ログイン (status {s})", s == 200 and "token" in r)
token = r.get("token")
s, r = call("POST", "/api/auth/login", {"email": "admin@sample-tax.jp", "password": "wrong"})
check(f"誤パスワードを拒否 (status {s})", s == 401)
s, r = call("GET", "/api/clients", token=None)
check(f"未認証アクセスを拒否 (status {s})", s == 401)

print("=== 顧問先 ===")
s, r = call("GET", "/api/clients", token=token)
check(f"顧問先一覧 {len(r.get('clients',[]))}社", s == 200 and len(r["clients"]) == 5)
cid = r["clients"][0]["id"]
s, r = call("GET", f"/api/clients/{cid}", token=token)
check("顧問先詳細にスコア履歴", s == 200 and "score_history" in r)

print("=== AI分析 (新規顧問先で実行) ===")
s, r = call("POST", "/api/clients", {"company_name": "テスト商事", "industry": "卸売",
            "employees_count": 15, "flags": {"it_tool": True, "sales_channel": True}}, token=token)
check("顧問先作成", s == 200)
ncid = r["id"]
fin = {"sales": 200, "gross_profit": 60, "operating_profit": 12, "ordinary_profit": 10,
       "net_profit": 6, "total_assets": 150, "current_assets": 90, "current_liabilities": 50,
       "net_assets": 60, "short_term_debt": 20, "long_term_debt": 30, "depreciation": 6,
       "cash": 40, "interest_expense": 1, "personnel_cost": 40, "value_added": 110}
s, r = call("POST", "/api/analysis/start", {"client_id": ncid, "financials": fin}, token=token)
check(f"診断実行 → {r.get('score',{}).get('rank')}ランク/{r.get('score',{}).get('total_score')}点",
      s == 200 and r["score"]["rank"] in "SABCD")
check("財務指標を算出", r["metrics"]["operating_margin"] == 6.0)
check("補助金診断を出力", len(r["subsidies"]) == 9 and r["subsidies"][0]["suitability_label"] in ["適性高い", "条件次第"])
s, r = call("GET", f"/api/analysis/{ncid}/result", token=token)
check("診断結果の再取得", s == 200 and "comment" in r)

print("=== AIチャット ===")
s, r = call("POST", "/api/chat", {"client_id": ncid, "message": "融資は受けられそう？"}, token=token)
check("融資の質問に応答", s == 200 and "ランク" in r["reply"])

print("=== レポート ===")
s, r = call("POST", "/api/reports/generate", {"client_id": ncid, "report_type": "client"}, token=token)
check("レポート生成", s == 200 and "report_id" in r)
rid = r["report_id"]
s, r = call("GET", f"/api/reports/{rid}", token=token)
check("レポートHTML取得", s == 200 and "財務診断レポート" in str(r))

print("=== 利用量・決済 ===")
s, r = call("GET", "/api/usage/current", token=token)
check(f"利用量 (診断 {r.get('usage',{}).get('diagnoses')}件)", s == 200 and "remaining" in r)
s, r = call("POST", "/api/payments/checkout", {"plan_id": "pro"}, token=token)
check("Stripeチェックアウト生成", s == 200 and r.get("checkout_url", "").startswith("https://checkout.stripe.com"))

print(f"\n結果: {ok} 件成功 / {fail} 件失敗")
exit(1 if fail else 0)
