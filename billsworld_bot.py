import os,time,uuid,threading,requests,json,hmac,hashlib,random
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler,HTTPServer
from wallet import DB,DB_OK,save,bal,add_balance,add_history,get_history
from Airtime import buy_airtime,NETWORKS
from data import buy_data,plans_for,get_plans
from withdraw import withdraw_fee,get_banks,resolve_account,create_withdrawal
from recharge import generate_epin
from prestige import prestige
from betting import get_betting_providers,verify_betting_customer,fund_betting_account,betting_charge,betting_total
from cable import get_cable_providers,get_cable_packages,find_cable_package,verify_cable_customer,buy_cable,cable_charge,cable_total
from electricity import get_electricity_companies,get_meter_types,verify_meter,buy_electricity,electricity_charge,electricity_total
from exams import get_exam_packages,find_exam_package,buy_exam_pin,exam_charge,exam_total
try:
 from wallet import deduct_balance
except Exception:
 def deduct_balance(uid,amount):add_balance(uid,-int(amount))
BOT_TOKEN=os.environ.get("BOT_TOKEN","")
OWNER_ID=os.environ.get("OWNER_ID","")
PAYSTACK_SECRET=os.environ.get("PAYSTACK_SECRET","")
PAYSTACK_PUBLIC_KEY=os.environ.get("PAYSTACK_PUBLIC_KEY","")
PUBLIC_URL=os.environ.get("RENDER_EXTERNAL_URL","").rstrip("/")
TG="https://api.telegram.org/bot"+BOT_TOKEN
state={}
BACK_MENU=[[{"text":"Back","callback_data":"menu"}]]
BACK_SETTINGS=[[{"text":"Back to Settings","callback_data":"settings"}]]
BACK_DATA=[[{"text":"Back","callback_data":"data"}]]
BACK_AIR=[[{"text":"Back","callback_data":"airtime"}]]
HELP_TEXT="""Bills World Help

How to use:
1. Top Up Wallet: Tap Top Up Wallet, open Bills World App, enter amount, tap Pay Securely. Wallet credits automatically.
2. Buy Airtime: Tap Buy Airtime, choose network, enter phone and amount, enter your 4-digit PIN.
3. Buy Data: Tap Buy Data, choose network and plan, enter phone, enter your 4-digit PIN.
4. Airtime PIN: Open Bills World App, tap Airtime PIN, choose network, amount and quantity, enter PIN. Use Copy PIN button or PIN sent to bot chat. Keep generated PIN secret.
5. Betting: Tap Betting, it opens Betting directly inside app. Verify Customer ID before funding.
6. Cable TV: Tap Cable TV, it opens Cable TV directly inside app. Verify Smartcard / IUC, choose package, enter phone and PIN. Charge is ₦50.
7. Electricity: Tap Electricity, it opens Electricity directly inside app. Choose company, Prepaid or Postpaid, verify meter number, enter amount from ₦500, phone and PIN. Charge is ₦50. Prepaid token will show in app and bot chat.
8. Exam PINs: Tap Exam PINs, it opens Exam PINs directly inside app. Choose exam PIN, enter phone and PIN. Charge is ₦200. PIN will show in app and bot chat. Keep PIN secret.
9. My Balance: Balance is hidden for security. Tap Show Balance or My Balance to see it.
10. Transactions: Tap Transactions to see your history.
11. Prestige: Your level rises from completed trades only. Rewards are reviewed only after you complete a level.
12. PIN: First purchase, you create 4-digit PIN. Keep it secret.
13. Reset PIN: Tap Settings, tap Reset PIN, bot sends 6-digit code to your Telegram, enter code, then new PIN twice.
14. Withdraw to bank: Coming soon.

Check number well before you enter PIN."""
def completed_spend(uid):
 total=0
 for r in get_history(uid):
  if r.get("kind") in ("Buy Airtime","Buy Data","Airtime PIN","Betting","Cable TV","Electricity","Exam PIN"):
   total+=int(r.get("amount",0) or 0)
 return total
def my_prestige(uid):return prestige(completed_spend(uid))
def data_price(plan_code):
 try:
  for p in get_plans():
   if str(p.get("code"))==str(plan_code):return int(p.get("price",0) or 0)
 except Exception:pass
 return 0
def pin_hash(uid,pin):return hashlib.sha256((uid+":"+pin).encode()).hexdigest()
def has_pin(uid):return uid in DB.setdefault("pins",{})
def check_pin(uid,pin):return has_pin(uid) and hmac.compare_digest(DB["pins"][uid],pin_hash(uid,pin))
def set_pin(uid,pin):DB.setdefault("pins",{})[uid]=pin_hash(uid,pin);save()
def send_reset_code(uid):
 code="{:06d}".format(random.randint(0,999999))
 DB.setdefault("reset_codes",{})[uid]={"hash":pin_hash(uid,code),"exp":int(time.time())+300};save()
 send(uid,"Bills World Reset PIN code: "+code+"\n\nCode expires in 5 minutes. Do not share it with anybody.")
def check_reset_code(uid,code):
 item=DB.setdefault("reset_codes",{}).get(uid,{})
 return bool(item and int(item.get("exp",0))>=int(time.time()) and hmac.compare_digest(item.get("hash",""),pin_hash(uid,str(code).strip())))
def clear_reset_code(uid):DB.setdefault("reset_codes",{}).pop(uid,None);save()
def app_pin(uid,pin):
 pin=str(pin or "").strip()
 if not(pin.isdigit() and len(pin)==4):return "Enter your 4-digit PIN"
 if not has_pin(uid):set_pin(uid,pin);return None
 if not check_pin(uid,pin):return "Wrong PIN. Purchase cancelled."
 return None
def short_plan(p):
 n=p.get("name","Data")
 n=n.replace(" Weekly Plan - 7 days"," Weekly").replace(" Monthly Plan - 30 days"," Monthly")
 n=n.replace(" Weekly Bundle - 7 days"," Weekly").replace(" Daily Plan - 1 day"," Daily")
 n=n.replace("(SME Data)","SME").replace("(Direct Data)","Direct").replace("(Awoof Data)","Awoof")
 n=n.replace(" - "," ").strip()
 return "₦{:,} - {}".format(p["price"],n[:38])
def history_text(uid):
 rows=get_history(uid)
 if not rows:return "Transactions\n\nNo transaction yet."
 lines=["Transactions",""]
 for r in rows[:10]:
  when=time.strftime("%d %b %Y %H:%M",time.gmtime(int(r.get("time",0))+3600))
  lines.append(when)
  lines.append("{}: {}".format(r.get("kind",""),r.get("detail","")))
  lines.append("Amount: ₦{:,} | Balance: ₦****".format(int(r.get("amount",0))))
  lines.append("")
 return "\n".join(lines).strip()
def prestige_text(uid):
 p=my_prestige(uid)
 lines=["👑 Bills World Prestige","","You are a {} Member".format(p["level"]),"Completed trades: ₦{:,}".format(p["spent"])]
 if p["next_level"]:lines.append("Spend ₦{:,} more to reach {}".format(p["remaining"],p["next_level"]))
 else:lines.append("You reached the highest level 👑")
 lines+=["","Your benefits:"]+["• "+b for b in p["benefits"]]
 lines+=["","Rewards are reviewed only after a level is completed through successful trades."]
 return "\n".join(lines)
def send(chat,text,buttons=None):
 d={"chat_id":chat,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 requests.post(TG+"/sendMessage",json=d,timeout=15)
def edit(chat,mid,text,buttons=None):
 d={"chat_id":chat,"message_id":mid,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 r=requests.post(TG+"/editMessageText",json=d,timeout=15)
 if not r.ok and "message to edit not found" in r.text.lower():send(chat,text,buttons)
def app_url(hash_part=""):
 return PUBLIC_URL+"/app?v=7"+hash_part
def menu_buttons(shown=False):
 rows=[]
 if PUBLIC_URL:rows.append([{"text":"Open Bills World App","web_app":{"url":app_url()}}])
 rows.append([{"text":"🙈 Hide Balance" if shown else "👁 Show Balance","callback_data":"hidebal" if shown else "showbal"}])
 rows+=[[{"text":"Top Up Wallet","callback_data":"topup"}],[{"text":"Buy Airtime","callback_data":"airtime"}],[{"text":"Buy Data","callback_data":"data"}],[{"text":"Airtime PIN","callback_data":"airtimepin"}],[{"text":"🎰 Betting","callback_data":"betting"}],[{"text":"📺 Cable TV","callback_data":"cabletv"}],[{"text":"💡 Electricity","callback_data":"electricity"}],[{"text":"🎓 Exam PINs","callback_data":"exams"}],[{"text":"👑 Prestige","callback_data":"prestige"}],[{"text":"Transactions","callback_data":"history"}],[{"text":"My Balance","callback_data":"balance"},{"text":"Settings","callback_data":"settings"}]]
 return rows
def menu_text(uid,shown=False):
 b="₦{:,}".format(bal(uid)) if shown else "₦****"
 p=my_prestige(uid)
 return "Bills World\nWallet balance: "+b+"\n{} Prestige: {}\n\nChoose service:".format(p["icon"],p["level"])
def settings_buttons():
 return [[{"text":"Help","callback_data":"help"}],[{"text":"Reset PIN","callback_data":"resetpin"}],[{"text":"Back","callback_data":"menu"}]]
# ADMIN
def record_user(user):
 uid=str(user.get("id",""))
 if not uid:return
 users=DB.setdefault("users",{})
 if uid not in users:
  users[uid]={"name":user.get("first_name",""),"username":user.get("username",""),"date":int(time.time())}
  save()
  if OWNER_ID and uid!=OWNER_ID:
   send(OWNER_ID,"New Bills World signup\n\nName: {}\nUsername: @{}\nID: {}\nDate: {}".format(users[uid]["name"],users[uid]["username"] or "none",uid,time.strftime("%d %b %Y %H:%M",time.gmtime(users[uid]["date"]+3600))))
def admin_users_text():
 users=DB.setdefault("users",{})
 if not users:return "Users\n\nNo signup recorded yet."
 lines=["Users: {:,}".format(len(users)),""]
 for uid,u in list(users.items())[-30:]:
  lines.append("{} (@{}) - {}".format(u.get("name",""),u.get("username") or "none",uid))
 return "\n".join(lines)
def admin_stats_text():
 users=DB.setdefault("users",{})
 topup=0;trades=0;trade_count=0
 for uid in users:
  for r in get_history(uid):
   amt=int(r.get("amount",0) or 0)
   if r.get("kind")=="Top Up":topup+=amt
   if r.get("kind") in ("Buy Airtime","Buy Data","Airtime PIN","Betting","Cable TV","Electricity","Exam PIN"):
    trades+=amt;trade_count+=1
 return "Bills World Stats\n\nTotal users: {:,}\nTotal top-up: \u20a6{:,}\nTotal trades: \u20a6{:,}\nTrade count: {:,}".format(len(users),topup,trades,trade_count)
def menu(chat,uid):
 if not DB_OK:send(chat,"Wallet temporarily unavailable. Try again shortly.");return
 send(chat,menu_text(uid),menu_buttons())
def auto_verify(chat,uid,ref):
 for _ in range(180):
  time.sleep(10)
  if ref in DB["used"] or ref not in DB["pending"]:return
  try:r=requests.get("https://api.paystack.co/transaction/verify/"+ref,headers={"Authorization":"Bearer "+PAYSTACK_SECRET},timeout=20).json()
  except Exception:continue
  d=r.get("data",{});pending=DB["pending"].get(ref,{})
  if d.get("status")=="success" and int(d.get("amount",0))>=int(pending.get("amt",0))*100:
   DB["used"].append(ref);DB["pending"].pop(ref,None);save();add_balance(uid,int(pending["amt"]))
   add_history(uid,"Top Up","Wallet top-up",int(pending["amt"]))
   if chat:send(chat,"Top-up successful: ₦{:,}\nWallet balance: ₦****\n\nChoose service:".format(int(pending["amt"])),menu_buttons())
   return
def start_topup(uid,amount,chat=None):
 ref="BW"+uuid.uuid4().hex[:16];DB["pending"][ref]={"uid":uid,"amt":amount};save()
 r=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":"Bearer "+PAYSTACK_SECRET},json={"email":uid+"@billsworld.example.com","amount":amount*100,"reference":ref},timeout=20).json()
 url=r.get("data",{}).get("authorization_url")
 if not url:DB["pending"].pop(ref,None);save();return None
 DB["pending"][ref]["url"]=url;save()
 threading.Thread(target=auto_verify,args=(chat,uid,ref),daemon=True).start()
 return {"ref":ref,"amount":amount,"balance":bal(uid),"email":uid+"@billsworld.example.com","public_key":PAYSTACK_PUBLIC_KEY}
def valid_user(init_data):
 try:
  pairs=dict(parse_qsl(init_data,keep_blank_values=True));got=pairs.pop("hash","")
  check="\n".join(k+"="+pairs[k] for k in sorted(pairs))
  secret=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
  if not hmac.compare_digest(hmac.new(secret,check.encode(),hashlib.sha256).hexdigest(),got):return None
  return str(json.loads(pairs["user"])["id"])
 except Exception:return None
APP_HTML="""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><script src='https://telegram.org/js/telegram-web-app.js'></script><script src='https://js.paystack.co/v1/inline.js'></script><style>
*{box-sizing:border-box}body{font-family:Arial;background:#06110b;color:#fff;padding:18px 18px 60px;margin:0;min-height:100vh}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:14px}
body.light{background:#eef7f0;color:#06110b}
body.light .card,body.light .tile{background:#fff;color:#06110b}
body.light .bal{color:#06110b}h1{font-size:30px;margin:6px 0}
.sub{color:#9fd8b4;min-height:22px;transition:opacity .35s ease}
.gear{width:42px;height:42px;flex:0 0 42px;padding:0;border-radius:50%;background:#0e2417;border:1px solid #1d5c38;font-size:20px;margin:0;color:#fff}
.msgrow{display:flex;align-items:center;gap:10px}
.worldwrap{position:relative;width:58px;height:58px;flex:0 0 58px;pointer-events:none}
.world{position:absolute;left:50%;top:50%;font-size:36px;transform:translate(-50%,-50%);animation:worldspin 9s linear infinite}
.orbit{position:absolute;inset:0;animation:orbit 5s linear infinite}
.crown{position:absolute;left:50%;top:-4px;font-size:18px;transform:translateX(-50%);animation:crownroll 5s linear infinite}
.target{position:absolute;right:-6px;bottom:0;font-size:16px;animation:targetpulse 1.6s ease-in-out infinite}
.floatsign{position:absolute;font-size:12px;animation:floaty 2.8s ease-in-out infinite}
.sign1{left:-8px;top:6px}.sign2{right:-9px;top:12px;animation-delay:.5s}.sign3{left:-5px;bottom:0;animation-delay:1s}.sign4{right:6px;bottom:-6px;animation-delay:1.4s}
@keyframes worldspin{from{transform:translate(-50%,-50%) rotate(0deg)}to{transform:translate(-50%,-50%) rotate(360deg)}}
@keyframes orbit{from{transform:rotate(0deg)}to{transform:rotate(360deg)}}
@keyframes crownroll{from{transform:translateX(-50%) rotate(0deg)}to{transform:translateX(-50%) rotate(-360deg)}}
@keyframes targetpulse{0%,100%{transform:scale(1)}50%{transform:scale(1.28) rotate(12deg)}}
@keyframes floaty{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}
.card{background:#0d2b1a;border:1px solid #1d5c38;border-radius:20px;padding:18px;margin:12px 0}
.balrow{display:flex;justify-content:space-between;align-items:center}.bal{font-size:38px;font-weight:800;color:#fff}
.eye{width:46px;height:46px;padding:0;border-radius:50%;background:#0e2417;border:1px solid #1d5c38;font-size:20px;margin:0;color:#fff}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.tile{background:#0e2417;border:1px solid #1d5c38;border-radius:18px;padding:18px;text-align:center;font-weight:700;cursor:pointer}
.tile:active,button:active{opacity:.75}
.tile small{display:block;margin-top:6px;line-height:1.35;color:#9fd8b4;font-weight:400}
button{width:100%;padding:16px;border:0;border-radius:14px;background:#18b85c;color:#fff;font-size:17px;font-weight:700;margin-top:10px;cursor:pointer}
input,select{width:100%;padding:15px;border-radius:12px;border:0;font-size:16px;margin:6px 0}
.msg{color:#b9f0cc;white-space:pre-wrap;word-break:break-word}.hidden{display:none}li{margin:8px 0}small{color:#9fd8b4}
.pinbox{background:#fff;color:#06110b;border-radius:12px;padding:14px;margin:8px 0;font-size:22px;font-weight:800;letter-spacing:1px;text-align:center;word-break:break-all}
.hist{border-bottom:1px solid #1d5c38;padding:10px 0}
.prestige{background:linear-gradient(135deg,#151515,#3a2b00);border:1px solid #d4af37;border-radius:22px;padding:18px;margin:12px 0;cursor:pointer}
.prestige h2{margin:4px 0;color:#ffd700}.bar{height:12px;background:#333;border-radius:99px;overflow:hidden;margin:12px 0}
.fill{height:100%;background:linear-gradient(90deg,#18b85c,#ffd700);width:0%}
.levels{display:flex;justify-content:space-between;font-size:11px;color:#ccc;text-align:center}.levels b{color:#ffd700}
.promo{display:flex;gap:12px;overflow-x:auto;padding:4px 0 10px}
.banner{min-width:82%;border-radius:20px;padding:20px;background:linear-gradient(135deg,#0d5c2e,#18b85c);cursor:pointer}
.banner:nth-child(2){background:linear-gradient(135deg,#7a5200,#d4af37);color:#111}
.banner:nth-child(3){background:linear-gradient(135deg,#123,#2563eb)}
.banner h3{margin:0 0 8px;font-size:24px}
.benefit{border:1px solid #1d5c38;border-radius:16px;padding:14px;margin:10px 0;background:#0e2417}
.locked{opacity:.65;cursor:pointer}
.locked:after{content:'Tap to see what you need ›';display:block;margin-top:10px;color:#ffd700;font-weight:700}
.topupmsg{color:#ffd700;font-weight:700}
</style></head><body>
<div class=top><div><h1>Bills World</h1><div class=msgrow><div class=worldwrap><div class=world>🌍</div><div class=orbit><div class=crown>👑</div></div><div class=target>🎯</div><div class='floatsign sign1'>⚡</div><div class='floatsign sign2'>📶</div><div class='floatsign sign3'>🎰</div><div class='floatsign sign4'>💡</div></div><div class=sub id=sub>Airtime in seconds ⚡</div></div></div><button class=gear id=gearBtn aria-label=Settings>⚙</button></div>
<div class=card>Wallet balance<div class=balrow><div class=bal id=bal>₦****</div><button class=eye id=eye aria-label='Show balance'>👁</button></div></div>
<div class=prestige id=prestigeCard><div>👑 Bills World Prestige</div><h2 id=plevel>Loading level...</h2><div id=pspent>Completed trades: ₦0</div><div class=bar><div class=fill id=pfill></div></div><div id=pnext>Trade to level up</div><div class=levels id=plevels></div><button id=prestigeBtn>Explore Benefits ›</button></div>
<div class=promo>
<div class=banner data-open=dat><h3>Huge data deals</h3><div>Small money, fast delivery. Tap to buy data.</div></div>
<div class=banner data-open=pin><h3>Airtime PIN</h3><div>Generate code to load later or sell.</div></div>
<div class=banner data-open=prestige><h3>Level up 👑</h3><div>Complete trades, unlock Prestige benefits.</div></div>
</div>
<div class=grid>
<div class=tile data-open=air>Buy Airtime<small>Instant top-up, all networks</small></div>
<div class=tile data-open=dat>Buy Data<small>Cheap plans, fast delivery</small></div>
<div class=tile data-open=bet>🎰 Betting<small>Fund your betting wallet</small></div>
<div class=tile data-open=elec>💡 Electricity<small>Get token instantly</small></div>
<div class=tile data-open=cable>📺 Cable TV<small>Cable subscription</small></div>
<div class=tile data-open=exam>🎓 Exam PINs<small>WAEC PIN delivered here</small></div>
<div class=tile data-open=pin>Airtime PIN<small>Generate code to sell or load</small></div>
<div class=tile data-open=hist>Transactions<small>See your history</small></div>
<div class=tile data-open=prestige>👑 Prestige<small>See your level and benefits</small></div>
<div class=tile id=gamesTile>🎮 Games<small>Lagos Life and other games</small></div>
<div class=tile data-open=vatar>💱 Trade Vatar<small>Buy Vatar / Sell Vatar</small></div>
<div class=tile id=eventsTile>🎟️ Events<small>Tickets, coming soon</small></div>
<div class=tile id=flightsTile>✈️ Flights<small>Book trips, coming soon</small></div>
</div>
<div class='card hidden' id=vatar><h3>💱 Trade Vatar</h3><p class=msg>Buy Vatar for Lagos Life, or sell your Vatar here.</p><button id=buyVatarBtn>Buy Vatar</button><button id=sellVatarBtn>Sell Vatar</button><p class=msg id=vatarmsg></p></div>
<div class='card hidden' id=games><h3>🎮 Games</h3><p class=msg>Lagos Life and other games coming here.</p><button data-open=vatar>💱 Trade Vatar</button></div>
<div class='card hidden' id=prestige><h3>👑 Prestige Level Benefits</h3><p class=msg>Rewards are reviewed only after you complete a level through successful trades.</p><p class=msg id=prestigeMsg></p><div id=benefits>Loading...</div><button id=prestigeTopupBtn>Top Up Wallet</button></div>
<div class='card hidden' id=air><h3>Buy Airtime</h3><select id=anet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04> Airtel</option></select><input id=aphone type=tel placeholder=Phone><input id=aamt type=number placeholder=Amount><input id=apin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=airBtn>Buy Airtime Now</button><p class=msg id=amsg></p></div>
<div class='card hidden' id=dat><h3>Buy Data</h3><select id=dnet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04> Airtel</option></select><select id=dplan><option>Loading plans...</option></select><input id=dphone type=tel placeholder=Phone><input id=dpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=dataBtn>Buy Data Now</button><p class=msg id=dmsg></p></div>
<div class='card hidden' id=bet><h3>🎰 Betting Funding</h3><p class=msg>Below ₦1,000 charge ₦20. ₦1,000 and above charge ₦50.</p><select id=bcomp><option>Loading companies...</option></select><input id=bcust placeholder='Customer ID'><button id=bverifyBtn>Verify Customer</button><p class=msg id=bname></p><input id=bamt type=number placeholder=Amount><p class=msg id=btotal></p><input id=bpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=bbtn>Fund Account</button><p class=msg id=bmsg></p></div>
<div class='card hidden' id=cable><h3>📺 Cable TV</h3><p class=msg>Charge is ₦50. Verify Smartcard / IUC before paying.</p><select id=cprov><option>Loading...</option></select><input id=ccard type=tel placeholder='Smartcard / IUC number'><button id=cverifyBtn>Verify Customer</button><p class=msg id=cname></p><select id=cpack><option>Loading packages...</option></select><p class=msg id=ctotal></p><input id=cphone type=tel placeholder='Phone number'><input id=cpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=cbtn>Pay Cable TV</button><p class=msg id=cmsg></p></div>
<div class='card hidden' id=elec><h3>💡 Electricity</h3><p class=msg>Charge is ₦50. Minimum amount ₦500. Verify meter before paying.</p><select id=ecomp><option>Loading companies...</option></select><select id=etype><option value=01>Prepaid</option><option value=02>Postpaid</option></select><input id=emeter type=tel placeholder='Meter number'><button id=everifyBtn>Verify Meter</button><p class=msg id=ename></p><input id=eamt type=number placeholder=Amount><p class=msg id=etotal></p><input id=ephone type=tel placeholder='Phone number'><input id=epin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=ebtn>Pay Electricity</button><div id=etoken></div><p class=msg id=emsg></p></div>
<div class='card hidden' id=exam><h3>🎓 Exam PINs</h3><p class=msg>Charge is ₦200. PIN will show here and also be sent to bot chat. Keep PIN secret.</p><select id=xpack><option>Loading exam PINs...</option></select><p class=msg id=xtotal></p><input id=xphone type=tel placeholder='Phone number'><input id=xpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=xbtn>Buy Exam PIN</button><div id=xdetails></div><p class=msg id=xmsg></p></div>
<div class='card hidden' id=pin><h3>Airtime PIN Generator</h3><p class=msg>Generate recharge PIN code to load later or sell. Use Copy PIN button.</p><select id=pnet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=pamt><option value=100>₦100</option><option value=200>₦200</option><option value=500>₦500</option><option value=1000>₦1,000</option></select><select id=pqty><option value=1>1 code</option><option value=2>2 codes</option><option value=5>5 codes</option><option value=10>10 codes</option></select><input id=ppin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=pbtn>Generate Airtime PIN</button><div id=pins></div><p class=msg id=pmsg></p></div>
<div class='card hidden' id=hist><h3>Transactions</h3><div id=histlist class=msg>Loading...</div></div>
<div class='card hidden' id=settings><h3>Settings</h3><button id=themeBtn>🌙 / ☀️ Change Theme</button><button data-open=help>Help</button><button data-open=support>Support</button><button data-open=reset>Reset PIN</button></div>
<div class='card hidden' id=help><h3>Help</h3><ol><li>Top Up Wallet: enter amount below, tap Pay Securely.</li><li>Buy Airtime: choose network, enter phone, amount and PIN.</li><li>Buy Data: choose network and plan, enter phone and PIN.</li><li>Airtime PIN: generate code, tap Copy PIN, or use PIN sent to bot chat. Keep PIN secret.</li><li>Betting: verify Customer ID before funding.</li><li>Cable TV: verify Smartcard / IUC before paying. Charge is ₦50.</li><li>Electricity: verify meter before paying. Charge is ₦50. Prepaid token shows in app and bot chat.</li><li>Exam PINs: choose exam PIN, enter phone and PIN. Charge is ₦200. PIN shows in app and bot chat.</li><li>Prestige level rises from completed trades only.</li><li>Balance is hidden for security. Tap eye to show or hide.</li><li>Transactions: tap Transactions tile to see history.</li><li>Reset PIN: tap gear at top, Reset PIN, Send Code to Telegram.</li><li>Withdraw to bank: coming soon.</li></ol><button data-open=settings>Back to Settings</button></div>
<div class='card hidden' id=reset><h3>Reset PIN</h3><button id=sendCodeBtn>Send Code to Telegram</button><input id=rcode type=tel inputmode=numeric maxlength=6 placeholder='6-digit code from Telegram'><input id=newpin type=password inputmode=numeric maxlength=4 placeholder='New 4-digit PIN'><input id=newpin2 type=password inputmode=numeric maxlength=4 placeholder='Confirm new PIN'><button id=resetBtn>Reset PIN</button><button data-open=settings>Back to Settings</button><p class=msg id=rmsg></p></div>
<div class=card id=topupcard><h3>Top Up Wallet</h3><input id=amt type=number placeholder=Amount><button id=topupBtn>Pay Securely</button><p class=msg id=msg></p></div>
<div class=card id=withdrawcard><h3>Withdraw</h3><p class=msg>Withdraw to bank is coming soon.</p><button data-open=withdraw>Withdraw to Bank</button></div>
<div class='card hidden' id=withdraw><h3>Withdraw to Bank</h3><p class=msg>Coming soon. Your wallet balance is safe.</p></div>
<div class=card id=supportcard><h3>Support</h3><p class=msg>Need help with payment, data, airtime or Vatar?</p><button data-open=support>Contact Support</button></div>
<div class='card hidden' id=support><h3>Support</h3><p class=msg>Send your problem to Bills World support in the bot chat. Add your transaction time and amount. Do not send your PIN to anybody.</p><button data-open=help>Open Help</button></div>
<script>
var tg=window.Telegram&&window.Telegram.WebApp?window.Telegram.WebApp:null;
if(tg){tg.ready();tg.expand()}
function el(id){return document.getElementById(id)}
var balVal=0,balShown=false;
function renderBal(){el('bal').innerText=balShown?'₦'+balVal.toLocaleString():'₦****';el('eye').innerText=balShown?'🙈':'👁'}
function toggleBal(){balShown=!balShown;renderBal()}
function show(id){
 var pages=['air','dat','bet','cable','elec','exam','pin','hist','settings','help','reset','prestige','vatar','games','withdraw','support'];
 pages.forEach(function(x){var p=el(x);if(p)p.classList.add('hidden')});
 var page=el(id);if(!page)return;
 page.classList.remove('hidden');
 if(id=='dat')loadPlans();
 if(id=='hist')loadHistory();
 if(id=='bet')loadBet();
 if(id=='cable')loadCable();
 if(id=='elec')loadElec();
 if(id=='exam')loadExam();
 setTimeout(function(){page.scrollIntoView({behavior:'smooth',block:'start'})},50);
}
function api(p,d){
 d.initData=tg?tg.initData:'';
 return fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(function(r){return r.json()});
}
function moneyNum(text){var m=String(text||'').replace(/,/g,'').match(/₦(\\d+)/);return m?Number(m[1]):0}
function goTopup(){
 var card=el('topupcard');
 if(card)card.scrollIntoView({behavior:'smooth',block:'start'});
 el('msg').innerHTML='<span class=topupmsg>Enter any amount you want 👑</span>';
}
function bindLocked(){
 var spent=moneyNum(el('pspent').innerText);
 document.querySelectorAll('.benefit.locked').forEach(function(card){
  card.onclick=function(){
   var target=moneyNum(card.innerText);
   var b=card.querySelector('b');
   var label=b?b.innerText.replace(/[^A-Za-z ]/g,'').trim():'next level';
   var need=Math.max(target-spent,0);
   el('prestigeMsg').innerHTML='<span class=topupmsg>Complete ₦'+need.toLocaleString()+' more in successful trades to reach '+label+' 👑</span>';
   el('prestigeMsg').scrollIntoView({behavior:'smooth',block:'center'});
  };
 });
}
function renderPrestige(p){
 if(!p)return;
 el('plevel').innerText=p.icon+' You are a '+p.level+' Member';
 el('pspent').innerText='Completed trades: ₦'+Number(p.spent).toLocaleString();
 el('pfill').style.width=p.progress+'%';
 el('pnext').innerText=p.next_level?('Spend ₦'+Number(p.remaining).toLocaleString()+' more to reach '+p.next_level):'Highest level reached 👑';
 el('plevels').innerHTML=p.levels.map(function(l){return '<span>'+(l.unlocked?'✅':'👑')+'<br><b>'+l.name+'</b></span>'}).join('');
 el('benefits').innerHTML=p.levels.map(function(l){
  return '<div class="benefit '+(l.unlocked?'':'locked')+'"><b>'+l.icon+' '+l.name+'</b> '+(l.unlocked?'✅ Unlocked':'🔒 Locked')+'<br><small>Complete ₦'+Number(l.spend).toLocaleString()+' in successful trades</small><br>'+l.benefits.map(function(b){return '• '+b}).join('<br>')+'</div>';
 }).join('');
 bindLocked();
}
function load(){
 return api('/api/me',{}).then(function(d){
  balVal=Number(d.balance||0);renderBal();renderPrestige(d.prestige);return balVal;
 }).catch(function(){return balVal});
}
function loadHistory(){
 el('histlist').innerText='Loading...';
 api('/api/history',{}).then(function(d){
  if(!d.rows||!d.rows.length){el('histlist').innerText='No transaction yet.';return}
  el('histlist').innerHTML=d.rows.map(function(r){
   return '<div class=hist><b>'+r.kind+'</b> - ₦'+Number(r.amount).toLocaleString()+'<br>'+r.detail+'<br><small>'+r.when+' | Balance ₦****</small></div>';
  }).join('');
 });
}
function buyAir(){
 el('amsg').innerText='Processing...';
 api('/api/airtime',{network:el('anet').value,phone:el('aphone').value,amount:el('aamt').value,pin:el('apin').value}).then(function(d){
  el('amsg').innerText=String(d.message||d.error||'').replace(/NGN ?/g,'₦');
  el('apin').value='';load();
 });
}
function loadPlans(){
 el('dplan').innerHTML='<option>Loading...</option>';
 api('/api/plans',{network:el('dnet').value}).then(function(d){
  if(!d.plans||!d.plans.length){el('dplan').innerHTML='<option>No plans now</option>';el('dmsg').innerText=d.error||'No plans now';return}
  el('dplan').innerHTML=d.plans.map(function(p){
   return '<option value="'+p.code+'">₦'+Number(p.price).toLocaleString()+' - '+p.name.replace(/^₦[0-9,]+ - /,'')+'</option>';
  }).join('');
 });
}
function buyData(){
 el('dmsg').innerText='Processing...';
 api('/api/data',{network:el('dnet').value,plan:el('dplan').value,phone:el('dphone').value,pin:el('dpin').value}).then(function(d){
  el('dmsg').innerText=String(d.message||d.error||'').replace(/NGN ?/g,'₦');
  el('dpin').value='';load();
 });
}
function copyText(t,msgId,okText){
 if(navigator.clipboard){navigator.clipboard.writeText(t);el(msgId).innerText=okText}
 else{el(msgId).innerText='Copy this: '+t}
}
function genPin(){
 el('pbtn').disabled=true;el('pins').innerHTML='';el('pmsg').innerText='Generating... Do not close app.';
 api('/api/airtimepin',{network:el('pnet').value,amount:el('pamt').value,quantity:el('pqty').value,pin:el('ppin').value}).then(function(d){
  var text=String(d.message||d.error||'').replace(/NGN ?/g,'₦');
  var found=text.match(/\\b\\d{12,20}\\b/g)||[];
  if(found.length){
   el('pins').innerHTML=found.map(function(p){
    return '<div class=pinbox>'+p+'</div><button data-copy-pin="'+p+'">Copy PIN</button>';
   }).join('');
   document.querySelectorAll('[data-copy-pin]').forEach(function(b){
    b.onclick=function(){copyText(b.getAttribute('data-copy-pin'),'pmsg','PIN copied. Paste it in dial code.')};
   });
   el('pmsg').innerText='PIN also sent to bot chat. Keep PIN secret.';
  }else{el('pmsg').innerText=text}
 }).catch(function(){
  el('pmsg').innerText='Network error. Check balance and bot chat before trying again.';
 }).then(function(){el('ppin').value='';el('pbtn').disabled=false;load()});
}
function loadBet(){
 api('/api/betting/providers',{}).then(function(d){
  el('bcomp').innerHTML=d.providers&&d.providers.length?d.providers.map(function(p){return '<option value="'+p.code+'">'+p.name+'</option>'}).join(''):'<option>No companies now</option>';
 });
}
function verifyBet(){
 el('bname').innerText='Verifying...';
 api('/api/betting/verify',{company:el('bcomp').value,customer_id:el('bcust').value}).then(function(d){
  el('bname').innerText=d.message||d.error||'';
 });
}
function betTotal(){
 var a=Number(el('bamt').value)||0,c=a<1000?20:50;
 el('btotal').innerText=a?('₦'+a.toLocaleString()+' + ₦'+c+' charge = ₦'+(a+c).toLocaleString()):'';
}
function fundBet(){
 el('bbtn').disabled=true;el('bmsg').innerText='Processing...';
 var sel=el('bcomp');
 api('/api/betting/fund',{company:sel.value,company_name:sel.options[sel.selectedIndex].text,customer_id:el('bcust').value,amount:el('bamt').value,pin:el('bpin').value}).then(function(d){
  el('bmsg').innerText=d.message||d.error||'';
 }).then(function(){el('bpin').value='';el('bbtn').disabled=false;load()});
}
function loadCable(){
 api('/api/cable/providers',{}).then(function(d){
  el('cprov').innerHTML=(d.providers||[]).map(function(p){return '<option value="'+p.code+'">'+p.name+'</option>'}).join('');
  loadCablePackages();
 });
}
function loadCablePackages(){
 el('cpack').innerHTML='<option>Loading packages...</option>';el('ctotal').innerText='';
 api('/api/cable/packages',{provider:el('cprov').value}).then(function(d){
  if(!d.packages||!d.packages.length){el('cpack').innerHTML='<option>No packages now</option>';el('cmsg').innerText='No packages showing now. Try again.';return}
  el('cpack').innerHTML=d.packages.map(function(p){
   return '<option value="'+p.code+'" data-price="'+p.price+'">₦'+Number(p.price).toLocaleString()+' - '+p.name+'</option>';
  }).join('');
  cableTotal();
 });
}
function verifyCable(){
 el('cname').innerText='Verifying...';
 api('/api/cable/verify',{provider:el('cprov').value,smartcard:el('ccard').value}).then(function(d){
  el('cname').innerText=d.message||d.error||'';
 });
}
function cableTotal(){
 var o=el('cpack').options[el('cpack').selectedIndex];
 if(!o||!o.getAttribute('data-price')){el('ctotal').innerText='';return}
 var a=Number(o.getAttribute('data-price'));
 el('ctotal').innerText='₦'+a.toLocaleString()+' + ₦50 charge = ₦'+(a+50).toLocaleString();
}
function buyCable(){
 el('cbtn').disabled=true;el('cmsg').innerText='Processing... Do not pay again.';
 var sel=el('cprov');
 api('/api/cable/buy',{provider:sel.value,provider_name:sel.options[sel.selectedIndex].text,package:el('cpack').value,smartcard:el('ccard').value,phone:el('cphone').value,pin:el('cpin').value}).then(function(d){
  el('cmsg').innerText=d.message||d.error||'';
 }).then(function(){el('cpin').value='';el('cbtn').disabled=false;load()});
}
function loadElec(){
 api('/api/electricity/companies',{}).then(function(d){
  el('ecomp').innerHTML=(d.companies||[]).map(function(p){return '<option value="'+p.code+'">'+p.name+'</option>'}).join('');
 });
}
function verifyMeter(){
 el('ename').innerText='Verifying...';
 api('/api/electricity/verify',{company:el('ecomp').value,meter_type:el('etype').value,meter_no:el('emeter').value}).then(function(d){
  el('ename').innerText=d.message||d.error||'';
 });
}
function elecTotal(){
 var a=Number(el('eamt').value)||0;
 el('etotal').innerText=a?('₦'+a.toLocaleString()+' + ₦50 charge = ₦'+(a+50).toLocaleString()):'';
}
function buyElec(){
 el('ebtn').disabled=true;el('etoken').innerHTML='';el('emsg').innerText='Processing... Do not pay again.';
 var sel=el('ecomp');
 api('/api/electricity/buy',{company:sel.value,company_name:sel.options[sel.selectedIndex].text,meter_type:el('etype').value,meter_no:el('emeter').value,amount:el('eamt').value,phone:el('ephone').value,pin:el('epin').value}).then(function(d){
  el('emsg').innerText=d.message||d.error||'';
  if(d.token){
   el('etoken').innerHTML='<div class=pinbox>'+d.token+'</div><button id=copyTokenBtn>Copy Token</button>';
   el('copyTokenBtn').onclick=function(){copyText(d.token,'emsg','Token copied.')};
  }
 }).catch(function(){
  el('emsg').innerText='Network error. Check balance and bot chat before trying again.';
 }).then(function(){el('epin').value='';el('ebtn').disabled=false;load()});
}
function loadExam(){
 api('/api/exam/packages',{}).then(function(d){
  if(!d.packages||!d.packages.length){el('xpack').innerHTML='<option>No exam PINs now</option>';el('xmsg').innerText='No exam PINs showing now. Try again.';return}
  el('xpack').innerHTML=d.packages.map(function(p){
   return '<option value="'+p.code+'" data-price="'+p.price+'">₦'+Number(p.price).toLocaleString()+' - '+p.name+'</option>';
  }).join('');
  examTotal();
 });
}
function examTotal(){
 var o=el('xpack').options[el('xpack').selectedIndex];
 if(!o||!o.getAttribute('data-price')){el('xtotal').innerText='';return}
 var a=Number(o.getAttribute('data-price'));
 el('xtotal').innerText='₦'+a.toLocaleString()+' + ₦200 charge = ₦'+(a+200).toLocaleString();
}
function buyExam(){
 el('xbtn').disabled=true;el('xdetails').innerHTML='';el('xmsg').innerText='Processing... Do not pay again.';
 api('/api/exam/buy',{package:el('xpack').value,phone:el('xphone').value,pin:el('xpin').value}).then(function(d){
  el('xmsg').innerText=d.message||d.error||'';
  if(d.details){
   el('xdetails').innerHTML='<div class=pinbox>'+d.details+'</div><button id=copyExamBtn>Copy Exam PIN</button>';
   el('copyExamBtn').onclick=function(){copyText(d.details,'xmsg','Exam PIN copied.')};
  }
 }).catch(function(){
  el('xmsg').innerText='Network error. Check balance and bot chat before trying again.';
 }).then(function(){el('xpin').value='';el('xbtn').disabled=false;load()});
}
function sendCode(){
 el('rmsg').innerText='Sending code...';
 api('/api/resetpin/request',{}).then(function(d){el('rmsg').innerText=d.message||d.error||''});
}
function resetPin(){
 el('rmsg').innerText='Processing...';
 api('/api/resetpin',{code:el('rcode').value,new_pin:el('newpin').value,confirm_pin:el('newpin2').value}).then(function(d){
  el('rmsg').innerText=d.message||d.error||'';
  el('rcode').value='';el('newpin').value='';el('newpin2').value='';
 });
}
function watchTopup(start,amount){
 el('msg').innerText='Waiting for payment confirmation...';
 var n=0;
 var t=setInterval(function(){
  n++;
  load().then(function(now){
   if(now>=start+amount){clearInterval(t);el('msg').innerText='Top-up successful: ₦'+amount.toLocaleString();el('amt').value=''}
   else if(n>=40){clearInterval(t);el('msg').innerText='If you paid, balance will update automatically.'}
  });
 },3000);
}
function topup(){
 el('msg').innerText='Preparing...';
 var amount=Number(el('amt').value);
 load().then(function(start){
  return api('/api/topup',{amount:amount}).then(function(d){
   if(!d.ref){el('msg').innerText=d.error||'Top-up failed';return}
   if(!d.public_key){el('msg').innerText='Payment not ready. Try again later.';return}
   watchTopup(start,amount);
   PaystackPop.setup({key:d.public_key,email:d.email,amount:d.amount*100,ref:d.ref,callback:function(){el('msg').innerText='Payment received. Crediting automatically...'}}).openIframe();
  });
 }).catch(function(){el('msg').innerText='Top-up failed. Try again.'});
}
document.querySelectorAll('[data-open]').forEach(function(item){
 item.onclick=function(){show(item.getAttribute('data-open'))};
});
el('gearBtn').onclick=function(){show('settings')};
if(localStorage.getItem('bw_theme')=='light')document.body.classList.add('light');
el('themeBtn').onclick=function(){document.body.classList.toggle('light');localStorage.setItem('bw_theme',document.body.classList.contains('light')?'light':'dark')};
el('eye').onclick=function(){toggleBal()};
el('prestigeCard').onclick=function(){show('prestige')};
el('prestigeBtn').onclick=function(e){e.stopPropagation();show('prestige')};
el('prestigeTopupBtn').onclick=function(){goTopup()};
el('gamesTile').onclick=function(){show('games')};
el('buyVatarBtn').onclick=function(){el('vatarmsg').innerText='Buy Vatar: tell Support how much Vatar you want.'};
el('sellVatarBtn').onclick=function(){el('vatarmsg').innerText='Sell Vatar: tell Support how much Vatar you want to sell.'};
el('eventsTile').onclick=function(){alert('🎟️ Events tickets coming soon')};
el('flightsTile').onclick=function(){alert('✈️ Flights coming soon')};
el('airBtn').onclick=buyAir;
el('dnet').onchange=loadPlans;
el('dataBtn').onclick=buyData;
el('bverifyBtn').onclick=verifyBet;
el('bamt').oninput=betTotal;
el('bbtn').onclick=fundBet;
el('cprov').onchange=loadCablePackages;
el('cverifyBtn').onclick=verifyCable;
el('cpack').onchange=cableTotal;
el('cbtn').onclick=buyCable;
el('everifyBtn').onclick=verifyMeter;
el('eamt').oninput=elecTotal;
el('ebtn').onclick=buyElec;
el('xpack').onchange=examTotal;
el('xbtn').onclick=buyExam;
el('pbtn').onclick=genPin;
el('sendCodeBtn').onclick=sendCode;
el('resetBtn').onclick=resetPin;
el('topupBtn').onclick=topup;
(function(){
 var phrases=['Airtime in seconds ⚡','Cheap data, instant delivery 📶','Fund betting wallet fast 🎯','Pay bills without stress 🌍','Level up with Prestige 👑'];
 var i=0,sub=el('sub');
 setInterval(function(){
  sub.style.opacity=0;
  setTimeout(function(){i=(i+1)%phrases.length;sub.innerText=phrases[i];sub.style.opacity=1},350);
 },2600);
})();
if(location.hash=='#bet')show('bet');
if(location.hash=='#cable')show('cable');
if(location.hash=='#elec')show('elec');
if(location.hash=='#exam')show('exam');
load();setInterval(load,10000);
</script></body></html>"""
def clean_msg(t):return str(t).replace("NGN ","₦").replace("NGN","₦")
def ask_pin(chat,uid,purchase,summary):
 if has_pin(uid):
  state[uid]={"step":"pin_check","purchase":purchase};send(chat,summary+"\n\nEnter your 4-digit PIN to confirm purchase:")
 else:
  state[uid]={"step":"pin_create","purchase":purchase};send(chat,summary+"\n\nCreate your 4-digit Bills World PIN:")
def finish_purchase(chat,uid,p):
 r=buy_airtime(uid,p["network"],p["phone"],p["amount"]) if p["type"]=="airtime" else buy_data(uid,p["network"],p["plan"],p["phone"])
 if r.get("message"):
  if p["type"]=="airtime":add_history(uid,"Buy Airtime","{} ₦{:,} to {}".format(NETWORKS[p["network"]],p["amount"],p["phone"]),p["amount"])
  else:add_history(uid,"Buy Data","Data to "+p["phone"],data_price(p["plan"]))
 state.pop(uid,None);send(chat,clean_msg(r.get("message") or r.get("error"))+"\n\nWallet balance: ₦****\nChoose service:",menu_buttons())
def handle_callback(cb):
 uid=str(cb["from"]["id"]);chat=cb["message"]["chat"]["id"];mid=cb["message"]["message_id"];data=cb["data"]
 if data=="balance" and DB_OK:
  requests.post(TG+"/answerCallbackQuery",json={"callback_query_id":cb["id"],"text":"Wallet balance: ₦{:,}".format(bal(uid)),"show_alert":True},timeout=10)
  edit(chat,mid,menu_text(uid),menu_buttons());return
 requests.post(TG+"/answerCallbackQuery",json={"callback_query_id":cb["id"]},timeout=10)
 if not DB_OK:edit(chat,mid,"Wallet temporarily unavailable.");return
 if data=="menu":
  state.pop(uid,None);edit(chat,mid,menu_text(uid),menu_buttons())
 elif data=="showbal":
  edit(chat,mid,menu_text(uid,True),menu_buttons(True))
 elif data=="hidebal":
  edit(chat,mid,menu_text(uid),menu_buttons())
 elif data=="prestige":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"Open Bills World App","web_app":{"url":app_url()}}])
  b.append(BACK_MENU[0]);edit(chat,mid,prestige_text(uid),b)
 elif data=="history":
  state.pop(uid,None);edit(chat,mid,history_text(uid),BACK_MENU)
 elif data=="settings":
  state.pop(uid,None);edit(chat,mid,"Settings\n\nChoose:",settings_buttons())
 elif data=="help":
  state.pop(uid,None);edit(chat,mid,HELP_TEXT,BACK_SETTINGS)
 elif data=="airtimepin":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"Open Bills World App","web_app":{"url":app_url()}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"Airtime PIN Generator\n\nGenerate recharge PIN code to load later or sell.\n\nOpen Bills World App and tap Airtime PIN.",b)
 elif data=="resetpin":
  send_reset_code(uid);state[uid]={"step":"reset_code"}
  send(chat,"Reset PIN\n\nI sent a 6-digit code to your Telegram. Enter the code here:")
 elif data=="topup":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"Open Bills World App to Top Up","web_app":{"url":app_url()}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"Top up inside Bills World App.\n\nTap below, enter amount, tap Pay Securely. Wallet credits automatically.",b)
 elif data in ("withdraw","wdconfirm") or data.startswith("wdbank:"):
  state.pop(uid,None);edit(chat,mid,"Withdraw to bank is coming soon.\n\nWallet balance: ₦****\nChoose service:",menu_buttons())
 elif data=="airtime":
  b=[[{"text":n,"callback_data":"airnet:"+c}] for c,n in NETWORKS.items()];b.append(BACK_MENU[0]);edit(chat,mid,"Choose airtime network:",b)
 elif data.startswith("airnet:"):
  state[uid]={"step":"airtime_phone","network":data.split(":")[1]};edit(chat,mid,"Enter phone number for airtime:",BACK_AIR)
 elif data=="data":
  b=[[{"text":n,"callback_data":"datanet:"+c}] for c,n in NETWORKS.items()];b.append(BACK_MENU[0]);edit(chat,mid,"Choose data network:",b)
 elif data.startswith("datanet:"):
  code=data.split(":")[1];plans=plans_for(code)[:30]
  if not plans:edit(chat,mid,"No data plans right now.",BACK_DATA);return
  b=[[{"text":short_plan(p),"callback_data":"plan:{}:{}:{}".format(code,p["code"],p["price"])}] for p in plans]
  b.append(BACK_DATA[0]);edit(chat,mid,"Choose "+NETWORKS[code]+" data plan:",b)
 elif data=="betting":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"🎰 Open Betting","web_app":{"url":app_url("#bet")}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"🎰 Betting Funding\n\nTap below, it will open Betting directly inside Bills World App.",b)
 elif data=="cabletv":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"📺 Open Cable TV","web_app":{"url":app_url("#cable")}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"📺 Cable TV\n\nCharge is ₦50. Verify Smartcard / IUC before paying.",b)
 elif data=="electricity":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"💡 Open Electricity","web_app":{"url":app_url("#elec")}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"💡 Electricity\n\nPrepaid and Postpaid. Charge is ₦50.",b)
 elif data=="exams":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"🎓 Open Exam PINs","web_app":{"url":app_url("#exam")}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"🎓 Exam PINs\n\nWAEC and other exam PINs. Charge is ₦200.",b)
 elif data.startswith("plan:"):
  parts=data.split(":");code=parts[1];plan_code=parts[2]
  fresh=[p for p in get_plans(force=True) if p["code"]==plan_code]
  if not fresh:edit(chat,mid,"Plan no longer available.",BACK_DATA);return
  p=fresh[0];state[uid]={"step":"data_phone","network":code,"plan":plan_code,"price":p["price"],"summary":short_plan(p)}
  send(chat,short_plan(p)+chr(10)+"Enter phone number for data:")
def handle_message(msg):
 uid=str(msg["from"]["id"]);chat=msg["chat"]["id"];text=msg.get("text","").strip()
 if text.startswith("/myid"):send(chat,"Your Telegram ID: "+uid);return
 if not DB_OK:send(chat,"Wallet temporarily unavailable.");return
 if text.startswith("/users"):
  send(chat,admin_users_text() if OWNER_ID and uid==OWNER_ID else "Not available.");return
 if text.startswith("/stats"):
  send(chat,admin_stats_text() if OWNER_ID and uid==OWNER_ID else "Not available.");return
 if text.startswith("/start"):record_user(msg["from"]);state.pop(uid,None);menu(chat,uid);return
 if text.startswith("/prestige"):state.pop(uid,None);send(chat,prestige_text(uid),BACK_MENU);return
 if text.startswith("/history"):state.pop(uid,None);send(chat,history_text(uid),BACK_MENU);return
 if text.startswith("/help"):state.pop(uid,None);send(chat,HELP_TEXT,BACK_SETTINGS);return
 if text.startswith("/settings"):state.pop(uid,None);send(chat,"Settings\n\nChoose:",settings_buttons());return
 if text.startswith("/resetpin"):
  send_reset_code(uid);state[uid]={"step":"reset_code"};send(chat,"Reset PIN\n\nI sent a 6-digit code to your Telegram. Enter the code here:");return
 st=state.get(uid,{})
 if st.get("step")=="reset_code":
  if not check_reset_code(uid,text):state.pop(uid,None);send(chat,"Wrong or expired code. Reset cancelled.\n\n"+menu_text(uid),menu_buttons());return
  state[uid]={"step":"reset_new"};send(chat,"Code correct. Enter new 4-digit PIN:")
 elif st.get("step")=="reset_new":
  if not(text.isdigit() and len(text)==4):send(chat,"PIN must be 4 numbers. Try again:");return
  state[uid]={"step":"reset_confirm","new_pin":text};send(chat,"Enter new PIN again to confirm:")
 elif st.get("step")=="reset_confirm":
  if text!=st["new_pin"]:state.pop(uid,None);send(chat,"PIN did not match. Reset cancelled.\n\n"+menu_text(uid),menu_buttons());return
  set_pin(uid,text);clear_reset_code(uid);state.pop(uid,None);send(chat,"PIN reset successful.\n\n"+menu_text(uid),menu_buttons())
 elif st.get("step")=="pin_create":
  if not(text.isdigit() and len(text)==4):send(chat,"PIN must be 4 numbers. Try again:");return
  state[uid]={"step":"pin_confirm","purchase":st["purchase"],"new_pin":text};send(chat,"Enter PIN again to confirm:")
 elif st.get("step")=="pin_confirm":
  if text!=st["new_pin"]:state.pop(uid,None);send(chat,"PIN did not match. Purchase cancelled.\n\n"+menu_text(uid),menu_buttons());return
  set_pin(uid,text);send(chat,"PIN created successfully.");finish_purchase(chat,uid,st["purchase"])
 elif st.get("step")=="pin_check":
  if not check_pin(uid,text):state.pop(uid,None);send(chat,"Wrong PIN. Purchase cancelled.\n\n"+menu_text(uid),menu_buttons());return
  finish_purchase(chat,uid,st["purchase"])
 elif st.get("step") in ("topup_amount","wd_amount","wd_bank","wd_account","wd_confirm"):
  state.pop(uid,None);menu(chat,uid)
 elif st.get("step")=="airtime_phone":
  if not(text.isdigit() and len(text)==11):send(chat,"Enter correct 11-digit phone number.");return
  state[uid]={"step":"airtime_amount","network":st["network"],"phone":text};send(chat,"Enter airtime amount. Minimum ₦50.")
 elif st.get("step")=="airtime_amount":
  if not text.isdigit() or int(text)<50:send(chat,"Enter amount from ₦50 upward.");return
  p={"type":"airtime","network":st["network"],"phone":st["phone"],"amount":int(text)}
  ask_pin(chat,uid,p,"Airtime: {} ₦{:,} to {}".format(NETWORKS[st["network"]],int(text),st["phone"]))
 elif st.get("step")=="data_phone":
  if not(text.isdigit() and len(text)==11):send(chat,"Enter correct 11-digit phone number.");return
  p={"type":"data","network":st["network"],"plan":st["plan"],"phone":text}
  ask_pin(chat,uid,p,"Data: {} to {}".format(st.get("summary",""),text))
 else:menu(chat,uid)
def poll():
 offset=0
 while True:
  try:
   r=requests.get(TG+"/getUpdates",params={"timeout":30,"offset":offset},timeout=40).json()
   for u in r.get("result",[]):
    offset=u["update_id"]+1
    if "callback_query" in u:handle_callback(u["callback_query"])
    elif "message" in u:handle_message(u["message"])
  except Exception as e:print("poll error",type(e).__name__,flush=True);time.sleep(5)
class Handler(BaseHTTPRequestHandler):
 def reply(self,code,body,ctype="application/json"):
  data=body.encode() if isinstance(body,str) else body
  self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path.startswith("/app"):self.reply(200,APP_HTML,"text/html; charset=utf-8");return
  self.reply(200,"Bills World running","text/plain; charset=utf-8")
 def do_POST(self):
  try:body=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except Exception:body={}
  uid=valid_user(body.get("initData",""))
  if not uid or not DB_OK:self.reply(401,json.dumps({"error":"Open from Telegram bot"}));return
  if self.path=="/api/me":self.reply(200,json.dumps({"balance":bal(uid),"has_pin":has_pin(uid),"prestige":my_prestige(uid)}))
  elif self.path=="/api/betting/providers":
   self.reply(200,json.dumps({"providers":get_betting_providers()}))
  elif self.path=="/api/betting/verify":
   ok,name=verify_betting_customer(str(body.get("company","")),str(body.get("customer_id","")))
   self.reply(200,json.dumps({"message":"Verified: "+name} if ok else {"error":name}))
  elif self.path=="/api/betting/fund":
   company=str(body.get("company",""));customer=str(body.get("customer_id","")).strip()
   try:amount=int(float(body.get("amount") or 0))
   except Exception:amount=0
   providers=[p for p in get_betting_providers() if p["code"]==company]
   err=app_pin(uid,body.get("pin"))
   if not providers or not customer:self.reply(200,json.dumps({"error":"Choose company and enter Customer ID"}))
   elif amount<providers[0]["min"] or amount>providers[0]["max"]:self.reply(200,json.dumps({"error":"Amount must be ₦{:,} to ₦{:,}".format(providers[0]["min"],providers[0]["max"])}))
   elif err:self.reply(200,json.dumps({"error":err}))
   elif bal(uid)<betting_total(amount):self.reply(200,json.dumps({"error":"Insufficient balance. Need ₦{:,}".format(betting_total(amount))}))
   else:
    ok,name=verify_betting_customer(company,customer)
    if not ok:self.reply(200,json.dumps({"error":name}))
    else:
     deduct_balance(uid,betting_total(amount));status,result=fund_betting_account(company,customer,amount)
     if status=="failed":
      add_balance(uid,betting_total(amount));self.reply(200,json.dumps({"error":"Funding failed. Money refunded to wallet."}))
     else:
      add_history(uid,"Betting","{} ₦{:,} to {}".format(str(body.get("company_name","Betting"))[:40],amount,customer),amount)
      self.reply(200,json.dumps({"message":"Processing. Do not fund again yet." if status=="pending" else "Betting funded ₦{:,}. Charge ₦{:,}.".format(amount,betting_charge(amount))}))
  elif self.path=="/api/cable/providers":
   self.reply(200,json.dumps({"providers":get_cable_providers()}))
  elif self.path=="/api/cable/packages":
   self.reply(200,json.dumps({"packages":get_cable_packages(str(body.get("provider","")))}))
  elif self.path=="/api/cable/verify":
   ok,name=verify_cable_customer(str(body.get("provider","")),str(body.get("smartcard","")))
   self.reply(200,json.dumps({"message":"Verified: "+name} if ok else {"error":name}))
  elif self.path=="/api/cable/buy":
   provider=str(body.get("provider",""));package_code=str(body.get("package",""));smartcard=str(body.get("smartcard","")).strip();phone=str(body.get("phone","")).strip()
   pack=find_cable_package(provider,package_code);err=app_pin(uid,body.get("pin"))
   if not pack:self.reply(200,json.dumps({"error":"Choose package again"}))
   elif not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Enter correct 11-digit phone number"}))
   elif err:self.reply(200,json.dumps({"error":err}))
   elif bal(uid)<cable_total(pack["price"]):self.reply(200,json.dumps({"error":"Insufficient balance. Need ₦{:,}".format(cable_total(pack["price"]))}))
   else:
    ok,name=verify_cable_customer(provider,smartcard)
    if not ok:self.reply(200,json.dumps({"error":name}))
    else:
     deduct_balance(uid,cable_total(pack["price"]));status,result=buy_cable(provider,package_code,smartcard,phone)
     if status=="failed":
      add_balance(uid,cable_total(pack["price"]));self.reply(200,json.dumps({"error":"Cable TV failed. Money refunded to wallet."}))
     else:
      add_history(uid,"Cable TV","{} {} to {}".format(str(body.get("provider_name","Cable TV"))[:30],pack["name"][:40],smartcard),pack["price"])
      self.reply(200,json.dumps({"message":"Processing. Do not pay again yet." if status=="pending" else "Cable TV successful. {} ₦{:,} + ₦50 charge.".format(pack["name"],pack["price"])}))
  elif self.path=="/api/electricity/companies":
   self.reply(200,json.dumps({"companies":get_electricity_companies(),"meter_types":get_meter_types()}))
  elif self.path=="/api/electricity/verify":
   ok,name=verify_meter(str(body.get("company","")),str(body.get("meter_type","")),str(body.get("meter_no","")))
   self.reply(200,json.dumps({"message":"Verified: "+name} if ok else {"error":name}))
  elif self.path=="/api/electricity/buy":
   company=str(body.get("company",""));meter_type=str(body.get("meter_type",""));meter_no=str(body.get("meter_no","")).strip();phone=str(body.get("phone","")).strip()
   try:amount=int(float(body.get("amount") or 0))
   except Exception:amount=0
   err=app_pin(uid,body.get("pin"))
   if amount<500:self.reply(200,json.dumps({"error":"Enter amount from ₦500 upward"}))
   elif not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Enter correct 11-digit phone number"}))
   elif err:self.reply(200,json.dumps({"error":err}))
   elif bal(uid)<electricity_total(amount):self.reply(200,json.dumps({"error":"Insufficient balance. Need ₦{:,}".format(electricity_total(amount))}))
   else:
    ok,name=verify_meter(company,meter_type,meter_no)
    if not ok:self.reply(200,json.dumps({"error":name}))
    else:
     deduct_balance(uid,electricity_total(amount))
     status,token,result=buy_electricity(company,meter_type,meter_no,amount,phone)
     if status=="failed":
      add_balance(uid,electricity_total(amount));self.reply(200,json.dumps({"error":"Electricity failed. Money refunded to wallet."}))
     else:
      kind="Prepaid" if meter_type=="01" else "Postpaid"
      add_history(uid,"Electricity","{} {} ₦{:,} to {}".format(str(body.get("company_name","Electricity"))[:40],kind,amount,meter_no),amount)
      if token:
       send(uid,"💡 Electricity Token\n\nMeter: {}\nAmount: ₦{:,}\nToken: {}\n\nKeep token secret.".format(meter_no,amount,token))
       msg="Electricity successful. ₦{:,} + ₦50 charge. Token also sent to bot chat.".format(amount)
      elif status=="pending":
       msg="Processing. Do not pay again yet."
      else:
       msg="Electricity successful. ₦{:,} + ₦50 charge.".format(amount)
      self.reply(200,json.dumps({"message":msg,"token":token}))
  elif self.path=="/api/exam/packages":
   self.reply(200,json.dumps({"packages":get_exam_packages()}))
  elif self.path=="/api/exam/buy":
   package_code=str(body.get("package",""));phone=str(body.get("phone","")).strip()
   pack=find_exam_package(package_code);err=app_pin(uid,body.get("pin"))
   if not pack:self.reply(200,json.dumps({"error":"Choose exam PIN again"}))
   elif not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Enter correct 11-digit phone number"}))
   elif err:self.reply(200,json.dumps({"error":err}))
   elif bal(uid)<exam_total(pack["price"]):self.reply(200,json.dumps({"error":"Insufficient balance. Need ₦{:,}".format(exam_total(pack["price"]))}))
   else:
    deduct_balance(uid,exam_total(pack["price"]))
    status,details,result=buy_exam_pin(package_code,phone)
    if status=="failed":
     add_balance(uid,exam_total(pack["price"]));self.reply(200,json.dumps({"error":"Exam PIN failed. Money refunded to wallet."}))
    else:
     add_history(uid,"Exam PIN","{} to {}".format(pack["name"][:50],phone),pack["price"])
     if details:
      send(uid,"🎓 Exam PIN\n\n{}\nPhone: {}\n{}\n\nKeep PIN secret.".format(pack["name"],phone,details))
      msg="Exam PIN successful. ₦{:,} + ₦200 charge. PIN also sent to bot chat.".format(pack["price"])
     elif status=="pending":
      msg="Processing. Do not pay again yet. PIN will be sent to bot chat."
     else:
      msg="Exam PIN successful. ₦{:,} + ₦200 charge.".format(pack["price"])
     self.reply(200,json.dumps({"message":msg,"details":details}))
  elif self.path=="/api/history":
   rows=[]
   for r in get_history(uid):
    rows.append({"when":time.strftime("%d %b %Y %H:%M",time.gmtime(int(r.get("time",0))+3600)),"kind":r.get("kind",""),"detail":clean_msg(r.get("detail","")),"amount":int(r.get("amount",0)),"balance":int(r.get("balance",0))})
   self.reply(200,json.dumps({"rows":rows}))
  elif self.path=="/api/airtimepin":
   code=str(body.get("network",""))
   try:amount=int(body.get("amount") or 0);qty=int(body.get("quantity") or 0)
   except Exception:amount=0;qty=0
   err=app_pin(uid,body.get("pin"))
   if err:self.reply(200,json.dumps({"error":err}));return
   r=generate_epin(uid,code,amount,qty)
   if r.get("message"):add_history(uid,"Airtime PIN","{} ₦{:,} x {}".format(NETWORKS.get(code,code),amount,qty),amount*qty)
   self.reply(200,json.dumps(r))
  elif self.path=="/api/resetpin/request":
   send_reset_code(uid);self.reply(200,json.dumps({"message":"Code sent to your Telegram bot chat. Enter it here within 5 minutes."}))
  elif self.path=="/api/resetpin":
   code=str(body.get("code") or "");new=str(body.get("new_pin") or "");confirm=str(body.get("confirm_pin") or "")
   if not check_reset_code(uid,code):self.reply(200,json.dumps({"error":"Wrong or expired code. Tap Send Code again."}))
   elif not(new.isdigit() and len(new)==4):self.reply(200,json.dumps({"error":"New PIN must be 4 numbers"}))
   elif new!=confirm:self.reply(200,json.dumps({"error":"PIN did not match. Reset cancelled."}))
   else:set_pin(uid,new);clear_reset_code(uid);self.reply(200,json.dumps({"message":"PIN reset successful"}))
  elif self.path=="/api/banks":self.reply(200,json.dumps({"banks":get_banks()}))
  elif self.path=="/api/resolve":
   name=resolve_account(str(body.get("bank_code","")),str(body.get("account_number","")))
   self.reply(200,json.dumps({"account_name":name,"error":"" if name else "Account not found"}))
  elif self.path=="/api/withdraw":self.reply(200,json.dumps({"error":"Withdraw to bank is coming soon"}))
  elif self.path=="/api/topup":
   try:amount=int(body.get("amount") or 0)
   except Exception:amount=0
   if amount<100:self.reply(400,json.dumps({"error":"Enter amount from ₦100 upward"}));return
   info=start_topup(uid,amount);self.reply(200,json.dumps(info if info else {"error":"Top-up failed"}))
  elif self.path=="/api/airtime":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip()
   try:amount=int(body.get("amount") or 0)
   except Exception:amount=0
   if code not in NETWORKS or not(phone.isdigit() and len(phone)==11) or amount<50:self.reply(200,json.dumps({"error":"Enter network, correct phone, amount from ₦50"}));return
   err=app_pin(uid,body.get("pin"))
   if err:self.reply(200,json.dumps({"error":err}));return
   r=buy_airtime(uid,code,phone,amount)
   if r.get("message"):add_history(uid,"Buy Airtime","{} ₦{:,} to {}".format(NETWORKS[code],amount,phone),amount)
   self.reply(200,json.dumps(r))
  elif self.path=="/api/plans":
   code=str(body.get("network","01"));plans=[]
   for p in plans_for(code)[:50]:plans.append({"code":p["code"],"name":short_plan(p),"price":p["price"],"network":p["network"]})
   self.reply(200,json.dumps({"plans":plans,"error":"" if plans else "No data plans right now"}))
  elif self.path=="/api/data":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip();plan=str(body.get("plan",""))
   if code not in NETWORKS or not plan or not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Choose plan and enter correct phone"}));return
   err=app_pin(uid,body.get("pin"))
   if err:self.reply(200,json.dumps({"error":err}));return
   r=buy_data(uid,code,plan,phone)
   if r.get("message"):add_history(uid,"Buy Data","Data to "+phone,data_price(plan))
   self.reply(200,json.dumps(r))
  else:self.reply(404,json.dumps({"error":"Not found"}))
 def log_message(self,*args):pass
if __name__=="__main__":
 print("Bills World starting",flush=True)
 threading.Thread(target=poll,daemon=True).start()
 HTTPServer(("0.0.0.0",int(os.environ.get("PORT",10000))),Handler).serve_forever()
