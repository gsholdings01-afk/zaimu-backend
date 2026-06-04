# AI財務診断クラウド — バックエンドAPI（本番化対応版 v1.1）

税理士事務所向け AI財務診断SaaS のバックエンド。**実際に起動して動きます。**
財務指標計算・銀行評価スコア・補助金適性診断は実アルゴリズムで実装。
LLM / OCR / Stripe は本番接続点を明示したアダプタ構成（差し替えるだけで本番化）。

## 特徴
- **ゼロ依存に近い**：Python標準ライブラリ + `PyJWT` + `bcrypt` のみ。
- **マルチテナント**：全データを `accounting_firm_id` で行レベル分離。範囲外は404。
- **認証**：bcryptハッシュ + JWT（72バイト超過も安全処理）。
- **課金制御**：プラン上限（顧問先数・月間診断回数・職員数）を実装。超過は403。
- **堅牢性**：ゼロ除算・欠損・文字列数値・巨大ボディ・不正IDを全てハンドリング。

## 起動
```bash
pip install PyJWT bcrypt        # 多くの環境で導入済み
python3 seed.py                 # サンプル投入（事務所1+顧問先5）
python3 app.py 8000             # http://localhost:8000
python3 smoke_test.py           # 基本15項目（別ターミナル）
python3 extended_test.py        # 敵対的52項目（別ターミナル）
```
ログイン: `admin@sample-tax.jp` / `password123`
> ネットワークドライブ等で sqlite が動かない場合: `DB_PATH=/tmp/data.db python3 app.py`

## ファイル構成（機能分割）
| ファイル | 役割 |
|---|---|
| `app.py` | HTTPサーバ + ディスパッチ（CORS/認証/エラー処理） |
| `core.py` | ルーティング基盤 + 共通ヘルパー（テナント検証・ID検証） |
| `routes_auth.py` | 認証・事務所・職員アカウント |
| `routes_clients.py` | 顧問先CRUD・資料アップロード |
| `routes_diag.py` | AI分析・チャット・レポート・利用量・決済 |
| `diagnosis_engine.py` | 財務指標・銀行評価・補助金診断・AIコメント（中核ロジック） |
| `db.py` | DBスキーマ（10テーブル）+ プラン定義 |
| `security.py` | bcrypt + JWT |
| `services.py` | OCR / LLM / Stripe / PDF の差し込み口 |
| `seed.py` / `smoke_test.py` / `extended_test.py` | データ投入・テスト |

## API（22エンドポイント）
認証 `register/login/me` ／ 事務所 `GET,PUT /firms/{id}` ／ 職員 `POST,GET,DELETE /users`
／ 顧問先 `POST,GET,PUT,DELETE /clients` ／ 資料 `/files/upload`
／ 分析 `/analysis/start`,`/analysis/{id}/result` ／ チャット `/chat`,`/chat/history/{id}`
／ レポート `/reports/generate`,`/reports/{id}` ／ 利用量 `/usage/current`
／ 決済 `/payments/checkout`,`/payments/webhook`

## 本番化のための差し替え点
1. **LLM**: `diagnosis_engine.LLM_ADAPTER` に実LLM呼び出しを設定（プロンプトはDB管理）。
2. **OCR**: `services.extract_financials()` を Document AI/Vision + LLM構造化に。
3. **Stripe**: `services.create_checkout_session()`/`handle_webhook()` を実SDK + 署名検証に。
4. **DB**: SQLは標準的。PostgreSQL へ接続を変更して移行（IDは int 化済みで型安全）。
5. **非同期化**: `/api/analysis/start` をジョブキュー（Celery等）へ。
6. **Web框架**: 必要なら FastAPI へ移植（各ハンドラのロジックを流用）。
7. **本番必須**: `JWT_SECRET` を環境変数で上書き、HTTPS終端、CORSオリジン制限、レート制限。

## 免責
本システムの診断はAIによる簡易分析であり、税務・会計・融資・補助金採択を保証しません。
