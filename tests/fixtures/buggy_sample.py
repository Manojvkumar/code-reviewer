# Intentionally buggy Python file — used as a test fixture.
# Contains planted bugs, security vulnerabilities, style issues, and performance problems.

import os
import sqlite3

# ── Security: hardcoded credentials (OWASP A02) ──────────────────────────────
DB_PASSWORD = "admin123"           # noqa: S105
API_KEY = "sk-1234567890abcdef"   # noqa: S105


# ── Bug: SQL injection (OWASP A03) + resource leak ───────────────────────────
def get_user(user_id):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    # SQL injection: user_id is concatenated directly into the query
    query = "SELECT * FROM users WHERE id = " + user_id
    cursor.execute(query)
    return cursor.fetchone()
    # Bug: conn is never closed — resource leak


# ── Bug: ZeroDivisionError on empty list ─────────────────────────────────────
def calculate_average(numbers):
    total = 0
    for n in numbers:
        total += n
    return total / len(numbers)   # ZeroDivisionError when numbers is empty


# ── Bug: off-by-one error ─────────────────────────────────────────────────────
def find_item(items, target):
    for i in range(len(items) + 1):   # +1 causes IndexError on last iteration
        if items[i] == target:
            return i
    return -1


# ── Performance: O(n²) duplicate detection ───────────────────────────────────
def find_duplicates(data):
    result = []
    for i in range(len(data)):
        for j in range(len(data)):
            if data[i] == data[j] and i != j:
                result.append(data[i])
    return result


# ── Bug: resource leak (file handle never closed) ────────────────────────────
def read_config(path):
    f = open(path)          # noqa: WPS515  — file never closed
    content = f.read()
    return content


# ── Best practice: mutable default argument ───────────────────────────────────
class UserManager:
    def __init__(self, users=[]):   # Bug: mutable default argument
        self.users = users

    def add_user(self, name, password):
        # Security: password stored as plain text
        self.users.append({"name": name, "password": password})


# ── Performance: string concatenation in loop ────────────────────────────────
def build_report(entries):
    report = ""
    for entry in entries:
        report = report + str(entry) + "\n"   # Should use list + join
    return report


# ── Best practice: silently swallowing exceptions ────────────────────────────
def safe_parse(value):
    try:
        return int(value)
    except Exception:
        pass   # Bug: exception silently ignored — caller gets None unexpectedly
