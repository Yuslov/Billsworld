import os, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"Bills World Bot running")
    def log_message(self, *a): pass
def run_port():
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 10000))), H).serve_forever()
threading.Thread(target=run_port, daemon=True).start()
import os, requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

BOT_TOKEN = os.environ.get("BOT_TOKEN")
VTU_API_KEY = os.environ.get("VTU_API_KEY")
PAYSTACK_SECRET = os.environ.get("PAYSTACK_SECRET")
PAYSTACK_SHOP = "https://paystack.shop/pay/billsworld"
VTU_BASE = "https://vtu.ng/wp-json/api/v2"

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = "Welcome to Bills World 🌍\nBuy Airtime, Data, DSTV, GOTV, Electricity, Exam Pins fast.\n\n1. Tap Buy MTN Airtime\n2. Send your number + amount\n3. Pay on Paystack\n4. Bot delivers automatically\n\nPay here: https://paystack.shop/pay/billsworld"
    kb = [[InlineKeyboardButton("Buy MTN Airtime", callback_data="buy_mtn")],
          [InlineKeyboardButton("Pay on Paystack", url=PAYSTACK_SHOP)]]
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "buy_mtn":
        await q.message.reply_text("Send: MTN number + amount\nExample: 08141234567 500")
        context.user_data["mode"] = "mtn"

async def handle_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    txt = update.message.text.strip()
    mode = context.user_data.get("mode")
    if mode == "mtn":
        try:
            number, amount = txt.split()
            await update.message.reply_text(f"Got it: MTN {number} - N{amount}\nPay here: https://paystack.shop/pay/billsworld\nAfter you pay, send receipt here and I will deliver.")
        except:
            await update.message.reply_text("Wrong format. Send like: 08141234567 500")

if __name__ == "__main__":
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_msg))
    print("Bills World Bot running")
    app.run_polling()
