# -*- coding: utf-8 -*-
"""
AI財務診断クラウド — 診断エンジン
財務指標計算・銀行評価スコア・補助金適性診断・AIコメント生成。
外部ライブラリ不要の純Python実装。
LLMコメントのみ本番で LLM_ADAPTER を実APIに差し替える。
"""
from __future__ import annotations


# ----------------------------------------------------------------------
# 1) 財務指標エンジン
# ----------------------------------------------------------------------
def _safe(n, d):
    try:
        if n is None or d is None or d == 0:
            return None
        return n / d
    except (TypeError, ZeroDivisionError):
        return None


def _pct(n, d, nd=1):
    r = _safe(n, d)
    return None if r is None else round(r * 100, nd)


def _num(v):
    """文字列やカンマ付き数値も安全に float 化。不可なら None。"""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def calc_metrics(f: dict) -> dict:
    """生の財務数値(f)から財務指標を算出。算出不可は None(N/A)。"""
    f = {k: _num(v) for k, v in (f or {}).items()}
    g = f.get
    sales = g("sales")
    interest_bearing = (g("short_term_debt") or 0) + (g("long_term_debt") or 0)
    monthly_sales = _safe(sales, 12)

    m = {
        "gross_margin": _pct(g("gross_profit"), sales),
        "operating_margin": _pct(g("operating_profit"), sales),
        "ordinary_margin": _pct(g("ordinary_profit"), sales),
        "net_margin": _pct(g("net_profit"), sales),
        "equity_ratio": _pct(g("net_assets"), g("total_assets")),
        "current_ratio": _pct(g("current_assets"), g("current_liabilities")),
        "quick_ratio": _pct(g("quick_assets"), g("current_liabilities")),
        "fixed_ratio": _pct(g("fixed_assets"), g("net_assets")),
        "debt_dependency": _pct(interest_bearing, g("total_assets")),
        "debt_repayment_years": _safe(
            interest_bearing, ((g("operating_profit") or 0) + (g("depreciation") or 0))),
        "interest_coverage": _safe(g("operating_profit"), g("interest_expense")),
        "labor_share": _pct(g("personnel_cost"), g("value_added")),
        "personnel_ratio": _pct(g("personnel_cost"), sales),
        "ad_ratio": _pct(g("ad_cost"), sales),
        "rent_ratio": _pct(g("rent"), sales),
        "cash_to_monthly_sales": _safe(g("cash"), monthly_sales),
        "debt_to_monthly_sales": _safe(interest_bearing, monthly_sales),
    }
    vr, fc = g("variable_cost_ratio"), g("fixed_cost")
    m["break_even_sales"] = round(fc / (1 - vr), 1) if (fc is not None and vr is not None and (1 - vr) > 0) else None
    for k in ("debt_repayment_years", "interest_coverage", "cash_to_monthly_sales", "debt_to_monthly_sales"):
        if m[k] is not None:
            m[k] = round(m[k], 2)
    return m


METRIC_LABELS = {
    "gross_margin": "売上総利益率(%)", "operating_margin": "営業利益率(%)",
    "ordinary_margin": "経常利益率(%)", "net_margin": "当期純利益率(%)",
    "equity_ratio": "自己資本比率(%)", "current_ratio": "流動比率(%)",
    "quick_ratio": "当座比率(%)", "fixed_ratio": "固定比率(%)",
    "debt_dependency": "借入依存度(%)", "debt_repayment_years": "債務償還年数(年)",
    "interest_coverage": "インタレストカバレッジ(倍)", "labor_share": "労働分配率(%)",
    "personnel_ratio": "人件費率(%)", "ad_ratio": "広告宣伝費率(%)",
    "rent_ratio": "家賃比率(%)", "cash_to_monthly_sales": "現預金月商倍率(ヶ月)",
    "debt_to_monthly_sales": "借入月商倍率(ヶ月)", "break_even_sales": "損益分岐点売上高",
}


# ----------------------------------------------------------------------
# 2) 銀行評価スコアエンジン
# ----------------------------------------------------------------------
SCORE_WEIGHTS = {
    "収益性": 14, "安全性": 14, "返済能力": 13, "資金繰り安定性": 11,
    "自己資本": 11, "借入バランス": 9, "事業継続性": 9,
    "代表者信用": 5, "資料整備状況": 6, "成長性": 8,
}
RANK_TABLE = [(85, "S"), (75, "A"), (60, "B"), (45, "C"), (0, "D")]


def _hi(v, t):
    if v is None:
        return 50
    for limit, score in t:
        if v >= limit:
            return score
    return t[-1][1]


def _lo(v, t):
    if v is None:
        return 50
    for limit, score in t:
        if v <= limit:
            return score
    return t[-1][1]


def calc_bank_score(metrics: dict, ctx: dict | None = None) -> dict:
    ctx = ctx or {}
    m = metrics
    item = {}
    item["収益性"] = _hi(m.get("operating_margin"), [(10, 100), (6, 85), (3, 65), (1, 45), (-999, 25)])
    item["安全性"] = _hi(m.get("current_ratio"), [(200, 100), (150, 85), (120, 65), (100, 45), (-999, 25)])
    item["返済能力"] = _lo(m.get("debt_repayment_years"), [(5, 100), (10, 80), (15, 60), (20, 40), (10 ** 9, 20)])
    item["資金繰り安定性"] = _hi(m.get("cash_to_monthly_sales"), [(3, 100), (1.5, 80), (1, 60), (0.5, 40), (-999, 20)])
    item["自己資本"] = _hi(m.get("equity_ratio"), [(50, 100), (35, 85), (20, 65), (10, 45), (-999, 20)])
    item["借入バランス"] = _lo(m.get("debt_to_monthly_sales"), [(3, 100), (6, 80), (9, 60), (12, 40), (10 ** 9, 20)])
    item["事業継続性"] = _hi(ctx.get("years_in_business", 10), [(20, 100), (10, 85), (5, 70), (3, 55), (-999, 40)])
    item["代表者信用"] = int(ctx.get("rep_credit", 70))
    item["資料整備状況"] = int(ctx.get("docs_ready", 75))
    base_growth = _hi(m.get("ordinary_margin"), [(8, 95), (4, 75), (2, 60), (0, 45), (-999, 30)])
    item["成長性"] = min(100, base_growth + (10 if ctx.get("has_growth") else 0))

    total = round(sum(item[k] * w for k, w in SCORE_WEIGHTS.items()) / sum(SCORE_WEIGHTS.values()))
    rank = next(r for limit, r in RANK_TABLE if total >= limit)
    summary = {
        "profitability": item["収益性"], "safety": item["安全性"],
        "repayment": item["返済能力"], "cashflow": item["資金繰り安定性"],
        "equity": item["自己資本"], "growth": item["成長性"],
    }
    return {"items": item, "summary": summary, "total_score": total, "rank": rank}


# ----------------------------------------------------------------------
# 3) 補助金・助成金 適性診断エンジン（ルールベース）
# ----------------------------------------------------------------------
SUBSIDY_RULES = [
    {"name": "小規模事業者持続化補助金", "want": ["sales_channel"], "small": True,
     "ok": "販路開拓予定があり、小規模事業者の要件に適合しやすい", "no": "販路開拓の予定が確認できない"},
    {"name": "IT導入補助金", "want": ["it_tool"],
     "ok": "ITツール導入予定があり対象になりやすい", "no": "ITツール導入予定が確認できない"},
    {"name": "ものづくり補助金", "want": ["capex", "new_business"],
     "ok": "設備投資・新事業の計画があり対象候補", "no": "革新的な設備投資・試作開発の計画が必要"},
    {"name": "省力化投資補助金", "want": ["capex"],
     "ok": "省力化に資する設備投資予定がある", "no": "省力化設備の導入予定が必要"},
    {"name": "新事業進出補助金", "want": ["new_business"],
     "ok": "新規事業の予定があり対象候補", "no": "新規事業・事業転換の計画が必要"},
    {"name": "事業承継・M&A補助金", "want": ["succession"],
     "ok": "事業承継・M&Aの予定があり対象になりやすい", "no": "承継・M&Aの予定が確認できない"},
    {"name": "業務改善助成金", "want": ["wage_increase"],
     "ok": "賃上げ予定があり、設備投資を伴えば対象になりやすい", "no": "事業場内最低賃金の引上げ予定が必要"},
    {"name": "キャリアアップ助成金", "want": ["hiring"],
     "ok": "採用・正社員転換の予定があり対象になりやすい", "no": "有期→正規転換などの取組予定が必要"},
    {"name": "人材開発支援助成金", "want": ["hiring"],
     "ok": "人材育成・研修の予定があり対象候補", "no": "計画的な訓練の実施予定が必要"},
]
_ACTION_MAP = {
    "capex": "設備投資計画の具体化", "hiring": "採用・人材育成計画の整理",
    "wage_increase": "賃上げ計画の策定", "new_business": "新規事業計画書の作成",
    "it_tool": "導入ITツールの選定", "sales_channel": "販路開拓計画の作成",
    "succession": "承継・M&A方針の整理",
}


def _missing_action(missing):
    return "申請要件をおおむね満たす。公募要領で最終確認" if not missing \
        else " / ".join(_ACTION_MAP.get(x, x) for x in missing)


def diagnose_subsidies(flags: dict) -> list:
    out = []
    for r in SUBSIDY_RULES:
        hits = sum(1 for w in r["want"] if flags.get(w))
        need = len(r["want"])
        if r.get("small") and not flags.get("small", True):
            label, score, reason, missing = "対象外の可能性あり", 20, "小規模事業者の従業員数要件を超える可能性", ["従業員数要件の確認"]
        elif hits == need:
            label, score, reason, missing = "適性高い", 90, r["ok"], []
        elif hits >= 1:
            label, score, reason = "条件次第", 60, r["ok"] + "（一部条件の確認が必要）"
            missing = [w for w in r["want"] if not flags.get(w)]
        else:
            label, score, reason, missing = "現時点では低い", 30, r["no"], list(r["want"])
        out.append({"subsidy_name": r["name"], "suitability_label": label,
                    "suitability_score": score, "reason": reason,
                    "required_actions": _missing_action(missing)})
    out.sort(key=lambda x: -x["suitability_score"])
    return out


# ----------------------------------------------------------------------
# 4) 財務課題の自動抽出 & AIコメント生成（LLM差し込み口）
# ----------------------------------------------------------------------
def build_issues(metrics: dict) -> list:
    issues = []
    if (metrics.get("equity_ratio") or 100) < 20:
        issues.append("自己資本比率が低く財務基盤が脆弱（増資・利益積み上げが課題）")
    if (metrics.get("operating_margin") or 100) < 3:
        issues.append("営業利益率が低く、固定費・原価の見直しが必要")
    if (metrics.get("debt_to_monthly_sales") or 0) > 6:
        issues.append("借入月商倍率が高く、借入負担が重い")
    if (metrics.get("debt_repayment_years") or 0) > 10:
        issues.append("債務償還年数が長く、返済計画の見直しが望ましい")
    if (metrics.get("current_ratio") or 200) < 120:
        issues.append("流動比率が低く、短期の資金繰りに注意が必要")
    if not issues:
        issues.append("大きな財務課題は見られないが、成長投資の機会を検討")
    return issues[:4]


# 本番では実LLMアダプタを設定（プロンプトはDB管理）。既定は None でテンプレ動作。
LLM_ADAPTER = None


def generate_comment(client: dict, metrics: dict, score: dict) -> str:
    if LLM_ADAPTER is not None:
        try:
            return LLM_ADAPTER(client, metrics, score)
        except Exception:
            pass
    rank, total = score["rank"], score["total_score"]
    tone = {
        "S": "財務は非常に良好で、銀行からの信用力も高い状態です。",
        "A": "財務は良好です。安定した経営基盤が評価されています。",
        "B": "財務は標準的な水準です。重点的に改善すれば評価向上が見込めます。",
        "C": "いくつか改善が必要な点があります。早めの対策で評価を引き上げられます。",
        "D": "財務基盤の立て直しが必要です。まず改善計画の提示が重要です。",
    }[rank]
    return (f"御社の現在の銀行評価は{rank}ランク（{total}点）です。{tone} "
            f"営業利益率は{metrics.get('operating_margin')}%、自己資本比率は{metrics.get('equity_ratio')}%です。"
            "次回面談では優先度の高い改善ポイントから着手することをおすすめします。"
            "なお本コメントはAIによる簡易分析であり、融資可否や補助金採択を保証するものではありません。")
