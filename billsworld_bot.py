import os, threading, time, json, requests
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"Bills World Bot running")
    def log_message(self, *a): pass
threading.Thread(target=lambda: HTTPServer(("0.0.0.0", int(os.environ.get("PORT",10000))),H).serve_forever(),daemon=True).start()
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, ContextTypes, filters
BOT_TOKEN=os.environ["BOT_TOKEN"]; PAYSTACK_SECRET=os.environ["PAYSTACK_SECRET"]
VTU_API_KEY=os.environ["VTU_API_KEY"]; VTU_USER_ID=os.environ.get("VTU_USER_ID","")
NET={"MTN":"01","GLO":"02","9MOBILE":"03","【entity-AIRTEL¦canonical_name=AIRTEL】":"04"}
pending={}; state={}
try: DB=json.load(open("balances.json"))
except Exception: DB={"bal":{},"used":[]}
def save():
    try: json.dump(DB,open("balances.json","w"))
    except Exception: pass
def bal(uid): return DB["bal"].get(str(uid),0)
def menu(uid):
    return InlineKeyboardMarkup([
      [InlineKeyboardButton("Top Up Balance",callback_data="topup"),InlineKeyboardButton(f"My Balance: N{bal(uid)}",callback_data="bal")],
      [InlineKeyboardButton("Buy Airtime",callback_data="air"),InlineKeyboardButton("Buy MTN 1GB Data - N500",callback_data="data")]])
async def welcome(msg,uid):
    await msg.reply_text(f"Welcome to Bills World\nYour balance: N{bal(uid)}\nAirtime: N100 = N120 from balance\nMTN 1GB Data = N500 from balance",reply_markup=menu(uid))
async def text(update,context):
    uid=update.effective_user.id; t=update.message.text.strip(); parts=t.upper().split(); st=state.get(uid)
    if st=="topup_amt":
        if not t.isdigit() or int(t)<100: await update.message.reply_text("Send top up amount, minimum N100. Example: 1000"); return
        amt=int(t); ref=f"BWT{int(time.time())}{uid}"; pending[ref]={"uid":uid,"amt":amt}
        r=requests.post("https://api.paystack.co/transaction/initialize",json={"email":f"{uid}@billsworld.shop","amount":amt*100,"reference":ref},headers={"Authorization":f"Bearer {PAYSTACK_SECRET}"},timeout=30).json()
        url=(r.get("data") or {}).get("authorization_url")
        if not url: await update.message.reply_text("Payment link failed. Try again."); return
        state.pop(uid,None)
        kb=InlineKeyboardMarkup([[InlineKeyboardButton(f"Pay N{amt} on Paystack",url=url)],[InlineKeyboardButton("I Have Paid - Add Balance",callback_data=f"paid:{ref}")]])
        await update.message.reply_text(f"Top up N{amt}\nTap Pay, pay, come back and tap I Have Paid.",reply_markup=kb); return
    if st in ("air","data"):
        if st=="data":
            if len(parts)!=1 or len(parts[0])!=11 or not parts[0].isdigit(): await update.message.reply_text("Send MTN number only. Example: 08141234567"); return
            net,phone,amt,cost="MTN",parts[0],0,500
        else:
            if len(parts)!=3 or parts[0] not in NET or len(parts[1])!=11 or not parts[1].isdigit() or not parts[2].isdigit():
                await update.message.reply_text("Send like: MTN 08141234567 100\nNetworks: MTN, GLO, 【entity-AIRTEL¦canonical_name=AIRTEL】, 9MOBILE"); return
            net,phone,amt=parts[0],parts[1],int(parts[2]); cost=int(round(amt*1.20))
            if amt<50: await update.message.reply_text("Minimum airtime is N50."); return
        if bal(uid)<cost:
            await update.message.reply_text(f"Balance low. Need N{cost}, you have N{bal(uid)}. Top up first.",reply_markup=menu(uid)); return
        ref=f"BW{int(time.time())}{uid}"
        if st=="data":
            params={"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":"01","DataPlan":"4","MobileNumber":phone,"RequestID":ref,"CallBackURL":"https://billsworld.onrender.com/"}
            url="https://www.nellobytesystems.com/APIDatabundleV1.asp"; label="MTN 1GB Data"
        else:
            params={"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":NET[net],"Amount":amt,"MobileNumber":phone,"RequestID":ref,"CallBackURL":"https://billsworld.onrender.com/"}
            url="https://www.nellobytesystems.com/APIAirtimeV1.asp"; label=f"{net} N{amt} airtime"
        await update.message.reply_text("Delivering...")
        try: vj=requests.get(url,params=params,timeout=30).json()
        except Exception: vj={}
        if str(vj.get("status")) in ("ORDER_RECEIVED","ORDER_COMPLETED") or str(vj.get("statuscode")) in ("100","200"):
            DB["bal"][str(uid)]=bal(uid)-cost; save(); state.pop(uid,None)
            await update.message.reply_text(f"Delivered: {label} to {phone}\nCharged: N{cost}\nBalance left: N{bal(uid)}",reply_markup=menu(uid))
        else:
            await update.message.reply_text(f"Delivery failed: {vj.get('status','NO_RESPONSE')}. Balance not charged. Try again later.",reply_markup=menu(uid))
        return
    await welcome(update.message,uid)
async def button(update,context):
    q=update.callback_query; uid=q.from_user.id; await q.answer()
    if q.data=="bal": await q.message.reply_text(f"Your balance: N{bal(uid)}",reply_markup=menu(uid))
    elif q.data=="topup": state[uid]="topup_amt"; await q.message.reply_text("How much top up? Send amount. Example: 1000")
    elif q.data=="air": state[uid]="air"; await q.message.reply_text("Send: NETWORK number amount\nExample: MTN 08141234567 100\nExample: AIRTEL 08021234567 100")
    elif q.data=="data": state[uid]="data"; await q.message.reply_text("MTN 1GB Data = N500 from balance.\nSend MTN number. Example: 08141234567")
    elif q.data.startswith("paid:"):
        ref=q.data.split(":",1)[1]
        if ref in DB["used"]: await q.message.reply_text(f"Already added. Balance: N{bal(uid)}",reply_markup=menu(uid)); return
        o=pending.get(ref)
        if not o: await q.message.reply_text("Top up not found. Tap Top Up Balance again."); return
        await q.message.reply_text("Checking payment...")
        r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}",headers={"Authorization":f"Bearer {PAYSTACK_SECRET}"},timeout=30).json(); d=r.get("data") or {}
        if d.get("status")!="success" or int(d.get("amount",0))<o["amt"]*100:
            await q.message.reply_text("Payment not confirmed yet. Pay first, wait 10 seconds, tap I Have Paid again."); return
        DB["used"].append(ref); DB["bal"][str(uid)]=bal(uid)+o["amt"]; save()
        await q.message.reply_text(f"Balance added: N{o['amt']}\nYour balance: N{bal(uid)}",reply_markup=menu(uid))
def main():
    app=Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(filters.TEXT,text))
    print("Bills World Bot running",flush=True); app.run_polling()
if __name__=="__main__": main()
