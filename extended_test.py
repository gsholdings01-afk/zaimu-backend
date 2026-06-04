# -*- coding: utf-8 -*-
"""徹底的な敵対的テスト：セキュリティ・テナント分離・上限・エッジケース・エンジン数式。"""
import json
import urllib.request as u

BASE = "http://localhost:8000"
ok = fail = 0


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
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def check(name, cond, extra=""):
    global ok, fail
    print(("  ✓ " if cond else "  ✗ FAIL: ") + name + (f"  [{extra}]" if (extra and not cond) else ""))
    ok += bool(cond)
    fail += (not cond)


def reg(firm, email, plan="standard", pw="password123"):
    s, r = call("POST", "/api/auth/register",
                {"firm_name": firm, "email": email, "password": pw, "plan_id": plan, "contact_name": "管理者"})
    return r.get("token"), r, s


# ====================================================================
print("=== 0) エンジン数式 単体検証（直接importして数値の正しさを確認）===")
import diagnosis_engine as eng
fin = {"sales": 1000, "gross_profit": 300, "operating_profit": 100, "ordinary_profit": 90,
       "net_profit": 60, "total_assets": 500, "net_assets": 200, "current_assets": 300,
       "current_liabilities": 150, "short_term_debt": 50, "long_term_debt": 50,
       "depreciation": 50, "cash": 100, "interest_expense": 5}
m = eng.calc_metrics(fin)
check("売上総利益率 300/1000=30.0%", m["gross_margin"] == 30.0, m["gross_margin"])
check("営業利益率 100/1000=10.0%", m["operating_margin"] == 10.0, m["operating_margin"])
check("自己資本比率 200/500=40.0%", m["equity_ratio"] == 40.0, m["equity_ratio"])
check("流動比率 300/150=200.0%", m["current_ratio"] == 200.0, m["current_ratio"])
check("債務償還年数 100/(100+50)=0.67年", m["debt_repayment_years"] == 0.67, m["debt_repayment_years"])
check("現預金月商倍率 100/(1000/12)=1.2", m["cash_to_monthly_sales"] == 1.2, m["cash_to_monthly_sales"])
check("インタレストカバレッジ 100/5=20.0", m["interest_coverage"] == 20.0, m["interest_coverage"])
# ゼロ除算・欠損
m0 = eng.calc_metrics({})
check("空データでも例外なし & N/A(None)", m0["operating_margin"] is None, m0["operating_margin"])
mz = eng.calc_metrics({"sales": 0, "operating_profit": 10})
check("売上0でゼロ除算回避(None)", mz["operating_margin"] is None, mz["operating_margin"])
# スコアの決定性・範囲
sc = eng.calc_bank_score(m, {"years_in_business": 15})
check("総合スコアが0-100の範囲", 0 <= sc["total_score"] <= 100, sc["total_score"])
check("ランクはS/A/B/C/Dのいずれか", sc["rank"] in "SABCD", sc["rank"])
check("同入力で決定的（再現性）", eng.calc_bank_score(m, {"years_in_business": 15})["total_score"] == sc["total_score"])
sc_empty = eng.calc_bank_score(m0, {})
check("空指標でもスコア算出（例外なし）", 0 <= sc_empty["total_score"] <= 100, sc_empty["total_score"])
# 補助金：フラグ無し→全て低い/対象外、フラグ有り→高い
sub_none = eng.diagnose_subsidies({"small": True})
check("フラグ無しで適性高いが出ない", all(s["suitability_label"] != "適性高い" for s in sub_none))
sub_it = eng.diagnose_subsidies({"it_tool": True, "small": True})
check("IT予定ありでIT導入補助金が適性高い",
      any(s["subsidy_name"] == "IT導入補助金" and s["suitability_label"] == "適性高い" for s in sub_it))

# ====================================================================
print("=== 1) 認証・トークン安全性 ===")
tokA, rA, sA = reg("テスト事務所A", "a@firmA.jp")
check("事務所A登録", sA == 200 and tokA)
check("未認証は401", call("GET", "/api/clients")[0] == 401)
check("不正トークンは401", call("GET", "/api/clients", token="garbage.token.xyz")[0] == 401)
check("改ざんトークンは401", call("GET", "/api/clients", token=tokA[:-3] + "AAA")[0] == 401)
check("短いパスワードは拒否(400)", reg("x", "short@x.jp", pw="123")[2] == 400)
check("不正メール形式は拒否(400)", call("POST", "/api/auth/register",
      {"firm_name": "x", "email": "noat", "password": "password123"})[0] == 400)
check("必須項目欠落は400", call("POST", "/api/auth/register", {"firm_name": "x"})[0] == 400)
check("重複メールは409", reg("dup", "a@firmA.jp")[2] == 409)
check("SQLi風メールでも落ちず401", call("POST", "/api/auth/login",
      {"email": "' OR '1'='1", "password": "x"})[0] == 401)

# ====================================================================
print("=== 2) テナント分離（最重要）===")
tokB, rB, sB = reg("テスト事務所B", "b@firmB.jp")
s, r = call("POST", "/api/clients", {"company_name": "A社の顧問先", "employees_count": 10}, token=tokA)
acid = r["id"]
check("Aが顧問先作成", s == 200)
s, r = call("GET", f"/api/clients/{acid}", token=tokB)
check("BはAの顧問先を見られない(404)", s == 404, f"status={s}")
s, r = call("PUT", f"/api/clients/{acid}", {"company_name": "乗っ取り"}, token=tokB)
check("BはAの顧問先を更新できない(404)", s == 404, f"status={s}")
s, r = call("DELETE", f"/api/clients/{acid}", token=tokB)
check("BはAの顧問先を削除できない(404)", s == 404, f"status={s}")

# ====================================================================
print("=== 3) 入力検証・ルーティング ===")
check("非数値IDは400", call("GET", "/api/clients/abc", token=tokA)[0] == 400)
check("未知エンドポイントは404", call("GET", "/api/nope", token=tokA)[0] == 404)
check("既存パスに不正メソッドは405", call("DELETE", "/api/auth/login", {}, token=tokA)[0] == 405)
check("financialsが非dictなら400", call("POST", "/api/analysis/start",
      {"client_id": acid, "financials": "bad"}, token=tokA)[0] == 400)

# ====================================================================
print("=== 4) AI分析エッジケース ===")
s, r = call("POST", "/api/analysis/start", {"client_id": acid, "financials": {}}, token=tokA)
check("空財務でも診断成功(例外なし)", s == 200 and r["score"]["rank"] in "SABCD", f"status={s}")
s, r = call("POST", "/api/analysis/start",
            {"client_id": acid, "financials": {"sales": "100", "operating_profit": "10"}}, token=tokA)
check("数値が文字列でも落ちない", s == 200, f"status={s}")
s, r = call("POST", "/api/chat", {"client_id": acid, "message": "融資は？"}, token=tokA)
check("分析後のチャット応答", s == 200 and "ランク" in r.get("reply", ""))

# 分析前のクライアントでレポート → 404
s, r = call("POST", "/api/clients", {"company_name": "未分析社", "employees_count": 5}, token=tokA)
ncid = r["id"]
check("分析前レポートは404", call("POST", "/api/reports/generate", {"client_id": ncid}, token=tokA)[0] == 404)
check("分析前チャットも落ちない(200)", call("POST", "/api/chat",
      {"client_id": ncid, "message": "こんにちは"}, token=tokA)[0] == 200)

# ====================================================================
print("=== 5) 権限（ロール）===")
# Aにstaffを追加 → staffトークンで管理操作を拒否
s, r = call("POST", "/api/users", {"name": "職員", "email": "staff@firmA.jp",
            "password": "password123", "role": "staff"}, token=tokA)
check("管理者は職員を作成可", s == 200, f"status={s}")
s, r = call("POST", "/api/auth/login", {"email": "staff@firmA.jp", "password": "password123"})
stok = r.get("token")
check("staffはユーザー作成不可(403)", call("POST", "/api/users",
      {"name": "x", "email": "y@firmA.jp", "password": "password123"}, token=stok)[0] == 403)
check("staffは決済不可(403)", call("POST", "/api/payments/checkout", {"plan_id": "pro"}, token=stok)[0] == 403)
check("staffは事務所更新不可(403)", call("PUT", f"/api/firms/{rA['firm_id']}",
      {"firm_name": "x"}, token=stok)[0] == 403)
check("最後の管理者は削除不可(400)", call("DELETE", f"/api/users/{rA['user_id']}", token=tokA)[0] == 400)

# ====================================================================
print("=== 6) プラン上限 ===")
tokL, rL, _ = reg("ライト事務所", "light@firmL.jp", plan="light")  # clients=10, diagnoses=10, staff=1
# 職員上限（light=1, 既に管理者1名）→ 追加で403
check("ライトは職員追加で上限403", call("POST", "/api/users",
      {"name": "x", "email": "ls@firmL.jp", "password": "password123"}, token=tokL)[0] == 403)
# 顧問先上限（10社）
limit_hit = None
for i in range(11):
    s, r = call("POST", "/api/clients", {"company_name": f"C{i}", "employees_count": 3}, token=tokL)
    if s == 403:
        limit_hit = i
        break
check("顧問先は10社で上限403", limit_hit == 10, f"hit at {limit_hit}")
# 診断回数上限（10件）: 1社で11回
lcid = call("GET", "/api/clients", token=tokL)[1]["clients"][0]["id"]
dlimit = None
for i in range(11):
    s, r = call("POST", "/api/analysis/start", {"client_id": lcid, "financials": {"sales": 100, "operating_profit": 5}}, token=tokL)
    if s == 403:
        dlimit = i
        break
check("診断は10件で上限403", dlimit == 10, f"hit at {dlimit}")

# ====================================================================
print("=== 7) レポートのテナント分離 ===")
call("POST", "/api/analysis/start", {"client_id": acid, "financials": {"sales": 500, "operating_profit": 30, "net_assets": 100, "total_assets": 300}}, token=tokA)
s, r = call("POST", "/api/reports/generate", {"client_id": acid}, token=tokA)
rid = r["report_id"]
check("Aがレポート生成", s == 200)
check("BはAのレポートを取得不可(404)", call("GET", f"/api/reports/{rid}", token=tokB)[0] == 404)
check("Aは自分のレポート取得可", "財務診断レポート" in str(call("GET", f"/api/reports/{rid}", token=tokA)[1]))

# ====================================================================
print("=== 8) 顧問先 更新・削除 ===")
s, r = call("PUT", f"/api/clients/{acid}", {"annual_sales": 999}, token=tokA)
check("顧問先更新", s == 200)
check("更新が反映", call("GET", f"/api/clients/{acid}", token=tokA)[1]["annual_sales"] == 999)
check("顧問先削除", call("DELETE", f"/api/clients/{acid}", token=tokA)[0] == 200)
check("削除後は404", call("GET", f"/api/clients/{acid}", token=tokA)[0] == 404)

print(f"\n=========== 結果: {ok} 件成功 / {fail} 件失敗 ===========")
exit(1 if fail else 0)
