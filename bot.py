import os
import json
import uuid
import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
DOMAIN = os.getenv("DOMAIN", "YOUR_DOMAIN")  # أضف هذا في .env

logging.basicConfig(level=logging.INFO)

EXAMS_FILE = "exams.json"
RESULTS_FILE = "results.json"
TEACHERS_FILE = "teachers.json"

def load_data(file):
    try:
        with open(file, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_data(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def create_teacher(user):
    teachers = load_data(TEACHERS_FILE)
    if str(user.id) not in teachers:
        teachers[str(user.id)] = {
            "name": user.full_name,
            "username": user.username,
            "created_at": datetime.now().isoformat(),
            "exams": []
        }
        save_data(TEACHERS_FILE, teachers)
        return True
    return False

async def create_exam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    create_teacher(user)
    
    await update.message.reply_text(
        "📝 *إنشاء امتحان جديد*\n\n"
        "اضغط الزر أدناه لبدء إنشاء الامتحان:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "➕ إنشاء امتحان",
                web_app=WebAppInfo(url=f"https://{DOMAIN}/create.html?teacher={user.id}")
            )
        ]]),
        parse_mode="Markdown"
    )

async def handle_webapp(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = json.loads(update.message.web_app_data.data)
    action = data.get("type")
    
    if action == "create_exam":
        await save_exam(update, context, data)
    elif action == "submit_answers":
        await save_result(update, context, data)

async def save_exam(update, context, data):
    exam_id = str(uuid.uuid4())[:8]
    user_id = str(update.effective_user.id)
    
    exams = load_data(EXAMS_FILE)
    
    exams[exam_id] = {
        "id": exam_id,
        "teacher_id": user_id,
        "title": data["title"],
        "subject": data["subject"],
        "duration": data["duration"],
        "total_score": data["total_score"],
        "questions": data["questions"],
        "created_at": datetime.now().isoformat(),
        "is_active": True,
        "students": []
    }
    
    save_data(EXAMS_FILE, exams)
    
    teachers = load_data(TEACHERS_FILE)
    if user_id in teachers:
        teachers[user_id]["exams"].append(exam_id)
        save_data(TEACHERS_FILE, teachers)
    
    link = f"https://t.me/{context.bot.username}?start=exam_{exam_id}"
    bot_username = context.bot.username
    
    # ✅ إضافة زر النتائج
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 عرض النتائج", callback_data=f"results_{exam_id}")],
        [InlineKeyboardButton("⏹️ إيقاف الامتحان", callback_data=f"stop_{exam_id}")],
        [InlineKeyboardButton("📤 مشاركة الرابط", switch_inline_query=f"امتحان: {data['title']}\n{link}")]
    ])
    
    await update.message.reply_text(
        f"✅ *تم إنشاء الامتحان بنجاح!*\n\n"
        f"📖 العنوان: {data['title']}\n"
        f"📚 المادة: {data['subject']}\n"
        f"⏱️ الوقت: {data['duration']} دقيقة\n"
        f"⭐ الدرجة الكلية: {data['total_score']}\n\n"
        f"🔗 *رابط الامتحان:*\n"
        f"`{link}`\n\n"
        f"شارك الرابط مع طلابك!",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args and context.args[0].startswith("exam_"):
        exam_id = context.args[0].replace("exam_", "")
        exams = load_data(EXAMS_FILE)
        exam = exams.get(exam_id)
        
        if not exam:
            await update.message.reply_text("❌ الامتحان غير موجود")
            return
        
        if not exam.get("is_active", True):
            await update.message.reply_text("⛔ الامتحان مغلق حالياً. راجع معلمك.")
            return
        
        await update.message.reply_text(
            f"📝 *{exam['title']}*\n\n"
            f"📚 {exam['subject']}\n"
            f"⏱️ {exam['duration']} دقيقة\n"
            f"⭐ {exam['total_score']} درجة\n\n"
            f"👇 اضغط لبدء الامتحان:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "🚀 ابدأ الامتحان",
                    web_app=WebAppInfo(
                        url=f"https://{DOMAIN}/take.html?exam={exam_id}&user={update.effective_user.id}"
                    )
                )
            ]]),
            parse_mode="Markdown"
        )
        return
    
    await update.message.reply_text(
        "👋 *مرحباً بك في منصة الامتحانات*\n\n"
        "• إذا كنت *معلم*: اضغط /create\n"
        "• إذا كنت *طالب*: اضغط على رابط الامتحان من معلمك\n\n"
        "لإنشاء امتحان جديد:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("📝 إنشاء امتحان", callback_data="create")
        ]]),
        parse_mode="Markdown"
    )

async def save_result(update, context, data):
    exam_id = data["exam_id"]
    student_id = str(update.effective_user.id)
    
    results = load_data(RESULTS_FILE)
    
    if exam_id not in results:
        results[exam_id] = []
    
    # التحقق من تكرار المحاولة
    if any(r["student_id"] == student_id for r in results[exam_id]):
        await update.message.reply_text("❌ لا يمكنك إعادة أداء هذا الامتحان مرة أخرى.")
        return
    
    entry = {
        "student_id": student_id,
        "name": data["name"],
        "score": data["score"],
        "percentage": data["percentage"],
        "time_seconds": data.get("time_seconds", 0),
        "violations": data.get("violations", 0),
        "submitted_at": datetime.now().isoformat()
    }
    
    results[exam_id].append(entry)
    results[exam_id].sort(key=lambda x: x["percentage"], reverse=True)
    save_data(RESULTS_FILE, results)
    
    # ✅ إشعار المعلم
    exams = load_data(EXAMS_FILE)
    exam = exams.get(exam_id)
    if exam:
        teacher_id = exam.get("teacher_id")
        if teacher_id:
            try:
                await context.bot.send_message(
                    chat_id=teacher_id,
                    text=f"📢 *طالب جديد أدى الامتحان*\n\n"
                         f"👨‍🎓 {data['name']}\n"
                         f"📝 {exam['title']}\n"
                         f"⭐ النتيجة: {data['score']} ({data['percentage']}%)",
                    parse_mode="Markdown"
                )
            except:
                pass
    
    await update.message.reply_text(
        f"🎉 *تم تسليم الامتحان!*\n\n"
        f"نتيجتك: *{data['score']}* ({data['percentage']}%)\n\n"
        f"شكراً لمشاركتك! 🎓",
        parse_mode="Markdown"
    )

async def show_results(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    exam_id = query.data.replace("results_", "")
    exams = load_data(EXAMS_FILE)
    results = load_data(RESULTS_FILE)
    
    exam = exams.get(exam_id)
    exam_results = results.get(exam_id, [])
    
    if not exam:
        await query.edit_message_text("❌ الامتحان غير موجود")
        return
    
    if not exam_results:
        await query.edit_message_text(
            f"📊 *نتائج امتحان: {exam['title']}*\n\n"
            f"📭 لا توجد نتائج حتى الآن.\n\n"
            f"🔗 رابط الامتحان:\n"
            f"`https://t.me/{context.bot.username}?start=exam_{exam_id}`",
            parse_mode="Markdown"
        )
        return
    
    # بناء لوحة المتصدرين
    leaderboard = "🏆 *المتصدرون*\n\n"
    for i, r in enumerate(exam_results[:10], 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
        leaderboard += f"{medal} {r['name']} — {r['percentage']}% ({r['score']})\n"
    
    # إحصائيات
    scores = [r["percentage"] for r in exam_results]
    avg_score = sum(scores) / len(scores)
    
    stats = f"\n📊 *إحصائيات*\n"
    stats += f"• عدد الطلاب: {len(exam_results)}\n"
    stats += f"• متوسط الدرجات: {avg_score:.1f}%\n"
    stats += f"• أعلى درجة: {max(scores)}%\n"
    stats += f"• أدنى درجة: {min(scores)}%\n"
    
    # ✅ زر تحديث النتائج
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("🔄 تحديث", callback_data=f"results_{exam_id}")
    ]])
    
    await query.edit_message_text(
        f"📊 *نتائج امتحان: {exam['title']}*\n\n{leaderboard}\n{stats}",
        reply_markup=keyboard,
        parse_mode="Markdown"
    )

async def toggle_exam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    exam_id = query.data.replace("stop_", "")
    exams = load_data(EXAMS_FILE)
    
    if exam_id in exams:
        current = exams[exam_id].get("is_active", True)
        exams[exam_id]["is_active"] = not current
        save_data(EXAMS_FILE, exams)
        
        status = "🟢 مفتوح" if not current else "🔴 مغلق"
        await query.edit_message_text(
            f"✅ تم تغيير حالة الامتحان إلى: {status}\n\n"
            f"🔗 الرابط: `https://t.me/{context.bot.username}?start=exam_{exam_id}`",
            parse_mode="Markdown"
        )

async def create_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await create_exam(update, context)

def main():
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("create", create_exam))
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, handle_webapp))
    
    app.add_handler(CallbackQueryHandler(show_results, pattern="^results_"))
    app.add_handler(CallbackQueryHandler(toggle_exam, pattern="^stop_"))
    app.add_handler(CallbackQueryHandler(create_callback, pattern="^create$"))
    
    print("🚀 Bot Running...")
    app.run_polling()

if __name__ == "__main__":
    main()