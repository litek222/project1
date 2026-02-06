CREATE TABLE IF NOT EXISTS tasks (
    task_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT,
    deadline TEXT,
    tz_file TEXT,
    status TEXT,
    customer_id INTEGER,
    executor_id INTEGER,
    result_file TEXT,
    feedback TEXT
);