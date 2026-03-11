import asyncio
import os
import random
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.exceptions import TelegramForbiddenError

import database
import parser_logic

# .env faylidan o'zgaruvchilarni yuklash (lokal uchun)
load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
# Admin ID'larni vergul bilan ajratilgan stringdan listga aylantiramiz
admin_ids_str = os.getenv("ADMIN_IDS", "6368117162")
ADMIN_IDS = [int(i.strip()) for i in admin_ids_str.split(",") if i.strip().isdigit()]

if not TOKEN:
    print("XATO: BOT_TOKEN topilmadi! .env fayli yoki Environment Variables ni tekshiring.")
    exit(1)

bot = Bot(token=TOKEN)
dp = Dispatcher()

class AdminState(StatesGroup):
    adding_subject = State()
    uploading_test = State()
    deleting_subject = State()

class QuizState(StatesGroup):
    selecting_subject = State()
    answering = State()

def get_main_kb(is_admin):
    kb = ReplyKeyboardBuilder()
    kb.button(text="📝 Testni boshlash")
    kb.button(text="📊 Mening statistikam")
    kb.button(text="🏆 Global Reyting")
    if is_admin:
        kb.button(text="⚙️ Admin Paneli")
    kb.adjust(2)
    return kb.as_markup(resize_keyboard=True)

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    try:
        await database.init_db()
        # Foydalanuvchi malumotlarini saqlash
        await database.update_user(
            message.from_user.id, 
            message.from_user.full_name, 
            message.from_user.username
        )
        is_admin = message.from_user.id in ADMIN_IDS
        await message.answer(
            "Xush kelibsiz! Test topshirish va natijalaringizni ko'rish uchun tugmalardan foydalaning:",
            reply_markup=get_main_kb(is_admin)
        )
    except TelegramForbiddenError:
        print(f"Foydalanuvchi {message.from_user.id} botni bloklagan.")
    except Exception as e:
        print(f"Xatolik yuz berdi: {e}")

@dp.message(F.text == "🏆 Global Reyting")
async def show_leaderboard(message: types.Message):
    # Adminlarni chiqarib tashlab, eng yaxshi natijalar boyicha reyting
    leaderboard = await database.get_leaderboard(ADMIN_IDS, limit=10)
    if not leaderboard:
        await message.answer("Hozircha reyting jadvali bosh (adminlar hisobga olinmaydi).")
        return
    
    text = "🏆 <b>TOP 10 NATIJALAR (Eng yaxshi urinish)</b>\n"
    text += "━━━━━━━━━━━━━━━\n"
    
    emojis = ["🥇", "🥈", "🥉", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    
    for i, row in enumerate(leaderboard):
        name, top_score, total, subject = row
        emoji = emojis[i] if i < len(emojis) else f"{i+1}."
        # Fan nomi bilan birga korsatamiz
        text += f"{emoji} <b>{name}</b>\n   └ ✅ <b>{top_score}/{total}</b> ({subject})\n"
    
    text += "━━━━━━━━━━━━━━━\nOz natijangizni yaxshilashda davom eting! 🚀"
    await message.answer(text, parse_mode="HTML")

# --- Admin Panel Handlers ---
@dp.message(F.text == "⚙️ Admin Paneli")
async def admin_panel(message: types.Message):
    if message.from_user.id not in ADMIN_IDS: return
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Fan qoshish", callback_data="adm:add_sub")
    kb.button(text="📂 Test yuklash", callback_data="adm:upload")
    kb.button(text="🗑 Fanni ochirish", callback_data="adm:del_sub")
    kb.adjust(1)
    await message.answer("Admin boshqaruv paneli:", reply_markup=kb.as_markup())

@dp.callback_query(F.data == "adm:add_sub")
async def ask_subject_name(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.answer("Yangi fan nomini kiriting:")
    await state.set_state(AdminState.adding_subject)
    await callback.answer()

@dp.message(AdminState.adding_subject)
async def process_add_subject(message: types.Message, state: FSMContext):
    if await database.add_subject(message.text):
        await message.answer(f"✅ Fan '{message.text}' qoshildi!")
    else:
        await message.answer("❌ Bu fan allaqachon mavjud.")
    await state.clear()

@dp.callback_query(F.data == "adm:upload")
async def list_subjects_for_upload(callback: types.CallbackQuery):
    subs = await database.get_subjects()
    if not subs:
        await callback.message.answer("Avval fan qoshishingiz kerak!")
        return
    kb = InlineKeyboardBuilder()
    for sid, name in subs: kb.button(text=name, callback_data=f"upl:{sid}")
    kb.adjust(2)
    await callback.message.answer("Qaysi fanga test yuklamoqchisiz?", reply_markup=kb.as_markup())
    await callback.answer()

@dp.callback_query(F.data.startswith("upl:"))
async def ask_file_for_upload(callback: types.CallbackQuery, state: FSMContext):
    sid = int(callback.data.split(":")[1])
    await state.update_data(subject_id=sid)
    await callback.message.answer("Endi .docx faylni yuboring...")
    await state.set_state(AdminState.uploading_test)
    await callback.answer()

@dp.message(AdminState.uploading_test, F.document)
async def process_upload(message: types.Message, state: FSMContext):
    if not message.document.file_name.endswith('.docx'):
        await message.answer("Faqat .docx fayl yuboring.")
        return
    data = await state.get_data()
    sid = data['subject_id']
    file = await bot.get_file(message.document.file_id)
    path = f"temp_{message.document.file_name}"
    await bot.download_file(file.file_path, path)
    await parser_logic.parse_docx_and_save(path, sid)
    os.remove(path)
    await message.answer("✅ Testlar yuklandi!")
    await state.clear()

@dp.callback_query(F.data == "adm:del_sub")
async def list_subjects_for_delete(callback: types.CallbackQuery):
    subs = await database.get_subjects()
    kb = InlineKeyboardBuilder()
    for sid, name in subs: kb.button(text=f"🗑 {name}", callback_data=f"del:{sid}")
    kb.adjust(2)
    await callback.message.answer("Ochirmoqchi bolgan fanni tanlang:", reply_markup=kb.as_markup())
    await callback.answer()

@dp.callback_query(F.data.startswith("del:"))
async def process_delete(callback: types.CallbackQuery):
    sid = int(callback.data.split(":")[1])
    await database.delete_subject(sid)
    await callback.message.edit_text("✅ Fan ochirildi!")
    await callback.answer()

# --- Quiz Flow ---
@dp.message(F.text == "📝 Testni boshlash")
async def select_subject_for_quiz(message: types.Message):
    subs = await database.get_subjects()
    if not subs:
        await message.answer("Fanlar mavjud emas.")
        return
    kb = InlineKeyboardBuilder()
    for sid, name in subs: kb.button(text=name, callback_data=f"quiz_start:{sid}")
    kb.adjust(2)
    await message.answer("Fanni tanlang:", reply_markup=kb.as_markup())

@dp.callback_query(F.data.startswith("quiz_start:"))
async def start_quiz_flow(callback: types.CallbackQuery, state: FSMContext):
    sid = int(callback.data.split(":")[1])
    questions = await database.get_random_questions(sid, limit=20)
    if not questions:
        await callback.message.answer("Bu fanda savollar yoq.")
        return
    
    # User malumotini har ehtimolga qarshi yangilash
    await database.update_user(callback.from_user.id, callback.from_user.full_name, callback.from_user.username)
    
    user_name = callback.from_user.first_name
    await callback.message.delete()
    prep_msg = await callback.message.answer(f"🚀 Diqqat, {user_name}! Tayyorlaning...")
    await asyncio.sleep(1)
    for i in range(3, 0, -1):
        await prep_msg.edit_text(f"🚨 <b>{i}...</b>", parse_mode="HTML")
        await asyncio.sleep(1)
    await prep_msg.delete()
    await state.update_data(questions=questions, current_idx=0, score=0, subject_id=sid)
    await send_next_quiz(callback.from_user.id, state)

async def send_next_quiz(chat_id, state: FSMContext):
    data = await state.get_data()
    idx, questions, score, sid = data['current_idx'], data['questions'], data['score'], data['subject_id']
    total = len(questions)
    
    if idx >= total:
        await database.save_result(chat_id, sid, score, total)
        perc = (score / total) * 100
        res_text = f"🏁 <b>Test Yakunlandi!</b>\nNatija: {score}/{total} ({perc:.1f}%)\n"
        kb = InlineKeyboardBuilder()
        kb.button(text="🔄 Qayta boshlash", callback_data=f"quiz_start:{sid}")
        kb.button(text="🏠 Bosh menu", callback_data="main_menu")
        eff = "5046509860389126442" if perc >= 70 else None
        await bot.send_message(chat_id, res_text, parse_mode="HTML", reply_markup=kb.as_markup(), message_effect_id=eff)
        await state.clear()
        return

    q = questions[idx]
    opts = [q['correct']] + q['wrong']
    random.shuffle(opts)
    f_opts = [o if len(o) <= 100 else o[:97]+"..." for o in opts]
    c_idx = f_opts.index(q['correct'] if len(q['correct']) <= 100 else q['correct'][:97]+"...")
    poll = await bot.send_poll(
        chat_id=chat_id,
        question=f"[{idx+1}/{total}] {q['question'][:290]}",
        options=f_opts, type='quiz', correct_option_id=c_idx, is_anonymous=False
    )
    await state.update_data(last_poll_id=poll.poll.id, current_correct_id=c_idx)

@dp.poll_answer()
async def handle_poll_answer(poll_answer: types.PollAnswer, state: FSMContext):
    data = await state.get_data()
    if not data or 'last_poll_id' not in data: return
    score = data['score'] + (1 if poll_answer.option_ids[0] == data['current_correct_id'] else 0)
    await state.update_data(current_idx=data['current_idx'] + 1, score=score)
    await asyncio.sleep(1.5)
    await send_next_quiz(poll_answer.user.id, state)

@dp.message(F.text == "📊 Mening statistikam")
async def show_stats(message: types.Message):
    summary = await database.get_user_stats(message.from_user.id)
    if not summary:
        await message.answer("Hali test yechmagansiz.")
        return
    detailed = await database.get_detailed_stats(message.from_user.id)
    text = f"📊 <b>Statistika:</b>\nUrinishlar: {summary['total_quizzes']}\nOrtacha: {summary['avg_score']:.1f}%\n\nOxirgi 10 ta:\n"
    for i, r in enumerate(detailed, 1):
        text += f"{i}. {r[3]}: {r[0]}/{r[1]} ({r[2].split(' ')[0]})\n"
    await message.answer(text, parse_mode="HTML")

@dp.callback_query(F.data == "main_menu")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    is_admin = callback.from_user.id in ADMIN_IDS
    await callback.message.answer("Bosh menu:", reply_markup=get_main_kb(is_admin))
    await callback.answer()

async def main():
    await database.init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
