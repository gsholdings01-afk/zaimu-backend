# -*- coding: utf-8 -*-
"""サンプルデータ投入（事務所1 + 顧問先5 + 財務診断実行）。"""
import json
import db
import security as sec
import diagnosis_engine as eng

db.init_db()
conn = db.get_conn()

# 既存をクリア（デモ用）
for t in ["chat_messages", "subsidy_diagnoses", "financial_scores", "financial_data",
          "uploaded_files", "reports", "usage_logs", "clients", "subscriptions", "users", "accounting_firms"]:
    conn.execute(f"DELETE FROM {t}")
conn.commit()

# 事務所 + 管理者
firm_id = conn.execute(
    "INSERT INTO accounting_firms(firm_name,representative_name,contact_name,email,plan_id,created_at,updated_at)"
    " VALUES(?,?,?,?,?,?,?)",
    ("サンプル税理士事務所", "山田 太郎", "山田 太郎", "admin@sample-tax.jp", "standard", db.now(), db.now())).lastrowid
admin_id = conn.execute(
    "INSERT INTO users(accounting_firm_id,name,email,password_hash,role,status,created_at,updated_at)"
    " VALUES(?,?,?,?,?,?,?,?)",
    (firm_id, "山田 太郎", "admin@sample-tax.jp", sec.hash_password("password123"),
     "admin", "active", db.now(), db.now())).lastrowid
conn.execute("INSERT INTO subscriptions(accounting_firm_id,plan_id,status,created_at,updated_at) VALUES(?,?,?,?,?)",
             (firm_id, "standard", "active", db.now(), db.now()))

# 顧問先サンプル（raw財務数値・百万円単位）＋提案フラグ
SAMPLES = [
    {"company_name": "株式会社サンライズ製作所", "industry": "金属製品製造", "location": "大阪府",
     "annual_sales": 480, "employees_count": 38, "founded_date": "2008-04",
     "flags": {"capex": True, "it_tool": True, "sales_channel": True, "wage_increase": True},
     "fin": {"sales": 480, "gross_profit": 115, "operating_profit": 15, "ordinary_profit": 11.5,
             "net_profit": 7, "total_assets": 360, "current_assets": 180, "quick_assets": 120,
             "fixed_assets": 180, "current_liabilities": 153, "net_assets": 66.6,
             "short_term_debt": 70, "long_term_debt": 90, "depreciation": 18,
             "personnel_cost": 120, "ad_cost": 6, "rent": 14, "interest_expense": 3.2,
             "cash": 40, "value_added": 230}},
    {"company_name": "グリーンフーズ株式会社", "industry": "食品卸売", "location": "東京都",
     "annual_sales": 1240, "employees_count": 62, "founded_date": "1998-07",
     "flags": {"hiring": True, "sales_channel": True},
     "fin": {"sales": 1240, "gross_profit": 229, "operating_profit": 60, "ordinary_profit": 56,
             "net_profit": 38, "total_assets": 520, "current_assets": 330, "quick_assets": 250,
             "fixed_assets": 190, "current_liabilities": 200, "net_assets": 198,
             "short_term_debt": 40, "long_term_debt": 62, "depreciation": 14,
             "personnel_cost": 150, "ad_cost": 30, "rent": 22, "interest_expense": 2.0,
             "cash": 150, "value_added": 360}},
    {"company_name": "みらいケアサービス合同会社", "industry": "介護・福祉", "location": "福岡県",
     "annual_sales": 320, "employees_count": 45, "founded_date": "2015-10",
     "flags": {"hiring": True, "wage_increase": True},
     "fin": {"sales": 320, "gross_profit": 134, "operating_profit": 16.6, "ordinary_profit": 15.7,
             "net_profit": 10, "total_assets": 180, "current_assets": 95, "quick_assets": 70,
             "fixed_assets": 85, "current_liabilities": 68, "net_assets": 50.4,
             "short_term_debt": 20, "long_term_debt": 60, "depreciation": 8,
             "personnel_cost": 175, "ad_cost": 3, "rent": 16, "interest_expense": 1.4,
             "cash": 30, "value_added": 210}},
    {"company_name": "テックウェーブ株式会社", "industry": "ソフトウェア開発", "location": "東京都",
     "annual_sales": 680, "employees_count": 34, "founded_date": "2012-01",
     "flags": {"it_tool": True, "hiring": True, "new_business": True, "capex": True},
     "fin": {"sales": 680, "gross_profit": 422, "operating_profit": 97, "ordinary_profit": 94,
             "net_profit": 64, "total_assets": 400, "current_assets": 300, "quick_assets": 270,
             "fixed_assets": 100, "current_liabilities": 130, "net_assets": 220,
             "short_term_debt": 5, "long_term_debt": 10, "depreciation": 9,
             "personnel_cost": 230, "ad_cost": 20, "rent": 24, "interest_expense": 0.4,
             "cash": 180, "value_added": 470}},
    {"company_name": "さくら建設工業株式会社", "industry": "総合建設", "location": "愛知県",
     "annual_sales": 920, "employees_count": 55, "founded_date": "2005-06",
     "flags": {"capex": True},
     "fin": {"sales": 920, "gross_profit": 138, "operating_profit": 11, "ordinary_profit": 5.5,
             "net_profit": 2, "total_assets": 700, "current_assets": 360, "quick_assets": 240,
             "fixed_assets": 340, "current_liabilities": 353, "net_assets": 63,
             "short_term_debt": 180, "long_term_debt": 240, "depreciation": 20,
             "personnel_cost": 160, "ad_cost": 4, "rent": 12, "interest_expense": 6.5,
             "cash": 60, "value_added": 300}},
]

for sp in SAMPLES:
    flags = dict(sp["flags"]); flags["small"] = sp["employees_count"] <= 20
    cid = conn.execute(
        "INSERT INTO clients(accounting_firm_id,assigned_user_id,company_name,industry,location,"
        "annual_sales,employees_count,founded_date,flags,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (firm_id, admin_id, sp["company_name"], sp["industry"], sp["location"],
         sp["annual_sales"], sp["employees_count"], sp["founded_date"],
         json.dumps(flags, ensure_ascii=False), db.now(), db.now())).lastrowid

    raw = sp["fin"]
    metrics = eng.calc_metrics(raw)
    yrs = 2026 - int(sp["founded_date"][:4])
    score = eng.calc_bank_score(metrics, {"has_growth": bool(flags.get("new_business") or flags.get("sales_channel")),
                                          "years_in_business": yrs})
    subs = eng.diagnose_subsidies(flags)
    conn.execute("INSERT INTO financial_data(client_id,period,raw,metrics,created_at) VALUES(?,?,?,?,?)",
                 (cid, "2025", json.dumps(raw, ensure_ascii=False), json.dumps(metrics, ensure_ascii=False), db.now()))
    s = score["summary"]
    conn.execute("INSERT INTO financial_scores(client_id,profitability_score,safety_score,repayment_score,"
                 "cashflow_score,equity_score,growth_score,bank_score,total_score,rank,detail,created_at)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (cid, s["profitability"], s["safety"], s["repayment"], s["cashflow"], s["equity"],
                  s["growth"], score["total_score"], score["total_score"], score["rank"],
                  json.dumps(score["items"], ensure_ascii=False), db.now()))
    for sub in subs:
        conn.execute("INSERT INTO subsidy_diagnoses(client_id,subsidy_name,suitability_score,suitability_label,reason,required_actions,created_at)"
                     " VALUES(?,?,?,?,?,?,?)",
                     (cid, sub["subsidy_name"], sub["suitability_score"], sub["suitability_label"], sub["reason"], sub["required_actions"], db.now()))
    conn.execute("INSERT INTO usage_logs(accounting_firm_id,user_id,client_id,usage_type,count,created_at) VALUES(?,?,?,?,1,?)",
                 (firm_id, admin_id, cid, "diagnosis", db.now()))
    print(f"  {sp['company_name']:<24} 評価 {score['rank']} / {score['total_score']}点")

conn.commit()
conn.close()
print("\nシード完了：ログイン  admin@sample-tax.jp / password123")
