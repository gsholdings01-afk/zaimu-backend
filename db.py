# -*- coding: utf-8 -*-
"""データベース層（sqlite3・標準ライブラリのみ）。仕様書§21の10テーブル。"""
import sqlite3
import os
import datetime

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "data.db"))


def now():
    return datetime.datetime.utcnow().isoformat(timespec="seconds")


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS accounting_firms (
  id INTEGER PRIMARY KEY AUTOINCREMENT, firm_name TEXT NOT NULL,
  representative_name TEXT, contact_name TEXT,
  email TEXT UNIQUE NOT NULL, phone TEXT, address TEXT,
  tax_accountant_number TEXT, website_url TEXT,
  plan_id TEXT DEFAULT 'standard', created_at TEXT, updated_at TEXT );
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, accounting_firm_id INTEGER NOT NULL,
  name TEXT, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
  role TEXT DEFAULT 'staff', status TEXT DEFAULT 'active',
  created_at TEXT, updated_at TEXT,
  FOREIGN KEY(accounting_firm_id) REFERENCES accounting_firms(id) );
CREATE TABLE IF NOT EXISTS clients (
  id INTEGER PRIMARY KEY AUTOINCREMENT, accounting_firm_id INTEGER NOT NULL,
  assigned_user_id INTEGER, company_name TEXT NOT NULL, representative_name TEXT,
  industry TEXT, location TEXT, business_description TEXT,
  founded_date TEXT, annual_sales REAL, employees_count INTEGER, capital REAL,
  flags TEXT, created_at TEXT, updated_at TEXT,
  FOREIGN KEY(accounting_firm_id) REFERENCES accounting_firms(id) );
CREATE TABLE IF NOT EXISTS uploaded_files (
  id INTEGER PRIMARY KEY AUTOINCREMENT, accounting_firm_id INTEGER NOT NULL,
  client_id INTEGER NOT NULL, uploaded_by_user_id INTEGER,
  file_name TEXT, file_type TEXT, file_url TEXT,
  status TEXT DEFAULT 'uploaded', uploaded_at TEXT );
CREATE TABLE IF NOT EXISTS financial_data (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER NOT NULL, period TEXT,
  raw TEXT, metrics TEXT, created_at TEXT );
CREATE TABLE IF NOT EXISTS financial_scores (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER NOT NULL,
  profitability_score INTEGER, safety_score INTEGER, repayment_score INTEGER,
  cashflow_score INTEGER, equity_score INTEGER, growth_score INTEGER,
  bank_score INTEGER, total_score INTEGER, rank TEXT, detail TEXT, created_at TEXT );
CREATE TABLE IF NOT EXISTS subsidy_diagnoses (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER NOT NULL,
  subsidy_name TEXT, suitability_score INTEGER, suitability_label TEXT,
  reason TEXT, required_actions TEXT, created_at TEXT );
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER NOT NULL,
  report_type TEXT, report_title TEXT, report_url TEXT, body TEXT,
  created_by_user_id INTEGER, created_at TEXT );
CREATE TABLE IF NOT EXISTS subscriptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, accounting_firm_id INTEGER NOT NULL,
  plan_id TEXT, stripe_customer_id TEXT, stripe_subscription_id TEXT,
  status TEXT DEFAULT 'active', current_period_start TEXT, current_period_end TEXT,
  created_at TEXT, updated_at TEXT );
CREATE TABLE IF NOT EXISTS usage_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, accounting_firm_id INTEGER NOT NULL,
  user_id INTEGER, client_id INTEGER, usage_type TEXT,
  count INTEGER DEFAULT 1, created_at TEXT );
CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_id INTEGER NOT NULL,
  role TEXT, content TEXT, created_at TEXT );
"""

PLANS = {
    "light":      {"label": "ライト",           "clients": 10,    "diagnoses": 10,    "staff": 1,   "price": 29800},
    "standard":   {"label": "スタンダード",     "clients": 30,    "diagnoses": 30,    "staff": 3,   "price": 59800},
    "pro":        {"label": "プロ",             "clients": 100,   "diagnoses": 100,   "staff": 10,  "price": 98000},
    "enterprise": {"label": "エンタープライズ", "clients": 99999, "diagnoses": 99999, "staff": 999, "price": 200000},
}


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def month_prefix():
    return datetime.datetime.utcnow().strftime("%Y-%m")


def monthly_usage(conn, firm_id, usage_type):
    row = conn.execute(
        "SELECT COALESCE(SUM(count),0) c FROM usage_logs "
        "WHERE accounting_firm_id=? AND usage_type=? AND substr(created_at,1,7)=?",
        (firm_id, usage_type, month_prefix())).fetchone()
    return row["c"]
