import asyncio
import logging
import random
import sqlite3
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    KeyboardButton,
    BotCommand,
    BotCommandScopeAllPrivateChats,
)

# Токен твоего бота
API_TOKEN = "9031467014:AAGCMd1TJv2T9uShY_rkG2xaXtw3bqtmBr4"

logging.basicConfig(level=logging.INFO)

bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# --- Работа с базой данных ---
def init_db():
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()

    # Таблица анкет
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS profiles (
            user_id INTEGER PRIMARY KEY,
            name TEXT,
            age INTEGER,
            city TEXT,
            bio TEXT,
            photo_id TEXT
        )
    """)

    # Таблица лайков
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_user_id INTEGER,
            to_user_id INTEGER,
            action TEXT,
            UNIQUE(from_user_id, to_user_id)
        )
    """)

    conn.commit()
    conn.close()

def save_profile(user_id, name, age, city, bio, photo_id):
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO profiles (user_id, name, age, city, bio, photo_id)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, name, age, city, bio, photo_id))
    conn.commit()
    conn.close()

def get_profile(user_id):
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
    profile = cursor.fetchone()
    conn.close()
    return profile

def save_like(from_id, to_id, action):
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO likes (from_user_id, to_user_id, action)
        VALUES (?, ?, ?)
    """, (from_id, to_id, action))
    conn.commit()
    conn.close()

# Проверка на взаимный лайк (мэтч)
def check_match(from_id, to_id):
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 1 FROM likes 
        WHERE from_user_id = ? AND to_user_id = ? AND action = 'like'
    """, (to_id, from_id))
    match = cursor.fetchone()
    conn.close()
    return bool(match)

# --- Клавиатуры ---
def get_main_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔍 Смотреть анкеты")],
            [KeyboardButton(text="👤 Мой профиль"), KeyboardButton(text="📝 Заполнить заново")]
        ],
        resize_keyboard=True
    )

def get_like_keyboard(target_id: int):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="❤️ Лайк", callback_data=f"like_{target_id}"),
                InlineKeyboardButton(text="👎 Дизлайк", callback_data=f"dislike_{target_id}")
            ]
        ]
    )

# --- Логика ленты ---
async def send_next_profile(message: types.Message, user_id: int):
    conn = sqlite3.connect("dating.db")
    cursor = conn.cursor()

    cursor.execute("""
        SELECT user_id, name, age, city, bio, photo_id 
        FROM profiles 
        WHERE user_id != ? AND user_id NOT IN (
            SELECT to_user_id FROM likes WHERE from_user_id = ?
        )
    """, (user_id, user_id))

    profiles = cursor.fetchall()
    conn.close()

    if not profiles:
        await message.answer(
            "Пока нет новых анкет. Возвращайся позже!",
            reply_markup=get_main_menu()
        )
        return

    profile = random.choice(profiles)
    target_id, name, age, city, bio, photo_id = profile
    caption = f"{name}, {age}, {city}\n\n{bio}"

    await message.answer_photo(
        photo=photo_id,
        caption=caption,
        reply_markup=get_like_keyboard(target_id)
    )

@dp.message(Command("find"))
@dp.message(F.text == "🔍 Смотреть анкеты")
async def cmd_find(message: types.Message):
    await send_next_profile(message, message.from_user.id)

@dp.message(F.text == "👤 Мой профиль")
async def show_profile(message: types.Message):
    profile = get_profile(message.from_user.id)
    if not profile:
        await message.answer("У тебя еще нет анкеты. Нажми «Заполнить заново»!")
        return

    user_id, name, age, city, bio, photo_id = profile
    caption = f"ТВОЯ АНКЕТА:\n\n{name}, {age}, {city}\n\n{bio}"
    await message.answer_photo(photo=photo_id, caption=caption, reply_markup=get_main_menu())

# Обработка лайков
@dp.callback_query(F.data.startswith("like_"))
async def process_like(callback: types.CallbackQuery):
    target_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id
    save_like(user_id, target_id, "like")

    await callback.answer("Ты поставил лайк!")
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✓ Оценено")
    await callback.message.edit_reply_markup(reply_markup=None)

    # Проверяем, взаимный ли лайк
    if check_match(user_id, target_id):
        profile_me = get_profile(user_id)
        profile_target = get_profile(target_id)
        if profile_target:
            await callback.message.answer(
                f"💕 Взаимная симпатия! У вас мэтч с {profile_target[1]} ({profile_target[2]} лет, {profile_target[3]})!"
            )
        try:
            if profile_me:
                await bot.send_message(
                    target_id,
                    f"💕 Взаимная симпатия! У вас мэтч с {profile_me[1]} ({profile_me[2]} лет, {profile_me[3]})!"
                )
        except Exception:
            pass

    await send_next_profile(callback.message, user_id)

# Обработка дизлайков
@dp.callback_query(F.data.startswith("dislike_"))
async def process_dislike(callback: types.CallbackQuery):
    target_id = int(callback.data.split("_")[1])
    user_id = callback.from_user.id
    save_like(user_id, target_id, "dislike")

    await callback.answer("Анкета пропущена.")
    await callback.message.edit_caption(caption=callback.message.caption + "\n\n✕ Пропущено")
    await callback.message.edit_reply_markup(reply_markup=None)

    await send_next_profile(callback.message, user_id)

# --- Состояния и регистрация ---
class Form(StatesGroup):
    name = State()
    age = State()
    city = State()
    bio = State()
    photo = State()

@dp.message(Command("start"))
@dp.message(F.text == "📝 Заполнить заново")
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Привет! Давай создадим твою анкету.\nКак тебя зовут?",
        reply_markup=types.ReplyKeyboardRemove()
    )
    await state.set_state(Form.name)

@dp.message(Form.name)
async def process_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("Сколько тебе лет? (напиши только число)")
    await state.set_state(Form.age)

@dp.message(Form.age)
async def process_age(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Пожалуйста, введи возраст цифрами.")
        return
    await state.update_data(age=int(message.text))
    await message.answer("Из какого ты города?")
    await state.set_state(Form.city)

@dp.message(Form.city)
async def process_city(message: types.Message, state: FSMContext):
    await state.update_data(city=message.text)
    await message.answer("Расскажи коротко о себе (интересы, кого ищешь):")
    await state.set_state(Form.bio)

@dp.message(Form.bio)
async def process_bio(message: types.Message, state: FSMContext):
    await state.update_data(bio=message.text)
    await message.answer("Отлично! Теперь отправь свое фото.")
    await state.set_state(Form.photo)

@dp.message(Form.photo, F.photo)
async def process_photo(message: types.Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    data = await state.get_data()

    save_profile(
        user_id=message.from_user.id,
        name=data["name"],
        age=data["age"],
        city=data["city"],
        bio=data["bio"],
        photo_id=photo_id,
    )

    caption = (
        f"Твоя анкета готова:\n\n"
        f"{data['name']}, {data['age']}, {data['city']}\n"
        f"{data['bio']}"
    )
    await message.answer_photo(
        photo=photo_id,
        caption=caption,
        reply_markup=get_main_menu()
    )
    await state.clear()

@dp.message(Form.photo)
async def process_photo_invalid(message: types.Message):
    await message.answer("Это не фото. Пожалуйста, отправь именно изображение.")

# --- Запуск ---
async def main():
    init_db()
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Запустить бота"),
            BotCommand(command="find", description="Смотреть анкеты")
        ],
        scope=BotCommandScopeAllPrivateChats()
    )
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())