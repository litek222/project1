import asyncio
import sqlite3

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

BOT_TOKEN = "7511835829:AAGQid6DQHc165rCMJMSShp2cYZukE3T9Fc"

conn = sqlite3.connect("tasks.db")
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

def init_db():
    """Инициализация базы и таблицы tasks"""
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        task_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        deadline TEXT,
        tz_file TEXT,
        result_file TEXT,
        status TEXT,
        customer_id INTEGER,
        executor_id INTEGER,
        feedback TEXT
    )
    """)
    conn.commit()

def clear_tasks():
    """Очистка всех задач (для тестов)"""
    cursor.execute("DELETE FROM tasks")
    conn.commit()


def load_ids(filename: str) -> set[int]:
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return {int(line.strip()) for line in f if line.strip()}
    except FileNotFoundError:
        return set()

EXECUTORS = load_ids("executors.txt")
REVIEWERS = load_ids("reviewers.txt")

def get_role(user_id: int) -> str:
    if user_id in REVIEWERS:
        return "reviewer"
    if user_id in EXECUTORS:
        return "executor"
    return "customer"


def create_task(title, deadline, tz_file, customer_id):
    cursor.execute(
        "INSERT INTO tasks (title, deadline, tz_file, status, customer_id) VALUES (?, ?, ?, 'Новая', ?)",
        (title, deadline, tz_file, customer_id)
    )
    conn.commit()
    return cursor.lastrowid

def update_task(task_id, **fields):
    keys = ", ".join([f"{k}=?" for k in fields])
    values = list(fields.values())
    cursor.execute(f"UPDATE tasks SET {keys} WHERE task_id=?", values + [task_id])
    conn.commit()

def get_task(task_id):
    cursor.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,))
    return cursor.fetchone()

# ---------- FSM ----------

class CreateTask(StatesGroup):
    title = State()
    deadline = State()
    tz = State()

class UploadResult(StatesGroup):
    file = State()

class FeedbackState(StatesGroup):
    waiting_text = State()


def kb_take(task_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛠 Взять в работу", callback_data=f"take:{task_id}")]
    ])

def kb_review(task_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="❌ На доработку", callback_data=f"redo:{task_id}"),
            InlineKeyboardButton(text="✅ Принять", callback_data=f"done:{task_id}")
        ]
    ])


bot = Bot(BOT_TOKEN)
dp = Dispatcher()


@dp.message(Command("start"))
async def start(msg: Message):
    role = get_role(msg.from_user.id)
    if role == "customer":
        text = "👤 Вы — Заказчик\n/newtask — создать задачу\n/tasks — мои задачи"
    elif role == "executor":
        text = "🛠 Вы — Исполнитель\n/tasks — мои задачи\n/upload — отправить результат"
    else:
        text = "🔍 Вы — Ревьюер\n/tasks — задачи на проверке"
    await msg.answer(text)


@dp.message(Command("newtask"))
async def new_task(msg: Message, state: FSMContext):
    if get_role(msg.from_user.id) != "customer":
        return await msg.answer("❌ Только заказчик может создавать задачи")
    await state.set_state(CreateTask.title)
    await msg.answer("Введите название задачи:")

@dp.message(CreateTask.title)
async def task_title(msg: Message, state: FSMContext):
    await state.update_data(title=msg.text)
    await state.set_state(CreateTask.deadline)
    await msg.answer("Введите дедлайн:")

@dp.message(CreateTask.deadline)
async def task_deadline(msg: Message, state: FSMContext):
    await state.update_data(deadline=msg.text)
    await state.set_state(CreateTask.tz)
    await msg.answer("Загрузите ТЗ (файл):")

@dp.message(CreateTask.tz, F.document)
async def task_tz(msg: Message, state: FSMContext):
    data = await state.get_data()
    task_id = create_task(data["title"], data["deadline"], msg.document.file_id, msg.from_user.id)
    await msg.answer(f"✅ Задача #{task_id} создана")

    for executor_id in EXECUTORS:
        await bot.send_message(
            executor_id,
            f"🆕 Новая задача #{task_id}\n📌 {data['title']}\n⏰ Дедлайн: {data['deadline']}",
            reply_markup=kb_take(task_id)
        )
    await state.clear()


@dp.message(Command("tasks"))
async def tasks_list(msg: Message):
    user_id = msg.from_user.id
    role = get_role(user_id)

    if role == "customer":
        cursor.execute("SELECT * FROM tasks WHERE customer_id=?", (user_id,))
    elif role == "executor":
        cursor.execute("SELECT * FROM tasks WHERE executor_id=?", (user_id,))
    elif role == "reviewer":
        cursor.execute("SELECT * FROM tasks WHERE status='На проверке'")
    else:
        return await msg.answer("❌ Ваша роль не определена")

    tasks = cursor.fetchall()
    if not tasks:
        return await msg.answer("📭 Задач нет")

    text = "📋 Ваши задачи:\n\n"
    for t in tasks:
        text += f"#{t['task_id']} | {t['title']} | {t['status']}\n"
        feedback = t.get("feedback")  
        if feedback:
            text += f"💬 Комментарий: {feedback}\n"
        text += "\n"
    await msg.answer(text)


@dp.callback_query(F.data.startswith("take:"))
async def take_task(cb: CallbackQuery):
    if get_role(cb.from_user.id) != "executor":
        return await cb.answer("❌ Только исполнитель", show_alert=True)

    task_id = int(cb.data.split(":")[1])
    task = get_task(task_id)

    if task["executor_id"]:
        return await cb.answer("❗ Задача уже взята", show_alert=True)

    update_task(task_id, status="В работе", executor_id=cb.from_user.id)

    await cb.message.answer("🛠 Вы взяли задачу в работу")

    await bot.send_message(
        task["customer_id"],
        f"📌 Задача #{task_id} '{task['title']}' взята в работу исполнителем!"
    )

@dp.message(Command("upload"))
async def upload(msg: Message, state: FSMContext):
    if get_role(msg.from_user.id) != "executor":
        return await msg.answer("❌ Только исполнитель может загружать результат")
    await state.set_state(UploadResult.file)
    await msg.answer("Загрузите файл с подписью: #TASK-1")

@dp.message(UploadResult.file, F.document)
async def upload_file(msg: Message, state: FSMContext):
    try:
        task_id = int(msg.caption.replace("#TASK-", ""))
    except:
        return await msg.answer("❌ Формат подписи: #TASK-1")
    task = get_task(task_id)
    if task["executor_id"] != msg.from_user.id:
        return await msg.answer("❌ Это не ваша задача")
    update_task(task_id, result_file=msg.document.file_id, status="На проверке")

    for reviewer_id in REVIEWERS:
        await bot.send_document(
            reviewer_id,
            msg.document.file_id,
            caption=f"📥 Задача #{task_id} на проверке",
            reply_markup=kb_review(task_id)
        )
    await msg.answer("📤 Результат отправлен на проверку")
    await state.clear()



@dp.callback_query(F.data.startswith("redo:"))
async def redo(cb: CallbackQuery, state: FSMContext):
    if get_role(cb.from_user.id) != "reviewer":
        return await cb.answer("❌ Только ревьюер", show_alert=True)
    task_id = int(cb.data.split(":")[1])
    await state.update_data(task_id=task_id)
    await state.set_state(FeedbackState.waiting_text)
    await cb.message.answer("✍️ Напишите комментарий для исполнителя:")

@dp.message(FeedbackState.waiting_text)
async def feedback(msg: Message, state: FSMContext):
    data = await state.get_data()
    task_id = data["task_id"]

    task = get_task(task_id)
    update_task(task_id, status="В работе", feedback=msg.text)
    await bot.send_message(
        task["executor_id"],
        f"❌ Задача #{task_id} отправлена на доработку\n💬 Комментарий ревьюера:\n{msg.text}"
    )
    await msg.answer("✅ Комментарий отправлен исполнителю")
    await state.clear()

@dp.callback_query(F.data.startswith("done:"))
async def done(cb: CallbackQuery):
    if get_role(cb.from_user.id) != "reviewer":
        return await cb.answer("❌ Только ревьюер", show_alert=True)

    task_id = int(cb.data.split(":")[1])
    task = get_task(task_id)
    update_task(task_id, status="Завершено")


    if task["result_file"]:
        await bot.send_document(
            task["customer_id"],
            task["result_file"],
            caption=f"✅ Задача #{task_id} '{task['title']}' принята и завершена"
        )
    else:
        await bot.send_message(
            task["customer_id"],
            f"✅ Задача #{task_id} '{task['title']}' принята и завершена"
        )

    await cb.message.answer("✅ Работа принята и заказчик уведомлен")



async def main():
    init_db()
    clear_tasks() 
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())