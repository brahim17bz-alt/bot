import os
import logging
import sqlite3
from telegram import Update, ReplyKeyboardMarkup, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, CallbackQueryHandler, filters
)

from openai import AsyncOpenAI

# ================== CONFIG ==================
BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID"))
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

logging.basicConfig(level=logging.INFO)

# ================== DATABASE ==================
conn = sqlite3.connect("bot.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
user_id INTEGER PRIMARY KEY,
username TEXT,
premium INTEGER DEFAULT 0,
points INTEGER DEFAULT 0
)
""")
conn.commit()

def add_user(user_id, username):
    cursor.execute("INSERT OR IGNORE INTO users VALUES (?, ?, 0, 0)", (user_id, username))
    conn.commit()

def set_premium(user_id, value):
    cursor.execute("UPDATE users SET premium=? WHERE user_id=?", (value, user_id))
    conn.commit()

def is_premium(user_id):
    cursor.execute("SELECT premium FROM users WHERE user_id=?", (user_id,))
    res = cursor.fetchone()
    return res and res[0] == 1

def add_points(user_id, pts):
    cursor.execute("UPDATE users SET points = points + ? WHERE user_id=?", (pts, user_id))
    conn.commit()

def get_points(user_id):
    cursor.execute("SELECT points FROM users WHERE user_id=?", (user_id,))
    res = cursor.fetchone()
    return res[0] if res else 0

def get_stats():
    cursor.execute("SELECT COUNT(*) FROM users")
    return cursor.fetchone()[0]

# ================== UI ==================
menu = ReplyKeyboardMarkup(
    [
        ["🆓 Free Mode", "💎 Premium Mode"],
        ["📊 My Stats", "ℹ️ Help"]
    ],
    resize_keyboard=True
)

# ================== AI ==================
async def ask_ai(text, premium=False):
    try:
        model = "gpt-4o-mini"

        system = "أنت مساعد ذكي بسيط للطلاب الجزائريين."

        if premium:
            system = "أنت مساعد ذكي قوي جدا، تعطي شرح مفصل + أمثلة + حلول امتحانات."

        res = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": text}
            ]
        )
        return res.choices[0].message.content

    except Exception:
        return "⚠️ خطأ في الذكاء الاصطناعي"

# ================== START ==================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    add_user(user.id, user.username or "unknown")

    await update.message.reply_text(
        "🤖 مرحبا بك في البوت الاحترافي\nاختار وضع:",
        reply_markup=menu
    )

# ================== HELP ==================
async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📌 الأوامر:\n"
        "- Free Mode: ردود عادية\n"
        "- Premium Mode: شرح قوي + حلول\n"
        "- /stats: إحصائياتك"
    )

# ================== STATS ==================
async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    pts = get_points(user.id)
    prem = "Yes" if is_premium(user.id) else "No"

    await update.message.reply_text(
        f"📊 Stats:\nPoints: {pts}\nPremium: {prem}"
    )

# ================== PREMIUM REQUEST ==================
async def request_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Accept", callback_data=f"ok_{user.id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"no_{user.id}")
        ]
    ])

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=f"💎 طلب Premium جديد:\nUser: {user.first_name}\nID: {user.id}",
        reply_markup=keyboard
    )

    await update.message.reply_text("📩 تم إرسال طلبك للمدير")

# ================== CALLBACK ADMIN ==================
async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data.startswith("ok_"):
        uid = int(data.split("_")[1])
        set_premium(uid, 1)
        await query.edit_message_text("✅ تم قبول المستخدم Premium")

        await context.bot.send_message(uid, "🎉 تم تفعيل Premium لك!")

    elif data.startswith("no_"):
        uid = int(data.split("_")[1])
        await query.edit_message_text("❌ تم رفض الطلب")

# ================== MESSAGE HANDLER ==================
async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user = update.effective_user

    add_user(user.id, user.username or "unknown")

    if text == "💎 Premium Mode":
        await request_premium(update, context)
        return

    if text == "🆓 Free Mode":
        await update.message.reply_text("🆓 أنت في الوضع المجاني")
        return

    if text == "📊 My Stats":
        await stats(update, context)
        return

    if text == "ℹ️ Help":
        await help_cmd(update, context)
        return

    # AI response
    msg = await update.message.reply_text("⏳ Thinking...")

    premium = is_premium(user.id)

    answer = await ask_ai(text, premium)

    add_points(user.id, 1)

    await msg.delete()
    await update.message.reply_text(answer)

# ================== MAIN ==================
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("stats", stats))

    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))

    print("🔥 Pro Bot Running...")
    app.run_polling()

if __name__ == "__main__":
    main()
