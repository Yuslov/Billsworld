import os, threading, time, requests
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"Bills World Bot running")
    def log_message(self, *a): pass
def run_port():
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", 10000))), H).serve_forever()
threading.Thread(target=run_port, daemon=True).start()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

BOT_TOKEN = os.environ["BOT_TOKEN"]
PAYSTACK_SECRET = os.environ["PAYSTACK_SECRET"]
VTU_API_KEY = os.environ["VTU_API_KEY"]
VTU_USER_ID = os.environ.get("VTU_USER_ID", "")
orders = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("Buy MTN Airtime", callback_data="buy_mtn")]]
    await update.message.reply_text("Welcome to Bills World\nBuy MTN Airtime fast.\nPrice: N100 airtime = N120 to pay (20% fee).", reply_markup=InlineKeyboardMarkup(kb))

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "buy_mtn":
        await q.message.reply_text("Send: MTN number + amount\nExample: 08141234567 100")
    elif q.data.startswith("paid:"):
        ref = q.data.split(":", 1)[1]
        order = orders.get(ref)
        if not order:
            await q.message.reply_text("Order not found. Send /start and order again.")
            return
        if order.get("delivered"):
            await q.message.reply_text("Already delivered for this order.")
            return
        await q.message.reply_text("Checking your payment...")
        r = requests.get(f"https://api.paystack.co/transaction/verify/{ref}", headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"}, timeout=30).json()
        data = r.get("data") or {}
        if data.get("status") != "success" or int(data.get("amount", 0)) < order["pay_kobo"]:
            await q.message.reply_text("Payment not confirmed yet. Pay first, wait 10 seconds, then tap I Have Paid again.")
            return
        if not VTU_USER_ID:
            await q.message.reply_text("Payment confirmed, but VTU_USER_ID is missing on Render. Contact admin.")
            return
        params = {"UserID": VTU_USER_ID, "APIKey": VTU_API_KEY, "MobileNetwork": "01", "Amount": order["amount"], "MobileNumber": order["phone"], "RequestID": ref, "CallBackURL": "https://example.com/callback"}
        v = requests.get("https://www.nellobytesystems.com/APIAirtimeV1.asp", params=params, timeout=30)
        try:
            vj = v.json()
        except Exception:
            vj = {"status": v.text[:200]}
        status = str(vj.get("status", ""))
        if status in ("ORDER_RECEIVED", "ORDER_COMPLETED") or str(vj.get("statuscode")) in ("100", "200"):
            order["delivered"] = True
            await q.message.reply_text(f"Delivered: MTN N{order['amount']} to {order['phone']}. Thank you for using Bills World.")
        else:
            await q.message.reply_text(f"Payment confirmed, delivery failed: {status}. Admin will deliver manually. Do not pay again.")

async def text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    parts = update.message.text.strip().split()
    if len(parts) != 2 or len(parts[0]) != 11 or not parts[0].isdigit() or not parts[1].isdigit():
        await update.message.reply_text("Wrong format. Send like: 08141234567 100")
        return
    phone, amount = parts[0], int(parts[1])
    if amount < 50:
        await update.message.reply_text("Minimum MTN airtime is N50.")
        return
    pay = int(round(amount * 1.20))
    ref = f"BW{int(time.time())}{update.effective_user.id}"
    orders[ref] = {"phone": phone, "amount": amount, "pay_kobo": pay * 100, "delivered": False}
    payload = {"email": f"{update.effective_user.id}@billsworld.shop", "amount": pay * 100, "reference": ref, "metadata": {"phone": phone, "airtime_amount": amount}}
    r = requests.post("https://api.paystack.co/transaction/initialize", json=payload, headers={"Authorization": f"Bearer {PAYSTACK_SECRET}"}, timeout=30).json()
    url = (r.get("data") or {}).get("authorization_url")
    if not url:
        await update.message.reply_text("Could not create payment link. Try again.")
        return
    kb = [[InlineKeyboardButton(f"Pay N{pay} on Paystack", url=url)], [InlineKeyboardButton("I Have Paid - Deliver", callback_data=f"paid:{ref}")]]
    await update.message.reply_text(f"Order: MTN N{amount} to {phone}\nYou pay: N{pay}\nTap Pay, pay, come back and tap I Have Paid - Deliver.", reply_markup=InlineKeyboardMarkup(kb))

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text))
    print("Bills World Bot running", flush=True)
    app.run_polling()

if __name__ == "__main__":
    main()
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
