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
def menu_buttons(shown=False):
 rows=[]
 if PUBLIC_URL:rows.append([{"text":"Open Bills World App","web_app":{"url":PUBLIC_URL+"/app"}}])
 rows.append([{"text":"🙈 Hide Balance" if shown else "👁 Show Balance","callback_data":"hidebal" if shown else "showbal"}])
 rows+=[[{"text":"Top Up Wallet","callback_data":"topup"}],[{"text":"Buy Airtime","callback_data":"airtime"}],[{"text":"Buy Data","callback_data":"data"}],[{"text":"Airtime PIN","callback_data":"airtimepin"}],[{"text":"🎰 Betting","callback_data":"betting"}],[{"text":"📺 Cable TV","callback_data":"cabletv"}],[{"text":"💡 Electricity","callback_data":"electricity"}],[{"text":"🎓 Exam PINs","callback_data":"exams"}],[{"text":"👑 Prestige","callback_data":"prestige"}],[{"text":"Transactions","callback_data":"history"}],[{"text":"My Balance","callback_data":"balance"},{"text":"Settings","callback_data":"settings"}]]
 return rows
def menu_text(uid,shown=False):
 b="₦{:,}".format(bal(uid)) if shown else "₦****"
 p=my_prestige(uid)
 return "Bills World\nWallet balance: "+b+"\n{} Prestige: {}\n\nChoose service:".format(p["icon"],p["level"])
def settings_buttons():
 return [[{"text":"Help","callback_data":"help"}],[{"text":"Reset PIN","callback_data":"resetpin"}],[{"text":"Back","callback_data":"menu"}]]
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
APP_HTML="""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><script src='https://telegram.org/js/telegram-web-app.js'></script><script src='https://js.paystack.co/v1/inline.js'></script><style>*{box-sizing:border-box}body{font-family:Arial;background:#06110b;color:#fff;padding:18px;margin:0}.top{display:flex;justify-content:space-between;align-items:flex-start}h1{font-size:30px;margin:6px 0}.sub{color:#9fd8b4}.gear{width:42px;height:42px;padding:0;border-radius:50%;background:#0e2417;border:1px solid #1d5c38;font-size:20px;margin:0}.card{background:#0d2b1a;border:1px solid #1d5c38;border-radius:20px;padding:18px;margin:12px 0}.balrow{display:flex;justify-content:space-between;align-items:center}.bal{font-size:38px;font-weight:800}.eye{width:46px;height:46px;padding:0;border-radius:50%;background:#0e2417;border:1px solid #1d5c38;font-size:20px;margin:0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{background:#0e2417;border:1px solid #1d5c38;border-radius:18px;padding:18px;text-align:center;font-weight:700}button{width:100%;padding:16px;border:0;border-radius:14px;background:#18b85c;color:#fff;font-size:17px;font-weight:700;margin-top:10px}input,select{width:100%;padding:15px;border-radius:12px;border:0;font-size:16px;margin:6px 0}.msg{color:#b9f0cc;white-space:pre-wrap;word-break:break-word}.hidden{display:none}li{margin:8px 0}small{color:#9fd8b4}.pinbox{background:#fff;color:#06110b;border-radius:12px;padding:14px;margin:8px 0;font-size:22px;font-weight:800;letter-spacing:1px;text-align:center;word-break:break-all}.hist{border-bottom:1px solid #1d5c38;padding:10px 0}.prestige{background:linear-gradient(135deg,#151515,#3a2b00);border:1px solid #d4af37;border-radius:22px;padding:18px;margin:12px 0}.prestige h2{margin:4px 0;color:#ffd700}.bar{height:12px;background:#333;border-radius:99px;overflow:hidden;margin:12px 0}.fill{height:100%;background:linear-gradient(90deg,#18b85c,#ffd700);width:0%}.levels{display:flex;justify-content:space-between;font-size:11px;color:#ccc;text-align:center}.levels b{color:#ffd700}.promo{display:flex;gap:12px;overflow-x:auto;padding:4px 0 10px}.banner{min-width:82%;border-radius:20px;padding:20px;background:linear-gradient(135deg,#0d5c2e,#18b85c)}.banner:nth-child(2){background:linear-gradient(135deg,#7a5200,#d4af37);color:#111}.banner:nth-child(3){background:linear-gradient(135deg,#123,#2563eb)}.banner h3{margin:0 0 8px;font-size:24px}.benefit{border:1px solid #1d5c38;border-radius:16px;padding:14px;margin:10px 0;background:#0e2417}.locked{opacity:.55}</style></head><body><div class=top><div><h1>Bills World</h1><div class=sub>Airtime, Data and Wallet</div></div><button class=gear onclick="show('settings')" aria-label=Settings>⚙</button></div><div class=card>Wallet balance<div class=balrow><div class=bal id=bal>₦****</div><button class=eye id=eye onclick=toggleBal() aria-label='Show balance'>👁</button></div></div><div class=prestige onclick="show('prestige')"><div>👑 Bills World Prestige</div><h2 id=plevel>Loading level...</h2><div id=pspent>Completed trades: ₦0</div><div class=bar><div class=fill id=pfill></div></div><div id=pnext>Trade to level up</div><div class=levels id=plevels></div><button>Explore Benefits ›</button></div><div class=promo><div class=banner onclick="show('dat')"><h3>Huge data deals</h3><div>Small money, fast delivery. Tap to buy data.</div></div><div class=banner onclick="show('pin')"><h3>Airtime PIN</h3><div>Generate code to load later or sell.</div></div><div class=banner onclick="show('prestige')"><h3>Level up 👑</h3><div>Complete trades, unlock Prestige benefits.</div></div></div><div class=grid><div class=tile onclick="show('air')">Buy Airtime</div><div class=tile onclick="show('dat')">Buy Data</div><div class=tile>Electricity<br><small>Coming soon</small></div><div class=tile>Cable TV<br><small>Coming soon</small></div><div class=tile onclick="show('pin')">Airtime PIN<br><small>Generate code</small></div><div class=tile onclick="show('hist')">Transactions<br><small>History</small></div><div class=tile onclick="show('prestige')">👑 Prestige<br><small>My level</small></div><div class=tile>🎮 Games<br><small>Coming soon</small></div></div><div class='card hidden' id=prestige><h3>👑 Prestige Level Benefits</h3><p class=msg>Rewards are reviewed only after you complete a level through successful trades.</p><div id=benefits>Loading...</div><button onclick="show('dat')">Trade and Level Up</button></div><div class='card hidden' id=air><h3>Buy Airtime</h3><select id=anet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><input id=aphone type=tel placeholder=Phone><input id=aamt type=number placeholder=Amount><input id=apin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button onclick=buyAir()>Buy Airtime Now</button><p class=msg id=amsg></p></div><div class='card hidden' id=dat><h3>Buy Data</h3><select id=dnet onchange=loadPlans()><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=dplan><option>Loading plans...</option></select><input id=dphone type=tel placeholder=Phone><input id=dpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button onclick=buyData()>Buy Data Now</button><p class=msg id=dmsg></p></div><div class='card hidden' id=pin><h3>Airtime PIN Generator</h3><p class=msg>Generate recharge PIN code to load later or sell. Use Copy PIN button.</p><select id=pnet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=pamt><option value=100>₦100</option><option value=200>₦200</option><option value=500>₦500</option><option value=1000>₦1,000</option></select><select id=pqty><option value=1>1 code</option><option value=2>2 codes</option><option value=5>5 codes</option><option value=10>10 codes</option></select><input id=ppin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=pbtn onclick=genPin()>Generate Airtime PIN</button><div id=pins></div><p class=msg id=pmsg></p></div><div class='card hidden' id=hist><h3>Transactions</h3><div id=histlist class=msg>Loading...</div></div><div class='card hidden' id=settings><h3>Settings</h3><button onclick="show('help')">Help</button><button onclick="show('reset')">Reset PIN</button></div><div class='card hidden' id=help><h3>Help</h3><ol><li>Top Up Wallet: enter amount below, tap Pay Securely.</li><li>Buy Airtime: choose network, enter phone, amount and PIN.</li><li>Buy Data: choose network and plan, enter phone and PIN.</li><li>Airtime PIN: generate code, tap Copy PIN, or use PIN sent to bot chat. Keep PIN secret.</li><li>Betting: verify Customer ID before funding.</li><li>Cable TV: verify Smartcard / IUC before paying. Charge is ₦50.</li><li>Electricity: verify meter before paying. Charge is ₦50. Prepaid token shows in app and bot chat.</li><li>Exam PINs: choose exam PIN, enter phone and PIN. Charge is ₦200. PIN shows in app and bot chat.</li><li>Prestige level rises from completed trades only.</li><li>Balance is hidden for security. Tap eye to show or hide.</li><li>Transactions: tap Transactions tile to see history.</li><li>Reset PIN: tap gear at top, Reset PIN, Send Code to Telegram.</li><li>Withdraw to bank: coming soon.</li></ol><button onclick="show('settings')">Back to Settings</button></div><div class='card hidden' id=reset><h3>Reset PIN</h3><button onclick=sendCode()>Send Code to Telegram</button><input id=rcode type=tel inputmode=numeric maxlength=6 placeholder='6-digit code from Telegram'><input id=newpin type=password inputmode=numeric maxlength=4 placeholder='New 4-digit PIN'><input id=newpin2 type=password inputmode=numeric maxlength=4 placeholder='Confirm new PIN'><button onclick=resetPin()>Reset PIN</button><button onclick="show('settings')">Back to Settings</button><p class=msg id=rmsg></p></div><div class=card><h3>Top Up Wallet</h3><input id=amt type=number placeholder=Amount><button onclick=topup()>Pay Securely</button><p class=msg id=msg></p></div><script>const tg=Telegram.WebApp;tg.ready();tg.expand();let balVal=0,balShown=false;function renderBal(){bal.innerText=balShown?'₦'+balVal.toLocaleString():'₦****';eye.innerText=balShown?'🙈':'👁'}function toggleBal(){balShown=!balShown;renderBal()}function show(id){['air','dat','pin','hist','settings','help','reset','prestige'].forEach(x=>document.getElementById(x).classList.add('hidden'));document.getElementById(id).classList.remove('hidden');if(id=='dat')loadPlans();if(id=='hist')loadHistory();window.scrollTo(0,document.getElementById(id).offsetTop-10)}async function api(p,d){d.initData=tg.initData;let r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});return r.json()}function renderPrestige(p){if(!p)return;plevel.innerText=p.icon+' You are a '+p.level+' Member';pspent.innerText='Completed trades: ₦'+Number(p.spent).toLocaleString();pfill.style.width=p.progress+'%';pnext.innerText=p.next_level?('Spend ₦'+Number(p.remaining).toLocaleString()+' more to reach '+p.next_level):'Highest level reached 👑';plevels.innerHTML=p.levels.map(l=>'<span>'+(l.unlocked?'✅':'👑')+'<br><b>'+l.name+'</b></span>').join('');benefits.innerHTML=p.levels.map(l=>'<div class="benefit '+(l.unlocked?'':'locked')+'"><b>'+l.icon+' '+l.name+'</b> '+(l.unlocked?'✅ Unlocked':'🔒 Locked')+'<br><small>Complete ₦'+Number(l.spend).toLocaleString()+' in successful trades</small><br>'+l.benefits.map(b=>'• '+b).join('<br>')+'</div>').join('')}async function load(){let d=await api('/api/me',{});balVal=Number(d.balance||0);renderBal();renderPrestige(d.prestige);return balVal}async function loadHistory(){histlist.innerText='Loading...';let d=await api('/api/history',{});if(!d.rows||!d.rows.length){histlist.innerText='No transaction yet.';return}histlist.innerHTML=d.rows.map(r=>'<div class=hist><b>'+r.kind+'</b> - ₦'+Number(r.amount).toLocaleString()+'<br>'+r.detail+'<br><small>'+r.when+' | Balance ₦****</small></div>').join('')}async function buyAir(){amsg.innerText='Processing...';let d=await api('/api/airtime',{network:anet.value,phone:aphone.value,amount:aamt.value,pin:apin.value});amsg.innerText=(d.message||d.error).replace(/NGN ?/g,'₦');apin.value='';load()}async function loadPlans(){dplan.innerHTML='<option>Loading...</option>';let d=await api('/api/plans',{network:dnet.value});if(!d.plans.length){dplan.innerHTML='<option>No plans now</option>';dmsg.innerText=d.error;return}dplan.innerHTML=d.plans.map(p=>'<option value="'+p.code+'">₦'+p.price.toLocaleString()+' - '+p.name.replace(/^₦[0-9,]+ - /,'')+'</option>').join('')}async function buyData(){dmsg.innerText='Processing...';let d=await api('/api/data',{network:dnet.value,plan:dplan.value,phone:dphone.value,pin:dpin.value});dmsg.innerText=(d.message||d.error).replace(/NGN ?/g,'₦');dpin.value='';load()}function copyPin(p){if(navigator.clipboard){navigator.clipboard.writeText(p);pmsg.innerText='PIN copied. Paste it in dial code.'}else{pmsg.innerText='Copy this PIN: '+p}}async function genPin(){pbtn.disabled=true;pins.innerHTML='';pmsg.innerText='Generating... Do not close app.';try{let d=await api('/api/airtimepin',{network:pnet.value,amount:pamt.value,quantity:pqty.value,pin:ppin.value});let text=(d.message||d.error||'').replace(/NGN ?/g,'₦');let found=text.match(/\\b\\d{12,20}\\b/g)||[];if(found.length){pins.innerHTML=found.map(p=>'<div class=pinbox>'+p+'</div><button onclick="copyPin(\\''+p+'\\')">Copy PIN</button>').join('');pmsg.innerText='PIN also sent to bot chat. Keep PIN secret.'}else{pmsg.innerText=text}}catch(e){pmsg.innerText='Network error. Check balance and bot chat before trying again.'}ppin.value='';pbtn.disabled=false;load()}async function sendCode(){rmsg.innerText='Sending code...';let d=await api('/api/resetpin/request',{});rmsg.innerText=d.message||d.error}async function resetPin(){rmsg.innerText='Processing...';let d=await api('/api/resetpin',{code:rcode.value,new_pin:newpin.value,confirm_pin:newpin2.value});rmsg.innerText=d.message||d.error;rcode.value='';newpin.value='';newpin2.value=''}function watchTopup(start,amount){msg.innerText='Waiting for payment confirmation...';let n=0;let t=setInterval(async()=>{n++;let now=await load();if(now>=start+amount){clearInterval(t);msg.innerText='Top-up successful: ₦'+amount.toLocaleString();amt.value=''}else if(n>=40){clearInterval(t);msg.innerText='If you paid, balance will update automatically.'}},3000)}async function topup(){try{msg.innerText='Preparing...';let amount=Number(amt.value);let start=await load();let d=await api('/api/topup',{amount:amount});if(!d.ref){msg.innerText=d.error||'Top-up failed';return}if(!d.public_key){msg.innerText='Payment not ready. Try again later.';return}watchTopup(start,amount);PaystackPop.setup({key:d.public_key,email:d.email,amount:d.amount*100,ref:d.ref,callback:()=>{msg.innerText='Payment received. Crediting automatically...'}}).openIframe()}catch(e){msg.innerText='Top-up failed. Try again.'}}load();setInterval(load,10000)</script></body></html>"""
APP_HTML=APP_HTML.replace("<div class=tile>Electricity<br><small>Coming soon</small></div>","<div class=tile onclick=\"show('bet')\">🎰 Betting<br><small>Fund account</small></div><div class=tile onclick=\"show('elec')\">💡 Electricity<br><small>Prepaid token</small></div>")
APP_HTML=APP_HTML.replace("<div class=tile>Cable TV<br><small>Coming soon</small></div>","<div class=tile onclick=\"show('cable')\">📺 Cable TV<br><small>Verify and pay</small></div>")
APP_HTML=APP_HTML.replace("<div class=tile onclick=\"show('pin')\">Airtime PIN<br><small>Generate code</small></div>","<div class=tile onclick=\"show('exam')\">🎓 Exam PINs<br><small>WAEC PIN</small></div><div class=tile onclick=\"show('pin')\">Airtime PIN<br><small>Generate code</small></div>")
BET_FORM="""<div class='card hidden' id=bet><h3>🎰 Betting Funding</h3><p class=msg>Below ₦1,000 charge ₦20. ₦1,000 and above charge ₦50.</p><select id=bcomp><option>Loading companies...</option></select><input id=bcust placeholder='Customer ID'><button onclick=verifyBet()>Verify Customer</button><p class=msg id=bname></p><input id=bamt type=number placeholder='Amount' oninput=betTotal()><p class=msg id=btotal></p><input id=bpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=bbtn onclick=fundBet()>Fund Account</button><p class=msg id=bmsg></p></div>"""
CABLE_FORM="""<div class='card hidden' id=cable><h3>📺 Cable TV</h3><p class=msg>Charge is ₦50. Verify Smartcard / IUC before paying.</p><select id=cprov onchange=loadCablePackages()><option>Loading...</option></select><input id=ccard type=tel placeholder='Smartcard / IUC number'><button onclick=verifyCable()>Verify Customer</button><p class=msg id=cname></p><select id=cpack onchange=cableTotal()><option>Loading packages...</option></select><p class=msg id=ctotal></p><input id=cphone type=tel placeholder='Phone number'><input id=cpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=cbtn onclick=buyCable()>Pay Cable TV</button><p class=msg id=cmsg></p></div>"""
ELEC_FORM="""<div class='card hidden' id=elec><h3>💡 Electricity</h3><p class=msg>Charge is ₦50. Minimum amount ₦500. Verify meter before paying.</p><select id=ecomp><option>Loading companies...</option></select><select id=etype><option value=01>Prepaid</option><option value=02>Postpaid</option></select><input id=emeter type=tel placeholder='Meter number'><button onclick=verifyMeter()>Verify Meter</button><p class=msg id=ename></p><input id=eamt type=number placeholder='Amount' oninput=elecTotal()><p class=msg id=etotal></p><input id=ephone type=tel placeholder='Phone number'><input id=epin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=ebtn onclick=buyElec()>Pay Electricity</button><div id=etoken></div><p class=msg id=emsg></p></div>"""
EXAM_FORM="""<div class='card hidden' id=exam><h3>🎓 Exam PINs</h3><p class=msg>Charge is ₦200. PIN will show here and also be sent to bot chat. Keep PIN secret.</p><select id=xpack onchange=examTotal()><option>Loading exam PINs...</option></select><p class=msg id=xtotal></p><input id=xphone type=tel placeholder='Phone number'><input id=xpin type=password inputmode=numeric maxlength=4 placeholder='4-digit PIN'><button id=xbtn onclick=buyExam()>Buy Exam PIN</button><div id=xdetails></div><p class=msg id=xmsg></p></div>"""
APP_HTML=APP_HTML.replace("<div class='card hidden' id=hist>",BET_FORM+CABLE_FORM+ELEC_FORM+EXAM_FORM+"<div class='card hidden' id=hist>")
APP_HTML=APP_HTML.replace("['air','dat','pin','hist'","['air','dat','pin','bet','cable','elec','exam','hist'")
APP_HTML=APP_HTML.replace("if(id=='hist')loadHistory();","if(id=='hist')loadHistory();if(id=='bet')loadBet();if(id=='cable')loadCable();if(id=='elec')loadElec();if(id=='exam')loadExam();")
BET_JS="""async function loadBet(){let d=await api('/api/betting/providers',{});bcomp.innerHTML=d.providers.length?d.providers.map(p=>'<option value="'+p.code+'">'+p.name+'</option>').join(''):'<option>No companies now</option>'}
async function verifyBet(){bname.innerText='Verifying...';let d=await api('/api/betting/verify',{company:bcomp.value,customer_id:bcust.value});bname.innerText=d.message||d.error}
function betTotal(){let a=Number(bamt.value)||0,c=a<1000?20:50;btotal.innerText=a?('₦'+a.toLocaleString()+' + ₦'+c+' charge = ₦'+(a+c).toLocaleString()):''}
async function fundBet(){bbtn.disabled=true;bmsg.innerText='Processing...';let d=await api('/api/betting/fund',{company:bcomp.value,company_name:bcomp.options[bcomp.selectedIndex].text,customer_id:bcust.value,amount:bamt.value,pin:bpin.value});bmsg.innerText=d.message||d.error;bpin.value='';bbtn.disabled=false;load()}
"""
CABLE_JS="""async function loadCable(){let d=await api('/api/cable/providers',{});cprov.innerHTML=d.providers.map(p=>'<option value="'+p.code+'">'+p.name+'</option>').join('');loadCablePackages()}
async function loadCablePackages(){cpack.innerHTML='<option>Loading packages...</option>';ctotal.innerText='';let d=await api('/api/cable/packages',{provider:cprov.value});if(!d.packages.length){cpack.innerHTML='<option>No packages now</option>';cmsg.innerText='No packages showing now. Try again.';return}cpack.innerHTML=d.packages.map(p=>'<option value="'+p.code+'" data-price="'+p.price+'">₦'+Number(p.price).toLocaleString()+' - '+p.name+'</option>').join('');cableTotal()}
async function verifyCable(){cname.innerText='Verifying...';let d=await api('/api/cable/verify',{provider:cprov.value,smartcard:ccard.value});cname.innerText=d.message||d.error}
function cableTotal(){let o=cpack.options[cpack.selectedIndex];if(!o||!o.dataset.price){ctotal.innerText='';return}let a=Number(o.dataset.price);ctotal.innerText='₦'+a.toLocaleString()+' + ₦50 charge = ₦'+(a+50).toLocaleString()}
async function buyCable(){cbtn.disabled=true;cmsg.innerText='Processing... Do not pay again.';let d=await api('/api/cable/buy',{provider:cprov.value,provider_name:cprov.options[cprov.selectedIndex].text,package:cpack.value,smartcard:ccard.value,phone:cphone.value,pin:cpin.value});cmsg.innerText=d.message||d.error;cpin.value='';cbtn.disabled=false;load()}
"""
ELEC_JS="""async function loadElec(){let d=await api('/api/electricity/companies',{});ecomp.innerHTML=d.companies.map(p=>'<option value="'+p.code+'">'+p.name+'</option>').join('')}
async function verifyMeter(){ename.innerText='Verifying...';let d=await api('/api/electricity/verify',{company:ecomp.value,meter_type:etype.value,meter_no:emeter.value});ename.innerText=d.message||d.error}
function elecTotal(){let a=Number(eamt.value)||0;etotal.innerText=a?('₦'+a.toLocaleString()+' + ₦50 charge = ₦'+(a+50).toLocaleString()):''}
function copyToken(t){if(navigator.clipboard){navigator.clipboard.writeText(t);emsg.innerText='Token copied.'}else{emsg.innerText='Copy this token: '+t}}
async function buyElec(){ebtn.disabled=true;etoken.innerHTML='';emsg.innerText='Processing... Do not pay again.';try{let d=await api('/api/electricity/buy',{company:ecomp.value,company_name:ecomp.options[ecomp.selectedIndex].text,meter_type:etype.value,meter_no:emeter.value,amount:eamt.value,phone:ephone.value,pin:epin.value});emsg.innerText=d.message||d.error||'';if(d.token){etoken.innerHTML='<div class=pinbox>'+d.token+'</div><button onclick="copyToken(\\''+d.token+'\\')">Copy Token</button>'}}catch(e){emsg.innerText='Network error. Check balance and bot chat before trying again.'}epin.value='';ebtn.disabled=false;load()}
"""
EXAM_JS="""async function loadExam(){let d=await api('/api/exam/packages',{});if(!d.packages||!d.packages.length){xpack.innerHTML='<option>No exam PINs now</option>';xmsg.innerText='No exam PINs showing now. Try again.';return}xpack.innerHTML=d.packages.map(p=>'<option value="'+p.code+'" data-price="'+p.price+'">₦'+Number(p.price).toLocaleString()+' - '+p.name+'</option>').join('');examTotal()}
function examTotal(){let o=xpack.options[xpack.selectedIndex];if(!o||!o.dataset.price){xtotal.innerText='';return}let a=Number(o.dataset.price);xtotal.innerText='₦'+a.toLocaleString()+' + ₦200 charge = ₦'+(a+200).toLocaleString()}
function copyExam(t){if(navigator.clipboard){navigator.clipboard.writeText(t);xmsg.innerText='Exam PIN copied.'}else{xmsg.innerText='Copy this: '+t}}
async function buyExam(){xbtn.disabled=true;xdetails.innerHTML='';xmsg.innerText='Processing... Do not pay again.';try{let d=await api('/api/exam/buy',{package:xpack.value,phone:xphone.value,pin:xpin.value});xmsg.innerText=d.message||d.error||'';if(d.details){xdetails.innerHTML='<div class=pinbox>'+d.details+'</div><button onclick="copyExam(\\''+d.details.replace(/'/g,'')+'\\')">Copy Exam PIN</button>'}}catch(e){xmsg.innerText='Network error. Check balance and bot chat before trying again.'}xpin.value='';xbtn.disabled=false;load()}
"""
APP_HTML=APP_HTML.replace("load();setInterval(load,10000)",BET_JS+CABLE_JS+ELEC_JS+EXAM_JS+"if(location.hash=='#bet')show('bet');if(location.hash=='#cable')show('cable');if(location.hash=='#elec')show('elec');if(location.hash=='#exam')show('exam');load();setInterval(load,10000)")
APP_HTML=APP_HTML.replace("</body></html>","""<style>
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}
@keyframes shine{0%{background-position:-200px 0}100%{background-position:200px 0}}
.tile,.banner,.prestige,.card{animation:fadeUp .55s ease both}
.tile:nth-child(2){animation-delay:.05s}.tile:nth-child(3){animation-delay:.1s}.tile:nth-child(4){animation-delay:.15s}.tile:nth-child(5){animation-delay:.2s}.tile:nth-child(6){animation-delay:.25s}.tile:nth-child(7){animation-delay:.3s}.tile:nth-child(8){animation-delay:.35s}.tile:nth-child(9){animation-delay:.4s}.tile:nth-child(10){animation-delay:.45s}
.tile:active,button:active{transform:scale(.97)}
.tile small{display:block;margin-top:6px;line-height:1.35}
.sub{transition:opacity .35s ease,transform .35s ease;min-height:22px}
.bal{background:linear-gradient(90deg,#fff,#9fd8b4,#fff);background-size:200px 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 3s linear infinite}
.benefit.locked{cursor:pointer}
.benefit.locked:after{content:'Tap to top up and unlock ›';display:block;margin-top:10px;color:#ffd700;font-weight:700}
.topupmsg{color:#ffd700;font-weight:700}
</style><script>
const phrases=['Airtime in seconds ⚡','Cheap data, instant delivery 📶','Fund betting wallet fast 🎯','Pay bills without stress 🌍','Level up with Prestige 👑'];
let phraseIndex=0;const subEl=document.querySelector('.sub');
if(subEl){subEl.innerText=phrases[0];setInterval(()=>{subEl.style.opacity=0;subEl.style.transform='translateY(6px)';setTimeout(()=>{phraseIndex=(phraseIndex+1)%phrases.length;subEl.innerText=phrases[phraseIndex];subEl.style.opacity=1;subEl.style.transform='translateY(0)'},350)},2600)}
const tileWords={'Buy Airtime':'Instant top-up, all networks','Buy Data':'Cheap plans, fast delivery','🎰 Betting':'Fund your betting wallet','💡 Electricity':'Get token instantly','📺 Cable TV':'DStv, GOtv, Startimes','🎓 Exam PINs':'WAEC PIN delivered here','Airtime PIN':'Generate code to sell or load','Transactions':'See your history','👑 Prestige':'Tap to top up and level up','🎮 Games':'Play and win, coming soon'};
document.querySelectorAll('.tile').forEach(t=>{let name=t.innerText.split('\\n')[0].trim();if(tileWords[name]){let small=t.querySelector('small');if(!small){small=document.createElement('small');t.appendChild(small)}small.innerText=tileWords[name]}});
const grid=document.querySelector('.grid');
if(grid&&!document.getElementById('eventsTile')){grid.insertAdjacentHTML('beforeend','<div class=tile id=eventsTile>🎟️ Events<br><small>Tickets, coming soon</small></div><div class=tile id=flightsTile>✈️ Flights<br><small>Book trips, coming soon</small></div>')}
const topupCard=[...document.querySelectorAll('.card')].find(c=>c.innerText.includes('Top Up Wallet'));
if(topupCard)topupCard.id='topupcard';
function moneyNum(text){let m=String(text).replace(/,/g,'').match(/₦(\\d+)/);return m?Number(m[1]):0}
function goTopup(need,label){if(topupCard){topupCard.scrollIntoView({behavior:'smooth',block:'start'})}if(need>0){amt.value=need;msg.innerHTML='<span class=topupmsg>Top up ₦'+need.toLocaleString()+' more'+(label?' to reach '+label:'')+' 👑</span>'}else{msg.innerHTML='<span class=topupmsg>Top up your wallet to level up 👑</span>'}setTimeout(()=>amt.focus(),600)}
function prestigeNeed(){return moneyNum(document.getElementById('pnext')?.innerText||'')}
const prestigeBtn=document.querySelector('.prestige button');
if(prestigeBtn){prestigeBtn.innerText='💰 Top Up to Level Up';prestigeBtn.onclick=e=>{e.stopPropagation();goTopup(prestigeNeed(),'your next level')}}
const prestigeSection=document.getElementById('prestige');
if(prestigeSection&&!document.getElementById('prestigeTopupBtn')){let b=document.createElement('button');b.id='prestigeTopupBtn';b.innerText='💰 Top Up to Level Up';b.onclick=()=>goTopup(prestigeNeed(),'your next level');prestigeSection.appendChild(b)}
function bindLocked(){let spent=moneyNum(document.getElementById('pspent')?.innerText||'');document.querySelectorAll('.benefit.locked').forEach(card=>{if(card.dataset.bound)return;card.dataset.bound='1';card.onclick=()=>{let target=moneyNum(card.innerText);let label=(card.querySelector('b')?.innerText||'next level').replace(/[^A-Za-z ]/g,'').trim();goTopup(Math.max(target-spent,0),label)}})}
setInterval(bindLocked,800);bindLocked();
</script></body></html>""")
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
  if PUBLIC_URL:b.append([{"text":"Open Bills World App","web_app":{"url":PUBLIC_URL+"/app"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,prestige_text(uid),b)
 elif data=="history":
  state.pop(uid,None);edit(chat,mid,history_text(uid),BACK_MENU)
 elif data=="settings":
  state.pop(uid,None);edit(chat,mid,"Settings\n\nChoose:",settings_buttons())
 elif data=="help":
  state.pop(uid,None);edit(chat,mid,HELP_TEXT,BACK_SETTINGS)
 elif data=="airtimepin":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"Open Bills World App","web_app":{"url":PUBLIC_URL+"/app"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"Airtime PIN Generator\n\nGenerate recharge PIN code to load later or sell.\n\nOpen Bills World App and tap Airtime PIN.",b)
 elif data=="resetpin":
  send_reset_code(uid);state[uid]={"step":"reset_code"}
  send(chat,"Reset PIN\n\nI sent a 6-digit code to your Telegram. Enter the code here:")
 elif data=="topup":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"Open Bills World App to Top Up","web_app":{"url":PUBLIC_URL+"/app"}}])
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
  if PUBLIC_URL:b.append([{"text":"🎰 Open Betting","web_app":{"url":PUBLIC_URL+"/app#bet"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"🎰 Betting Funding\n\nTap below, it will open Betting directly inside Bills World App.",b)
 elif data=="cabletv":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"📺 Open Cable TV","web_app":{"url":PUBLIC_URL+"/app#cable"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"📺 Cable TV\n\nCharge is ₦50.\n\nTap below, it will open Cable TV directly inside Bills World App.",b)
 elif data=="electricity":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"💡 Open Electricity","web_app":{"url":PUBLIC_URL+"/app#elec"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"💡 Electricity\n\nPrepaid and Postpaid. Charge is ₦50.\n\nTap below, it will open Electricity directly inside Bills World App.",b)
 elif data=="exams":
  state.pop(uid,None);b=[]
  if PUBLIC_URL:b.append([{"text":"🎓 Open Exam PINs","web_app":{"url":PUBLIC_URL+"/app#exam"}}])
  b.append(BACK_MENU[0]);edit(chat,mid,"🎓 Exam PINs\n\nWAEC and other exam PINs. Charge is ₦200.\n\nTap below, it will open Exam PINs directly inside Bills World App. PIN will also be sent to this chat.",b)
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
 if text.startswith("/start"):state.pop(uid,None);menu(chat,uid);return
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
  self.send_response(code);self.send_header("Content-Type",ctype);self.end_headers();self.wfile.write(data)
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
