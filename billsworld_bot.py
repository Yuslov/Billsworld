import os,time,uuid,threading,requests,json,hmac,hashlib,random
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler,HTTPServer
from wallet import DB,DB_OK,save,bal,add_balance,add_history,get_history
from Airtime import buy_airtime,NETWORKS
from data import buy_data,plans_for,get_plans
from recharge import generate_epin
from prestige import prestige
from betting import get_betting_providers,verify_betting_customer,fund_betting_account,betting_charge,betting_total
try:
 from wallet import deduct_balance
except Exception:
 def deduct_balance(u,a):add_balance(u,-int(a))
BOT=os.environ.get("BOT_TOKEN","");PS=os.environ.get("PAYSTACK_SECRET","");PK=os.environ.get("PAYSTACK_PUBLIC_KEY","")
URL=os.environ.get("RENDER_EXTERNAL_URL","").rstrip("/");TG="https://api.telegram.org/bot"+BOT;state={}
BACK=[[{"text":"Back","callback_data":"menu"}]];BACKS=[[{"text":"Back to Settings","callback_data":"settings"}]]
HELP="Bills World Help\n\nTop up in the app. Buy airtime, data, Airtime PIN or fund betting with your 4-digit PIN.\nBetting charge: below ₦1,000 is ₦50, ₦1,000 and above is ₦100.\nBalance is hidden for security. Prestige rises from completed trades only.\nReset PIN in Settings with the 6-digit code sent to Telegram.\nCheck phone and Customer ID well before PIN."
def spend(u):return sum(int(r.get("amount",0) or 0) for r in get_history(u) if r.get("kind") in ("Buy Airtime","Buy Data","Airtime PIN","Betting"))
def mypres(u):return prestige(spend(u))
def dprice(c):
 for p in get_plans():
  if str(p.get("code"))==str(c):return int(p.get("price",0) or 0)
 return 0
def phash(u,p):return hashlib.sha256((u+":"+p).encode()).hexdigest()
def haspin(u):return u in DB.setdefault("pins",{})
def checkpin(u,p):return haspin(u) and hmac.compare_digest(DB["pins"][u],phash(u,p))
def setpin(u,p):DB.setdefault("pins",{})[u]=phash(u,p);save()
def apppin(u,p):
 p=str(p or "").strip()
 if not(p.isdigit() and len(p)==4):return "Enter your 4-digit PIN"
 if not haspin(u):setpin(u,p);return None
 return None if checkpin(u,p) else "Wrong PIN. Cancelled."
def sendcode(u):
 c="{:06d}".format(random.randint(0,999999));DB.setdefault("reset_codes",{})[u]={"h":phash(u,c),"e":int(time.time())+300};save()
 send(u,"Bills World Reset PIN code: "+c+"\nExpires in 5 minutes. Do not share it.")
def checkcode(u,c):
 x=DB.setdefault("reset_codes",{}).get(u,{})
 return bool(x and x.get("e",0)>=time.time() and hmac.compare_digest(x.get("h",""),phash(u,str(c).strip())))
def short(p):return "₦{:,} - {}".format(p["price"],p.get("name","Data").replace(" - "," ")[:38])
def send(c,t,b=None):
 d={"chat_id":c,"text":t,"disable_web_page_preview":True}
 if b:d["reply_markup"]={"inline_keyboard":b}
 requests.post(TG+"/sendMessage",json=d,timeout=15)
def edit(c,m,t,b=None):
 d={"chat_id":c,"message_id":m,"text":t,"disable_web_page_preview":True}
 if b:d["reply_markup"]={"inline_keyboard":b}
 r=requests.post(TG+"/editMessageText",json=d,timeout=15)
 if not r.ok:send(c,t,b)
def buttons(shown=False):
 r=[]
 if URL:r.append([{"text":"Open Bills World App","web_app":{"url":URL+"/app"}}])
 r.append([{"text":"🙈 Hide Balance" if shown else "👁 Show Balance","callback_data":"hidebal" if shown else "showbal"}])
 r+=[[{"text":x,"callback_data":y}] for x,y in [("Top Up Wallet","topup"),("Buy Airtime","airtime"),("Buy Data","data"),("Airtime PIN","airtimepin"),("🎰 Betting","betting"),("👑 Prestige","prestige"),("Transactions","history")]]
 r.append([{"text":"My Balance","callback_data":"balance"},{"text":"Settings","callback_data":"settings"}]);return r
def mtext(u,shown=False):
 p=mypres(u);return "Bills World\nWallet balance: "+("₦{:,}".format(bal(u)) if shown else "₦****")+"\n{} Prestige: {}\n\nChoose service:".format(p["icon"],p["level"])
def menu(c,u):send(c,mtext(u),buttons()) if DB_OK else send(c,"Wallet unavailable. Try again shortly.")
def histtext(u):
 rows=get_history(u)
 if not rows:return "Transactions\n\nNo transaction yet."
 return "Transactions\n\n"+"\n\n".join("{}: {}\nAmount: ₦{:,}".format(r.get("kind",""),r.get("detail",""),int(r.get("amount",0))) for r in rows[:10])
def prestext(u):
 p=mypres(u);s="👑 Bills World Prestige\n\nYou are a {} Member\nCompleted trades: ₦{:,}\n".format(p["level"],p["spent"])
 s+=("Spend ₦{:,} more to reach {}".format(p["remaining"],p["next_level"]) if p["next_level"] else "Highest level 👑")
 return s+"\n\nBenefits:\n"+"\n".join("• "+b for b in p["benefits"])
def verify_topup(c,u,ref):
 for _ in range(180):
  time.sleep(10)
  if ref in DB["used"] or ref not in DB["pending"]:return
  try:d=requests.get("https://api.paystack.co/transaction/verify/"+ref,headers={"Authorization":"Bearer "+PS},timeout=20).json().get("data",{})
  except Exception:continue
  p=DB["pending"].get(ref,{})
  if d.get("status")=="success" and int(d.get("amount",0))>=int(p.get("amt",0))*100:
   DB["used"].append(ref);DB["pending"].pop(ref,None);save();add_balance(u,int(p["amt"]));add_history(u,"Top Up","Wallet top-up",int(p["amt"]))
   if c:send(c,"Top-up successful: ₦{:,}".format(int(p["amt"])),buttons())
   return
def topup(u,amt):
 ref="BW"+uuid.uuid4().hex[:16];DB["pending"][ref]={"uid":u,"amt":amt};save()
 r=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":"Bearer "+PS},json={"email":u+"@billsworld.example.com","amount":amt*100,"reference":ref},timeout=20).json()
 if not r.get("data",{}).get("authorization_url"):DB["pending"].pop(ref,None);save();return None
 threading.Thread(target=verify_topup,args=(None,u,ref),daemon=True).start()
 return {"ref":ref,"amount":amt,"email":u+"@billsworld.example.com","public_key":PK}
def valid(s):
 try:
  p=dict(parse_qsl(s,keep_blank_values=True));h=p.pop("hash","")
  k=hmac.new(b"WebAppData",BOT.encode(),hashlib.sha256).digest()
  x="\n".join(a+"="+p[a] for a in sorted(p))
  return str(json.loads(p["user"])["id"]) if hmac.compare_digest(hmac.new(k,x.encode(),hashlib.sha256).hexdigest(),h) else None
 except Exception:return None
HTML="""<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<script src='https://telegram.org/js/telegram-web-app.js'></script><script src='https://js.paystack.co/v1/inline.js'></script>
<style>body{font-family:Arial;background:#06110b;color:#fff;padding:18px;margin:0}.card,.tile{background:#0e2417;border:1px solid #1d5c38;border-radius:18px;padding:18px;margin:12px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{text-align:center;font-weight:700;margin:0}button{width:100%;padding:16px;border:0;border-radius:14px;background:#18b85c;color:#fff;font-size:17px;font-weight:700;margin-top:10px}input,select{width:100%;padding:15px;border-radius:12px;border:0;font-size:16px;margin:6px 0;box-sizing:border-box}.hidden{display:none}.msg{color:#b9f0cc;white-space:pre-wrap}.bal{font-size:38px;font-weight:800}.row{display:flex;justify-content:space-between;align-items:center}.eye,.gear{width:44px;height:44px;border-radius:50%;padding:0;margin:0}.prestige{background:linear-gradient(135deg,#151515,#3a2b00);border:1px solid #d4af37;border-radius:20px;padding:18px}.bar{height:12px;background:#333;border-radius:99px;overflow:hidden}.fill{height:100%;background:#ffd700}.pinbox{background:#fff;color:#000;padding:14px;border-radius:12px;font-size:22px;font-weight:800;text-align:center}</style>
<div class=row><div><h1>Bills World</h1><p>Airtime, Data, Betting and Wallet</p></div><button class=gear onclick="show('settings')">⚙</button></div>
<div class=card>Wallet balance<div class=row><div class=bal id=bal>₦****</div><button class=eye id=eye onclick=toggle()>👁</button></div></div>
<div class=prestige onclick="show('prestige')"><div>👑 Prestige</div><h2 id=plevel>Loading...</h2><div id=pspent></div><div class=bar><div class=fill id=pfill></div></div><div id=pnext></div><button>Explore Benefits</button></div>
<div class=grid style='margin-top:12px'>
<div class=tile onclick="show('air')">Buy Airtime</div><div class=tile onclick="show('dat')">Buy Data</div>
<div class=tile onclick="show('bet')">🎰 Betting<br><small>Fund account</small></div><div class=tile>Electricity<br><small>Coming soon</small></div>
<div class=tile>Cable TV<br><small>Coming soon</small></div><div class=tile onclick="show('pin')">Airtime PIN</div>
<div class=tile onclick="show('hist')">Transactions</div><div class=tile onclick="show('prestige')">👑 Prestige</div>
<div class=tile>🎮 Games<br><small>Coming soon</small></div></div>
<div class='card hidden' id=prestige><h3>👑 Prestige Benefits</h3><div id=benefits></div></div>
<div class='card hidden' id=air><h3>Buy Airtime</h3><select id=anet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><input id=aphone type=tel placeholder=Phone><input id=aamt type=number placeholder=Amount><input id=apin type=password maxlength=4 placeholder='4-digit PIN'><button onclick=buyAir()>Buy Now</button><p class=msg id=amsg></p></div>
<div class='card hidden' id=dat><h3>Buy Data</h3><select id=dnet onchange=plans()><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=dplan></select><input id=dphone type=tel placeholder=Phone><input id=dpin type=password maxlength=4 placeholder='4-digit PIN'><button onclick=buyData()>Buy Now</button><p class=msg id=dmsg></p></div>
<div class='card hidden' id=bet><h3>🎰 Betting Funding</h3><p class=msg>Below ₦1,000 charge ₦50. ₦1,000 and above charge ₦100.</p><select id=bcomp><option>Loading companies...</option></select><input id=bcust placeholder='Customer ID'><button onclick=verifyBet()>Verify Customer</button><p class=msg id=bname></p><input id=bamt type=number placeholder='Amount' oninput=betTotal()><p class=msg id=btotal></p><input id=bpin type=password maxlength=4 placeholder='4-digit PIN'><button id=bbtn onclick=fundBet()>Fund Account</button><p class=msg id=bmsg></p></div>
<div class='card hidden' id=pin><h3>Airtime PIN</h3><select id=pnet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=pamt><option>100</option><option>200</option><option>500</option><option>1000</option></select><select id=pqty><option>1</option><option>2</option><option>5</option><option>10</option></select><input id=ppin type=password maxlength=4 placeholder='4-digit PIN'><button id=pbtn onclick=genPin()>Generate PIN</button><div id=pins></div><p class=msg id=pmsg></p></div>
<div class='card hidden' id=hist><h3>Transactions</h3><div id=histlist class=msg></div></div>
<div class='card hidden' id=settings><h3>Settings</h3><button onclick="show('help')">Help</button><button onclick="show('reset')">Reset PIN</button></div>
<div class='card hidden' id=help><h3>Help</h3><p>Top up, then buy airtime, data, Airtime PIN or fund betting with your PIN. Betting charge is ₦50 below ₦1,000 and ₦100 from ₦1,000.</p><button onclick="show('settings')">Back</button></div>
<div class='card hidden' id=reset><h3>Reset PIN</h3><button onclick=sendCode()>Send Code to Telegram</button><input id=rcode maxlength=6 placeholder='6-digit code'><input id=newpin type=password maxlength=4 placeholder='New PIN'><input id=newpin2 type=password maxlength=4 placeholder='Confirm PIN'><button onclick=resetPin()>Reset PIN</button><p class=msg id=rmsg></p></div>
<div class=card><h3>Top Up Wallet</h3><input id=amt type=number placeholder=Amount><button onclick=pay()>Pay Securely</button><p class=msg id=msg></p></div>
<script>const tg=Telegram.WebApp;tg.ready();tg.expand();let bv=0,bs=false;
function toggle(){bs=!bs;bal.innerText=bs?'₦'+bv.toLocaleString():'₦****';eye.innerText=bs?'🙈':'👁'}
function show(id){['air','dat','bet','pin','hist','settings','help','reset','prestige'].forEach(x=>document.getElementById(x).classList.add('hidden'));let e=document.getElementById(id);e.classList.remove('hidden');if(id=='dat')plans();if(id=='bet')loadBet();if(id=='hist')loadHist();scrollTo(0,e.offsetTop-10)}
async function api(p,d){d.initData=tg.initData;let r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});return r.json()}
async function load(){let d=await api('/api/me',{});bv=+d.balance||0;if(bs)bal.innerText='₦'+bv.toLocaleString();let p=d.prestige;plevel.innerText=p.icon+' '+p.level+' Member';pspent.innerText='Completed trades: ₦'+p.spent.toLocaleString();pfill.style.width=p.progress+'%';pnext.innerText=p.next_level?'Spend ₦'+p.remaining.toLocaleString()+' more to reach '+p.next_level:'Highest level 👑';benefits.innerHTML=p.levels.map(l=>'<p><b>'+l.icon+' '+l.name+'</b> '+(l.unlocked?'✅':'🔒')+'<br><small>Complete ₦'+l.spend.toLocaleString()+'</small><br>'+l.benefits.join('<br>')+'</p>').join('');return bv}
async function buyAir(){amsg.innerText='Processing...';let d=await api('/api/airtime',{network:anet.value,phone:aphone.value,amount:aamt.value,pin:apin.value});amsg.innerText=d.message||d.error;apin.value='';load()}
async function plans(){dplan.innerHTML='<option>Loading...</option>';let d=await api('/api/plans',{network:dnet.value});dplan.innerHTML=d.plans.length?d.plans.map(p=>'<option value="'+p.code+'">₦'+p.price.toLocaleString()+' - '+p.name+'</option>').join(''):'<option>No plans now</option>'}
async function buyData(){dmsg.innerText='Processing...';let d=await api('/api/data',{network:dnet.value,plan:dplan.value,phone:dphone.value,pin:dpin.value});dmsg.innerText=d.message||d.error;dpin.value='';load()}
async function loadBet(){let d=await api('/api/betting/providers',{});bcomp.innerHTML=d.providers.length?d.providers.map(p=>'<option value="'+p.code+'">'+p.name+'</option>').join(''):'<option>No companies now</option>'}
async function verifyBet(){bname.innerText='Verifying...';let d=await api('/api/betting/verify',{company:bcomp.value,customer_id:bcust.value});bname.innerText=d.message||d.error}
function betTotal(){let a=+bamt.value||0,c=a<1000?50:100;btotal.innerText=a?'₦'+a.toLocaleString()+' + ₦'+c+' = ₦'+(a+c).toLocaleString():''}
async function fundBet(){bbtn.disabled=true;bmsg.innerText='Processing...';let d=await api('/api/betting/fund',{company:bcomp.value,company_name:bcomp.options[bcomp.selectedIndex].text,customer_id:bcust.value,amount:bamt.value,pin:bpin.value});bmsg.innerText=d.message||d.error;bpin.value='';bbtn.disabled=false;load()}
function copyPin(p){navigator.clipboard&&navigator.clipboard.writeText(p);pmsg.innerText='PIN copied: '+p}
async function genPin(){pbtn.disabled=true;pmsg.innerText='Generating...';let d=await api('/api/airtimepin',{network:pnet.value,amount:pamt.value,quantity:pqty.value,pin:ppin.value});let t=d.message||d.error||'',f=t.match(/\\b\\d{12,20}\\b/g)||[];pins.innerHTML=f.map(p=>'<div class=pinbox>'+p+'</div><button onclick="copyPin(\\''+p+'\\')">Copy PIN</button>').join('');pmsg.innerText=f.length?'PIN also sent to bot chat.':t;ppin.value='';pbtn.disabled=false;load()}
async function loadHist(){let d=await api('/api/history',{});histlist.innerHTML=d.rows.length?d.rows.map(r=>'<p><b>'+r.kind+'</b> ₦'+r.amount.toLocaleString()+'<br>'+r.detail+'</p>').join(''):'No transaction yet.'}
async function sendCode(){let d=await api('/api/resetpin/request',{});rmsg.innerText=d.message||d.error}
async function resetPin(){let d=await api('/api/resetpin',{code:rcode.value,new_pin:newpin.value,confirm_pin:newpin2.value});rmsg.innerText=d.message||d.error}
async function pay(){let a=+amt.value,start=await load(),d=await api('/api/topup',{amount:a});if(!d.ref){msg.innerText=d.error;return}msg.innerText='Waiting for payment...';let n=0,t=setInterval(async()=>{if(await load()>=start+a){clearInterval(t);msg.innerText='Top-up successful'}else if(++n>40)clearInterval(t)},3000);PaystackPop.setup({key:d.public_key,email:d.email,amount:d.amount*100,ref:d.ref}).openIframe()}
load();setInterval(load,10000)</script>"""
def clean(t):return str(t).replace("NGN ","₦").replace("NGN","₦")
def askpin(c,u,p,s):
 state[u]={"step":"pin" if haspin(u) else "newpin","p":p};send(c,s+"\n\nEnter your 4-digit PIN:" if haspin(u) else s+"\n\nCreate your 4-digit PIN:")
def finish(c,u,p):
 r=buy_airtime(u,p["n"],p["phone"],p["amt"]) if p["t"]=="air" else buy_data(u,p["n"],p["plan"],p["phone"])
 if r.get("message"):add_history(u,"Buy Airtime" if p["t"]=="air" else "Buy Data",p["detail"],p["amt"])
 state.pop(u,None);send(c,clean(r.get("message") or r.get("error")),buttons())
def callback(cb):
 u=str(cb["from"]["id"]);c=cb["message"]["chat"]["id"];m=cb["message"]["message_id"];d=cb["data"]
 requests.post(TG+"/answerCallbackQuery",json={"callback_query_id":cb["id"],"text":"₦{:,}".format(bal(u)) if d=="balance" else "","show_alert":d=="balance"},timeout=10)
 if not DB_OK:edit(c,m,"Wallet unavailable.");return
 if d=="menu":state.pop(u,None);edit(c,m,mtext(u),buttons())
 elif d in("showbal","hidebal"):edit(c,m,mtext(u,d=="showbal"),buttons(d=="showbal"))
 elif d=="settings":edit(c,m,"Settings",[[{"text":"Help","callback_data":"help"}],[{"text":"Reset PIN","callback_data":"resetpin"}],BACK[0]])
 elif d=="help":edit(c,m,HELP,BACKS)
 elif d=="history":edit(c,m,histtext(u),BACK)
 elif d=="prestige":edit(c,m,prestext(u),BACK)
 elif d=="resetpin":sendcode(u);state[u]={"step":"code"};send(c,"Enter the 6-digit code sent to Telegram:")
 elif d in("topup","airtimepin","betting"):
  b=[[{"text":"Open Bills World App","web_app":{"url":URL+"/app"}}],BACK[0]] if URL else BACK
  edit(c,m,"Open Bills World App and tap "+d.replace("topup","Top Up Wallet").replace("airtimepin","Airtime PIN").title()+".",b)
 elif d=="airtime":edit(c,m,"Choose network:",[[{"text":n,"callback_data":"airnet:"+k}] for k,n in NETWORKS.items()]+BACK)
 elif d.startswith("airnet:"):state[u]={"step":"aphone","n":d.split(":")[1]};edit(c,m,"Enter phone number:",BACK)
 elif d=="data":edit(c,m,"Choose network:",[[{"text":n,"callback_data":"datanet:"+k}] for k,n in NETWORKS.items()]+BACK)
 elif d.startswith("datanet:"):
  k=d.split(":")[1];ps=plans_for(k)[:30]
  edit(c,m,"Choose plan:",[[{"text":short(p),"callback_data":"plan:"+k+":"+p["code"]}] for p in ps]+BACK) if ps else edit(c,m,"No plans now.",BACK)
 elif d.startswith("plan:"):
  _,k,code=d.split(":");p=[x for x in get_plans(force=True) if x["code"]==code]
  if not p:edit(c,m,"Plan unavailable.",BACK);return
  state[u]={"step":"dphone","n":k,"plan":code,"amt":p[0]["price"],"s":short(p[0])};send(c,short(p[0])+"\nEnter phone number:")
def message(msg):
 u=str(msg["from"]["id"]);c=msg["chat"]["id"];t=msg.get("text","").strip()
 if t.startswith("/start"):state.pop(u,None);menu(c,u);return
 if t.startswith("/help"):send(c,HELP,BACKS);return
 if t.startswith("/prestige"):send(c,prestext(u),BACK);return
 if t.startswith("/history"):send(c,histtext(u),BACK);return
 s=state.get(u,{})
 if s.get("step")=="code":
  if not checkcode(u,t):state.pop(u,None);send(c,"Wrong or expired code.",buttons())
  else:state[u]={"step":"resetnew"};send(c,"Enter new 4-digit PIN:")
 elif s.get("step")=="resetnew":
  if len(t)!=4 or not t.isdigit():send(c,"PIN must be 4 numbers:")
  else:state[u]={"step":"resetconfirm","pin":t};send(c,"Enter new PIN again:")
 elif s.get("step")=="resetconfirm":
  if t!=s["pin"]:state.pop(u,None);send(c,"PIN did not match.",buttons())
  else:setpin(u,t);DB["reset_codes"].pop(u,None);save();state.pop(u,None);send(c,"PIN reset successful.",buttons())
 elif s.get("step")=="newpin":
  if len(t)!=4 or not t.isdigit():send(c,"PIN must be 4 numbers:")
  else:state[u]={"step":"confirm","p":s["p"],"pin":t};send(c,"Enter PIN again:")
 elif s.get("step")=="confirm":
  if t!=s["pin"]:state.pop(u,None);send(c,"PIN did not match.",buttons())
  else:setpin(u,t);finish(c,u,s["p"])
 elif s.get("step")=="pin":
  if checkpin(u,t):finish(c,u,s["p"])
  else:state.pop(u,None);send(c,"Wrong PIN. Cancelled.",buttons())
 elif s.get("step")=="aphone":
  if len(t)!=11 or not t.isdigit():send(c,"Enter correct 11-digit phone:")
  else:state[u]={"step":"aamt","n":s["n"],"phone":t};send(c,"Enter amount, minimum ₦50:")
 elif s.get("step")=="aamt":
  if not t.isdigit() or int(t)<50:send(c,"Enter amount from ₦50:")
  else:askpin(c,u,{"t":"air","n":s["n"],"phone":s["phone"],"amt":int(t),"detail":"{} ₦{} to {}".format(NETWORKS[s["n"]],t,s["phone"])},"Airtime ₦"+t+" to "+s["phone"])
 elif s.get("step")=="dphone":
  if len(t)!=11 or not t.isdigit():send(c,"Enter correct 11-digit phone:")
  else:askpin(c,u,{"t":"data","n":s["n"],"plan":s["plan"],"phone":t,"amt":s["amt"],"detail":"Data to "+t},s["s"]+" to "+t)
 else:menu(c,u)
def poll():
 off=0
 while True:
  try:
   for x in requests.get(TG+"/getUpdates",params={"timeout":30,"offset":off},timeout=40).json().get("result",[]):
    off=x["update_id"]+1
    if "callback_query" in x:callback(x["callback_query"])
    elif "message" in x:message(x["message"])
  except Exception:time.sleep(5)
class H(BaseHTTPRequestHandler):
 def reply(self,code,body,ct="application/json"):
  b=body.encode();self.send_response(code);self.send_header("Content-Type",ct);self.end_headers();self.wfile.write(b)
 def do_GET(self):self.reply(200,HTML if self.path.startswith("/app") else "Bills World running","text/html; charset=utf-8")
 def do_POST(self):
  try:b=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except Exception:b={}
  u=valid(b.get("initData",""))
  if not u or not DB_OK:self.reply(401,json.dumps({"error":"Open from Telegram bot"}));return
  p=self.path
  if p=="/api/me":self.reply(200,json.dumps({"balance":bal(u),"prestige":mypres(u)}))
  elif p=="/api/history":self.reply(200,json.dumps({"rows":[{"kind":r.get("kind",""),"detail":clean(r.get("detail","")),"amount":int(r.get("amount",0))} for r in get_history(u)]}))
  elif p=="/api/betting/providers":self.reply(200,json.dumps({"providers":get_betting_providers()}))
  elif p=="/api/betting/verify":
   ok,name=verify_betting_customer(str(b.get("company","")),str(b.get("customer_id","")))
   self.reply(200,json.dumps({"message":"Verified: "+name} if ok else {"error":name}))
  elif p=="/api/betting/fund":
   co=str(b.get("company",""));cust=str(b.get("customer_id","")).strip();amt=int(float(b.get("amount") or 0))
   prov=[x for x in get_betting_providers() if x["code"]==co]
   if not prov or not cust:self.reply(200,json.dumps({"error":"Choose company and enter Customer ID"}));return
   if amt<prov[0]["min"] or amt>prov[0]["max"]:self.reply(200,json.dumps({"error":"Amount must be ₦{:,} to ₦{:,}".format(prov[0]["min"],prov[0]["max"])}));return
   e=apppin(u,b.get("pin"))
   if e:self.reply(200,json.dumps({"error":e}));return
   total=betting_total(amt)
   if bal(u)<total:self.reply(200,json.dumps({"error":"Insufficient balance. Need ₦{:,}".format(total)}));return
   ok,name=verify_betting_customer(co,cust)
   if not ok:self.reply(200,json.dumps({"error":name}));return
   deduct_balance(u,total);status,res=fund_betting_account(co,cust,amt)
   if status=="failed":add_balance(u,total);self.reply(200,json.dumps({"error":"Funding failed. ₦{:,} refunded.".format(total)}));return
   add_history(u,"Betting","{} ₦{:,} to {}".format(str(b.get("company_name","Betting"))[:40],amt,cust),amt)
   self.reply(200,json.dumps({"message":("Processing. Do not fund again yet." if status=="pending" else "Betting funded ₦{:,}. Charge ₦{:,}. Total ₦{:,}.".format(amt,betting_charge(amt),total))}))
  elif p=="/api/airtimepin":
   e=apppin(u,b.get("pin"))
   if e:self.reply(200,json.dumps({"error":e}));return
   amt=int(b.get("amount") or 0);qty=int(b.get("quantity") or 0);r=generate_epin(u,str(b.get("network","")),amt,qty)
   if r.get("message"):add_history(u,"Airtime PIN","₦{:,} x {}".format(amt,qty),amt*qty)
   self.reply(200,json.dumps(r))
  elif p=="/api/resetpin/request":sendcode(u);self.reply(200,json.dumps({"message":"Code sent to Telegram."}))
  elif p=="/api/resetpin":
   if not checkcode(u,b.get("code","")):self.reply(200,json.dumps({"error":"Wrong or expired code."}))
   elif str(b.get("new_pin",""))!=str(b.get("confirm_pin","")) or len(str(b.get("new_pin","")))!=4:self.reply(200,json.dumps({"error":"PIN did not match."}))
   else:setpin(u,str(b["new_pin"]));DB["reset_codes"].pop(u,None);save();self.reply(200,json.dumps({"message":"PIN reset successful"}))
  elif p=="/api/topup":
   amt=int(b.get("amount") or 0);r=topup(u,amt) if amt>=100 else None
   self.reply(200,json.dumps(r or {"error":"Enter amount from ₦100"}))
  elif p=="/api/airtime":
   n=str(b.get("network",""));phone=str(b.get("phone",""));amt=int(b.get("amount") or 0)
   if n not in NETWORKS or len(phone)!=11 or amt<50:self.reply(200,json.dumps({"error":"Check network, phone and amount"}));return
   e=apppin(u,b.get("pin"))
   if e:self.reply(200,json.dumps({"error":e}));return
   r=buy_airtime(u,n,phone,amt)
   if r.get("message"):add_history(u,"Buy Airtime","{} ₦{:,} to {}".format(NETWORKS[n],amt,phone),amt)
   self.reply(200,json.dumps(r))
  elif p=="/api/plans":self.reply(200,json.dumps({"plans":[{"code":x["code"],"name":x.get("name","Data"),"price":x["price"]} for x in plans_for(str(b.get("network","01")))[:50]]}))
  elif p=="/api/data":
   n=str(b.get("network",""));phone=str(b.get("phone",""));plan=str(b.get("plan",""))
   if n not in NETWORKS or len(phone)!=11 or not plan:self.reply(200,json.dumps({"error":"Choose plan and check phone"}));return
   e=apppin(u,b.get("pin"))
   if e:self.reply(200,json.dumps({"error":e}));return
   r=buy_data(u,n,plan,phone)
   if r.get("message"):add_history(u,"Buy Data","Data to "+phone,dprice(plan))
   self.reply(200,json.dumps(r))
  else:self.reply(404,json.dumps({"error":"Not found"}))
 def log_message(self,*a):pass
if __name__=="__main__":
 threading.Thread(target=poll,daemon=True).start()
 HTTPServer(("0.0.0.0",int(os.environ.get("PORT",10000))),H).serve_forever()
