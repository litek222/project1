import sqlite3

conn = sqlite3.connect("tasks.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

def init_db():
    with open("models.sql", encoding="utf-8") as f:
        cursor.executescript(f.read())
    conn.commit()

# ---------- USERS ----------

def set_user(user_id, role):
    cursor.execute(
        "INSERT OR REPLACE INTO users (id, role) VALUES (?, ?)",
        (user_id, role)
    )
    conn.commit()

def get_role(user_id):
    cursor.execute("SELECT role FROM users WHERE id=?", (user_id,))
    row = cursor.fetchone()
    return row["role"] if row else None

# ---------- TASKS ----------

def create_task(title, deadline, tz_file, customer_id):
    cursor.execute(
        """
        INSERT INTO tasks (title, deadline, tz_file, status, customer_id)
        VALUES (?, ?, ?, 'Новая', ?)
        """,
        (title, deadline, tz_file, customer_id)
    )
    conn.commit()
    return cursor.lastrowid

def update_task(task_id, **fields):
    keys = ", ".join([f"{k}=?" for k in fields])
    values = list(fields.values())
    cursor.execute(
        f"UPDATE tasks SET {keys} WHERE id=?",
        values + [task_id]
    )
    conn.commit()

def get_task(task_id):
    cursor.execute("SELECT * FROM tasks WHERE id=?", (task_id,))
    return cursor.fetchone()

def get_tasks_for_user(user_id, role):
    if role == "customer":
        cursor.execute("SELECT * FROM tasks WHERE customer_id=?", (user_id,))
    else:
        cursor.execute("SELECT * FROM tasks WHERE executor_id=?", (user_id,))
    return cursor.fetchall()