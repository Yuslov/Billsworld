import os, math, time, uuid, requests
from wallet import bal, deduct_balance
VTU_USER_ID=os.environ.get("VTU_USER_ID","")
VTU_API_KEY=os.environ.get("VTU_API_KEY","")
CK="https://www.nellobytesystems.com"
NETWORKS={"01":"MTN","02":"Glo","03":"9mobile","04":"Airtel"}
cache={"t":0,"plans":[]}
def selling_price(cost):
 return int(math.ceil((float(cost)*1.20)/50.0)*50)
def network_from_text(text):
 t=str(text).lower().strip()
 if "mtn" in t or t=="01": return "MTN"
 if "glo" in t or t=="02": return "Glo"
 if "9mobile" in t or "etisalat" in t or t=="03": return "9mobile"
 if "airtel" in t or t=="04": return "Airtel"
 return ""
def find_plans(obj,network=""):
 found=[]
 if isinstance(obj,dict):
  keys={str(k).lower():k for k in obj}
  netk=next((keys[k] for k in keys if "network" in k),None)
  if netk:
   detected=network_from_text(obj[netk])
   if detected: network=detected
  pk=next((keys[k] for k in keys if "price" in k or "amount" in k or "cost" in k),None)
  ck=next((keys[k] for k in ("product_code","plan_code","dataplan","code","id") if k in keys),None)
  nk=next((keys[k] for k in keys if "product_name" in k or "plan_name" in k or k in ("name","plan","description","title")),None)
  if pk and ck and nk:
   try:
    cost=float(str(obj[pk]).replace(",","").replace("NGN","").strip())
    if cost>0:
     found.append({"network":network or str(obj.get(netk,"")),"code":str(obj[ck]),"name":str(obj[nk]),"cost":cost,"price":selling_price(cost)})
   except Exception:
    pass
  for k,v in obj.items():
   if isinstance(v,(dict,list)):
    found+=find_plans(v,network_from_text(k) or network)
 elif isinstance(obj,list):
  for x in obj:
   found+=find_plans(x,network)
 return found
def get_plans(force=False):
 if not force and time.time()-cache["t"]<300 and cache["plans"]:
  return cache["plans"]
 plans=[]
 for params in ({"UserID":VTU_USER_ID},{"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY}):
  try:
   r=requests.get(f"{CK}/APIDatabundlePlansV3.asp",params=params,timeout=20)
   plans=find_plans(r.json())
   print("plans found",len(plans),plans[:3],flush=True)
   if plans: break
  except Exception as e:
   print("plans error",type(e).__name__,flush=True)
 unique={}
 for p in plans:
  key=(p["network"].lower(),p["code"],p["name"])
  if key not in unique or p["cost"]<unique[key]["cost"]:
   unique[key]=p
 cache["plans"]=sorted(unique.values(),key=lambda x:x["price"])
 cache["t"]=time.time()
 return cache["plans"]
def plan_matches(plan,code):
 return network_from_text(plan["network"])==NETWORKS[code]
def plans_for(code):
 all_plans=get_plans()
 matched=[p for p in all_plans if plan_matches(p,code)]
 return matched if matched else all_plans
def delivered(result):
 s=str(result).upper()
 return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s
def buy_data(uid,code,plan_code,phone):
 fresh=[p for p in get_plans(force=True) if p["code"]==plan_code and (plan_matches(p,code) or not network_from_text(p["network"]))]
 if not fresh:
  fresh=[p for p in get_plans() if p["code"]==plan_code]
 if not fresh:
  return {"error":f"Plan not available code {plan_code}. Load plans again."}
 p=fresh[0]
 real_code=next((c for c,n in NETWORKS.items() if network_from_text(p["network"])==n),code)
 if bal(uid)<p["price"]:
  return {"error":f"Insufficient balance. Price NGN {p['price']:,}, balance NGN {bal(uid):,}"}
 params={"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":real_code,"DataPlan":plan_code,"MobileNumber":phone,"RequestID":uuid.uuid4().hex[:20],"CallBackURL":"https://example.com/callback"}
 result=requests.get(f"{CK}/APIDatabundleV1.asp",params=params,timeout=30).json()
 print("data result",real_code,plan_code,p,result,flush=True)
 if not delivered(result):
  return {"error":f"Data failed network {real_code} code {plan_code} plan network {p['network']}: {str(result)[:120]} Balance not charged."}
 deduct_balance(uid,p["price"])
 return {"message":f"Delivered {p['name']} to {phone}","balance":bal(uid)}
