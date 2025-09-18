import os
import uuid
import yt_dlp
import logging
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# Load environment variables
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
ALLOWED_USERS = set([OWNER_ID])

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Temporary memory store
URL_MAP = {}

# /start handler
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id not in ALLOWED_USERS:
        await update.message.reply_text("❌ You are not authorized to use this bot.")
        return

    dev_name = await context.bot.get_chat(OWNER_ID)
    dev_display = dev_name.full_name or "Developer"
    await update.message.reply_text(
        f"👋 Hello {user.first_name}!\n\n"
        f"📥 Send me a media link (YouTube, Instagram, etc.) to download.\n\n"
        f"🤖 *Bot powered by OpenAI & yt-dlp*\n"
        f"👨‍💻 Developed by: {dev_display}",
        parse_mode="Markdown"
    )

# /owner handler
async def owner_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id == OWNER_ID:
        await update.message.reply_text("✅ You are the owner.")
    else:
        await update.message.reply_text("❌ You're not authorized.")

# /approve handler
async def approve_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return await update.message.reply_text("❌ You're not allowed.")
    if not context.args:
        return await update.message.reply_text("Usage: /approve <user_id>")
    uid = int(context.args[0])
    ALLOWED_USERS.add(uid)
    await update.message.reply_text(f"✅ Approved user {uid}")

# /revoke handler
async def revoke_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return await update.message.reply_text("❌ You're not allowed.")
    if not context.args:
        return await update.message.reply_text("Usage: /revoke <user_id>")
    uid = int(context.args[0])
    ALLOWED_USERS.discard(uid)
    await update.message.reply_text(f"🚫 Revoked access from user {uid}")

# Handle media URL
async def download_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user.id not in ALLOWED_USERS:
        return await update.message.reply_text("❌ You're not authorized.")

    url = update.message.text.strip()
    logger.info(f"Received URL: {url}")

    short_id = str(uuid.uuid4())[:8]
    URL_MAP[short_id] = url

    platform_icon = "📺" if "youtube" in url else "📸" if "instagram" in url else "🌐"
    await update.message.reply_text(
        f"{platform_icon} *Detected platform*: {url.split('.')[1].capitalize()}\n"
        "🔽 Choose the format to download:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🎥 360p", callback_data=f"360|{short_id}"),
                InlineKeyboardButton("🎥 720p", callback_data=f"720|{short_id}")
            ],
            [InlineKeyboardButton("🎵 Audio Only", callback_data=f"audio|{short_id}")]
        ])
    )

# Button handler
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    try:
        quality, short_id = query.data.split("|")
        user_id = query.from_user.id

        if user_id not in ALLOWED_USERS:
            return await query.edit_message_text("❌ You're not authorized.")

        url = URL_MAP.get(short_id)
        if not url:
            return await query.edit_message_text("⚠️ Expired or invalid request.")

        await query.edit_message_text(f"⏳ Preparing your {quality.upper()} download...")

        format_map = {
            "360": "bestvideo[height<=360]+bestaudio/best[height<=360]",
            "720": "bestvideo[height<=720]+bestaudio/best[height<=720]",
            "audio": "bestaudio"
        }

        opts = {
            'format': format_map.get(quality, 'best'),
            'outtmpl': 'downloads/%(title)s.%(ext)s',
            'quiet': True,
            'ffmpeg_location': os.getenv("FFMPEG_BINARY", "ffmpeg")
        }

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            file_path = ydl.prepare_filename(info)
            caption = f"✅ Done! Here is your file.\n🎞 Title: {info.get('title')}"

        if quality == "audio":
            await context.bot.send_audio(chat_id=query.message.chat.id, audio=open(file_path, 'rb'), caption=caption)
        else:
            await context.bot.send_video(chat_id=query.message.chat.id, video=open(file_path, 'rb'), caption=caption)

        os.remove(file_path)
        URL_MAP.pop(short_id, None)

    except Exception as e:
        logger.error(f"❌ Download/send error: {e}")
        await context.bot.send_message(chat_id=query.message.chat.id, text="⚠️ Something went wrong.")

# Main bot runner
if __name__ == "__main__":
    os.makedirs("downloads", exist_ok=True)
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("owner", owner_info))
    app.add_handler(CommandHandler("approve", approve_user))
    app.add_handler(CommandHandler("revoke", revoke_user))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, download_media))
    app.add_handler(CallbackQueryHandler(button_handler))

    logger.info("🚀 Bot is running...")
    app.run_polling()
