import os,time,uuid,requests,re
from wallet import bal,add_balance,deduct_balance
VTU_USER_ID=os.environ.get("VTU_USER_ID","")
VTU_API_KEY=os.environ.get("VTU_API_KEY","")
BOT_TOKEN=os.environ.get("BOT_TOKEN","")
API="https://api.nellobytesystems.com/v1"
NETWORKS={"01":"MTN","02":"Glo","03":"9mobile","04":" AIRTEL"}
def headers():
 return {"Authorization":"Bearer "+VTU_API_KEY,"X-User-ID":VTU_USER_ID,"Accept":"application/json","Content-Type":"application/json"}
def send_to_bot(uid,text):
 try:
  requests.post("https://api.telegram.org/bot"+BOT_TOKEN+"/sendMessage",json={"chat_id":uid,"text":text},timeout=15)
 except Exception:
  pass
def clean_pin(v):
 s=str(v).strip().replace(" ","").replace("-","")
 if s.isdigit() and 12<=len(s)<=20:
  return s
 return ""
def find_pins(obj):
 pins=[]
 if isinstance(obj,dict):
  for k,v in obj.items():
   key=re.sub(r"[^a-z]","",str(k).lower())
   if isinstance(v,(dict,list)):
    pins+=find_pins(v)
   elif key in ("pin","epin","rechargepin","pincode","vouchercode","rechargecode"):
    s=clean_pin(v)
    if s and s not in pins:
     pins.append(s)
 elif isinstance(obj,list):
  for x in obj:
   pins+=find_pins(x)
 return pins
def order_status(obj):
 if isinstance(obj,dict):
  for k,v in obj.items():
   if str(k).lower()=="status" and isinstance(v,str):
    return v.upper()
   s=order_status(v)
   if s:
    return s
 elif isinstance(obj,list):
  for x in obj:
   s=order_status(x)
   if s:
    return s
 return ""
def order_id(obj):
 if isinstance(obj,dict):
  for k,v in obj.items():
   if str(k).lower() in ("orderid","order_id") and v:
    return str(v)
   s=order_id(v)
   if s:
    return s
 elif isinstance(obj,list):
  for x in obj:
   s=order_id(x)
   if s:
    return s
 return ""
def poll_pins(req_id,oid,quantity):
 best=[]
 for _ in range(18):
  time.sleep(5)
  urls=[]
  if oid:
   urls.append((API+"/orders/"+oid,{"IncludePINs":"true"}))
  urls.append((API+"/orders",{"RequestID":req_id,"IncludePINs":"true"}))
  if oid:
   urls.append((API+"/orders",{"OrderID":oid,"IncludePINs":"true"}))
  for url,params in urls:
   try:
    r=requests.get(url,headers=headers(),params=params,timeout=30)
    data=r.json()
   except Exception:
    continue
   pins=find_pins(data)
   if len(pins)>len(best):
    best=pins
   if len(best)>=quantity:
    return best
   if order_status(data) in ("ORDER_FAILED","ORDER_CANCELLED","FAILED","CANCELLED"):
    return best
 return best
def generate_epin(uid,network,amount,quantity):
 amount=int(amount);quantity=int(quantity);total=amount*quantity
 if network not in NETWORKS or amount not in (100,200,500,1000) or quantity not in (1,2,5,10):
  return {"error":"Choose network, amount and quantity"}
 if bal(uid)<total:
  return {"error":"Insufficient balance. Need NGN {:,}. Your balance is NGN {:,}. Top up first.".format(total,bal(uid))}
 deduct_balance(uid,total)
 req_id="BWEPIN"+uuid.uuid4().hex[:16]
 try:
  r=requests.post(API+"/orders/epin",headers=headers(),json={"MobileNetwork":network,"Value":str(amount),"Quantity":str(quantity),"RequestID":req_id},timeout=30)
  data=r.json()
 except Exception:
  data={}
 pins=find_pins(data)
 if len(pins)<quantity and order_status(data) not in ("ORDER_FAILED","ORDER_CANCELLED","FAILED","CANCELLED"):
  more=poll_pins(req_id,order_id(data),quantity)
  for p in more:
   if p not in pins:
    pins.append(p)
 if len(pins)>=quantity:
  lines=["Bills World","{} NGN {:,} Airtime PIN".format(NETWORKS[network],amount),""]
  for i,p in enumerate(pins[:quantity],1):
   lines.append("{}. {}".format(i,p))
  lines+=["","Keep PIN secret. Anybody with PIN can load it.","Charged: NGN {:,}".format(total),"Balance left: NGN {:,}".format(bal(uid))]
  text="\n".join(lines)
  send_to_bot(uid,text)
  return {"message":text+"\n\nPIN also sent to bot chat."}
 add_balance(uid,total)
 text="Bills World\nAirtime PIN generation failed.\nYour NGN {:,} was refunded automatically.\nBalance: NGN {:,}".format(total,bal(uid))
 send_to_bot(uid,text)
 return {"error":text}
