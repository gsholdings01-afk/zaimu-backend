# -*- coding: utf-8 -*-
"""
外部連携サービスの差し込み口（OCR / LLM / Stripe / PDF）。
この環境では実APIに接続できないため、本番接続点を明示したスタブ実装。
本番では各 TODO を実SDK呼び出しに置き換える。
"""
import os
import json
import uuid


# ----------------------------------------------------------------------
# OCR / 帳票抽出（決算書PDF・試算表Excel → 財務数値dict）
# ----------------------------------------------------------------------
def extract_financials(file_meta: dict) -> dict:
    """
    本番: OCR(Vision/Document AI 等)+LLM構造化で決算書から数値抽出。
    ここではアップロード時に渡された raw 数値をそのまま返す（手入力/デモ用）。
    """
    # TODO(本番): file_url を取得 → OCR → LLMで勘定科目を構造化 → dict 化
    return file_meta.get("raw") or {}


# ----------------------------------------------------------------------
# Stripe（サブスク・従量課金）スタブ
# ----------------------------------------------------------------------
STRIPE_SECRET = os.environ.get("STRIPE_SECRET_KEY", "")


def create_checkout_session(firm_id: int, plan_id: str, price: int) -> dict:
    """
    本番: stripe.checkout.Session.create(...) を呼び、URL を返す。
    """
    if STRIPE_SECRET:
        # TODO(本番):
        # import stripe; stripe.api_key = STRIPE_SECRET
        # session = stripe.checkout.Session.create(mode="subscription", ...)
        # return {"checkout_url": session.url, "session_id": session.id}
        pass
    sid = "cs_test_" + uuid.uuid4().hex[:18]
    return {
        "checkout_url": f"https://checkout.stripe.com/c/pay/{sid}",
        "session_id": sid,
        "plan_id": plan_id,
        "amount": price,
        "mode": "stub",  # 本番キー設定時は実URLになる
    }


def handle_webhook(event: dict) -> dict:
    """
    本番: 署名検証(stripe.Webhook.construct_event)後、
    checkout.session.completed / invoice.paid 等でsubscriptions更新。
    """
    etype = event.get("type", "unknown")
    return {"received": True, "type": etype}


# ----------------------------------------------------------------------
# PDFレポート（本番は HTML→PDF レンダラ。ここでは印刷可能なHTMLを返す）
# ----------------------------------------------------------------------
def build_report_html(firm: dict, client: dict, metrics: dict,
                      score: dict, subsidies: list, issues: list,
                      comment: str, report_type: str = "client") -> str:
    rank = score["rank"]
    rows = "".join(
        f"<tr><td>{k}</td><td style='text-align:right'>{v}</td></tr>"
        for k, v in [
            ("売上総利益率(%)", metrics.get("gross_margin")),
            ("営業利益率(%)", metrics.get("operating_margin")),
            ("経常利益率(%)", metrics.get("ordinary_margin")),
            ("自己資本比率(%)", metrics.get("equity_ratio")),
            ("流動比率(%)", metrics.get("current_ratio")),
            ("債務償還年数(年)", metrics.get("debt_repayment_years")),
        ])
    subs = "".join(
        f"<li>{s['subsidy_name']} … <b>{s['suitability_label']}</b>（{s['reason']}）</li>"
        for s in subsidies[:5])
    iss = "".join(f"<li>{x}</li>" for x in issues)
    return f"""<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8">
<style>body{{font-family:'Yu Gothic',sans-serif;color:#1c2733;margin:40px}}
h1{{color:#1f3a5f;border-bottom:3px solid #2e6da4;padding-bottom:8px}}
h2{{color:#2e6da4;font-size:15px;border-left:4px solid #2e6da4;padding-left:8px;margin-top:22px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}td{{border:1px solid #ddd;padding:6px 10px}}
.rank{{display:inline-block;background:#2e6da4;color:#fff;padding:4px 12px;border-radius:6px;font-weight:bold}}
.note{{font-size:11px;color:#8a5a00;background:#fff6e8;border:1px solid #f0dcb4;padding:8px;border-radius:6px;margin-top:16px}}</style></head>
<body><div style="text-align:right;font-size:12px;color:#666">{firm.get('firm_name','')}</div>
<h1>財務診断レポート — {client.get('company_name','')} 様</h1>
<p>診断種別: {report_type} ／ 業種: {client.get('industry','')} ／ 年商: {client.get('annual_sales','')}百万円</p>
<h2>銀行評価スコア</h2><p><span class="rank">{rank}ランク</span> &nbsp; <b style="font-size:20px">{score['total_score']} / 100点</b></p>
<h2>主要財務指標</h2><table>{rows}</table>
<h2>財務課題</h2><ul>{iss}</ul>
<h2>補助金・助成金 適性</h2><ul>{subs}</ul>
<h2>税理士からのコメント</h2><p>{comment}</p>
<div class="note">本レポートはAIによる簡易分析であり、税務・会計・融資・補助金採択を保証するものではありません。最終判断は専門家・各公式情報に基づいて行ってください。</div>
</body></html>"""
