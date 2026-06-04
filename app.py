# -*- coding: utf-8 -*-
"""
AI財務診断クラウド — バックエンドAPIサーバ（標準ライブラリのみで起動）。
  起動:  python3 app.py [port]   → http://localhost:8000
  シード: python3 seed.py
ルーティングは core.ROUTES に集約。各 routes_*.py が import 時に登録する。
本番ではこの handlers を FastAPI のルータへ移植可能（ロジックは流用）。
"""
import sys
import json
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import db
import security as sec
from core import ROUTES, Ctx, ApiError

# import により各エンドポイントを core.ROUTES へ登録
import routes_auth      # noqa: F401
import routes_clients   # noqa: F401
import routes_diag      # noqa: F401

db.init_db()


class Handler(BaseHTTPRequestHandler):
    server_version = "AIZaimuShindan/1.0"
    MAX_BODY = 2 * 1024 * 1024  # 2MB 上限（DoS対策）

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")

    def _send(self, status, payload, raw_html=False):
        if raw_html:
            body = (payload or "").encode("utf-8")
            ctype = "text/html; charset=utf-8"
        else:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            ctype = "application/json; charset=utf-8"
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def log_message(self, *a):
        pass

    def _dispatch(self, method):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/health"):
            return self._send(200, {"service": "AI財務診断クラウド API",
                                    "status": "ok", "endpoints": len(ROUTES)})
        # body
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        if length > self.MAX_BODY:
            return self._send(413, {"error": "リクエストボディが大きすぎます"})
        body = None
        if length:
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError):
                return self._send(400, {"error": "JSONの解析に失敗しました"})

        matched_path = False
        for m, rx, fn, auth in ROUTES:
            mt = rx.match(path)
            if not mt:
                continue
            matched_path = True
            if m != method:
                continue
            user = None
            if auth:
                hdr = self.headers.get("Authorization", "")
                token = hdr[7:] if hdr.startswith("Bearer ") else ""
                payload = sec.decode_token(token)
                if not payload:
                    return self._send(401, {"error": "認証が必要です（トークンが無効か期限切れです）"})
                user = {"id": int(payload["sub"]), "firm": payload["firm"],
                        "role": payload.get("role", "staff")}
            try:
                result = fn(Ctx(body, mt.groupdict(), user))
                if isinstance(result, dict) and "_html" in result:
                    return self._send(200, result["_html"], raw_html=True)
                return self._send(200, result)
            except ApiError as e:
                return self._send(e.status, {"error": e.message})
            except Exception:
                traceback.print_exc(file=sys.stderr)  # 詳細はサーバ側ログのみ
                return self._send(500, {"error": "内部エラーが発生しました"})
        if matched_path:
            return self._send(405, {"error": "許可されていないメソッドです"})
        return self._send(404, {"error": "エンドポイントが見つかりません"})


def main(port=8000):
    print(f"AI財務診断クラウド API → http://localhost:{port}  ({len(ROUTES)} endpoints, Ctrl+C で停止)")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    import os
    # Render/Railway等は環境変数 PORT を渡す。無ければ引数か8000。
    _port = os.environ.get("PORT") or (sys.argv[1] if len(sys.argv) > 1 else "8000")
    main(int(_port))
