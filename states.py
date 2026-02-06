from aiogram.fsm.state import StatesGroup, State

class CreateTask(StatesGroup):
    title = State()
    deadline = State()
    tz = State()

class UploadResult(StatesGroup):
    file = State()