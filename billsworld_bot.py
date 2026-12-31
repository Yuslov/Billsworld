import os,time,uuid,threading,requests,json,hmac,hashlib
from urllib.parse import parse_qsl
from http.server import BaseHTTPRequestHandler,HTTPServer
from wallet import DB,DB_OK,save,bal,add_balance
from Airtime import buy_airtime,NETWORKS
from data import buy_data,plans_for,get_plans
from withdraw import withdraw_fee,get_banks,resolve_account,create_withdrawal,approve_withdrawal,reject_withdrawal,find_withdrawal
BOT_TOKEN=os.environ.get("BOT_TOKEN","")
PAYSTACK_SECRET=os.environ.get("PAYSTACK_SECRET","")
PAYSTACK_PUBLIC_KEY=os.environ.get("PAYSTACK_PUBLIC_KEY","")
OWNER_ID=os.environ.get("OWNER_ID","")
PUBLIC_URL=os.environ.get("RENDER_EXTERNAL_URL","").rstrip("/")
TG="https://api.telegram.org/bot"+BOT_TOKEN
state={}
BACK_MENU=[[{"text":"Back","callback_data":"menu"}]]
BACK_DATA=[[{"text":"Back","callback_data":"data"}]]
BACK_AIR=[[{"text":"Back","callback_data":"airtime"}]]
BANKS=[("OPay","999992"),("PalmPay","999991"),("Moniepoint","50515"),("Kuda","50211"),("GTBank","058"),("Access Bank","044"),("FirstBank","011"),("UBA","033"),("Zenith Bank","057"),("FCMB","214")]
def send(chat,text,buttons=None):
 d={"chat_id":chat,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 requests.post(TG+"/sendMessage",json=d,timeout=15)
def edit(chat,mid,text,buttons=None):
 d={"chat_id":chat,"message_id":mid,"text":text,"disable_web_page_preview":True}
 if buttons:d["reply_markup"]={"inline_keyboard":buttons}
 r=requests.post(TG+"/editMessageText",json=d,timeout=15)
 if not r.ok:send(chat,text,buttons)
def menu_buttons():
 rows=[]
 if PUBLIC_URL:rows.append([{"text":"Open Bills World App","web_app":{"url":PUBLIC_URL+"/app"}}])
 rows+=[[{"text":"Top Up Wallet","callback_data":"topup"}],[{"text":"Buy Airtime","callback_data":"airtime"}],[{"text":"Buy Data","callback_data":"data"}],[{"text":"Withdraw to Bank","callback_data":"withdraw"}],[{"text":"My Balance","callback_data":"balance"}]]
 return rows
def menu(chat,uid):
 if not DB_OK:send(chat,"Wallet temporarily unavailable. Try again shortly.");return
 send(chat,"Bills World\nWallet balance: NGN {:,}\n\nChoose service:".format(bal(uid)),menu_buttons())
def notify_owner(w):
 if not OWNER_ID:return
 text="New withdrawal request\nID: "+w["id"]+"\nAmount: NGN {:,}\nFee: NGN {:,}\nTo: {} - {} {}".format(w["amount"],w["fee"],w["account_name"],w["bank_name"],w["account_number"])
 send(OWNER_ID,text,[[{"text":"Approve and Send","callback_data":"wdapprove:"+w["id"]}],[{"text":"Reject and Refund","callback_data":"wdreject:"+w["id"]}]])
def auto_verify(chat,uid,ref):
 for _ in range(180):
  time.sleep(10)
  if ref in DB["used"] or ref not in DB["pending"]:return
  try:r=requests.get("https://api.paystack.co/transaction/verify/"+ref,headers={"Authorization":"Bearer "+PAYSTACK_SECRET},timeout=20).json()
  except Exception:continue
  d=r.get("data",{});pending=DB["pending"].get(ref,{})
  if d.get("status")=="success" and int(d.get("amount",0))>=int(pending.get("amt",0))*100:
   DB["used"].append(ref);DB["pending"].pop(ref,None);save();add_balance(uid,int(pending["amt"]))
   if chat:send(chat,"Top-up successful: NGN {:,}\nWallet balance: NGN {:,}".format(int(pending["amt"]),bal(uid)),menu_buttons())
   return
def start_topup(uid,amount,chat=None):
 ref="BW"+uuid.uuid4().hex[:16];DB["pending"][ref]={"uid":uid,"amt":amount};save()
 r=requests.post("https://api.paystack.co/transaction/initialize",headers={"Authorization":"Bearer "+PAYSTACK_SECRET},json={"email":uid+"@billsworld.example.com","amount":amount*100,"reference":ref},timeout=20).json()
 url=r.get("data",{}).get("authorization_url")
 if not url:DB["pending"].pop(ref,None);save();return None
 DB["pending"][ref]["url"]=url;save()
 threading.Thread(target=auto_verify,args=(chat,uid,ref),daemon=True).start()
 return {"ref":ref,"amount":amount,"balance":bal(uid),"email":uid+"@billsworld.example.com","public_key":PAYSTACK_PUBLIC_KEY,"pay_link":(PUBLIC_URL+"/pay/"+ref) if PUBLIC_URL else url}
def valid_user(init_data):
 try:
  pairs=dict(parse_qsl(init_data,keep_blank_values=True));got=pairs.pop("hash","")
  check="\n".join(k+"="+pairs[k] for k in sorted(pairs))
  secret=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
  if not hmac.compare_digest(hmac.new(secret,check.encode(),hashlib.sha256).hexdigest(),got):return None
  return str(json.loads(pairs["user"])["id"])
 except Exception:return None
APP_HTML="""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><script src='https://telegram.org/js/telegram-web-app.js'></script><script src='https://js.paystack.co/v1/inline.js'></script><style>*{box-sizing:border-box}body{font-family:Arial;background:#06110b;color:#fff;padding:18px;margin:0}h1{font-size:30px;margin:6px 0}.sub{color:#9fd8b4}.card{background:#0d2b1a;border:1px solid #1d5c38;border-radius:20px;padding:18px;margin:12px 0}.bal{font-size:38px;font-weight:800}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.tile{background:#0e2417;border:1px solid #1d5c38;border-radius:18px;padding:18px;text-align:center;font-weight:700}button{width:100%;padding:16px;border:0;border-radius:14px;background:#18b85c;color:#fff;font-size:17px;font-weight:700;margin-top:10px}input,select{width:100%;padding:15px;border-radius:12px;border:0;font-size:16px;margin:6px 0}.msg{color:#b9f0cc}.hidden{display:none}</style></head><body><h1>Bills World</h1><div class=sub>Airtime, Data and Wallet</div><div class=card>Wallet balance<div class=bal id=bal>NGN ...</div></div><div class=grid><div class=tile onclick="show('air')">Buy Airtime</div><div class=tile onclick="show('dat')">Buy Data</div><div class=tile onclick="show('wd')">Withdraw</div><div class=tile>Electricity<br><small>Coming soon</small></div></div><div class='card hidden' id=air><h3>Buy Airtime</h3><select id=anet><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04> 【entity-Airtel¦canonical_name=Airtel】</option></select><input id=aphone type=tel placeholder=Phone><input id=aamt type=number placeholder=Amount><button onclick=buyAir()>Buy Airtime Now</button><p class=msg id=amsg></p></div><div class='card hidden' id=dat><h3>Buy Data</h3><select id=dnet onchange=loadPlans()><option value=01>MTN</option><option value=02>Glo</option><option value=03>9mobile</option><option value=04> 【entity-Airtel¦canonical_name=Airtel】</option></select><select id=dplan><option>Loading plans...</option></select><input id=dphone type=tel placeholder=Phone><button onclick=buyData()>Buy Data Now</button><p class=msg id=dmsg></p></div><div class='card hidden' id=wd><h3>Withdraw to Bank</h3><select id=wbank><option>Loading banks...</option></select><input id=wacct type=tel maxlength=10 placeholder='Account number'><button onclick=resolveAcct()>Check Account Name</button><p class=msg id=wname></p><input id=wamt type=number placeholder='Amount' oninput=showFee()><p class=msg id=wfee>Fee: under 500 is NGN 20, 500 and above is NGN 50</p><button onclick=withdraw()>Withdraw Now</button><p class=msg id=wmsg></p></div><div class=card><h3>Top Up Wallet</h3><input id=amt type=number placeholder=Amount><button onclick=topup()>Pay Securely</button><p class=msg id=msg></p></div><script>const tg=Telegram.WebApp;tg.ready();tg.expand();let acctName='';function show(id){air.classList.add('hidden');dat.classList.add('hidden');wd.classList.add('hidden');document.getElementById(id).classList.remove('hidden');if(id=='dat')loadPlans();if(id=='wd')loadBanks()}async function api(p,d){d.initData=tg.initData;let r=await fetch(p,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});return r.json()}async function load(){let d=await api('/api/me',{});let b=Number(d.balance||0);bal.innerText='NGN '+b.toLocaleString();return b}async function buyAir(){amsg.innerText='Processing...';let d=await api('/api/airtime',{network:anet.value,phone:aphone.value,amount:aamt.value});amsg.innerText=d.message||d.error;load()}async function loadPlans(){dplan.innerHTML='<option>Loading...</option>';let d=await api('/api/plans',{network:dnet.value});if(!d.plans.length){dplan.innerHTML='<option>No plans now</option>';dmsg.innerText=d.error;return}dplan.innerHTML=d.plans.map(p=>'<option value="'+p.code+'">'+p.name+' - NGN '+p.price+'</option>').join('')}async function buyData(){dmsg.innerText='Processing...';let d=await api('/api/data',{network:dnet.value,plan:dplan.value,phone:dphone.value});dmsg.innerText=d.message||d.error;load()}async function loadBanks(){if(wbank.options.length>1)return;let d=await api('/api/banks',{});wbank.innerHTML=d.banks.map(b=>'<option value="'+b.code+'|'+b.name+'">'+b.name+'</option>').join('')}async function resolveAcct(){wname.innerText='Checking...';acctName='';let parts=wbank.value.split('|');let d=await api('/api/resolve',{bank_code:parts[0],account_number:wacct.value});acctName=d.account_name||'';wname.innerText=acctName?('Account name: '+acctName):(d.error||'Account not found')}function showFee(){let a=Number(wamt.value||0);let f=a<500?20:50;wfee.innerText=a?('Withdraw NGN '+a.toLocaleString()+' + fee NGN '+f+' = NGN '+(a+f).toLocaleString()+' from wallet'):'Fee: under 500 is NGN 20, 500 and above is NGN 50'}async function withdraw(){if(!acctName){await resolveAcct();if(!acctName)return}wmsg.innerText='Processing...';let parts=wbank.value.split('|');let d=await api('/api/withdraw',{bank_code:parts[0],bank_name:parts[1],account_number:wacct.value,account_name:acctName,amount:wamt.value});wmsg.innerText=d.message||d.error;load()}function watchTopup(start,amount){msg.innerText='Waiting for payment confirmation...';let n=0;let t=setInterval(async()=>{n++;let now=await load();if(now>=start+amount){clearInterval(t);msg.innerText='Top-up successful: NGN '+amount.toLocaleString();amt.value=''}else if(n>=40){clearInterval(t);msg.innerText='If you paid, balance will update automatically.'}},3000)}async function topup(){try{msg.innerText='Preparing...';let amount=Number(amt.value);let start=await load();let d=await api('/api/topup',{amount:amount});if(!d.ref){msg.innerText=d.error||'Top-up failed';return}watchTopup(start,amount);if(d.public_key){PaystackPop.setup({key:d.public_key,email:d.email,amount:d.amount*100,ref:d.ref,callback:()=>{msg.innerText='Payment received. Crediting automatically...'}}).openIframe()}else tg.openLink(d.pay_link)}catch(e){msg.innerText='Top-up failed. Try again.'}}load();setInterval(load,10000)</script></body></html>"""
def handle_callback(cb):
 uid=str(cb["from"]["id"]);chat=cb["message"]["chat"]["id"];mid=cb["message"]["message_id"];data=cb["data"]
 requests.post(TG+"/answerCallbackQuery",json={"callback_query_id":cb["id"]},timeout=10)
 if not DB_OK:edit(chat,mid,"Wallet temporarily unavailable.");return
 if data.startswith("wdapprove:") or data.startswith("wdreject:"):
  if OWNER_ID and uid!=OWNER_ID:edit(chat,mid,"Owner only.");return
  wid=data.split(":",1)[1]
  r=approve_withdrawal(wid) if data.startswith("wdapprove:") else reject_withdrawal(wid)
  edit(chat,mid,r.get("message") or r.get("error"))
  w=find_withdrawal(wid)
  if w and r.get("message"):
   send(w["uid"],"Withdrawal "+w["status"]+": NGN {:,} to {} {} {}".format(w["amount"],w["account_name"],w["bank_name"],w["account_number"]))
  return
 if data in ("balance","menu"):
  state.pop(uid,None);edit(chat,mid,"Bills World\nWallet balance: NGN {:,}\n\nChoose service:".format(bal(uid)),menu_buttons())
 elif data=="topup":
  state[uid]={"step":"topup_amount"};edit(chat,mid,"Enter top-up amount. Example: 500",BACK_MENU)
 elif data=="withdraw":
  state[uid]={"step":"wd_amount"};edit(chat,mid,"Withdraw to bank\nFee: under NGN 500 is NGN 20, NGN 500 and above is NGN 50\n\nEnter withdrawal amount. Minimum NGN 100:",BACK_MENU)
 elif data.startswith("wdbank:"):
  parts=data.split(":");code=parts[1];name=":".join(parts[2:])
  st=state.get(uid,{});st.update({"step":"wd_account","bank_code":code,"bank_name":name});state[uid]=st
  edit(chat,mid,"Enter 10-digit "+name+" account number:",BACK_MENU)
 elif data=="wdconfirm":
  st=state.get(uid,{})
  r=create_withdrawal(uid,st.get("bank_code",""),st.get("bank_name",""),st.get("account_number",""),st.get("account_name",""),st.get("amount",0))
  state.pop(uid,None);edit(chat,mid,r.get("message") or r.get("error"),menu_buttons())
  if r.get("id"):notify_owner(find_withdrawal(r["id"]))
 elif data=="airtime":
  b=[[{"text":n,"callback_data":"airnet:"+c}] for c,n in NETWORKS.items()];b.append(BACK_MENU[0]);edit(chat,mid,"Choose airtime network:",b)
 elif data.startswith("airnet:"):
  state[uid]={"step":"airtime_phone","network":data.split(":")[1]};edit(chat,mid,"Enter phone number for airtime:",BACK_AIR)
 elif data=="data":
  b=[[{"text":n,"callback_data":"datanet:"+c}] for c,n in NETWORKS.items()];b.append(BACK_MENU[0]);edit(chat,mid,"Choose data network:",b)
 elif data.startswith("datanet:"):
  code=data.split(":")[1];plans=plans_for(code)[:30]
  if not plans:edit(chat,mid,"No data plans right now.",BACK_DATA);return
  b=[[{"text":"{} - NGN {:,}".format(p["name"][:45],p["price"]),"callback_data":"plan:{}:{}:{}".format(code,p["code"],p["price"])}] for p in plans]
  b.append(BACK_DATA[0]);edit(chat,mid,"Choose "+NETWORKS[code]+" data plan:",b)
 elif data.startswith("plan:"):
  parts=data.split(":");code=parts[1];plan_code=parts[2]
  fresh=[p for p in get_plans(force=True) if p["code"]==plan_code]
  if not fresh:edit(chat,mid,"Plan no longer available.",BACK_DATA);return
  p=fresh[0];state[uid]={"step":"data_phone","network":code,"plan":plan_code,"price":p["price"],"name":p["name"]}
  txt=p["name"]+" - NGN {:,}".format(p["price"])+"\nEnter phone number for data:"
  edit(chat,mid,txt,BACK_DATA)
def handle_message(msg):
 uid=str(msg["from"]["id"]);chat=msg["chat"]["id"];text=msg.get("text","").strip()
 if text.startswith("/myid"):send(chat,"Your Telegram ID: "+uid);return
 if not DB_OK:send(chat,"Wallet temporarily unavailable.");return
 if text.startswith("/start"):state.pop(uid,None);menu(chat,uid);return
 st=state.get(uid,{})
 if st.get("step")=="topup_amount":
  if not text.isdigit() or int(text)<100:send(chat,"Enter amount from NGN 100 upward.");return
  info=start_topup(uid,int(text),chat);state.pop(uid,None)
  if not info:send(chat,"Top-up failed. Try again.");return
  send(chat,"Top up NGN {:,}\nTap Pay below. Wallet credits automatically:".format(int(text)),[[{"text":"Pay NGN {:,}".format(int(text)),"url":info["pay_link"]}]])
 elif st.get("step")=="wd_amount":
  if not text.isdigit() or int(text)<100:send(chat,"Enter withdrawal amount from NGN 100 upward.");return
  amount=int(text);fee=withdraw_fee(amount)
  if bal(uid)<amount+fee:send(chat,"Insufficient balance. Need NGN {:,} ({} + {} fee). Balance NGN {:,}".format(amount+fee,amount,fee,bal(uid)));return
  state[uid]={"step":"wd_bank","amount":amount}
  b=[[{"text":name,"callback_data":"wdbank:"+code+":"+name}] for name,code in BANKS];b.append(BACK_MENU[0])
  send(chat,"Withdraw NGN {:,} + fee NGN {:,} = NGN {:,} from wallet\nChoose bank:".format(amount,fee,amount+fee),b)
 elif st.get("step")=="wd_account":
  if not(text.isdigit() and len(text)==10):send(chat,"Enter correct 10-digit account number.");return
  name=resolve_account(st["bank_code"],text)
  if not name:send(chat,"Account name not found. Check bank and account number, enter again.");return
  st.update({"step":"wd_confirm","account_number":text,"account_name":name});state[uid]=st
  fee=withdraw_fee(st["amount"])
  send(chat,"Confirm withdrawal\nAmount: NGN {:,}\nFee: NGN {:,}\nTotal from wallet: NGN {:,}\nTo: {}\n{} {}".format(st["amount"],fee,st["amount"]+fee,name,st["bank_name"],text),[[{"text":"Confirm Withdraw","callback_data":"wdconfirm"}],[{"text":"Cancel","callback_data":"menu"}]])
 elif st.get("step")=="airtime_phone":
  if not(text.isdigit() and len(text)==11):send(chat,"Enter correct 11-digit phone number.");return
  state[uid]={"step":"airtime_amount","network":st["network"],"phone":text};send(chat,"Enter airtime amount. Minimum NGN 50.")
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
  if self.path.startswith("/pay/"):
   ref=self.path.split("/pay/",1)[1].strip("/");url=DB["pending"].get(ref,{}).get("url")
   if url:self.send_response(302);self.send_header("Location",url);self.end_headers();return
  if self.path.startswith("/app"):self.reply(200,APP_HTML,"text/html; charset=utf-8");return
  self.reply(200,"Bills World running","text/plain; charset=utf-8")
 def do_POST(self):
  try:body=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
  except Exception:body={}
  uid=valid_user(body.get("initData",""))
  if not uid or not DB_OK:self.reply(401,json.dumps({"error":"Open from Telegram bot"}));return
  if self.path=="/api/me":self.reply(200,json.dumps({"balance":bal(uid)}))
  elif self.path=="/api/banks":self.reply(200,json.dumps({"banks":get_banks()}))
  elif self.path=="/api/resolve":
   name=resolve_account(str(body.get("bank_code","")),str(body.get("account_number","")))
   self.reply(200,json.dumps({"account_name":name,"error":"" if name else "Account not found"}))
  elif self.path=="/api/withdraw":
   r=create_withdrawal(uid,str(body.get("bank_code","")),str(body.get("bank_name","")),str(body.get("account_number","")),str(body.get("account_name","")),int(body.get("amount") or 0))
   if r.get("id"):notify_owner(find_withdrawal(r["id"]))
   self.reply(200,json.dumps(r))
  elif self.path=="/api/topup":
   amount=int(body.get("amount") or 0)
   if amount<100:self.reply(400,json.dumps({"error":"Enter amount from NGN 100 upward"}));return
   info=start_topup(uid,amount);self.reply(200,json.dumps(info if info else {"error":"Top-up failed"}))
  elif self.path=="/api/airtime":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip();amount=int(body.get("amount") or 0)
   if code not in NETWORKS or not(phone.isdigit() and len(phone)==11) or amount<50:self.reply(200,json.dumps({"error":"Enter network, correct phone, amount from NGN 50"}));return
   self.reply(200,json.dumps(buy_airtime(uid,code,phone,amount)))
  elif self.path=="/api/plans":
   code=str(body.get("network","01"));plans=[{"code":p["code"],"name":p["name"],"price":p["price"],"network":p["network"]} for p in plans_for(code)][:50]
   self.reply(200,json.dumps({"plans":plans,"error":"" if plans else "No data plans right now"}))
  elif self.path=="/api/data":
   code=str(body.get("network",""));phone=str(body.get("phone","")).strip();plan=str(body.get("plan",""))
   if code not in NETWORKS or not plan or not(phone.isdigit() and len(phone)==11):self.reply(200,json.dumps({"error":"Choose plan and enter correct phone"}));return
   self.reply(200,json.dumps(buy_data(uid,code,plan,phone)))
  else:self.reply(404,json.dumps({"error":"Not found"}))
 def log_message(self,*args):pass
if __name__=="__main__":
 print("Bills World starting",flush=True)
 threading.Thread(target=poll,daemon=True).start()
 HTTPServer(("0.0.0.0",int(os.environ.get("PORT",10000))),Handler).serve_forever()
