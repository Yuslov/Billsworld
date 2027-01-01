import os,time,uuid,math,requests
from wallet import bal,add_balance,deduct_balance
VTU_USER_ID=os.environ.get("VTU_USER_ID","")
VTU_API_KEY=os.environ.get("VTU_API_KEY","")
CK="https://www.nellobytesystems.com"
NETWORKS={"01":"MTN","02":"Glo","03":"9mobile","04":"Airtel"}
cache={"t":0,"plans":[]}
def selling_price(cost):
 return int(math.ceil(float(cost)*1.20))
def find_plans(obj,network=""):
 found=[]
 if isinstance(obj,dict):
  keys={str(k).lower():k for k in obj}
  pk=next((keys[k] for k in keys if "price" in k or k in ("amount","cost")),None)
  ck=next((keys[k] for k in keys if "product_code" in k or k in ("code","dataplan","plan_code","id")),None)
  nk=next((keys[k] for k in keys if "product_name" in k or k in ("name","plan","description","title")),None)
  netk=next((keys[k] for k in keys if "network" in k),None)
  if pk and ck and nk:
   try:
    cost=float(str(obj[pk]).replace(",","").replace("NGN","").replace("₦",""))
    if cost>0:
     found.append({"network":str(obj.get(netk,network)) if netk else network,"code":str(obj[ck]),"name":str(obj[nk]),"cost":cost,"price":selling_price(cost)})
   except Exception:
    pass
  for k,v in obj.items():
   found+=find_plans(v,str(k))
 elif isinstance(obj,list):
  for x in obj:
   found+=find_plans(x,network)
 return found
def get_plans(force=False):
 if not force and time.time()-cache["t"]<300 and cache["plans"]:
  return cache["plans"]
 try:
  r=requests.get(CK+"/APIDatabundlePlansV3.asp",params={"UserID":VTU_USER_ID},timeout=20)
  plans=find_plans(r.json())
 except Exception:
  plans=[]
 unique={}
 for p in plans:
  key=(p["network"].lower(),p["code"])
  if key not in unique or p["cost"]<unique[key]["cost"]:
   unique[key]=p
 if unique:
  cache["plans"]=sorted(unique.values(),key=lambda x:x["price"])
  cache["t"]=time.time()
 return cache["plans"]
def plan_matches(plan,code):
 n=str(plan["network"]).lower()
 names={"01":["01","1","mtn"],"02":["02","2","glo"],"03":["03","3","9mobile","etisalat","t2"],"04":["04","4","airtel"]}
 return any(x==n or x in n for x in names[code])
def plans_for(code):
 return [p for p in get_plans() if plan_matches(p,code)]
def buy_data(uid,network,plan_code,phone):
 fresh=[p for p in get_plans(force=True) if plan_matches(p,network) and p["code"]==str(plan_code)]
 if not fresh:
  return {"error":"Plan no longer available. Open Buy Data again."}
 p=fresh[0];price=int(p["price"])
 if bal(uid)<price:
  return {"error":"Insufficient balance. Price is NGN {:,}. Your balance is NGN {:,}. Top up first.".format(price,bal(uid))}
 deduct_balance(uid,price)
 try:
  r=requests.get(CK+"/APIDatabundleV1.asp",params={"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":network,"DataPlan":plan_code,"MobileNumber":phone,"RequestID":uuid.uuid4().hex[:20],"CallBackURL":"https://example.com/callback"},timeout=30)
  result=r.json()
 except Exception:
  result={}
 s=str(result).upper()
 if "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s:
  return {"message":"Delivered: {} to {}\nCharged: NGN {:,}\nBalance left: NGN {:,}".format(p["name"],phone,price,bal(uid))}
 add_balance(uid,price)
 return {"error":"Data delivery failed. Your NGN {:,} was refunded. Balance: NGN {:,}".format(price,bal(uid))}
