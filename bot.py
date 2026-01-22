import os
import logging
from datetime import datetime

from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

import db

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("doc-number-bot")

STATE_WAIT_COMMENT = 1
STATE_WAIT_CANCEL_REASON = 2

BTN_ISSUE = "Выдать номер"
BTN_LIST = "Список"
BTN_CANCEL = "Отменить последний"
BTN_MYID = "Мой ID"


def parse_ids(env_value: str) -> set[int]:
    if not env_value:
        return set()
    result = set()
    for x in env_value.split(","):
        x = x.strip()
        if x.isdigit():
            result.add(int(x))
    return result


ALLOWED_USERS = parse_ids(os.getenv("ALLOWED_USERS", ""))
ADMIN_USERS = parse_ids(os.getenv("ADMIN_USERS", ""))


def is_admin(user_id: int) -> bool:
    return user_id == 1252191637


def has_access(user_id: int) -> bool:
    return (len(ALLOWED_USERS) == 0) or (user_id in ALLOWED_USERS) or is_admin(user_id)


def main_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(BTN_ISSUE)],
        [KeyboardButton(BTN_LIST)],
        [KeyboardButton(BTN_MYID)],
    ]
    if is_admin(user_id):
        rows.append([KeyboardButton(BTN_CANCEL)])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def format_doc(year: int, seq: int, issued_at_iso: str) -> str:
    issued_dt = datetime.fromisoformat(issued_at_iso)
    return f"{seq:02d}/{year} от {issued_dt.strftime('%d.%m.%Y')}"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.message.reply_text(
        "Бот для нумерации документов.\n"
        "Сначала нажми 'Мой ID' и пришли администратору.\n\n"
        "Меню:",
        reply_markup=main_keyboard(uid),
    )


async def myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.message.reply_text(f"Твой user_id: {uid}")


async def issue_number_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not has_access(uid):
        await update.message.reply_text("У тебя пока нет доступа. Отправь администратору свой ID.")
        return ConversationHandler.END

    now = datetime.now()
    year, seq, issued_at_iso = db.next_number_transaction(uid, now)
    doc_str = format_doc(year, seq, issued_at_iso)

    context.user_data["pending_year"] = year
    context.user_data["pending_seq"] = seq

    await update.message.reply_text(
        f"Выдан номер: {doc_str}\n\nТеперь напиши комментарий."
    )
    return STATE_WAIT_COMMENT


async def issue_number_save_comment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    comment = (update.message.text or "").strip()
    year = context.user_data.get("pending_year")
    seq = context.user_data.get("pending_seq")

    if not year or not seq:
        await update.message.reply_text("Номер не найден, попробуй снова.")
        return ConversationHandler.END

    db.set_comment(year, seq, comment)
    await update.message.reply_text("Сохранено.", reply_markup=main_keyboard(update.effective_user.id))
    return ConversationHandler.END


async def show_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not has_access(uid):
        await update.message.reply_text("У тебя пока нет доступа к списку.")
        return

    rows = db.list_numbers(limit=300)
    if not rows:
        await update.message.reply_text("Пока нет выданных номеров.")
        return

    lines = []
   for r in reversed(rows):
    doc_str = format_doc(int(r["year"]), int(r["seq"]), r["issued_at"])
    cancelled = int(r["cancelled"]) == 1
    comment = r["comment"] or ""

    # если пользователь НЕ админ и номер отменен - пропускаем
    if cancelled and not is_admin(uid):
        continue

    # если админ и номер отменен - показываем с причиной
    if cancelled and is_admin(uid):
        lines.append(f"{doc_str} (ОТМЕНЕН) - {comment or 'без причины'}")
    else:
        # обычный номер
        tail = f" - {comment}" if comment else ""
        lines.append(f"{doc_str}{tail}")
        
    text = "Выданные номера:\n" + "\n".join(lines[-120:])
    await update.message.reply_text(text, reply_markup=main_keyboard(uid))


async def cancel_entry(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text("Только для администраторов.")
        return ConversationHandler.END

    await update.message.reply_text("Напиши причину отмены.")
    return STATE_WAIT_CANCEL_REASON


async def cancel_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_admin(uid):
        await update.message.reply_text("Только для администраторов.")
        return ConversationHandler.END

    reason = (update.message.text or "").strip()
    year = datetime.now().year
    res = db.cancel_last(year, uid, reason)

    if not res:
        await update.message.reply_text("Нечего отменять.", reply_markup=main_keyboard(uid))
        return ConversationHandler.END

    y, seq = res
    await update.message.reply_text(f"Отменен номер {seq:02d}/{y}.", reply_markup=main_keyboard(uid))
    return ConversationHandler.END


async def fallback_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.message.reply_text("Меню:", reply_markup=main_keyboard(uid))


def main():
    db.init_db()

    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("Нет BOT_TOKEN в переменных окружения")

    app = Application.builder().token(token).build()

    conv_issue = ConversationHandler(
        entry_points=[MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_ISSUE}$"), issue_number_entry)],
        states={STATE_WAIT_COMMENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, issue_number_save_comment)]},
        fallbacks=[CommandHandler("start", start)],
    )

    conv_cancel = ConversationHandler(
        entry_points=[MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_CANCEL}$"), cancel_entry)],
        states={STATE_WAIT_CANCEL_REASON: [MessageHandler(filters.TEXT & ~filters.COMMAND, cancel_confirm)]},
        fallbacks=[CommandHandler("start", start)],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(conv_issue)
    app.add_handler(conv_cancel)
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_LIST}$"), show_list))
    app.add_handler(MessageHandler(filters.TEXT & filters.Regex(f"^{BTN_MYID}$"), myid))
    app.add_handler(MessageHandler(filters.ALL, fallback_menu))

    app.run_polling(close_loop=False)


if __name__ == "__main__":
    main()
