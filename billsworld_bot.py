import os, math, time, uuid, threading, requests, json, hmac, hashlib
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler, HTTPServer
from wallet import DB, DB_OK, save, bal, add_balance, deduct_balance
BOT_TOKEN=os.environ.get("BOT_TOKEN",""); VTU_USER_ID=os.environ.get("VTU_USER_ID",""); VTU_API_KEY=os.environ.get("VTU_API_KEY","")
PAYSTACK_SECRET=os.environ.get("PAYSTACK_SECRET",""); PAYSTACK_PUBLIC_KEY=os.environ.get("PAYSTACK_PUBLIC_KEY","")
PUBLIC_URL=os.environ.get("RENDER_EXTERNAL_URL","").rstrip("/")
TG=f"https://api.telegram.org/bot{BOT_TOKEN}"; CK="https://www.nellobytesystems.com"
NETWORKS={"01":"MTN","02":"Glo","03":"9mobile","04":"【entity-Airtel¦canonical_name=Airtel】"}; state={}; cache={"t":0,"plans":[]}
def send(chat,text,buttons=None):
 d={"chat_id":chat,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 requests.post(f"{TG}/sendMessage",json=d,timeout=15)
def edit(chat,mid,text,buttons=None):
 d={"chat_id":chat,"message_id":mid,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 r=requests.post(f"{TG}/editMessageText",json=d,timeout=15)
 if not r.ok:send(chat,text,buttons)
def menu_buttons():
 rows=[]
 if PUBLIC_URL:rows.append([{"text":"Open Bills World App","web_app":{"url":PUBLIC_URL+"/app"}}])
 rows+=[[{"text":"Top Up Wallet","callback_data":"topup"}],[{"text":"Buy Airtime","callback_data":"airtime"}],[{"text":"Buy Data","callback_data":"data"}],[{"text":"My Balance","callback_data":"balance"}]]
 return rows
def menu(chat,uid):
 if not DB_OK:send(chat,"Wallet temporarily unavailable. Try again shortly.");return
 send(chat,f"Bills World\nWallet balance: NGN {bal(uid):,}\n\nChoose service:",menu_buttons())
def selling_price(cost):return int(math.ceil((float(cost)*1.20)/50.0)*50)
def find_plans(obj,network=""):
 found=[]
 if isinstance(obj,dict):
  keys={str(k).lower():k for k in obj}
  pk=next((keys[k] for k in keys if "price" in k or "amount" in k or "cost" in k),None)
  ck=next((keys[k] for k in keys if "product_code" in k or "plan_code" in k or k in ("code","dataplan","id")),None)
  nk=next((keys[k] for k in keys if "product_name" in k or "plan_name" in k or k in ("name","plan","description","title")),None)
  netk=next((keys[k] for k in keys if "network" in k),None)
  if pk and ck and nk:
   try:
    cost=float(str(obj[pk]).replace(",","").replace("NGN","").strip())
    if cost>0:found.append({"network":str(obj.get(netk,network)) if netk else network,"code":str(obj[ck]),"name":str(obj[nk]),"cost":cost,"price":selling_price(cost)})
   except Exception:pass
  for k,v in obj.items():found+=find_plans(v,str(k))
 elif isinstance(obj,list):
  for x in obj:found+=find_plans(x,network)
 return found
def get_plans(force=False):
 if not force and time.time()-cache["t"]<300 and cache["plans"]:return cache["plans"]
 plans=[]
 for params in ({"UserID":VTU_USER_ID},{"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY}):
  try:
   r=requests.get(f"{CK}/APIDatabundlePlansV3.asp",params=params,timeout=20);plans=find_plans(r.json());print("plans found",len(plans),flush=True)
   if plans:break
  except Exception as e:print("plans error",type(e).__name__,flush=True)
 unique={}
 for p in plans:
  key=(p["network"].lower(),p["code"],p["name"])
  if key not in unique or p["cost"]<unique[key]["cost"]:unique[key]=p
 cache["plans"]=sorted(unique.values(),key=lambda x:x["price"]);cache["t"]=time.time();return cache["plans"]
def plan_matches(plan,code):
 n=plan["network"].lower();names={"01":["01","1","mtn"],"02":["02","2","glo"],"03":["03","3","9mobile","etisalat","t2"],"04":["04","4","【entity-airtel¦canonical_name=Airtel】"]}
 return any(x==n or x in n for x in names[code])
def plans_for(code):
 all_plans=get_plans();matched=[p for p in all_plans if plan_matches(p,code)]
 return matched if matched else all_plans
def ck_buy(endpoint,params):
 params.update({"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"RequestID":uuid.uuid4().hex[:20],"CallBackURL":"https://example.com/callback"})
 return requests.get(f"{CK}/{endpoint}",params=params,timeout=30).json()
def delivered(result):
 s=str(result).upper();return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s
def buy_airtime(uid,code,phone,amount):
 charge=int(round(amount*1.20))
 if bal(uid)<charge:return {"error":f"Insufficient balance. Need NGN {charge:,}, balance NGN {bal(uid):,}"}
 result=ck_buy("APIAirtimeV1.asp",{"MobileNetwork":code,"Amount":amount,"MobileNumber":phone})
 if not delivered(result):return {"error":"Delivery failed. Balance not charged."}
 deduct_balance(uid,charge);return {"message":f"Delivered {NETWORKS[code]} NGN {amount:,} airtime to {phone}","balance":bal(uid)}
def buy_data(uid,code,plan_code,phone):
 fresh=[p for p in get_plans(force=True) if p["code"]==plan_code]
 if not fresh:return {"error":"Plan not available now. Load plans again."}
 p=fresh[0]
 if bal(uid)<p["price"]:return {"error":f"Insufficient balance. Price NGN {p['price']:,}, balance NGN {bal(uid):,}"}
 result=ck_buy("APIDatabundleV1.asp",{"MobileNetwork":code,"DataPlan":plan_code,"MobileNumber":phone})
 if not delivered(result):return {"error":"Data delivery failed. Balance not charged."}
 deduct_balance(uid,p["price"]);return {"message":f"Delivered {p['name']} to {phone}","balance":bal(uid)}
def auto_verify(chat,uid,ref):
 for _ in range(180):
  time.sleep(10)
  if ref in DB["used"] or ref not in DB["pending"]:return
  try:r=requests.get(f"https://api.paystack.co/transaction/verify/{ref}",headers={"Authorization":f"Bearer {PAYSTACK_SECRET}"},timeout=20).json()
  except Exception:continue
  d=r.get("data",{});pending=DB["pending"].get(ref,{})
  if d.get("status")=="success" and int(d.get("amount",0))>=int(pending.get("amt",0))*100:
   DB["used"].append(ref);DB["pending"].pop(ref,None);save();add_balance(uid,int(pending["amt"]))
   if chat:send(chat,f"Top-up successful: NGN {int(pending['amt']):,}\nWallet balance: NGN {bal(uid):,}",menu_buttons())
   return
def start_topup(uid,amount,chat=None):
 ref="BW"+uuid.uuid4().hex[:16];DB["pending"][ref]={"uid":uid,"amt":amount};save()
 r=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":f"Bearer {PAYSTACK_SECRET}"},json={"email":f"{uid}@billsworld.example.com","amount":amount*100,"reference":ref},timeout=20).json()
 url=r.get("data",{}).get("authorization_url")
 if not url:DB["pending"].pop(ref,None);save();return None
 DB["pending"][ref]["url"]=url;save();threading.Thread(target=auto_verify,args=(chat,uid,ref),daemon=True).start()
 return {"ref":ref,"amount":amount,"email":f"{uid}@billsworld.example.com","public_key":PAYSTACK_PUBLIC_KEY,"pay_link":f"{PUBLIC_URL}/pay/{ref}" if PUBLIC_URL else url}
def valid_user(init_data):
 try:
  pairs=dict(parse_qsl(init_data,keep_blank_values=True));got=pairs.pop("hash","")
  check="\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
  secret=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
  if not hmac.compare_digest(hmac.new(secret,check.encode(),hashlib.sha256).hexdigest(),got):return None
  return str(json.loads(pairs["user"])["id"])
 except Exception:return None
APP_HTML="""<!doctype html><html><head><meta charset='utf-8'><meta name=viewport content='width=device-width,initial-scale=1'><script src='https://telegram.org/js/telegram-web-app.js'></script><script src='https://js.paystack.co/v1/inline.js'></script><style>*{box-sizing:border-box}body{font-family:-apple-system,Arial;background:#06110b;color:#fff;padding:18px;margin:0}h1{margin:6px 0 2px;font-size:30px}.sub{color:#9fd8b4;margin-bottom:16px}.card{background:linear-gradient(135deg,#0d3b22,#082416);border:1px solid #1d5c38;border-radius:20px;padding:18px;margin:12px 0}.bal{font-size:38px;font-weight:800;margin-top:6px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{background:#0e2417;border:1px solid #1d5c38;border-radius:18px;padding:18px;text-align:center;font-weight:700}button{width:100%;padding:16px;border:0;border-radius:14px;background:#18b85c;color:#fff;font-size:17px;font-weight:700;margin-top:10px}input,select{width:100%;padding:15px;border-radius:12px;border:0;font-size:16px;margin:6px 0}.msg{color:#b9f0cc}.hidden{display:none}</style></head><body><h1>Bills World</h1><div class=sub>Airtime, Data and Wallet</div><div class=card>Wallet balance<div class=bal id=bal>NGN ...</div></div><div class=grid><div class=tile onclick="show('air')">Buy Airtime</div><div class=tile onclick="show('dat')">Buy Data</div><div class=tile>Electricity<br><small>Coming soon</small></div><div class=tile>Cable TV<br><small>Coming soon</small></div></div><div class='card hidden' id=air><h3>Buy Airtime</h3><select id=anet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><input id=aphone type=tel placeholder='Phone e.g. 08012345678'><input id=aamt type=number placeholder='Amount e.g. 100'><button onclick=buyAir()>Buy Airtime Now</button><p class=msg id=amsg></p></div><div class='card hidden' id=dat><h3>Buy Data</h3><select id=dnet onchange=loadPlans()><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04>Airtel</option></select><select id=dplan><option>Loading plans...</option></select><input id=dphone type=tel placeholder='Phone e.g. 08012345678'><button onclick=buyData()>Buy Data Now</button><p class=msg id=dmsg></p></div><div class=card><h3>Top Up Wallet</h3><input id=amt type=number placeholder='Amount e.g. 500'><button onclick=topup()>Pay Securely</button><p class=msg id=msg></p></div><script>const tg=Telegram.WebApp;tg.ready();tg.expand();function show(id){document.getElementById('air').classList.add('hidden');document.getElementById('dat').classList.add('hidden');document.getElementById(id).classList.remove('hidden');if(id=='dat')loadPlans()}async function api(path,data){data.initData=tg.initData;let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});return await r.json()}async function load(){let d=await api('/api/me',{});document.getElementById('bal').innerText='NGN '+Number(d.balance||0).toLocaleString()}async function buyAir(){let m=document.getElementById('amsg');m.innerText='Processing...';let d=await api('/api/airtime',{network:document.getElementById('anet').value,phone:document.getElementById('aphone').value,amount:document.getElementById('aamt').value});m.innerText=d.message||d.error||'Failed';load()}async function loadPlans(){let s=document.getElementById('dplan');s.innerHTML='<option>Loading plans...</option>';let d=await api('/api/plans',{network:document.getElementById('dnet').value});if(!d.plans||!d.plans.length){s.innerHTML='<option value="">No plans from API now</option>';document.getElementById('dmsg').innerText=d.error||'';return}s.innerHTML=d.plans.map(p=>'<option value="'+p.code+'">'+p.name+' - NGN '+p.price.toLocaleString()+'</option>').join('')}async function buyData(){let m=document.getElementById('dmsg');m.innerText='Processing...';let d=await api('/api/data',{network:document.getElementById('dnet').value,plan:document.getElementById('dplan').value,phone:document.getElementById('dphone').value});m.innerText=d.message||d.error||'Failed';load()}async function topup(){let a=document.getElementById('amt').value;document.getElementById('msg').innerText='Preparing payment...';let d=await api('/api/topup',{amount:a});if(!d.ref){document.getElementById('msg').innerText=d.error||'Failed';return}if(d.public_key&&window.PaystackPop){let h=PaystackPop.setup({key:d.public_key,email:d.email,amount:d.amount*100,ref:d.ref,callback:function(){document.getElementById('msg').innerText='Payment received. Crediting automatically...';setTimeout(load,12000)},onClose:function(){document.getElementById('msg').innerText='Payment window closed.'}});h.openIframe()}else{tg.openLink(d.pay_link)}}load();setInterval(load,10000)</script></body></html>"""
def handle_callback(cb):
 uid=str(cb["from"]["id"]);chat=cb["message"]["chat"]["id"];mid=cb["message"]["message_id"];data=cb["data"]
 requests.post(f"{TG}/answerCallbackQuery",json={"callback_query_id":cb["id"]},timeout=10)
 if not DB_OK:edit(chat,mid,"Wallet temporarily unavailable.");return
 if data in ("balance","menu"):state.pop(uid,None);edit(chat,mid,f"Bills World\nWallet balance: NGN {bal(uid):,}\n\nChoose service:",menu_buttons())
 elif data=="topup":state[uid]={"step":"topup_amount"};edit(chat,mid,"Enter top-up amount. Example: 500",[[{"text":"Back","callback_data":"menu"}]])
 elif data=="airtime":
  b=[[{"text":n,"callback_data":f"airnet:{c}"}] for c,n in NETWORKS.items()];b.append([{"text":"Back","callback_data":"menu"}]);edit(chat,mid,"Choose airtime network:",b)
 elif data.startswith("airnet:"):state[uid]={"step":"airtime_phone","network":data.split(":")[1]};edit(chat,mid,"Enter phone number for airtime:",[[{"text":"Back","callback_data":"airtime"}]])
 elif data=="data":
  b=[[{"text":n,"callback_data":f"datanet:{c}"}] for c,n in NETWORKS.items()];b.append([{"text":"Back","callback_data":"menu"}]);edit(chat,mid,"Choose data network:",b)
 elif data.startswith("datanet:"):
  code=data.split(":")[1]
  try:plans=plans_for(code)[:30]
  except Exception:plans=[]
  if not plans:edit(chat,mid,"No data plans returned from API right now. Try again in 5 minutes.",[[{"text":"Back","callback_data":"data"}]]);return
  b=[[{"text":f"{p['name'][:45]} - NGN {p['price']:,}", "callback_data":f"plan:{code}:{p['code']}:{p['price']}"}] for p in plans];b.append([{"text":"Back","callback_data":"data"}]);edit(chat,mid,f"Choose {NETWORKS[code]} data plan:",b)
 elif data.startswith("plan:"):
  _,code,plan_code,price=data.split(":");fresh=[p for p in get_plans(force=True) if p["code"]==plan_code]
  if not fresh:edit(chat,mid,"Plan no longer available.",[[{"text":"Back","callback_data":"data"}]]);return
  p=fresh[0];state[uid]={"step":"data_phone","network":code,"plan":plan_code,"price":p["price"],"name":p["name"]}
  edit(chat,mid,f"{p['name']} - NGN {p['price']:,}\nEnter phone number for data:",[[{"text":"Back","callback_data":"data"}]])
def handle_message(msg):
 uid=str(msg["from"]["id"]);chat=msg["chat"]["id"];text=msg.get("text","").strip()
 if not DB_OK:send(chat,"Wallet temporarily unavailable.");return
 if text.startswith("/start"):state.pop(uid,None);menu(chat,uid);return
 st=state.get(uid,{})
 if st.get("step")=="topup_amount":
  if not text.isdigit() or int(text)<100:send(chat,"Enter amount from NGN 100 upward.");return
  info=start_topup(uid,int(text),chat);state.pop(uid,None)
  if not info:send(chat,"Top-up failed. Try again.");return
  send(chat,f"Top up NGN {int(text):,}\nTap Pay below. Wallet credits automatically:",[[{"text":f"Pay NGN {int(text):,}","url":info["pay_link"]}]])
 elif st.get("step")=="airtime_phone":
  if not(text.isdigit() and len(text)==11):send(chat,"Enter correct 11-digit phone number.");return
  state[uid]={"step":"airtime_amount","network":st["network"],"phone":text};send(chat,"Enter airtime amount. Minimum NGN 50. You pay amount + 20%.")
 elif st.get("step")=="airtime_amount":
  if not text.isdigit() or int(text)<50:send(chat,"Enter amount from NGN 50 upward.");return
  r=buy_airtime(uid,st["network"],st["phone"],int(text));state.pop(uid,None);send(chat,r.get("message") or r.get("error"));menu(chat,uid)
 elif st.get("step")=="data_phone":
  if not(text.isdigit() and len(text)==11):send(chat,"Enter correct 11-digit phone number.");return
  r=buy_data(uid,st["network"],st["plan"],text);state.pop(uid,None);send(chat,r.get("message") or r.get("error"));menu(chat,uid)
 else:menu(chat,uid)
def poll():
 offset=0
 while True:
  try:
   r=requests.get(f"{TG}/getUpdates",params={"timeout":30,"offset":offset},timeout=40).json()
   for u in r.get("result",[]):
    offset=u["update_id"]+1
    if "callback_query" in u:handle_callback(u["callback_query"])
    elif "message" in u:handle_message(u["message"])
  except Exception as e:print("poll error",type(e).__name__,flush=True);time.sleep(5)
class Handler(BaseHTTPRequestHandler):
 def reply(self,code,body,ctype="application/json"):
  data=body.encode() if isinstance(body,str) else body;self.send_response(code);self.send_header("Content-Type",ctype);self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path.startswith("/pay/"):
   ref=self.path.split("/pay/",1)[1].strip("/");url=DB["pending"].get(ref,{}).get("url")
   if url:self.send_response(302);self.send_header("Location",url);self.end_headers();return
  if self.path.startswith("/app"):self.reply(200,APP_HTML,"text/html; charset=utf-8");return
  self.reply(200,"Bills World bot running","text/plain; charset=utf-8")
 def do_POST(self):
  try:body=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except Exception:body={}
  uid=valid_user(body.get("initData",""))
  if not uid or not DB_OK:self.reply(401,json.dumps({"error":"Open from Telegram bot"}));return
  if self.path=="/api/me":self.reply(200,json.dumps({"balance":bal(uid)}))
  elif self.path=="/api/topup":
   amount=int(body.get("amount") or 0)
   if amount<100:self.reply(400,json.dumps({"error":"Enter amount from NGN 100 upward"}));return
   info=start_topup(uid,amount);self.reply(200,json.dumps(info if info else {"error":"Top-up failed"}))
  elif self.path=="/api/airtime":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip();amount=int(body.get("amount") or 0)
   if code not in NETWORKS or not(phone.isdigit() and len(phone)==11) or amount<50:self.reply(200,json.dumps({"error":"Enter network, correct 11-digit phone, amount from NGN 50"}));return
   self.reply(200,json.dumps(buy_airtime(uid,code,phone,amount)))
  elif self.path=="/api/plans":
   code=str(body.get("network","01"));plans=[{"code":p["code"],"name":p["name"],"price":p["price"]} for p in plans_for(code)][:50]
   self.reply(200,json.dumps({"plans":plans,"error":"" if plans else "No data plans returned from API right now"}))
  elif self.path=="/api/data":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip();plan=str(body.get("plan",""))
   if code not in NETWORKS or not plan or not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Choose plan and enter correct 11-digit phone"}));return
   self.reply(200,json.dumps(buy_data(uid,code,plan,phone)))
  else:self.reply(404,json.dumps({"error":"Not found"}))
 def log_message(self,*args):pass
if __name__=="__main__":
 print("Bills World bot starting",flush=True);threading.Thread(target=poll,daemon=True).start();HTTPServer(("0.0.0.0",int(os.environ.get("PORT",10000))),Handler).serve_forever()
