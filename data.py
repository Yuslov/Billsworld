import os,time,uuid,requests
from wallet import bal,deduct_balance,add_balance

def env(*names):
    for n in names:
        v=os.environ.get(n,"").strip()
        if v:return v
    return ""

VTU_USER_ID=env("VTU_USER_ID","CLUBKONNECT_USER_ID","NELLOBYTE_USER_ID","USER_ID")
VTU_API_KEY=env("VTU_API_KEY","CLUBKONNECT_API_KEY","NELLOBYTE_API_KEY","API_KEY")
CK="https://www.nellobytesystems.com"
REST="https://api.nellobytesystems.com/v1"
cache={"t":0,"plans":[]}
NET_WORDS={"01":["mtn"],"02":["glo"],"03":["9mobile","etisalat"],"04":[" airtel"]}

def selling_price(cost):
    return int(round(float(cost)*1.20))

def _pick(d,words):
    keys={str(k).lower():k for k in d}
    for w in words:
        if w in keys:return d[keys[w]]
    for w in words:
        for lk,k in keys.items():
            if w in lk:return d[k]
    return None

def find_plans(obj,network=""):
    found=[]
    if isinstance(obj,dict):
        price=_pick(obj,["product_amount","product_price","price","amount","cost"])
        code=_pick(obj,["product_code","dataplan","plan_code","code"])
        name=_pick(obj,["product_name","name","description","title"])
        net=_pick(obj,["mobile_network","network","network_name"])
        if price is not None and code is not None and name is not None:
            try:
                cost=float(str(price).replace(",","").replace("₦","").replace("NGN","").strip())
                if cost>0:
                    found.append({"network":str(net if net is not None else network),
                                  "code":str(code),"name":str(name),
                                  "cost":cost,"price":selling_price(cost)})
            except Exception:pass
        for k,v in obj.items():found+=find_plans(v,str(k))
    elif isinstance(obj,list):
        for x in obj:found+=find_plans(x,network)
    return found

def load_from_api():
    print("Data env user set:",bool(VTU_USER_ID),"key set:",bool(VTU_API_KEY),flush=True)
    headers={"Authorization":"Bearer "+VTU_API_KEY,"X-User-ID":VTU_USER_ID,
             "Accept":"application/json"}
    routes=["/databundle/plans","/data/plans","/mobile-data/plans",
            "/catalogue/databundle","/catalog/databundle","/databundle",
            "/data","/products/databundle","/plans/databundle"]
    for route in routes:
        try:
            r=requests.get(REST+route,headers=headers,timeout=20)
            print("REST plans",route,r.status_code,r.text[:120],flush=True)
            if r.status_code==200:
                plans=find_plans(r.json())
                if plans:return plans
        except Exception as e:
            print("REST plans error",route,type(e).__name__,flush=True)
    urls=[(CK+"/APIDatabundlePlansV3.asp",{"UserID":VTU_USER_ID}),
          (CK+"/APIDatabundlePlansV3.asp",{"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY}),
          (CK+"/APIDatabundlePlansV2.asp",{"UserID":VTU_USER_ID})]
    for url,params in urls:
        try:
            r=requests.get(url,params=params,timeout=25)
            print("Legacy plans",url.split("/")[-1],r.status_code,r.text[:160],flush=True)
            plans=find_plans(r.json())
            if plans:return plans
        except Exception as e:
            print("Legacy plans error",type(e).__name__,flush=True)
    return []

def get_plans(force=False):
    if not force and cache["plans"] and time.time()-cache["t"]<300:
        return cache["plans"]
    plans=load_from_api()
    unique={}
    for p in plans:unique[(p["network"].lower(),p["code"],p["name"].lower())]=p
    plans=sorted(unique.values(),key=lambda x:x["price"])
    print("Data plans loaded:",len(plans),flush=True)
    for code in NET_WORDS:
        print("Plans",code,len([p for p in plans if plan_matches(p,code)]),flush=True)
    if plans:cache["plans"]=plans;cache["t"]=time.time()
    return cache["plans"]

def plan_matches(plan,code):
    text=(str(plan.get("network",""))+" "+str(plan.get("name",""))).lower()
    return any(w in text for w in NET_WORDS.get(code,[]))

def plans_for(code):
    plans=[p for p in get_plans() if plan_matches(p,code)]
    if not plans:plans=[p for p in get_plans(force=True) if plan_matches(p,code)]
    return plans

def delivered(result):
    s=str(result).upper()
    return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s

def buy_data(uid,network,plan_code,phone):
    fresh=[p for p in get_plans(force=True) if plan_matches(p,network) and p["code"]==str(plan_code)]
    if not fresh:return {"error":"Plan no longer available. Open Buy Data again."}
    plan=fresh[0];price=int(plan["price"])
    if bal(uid)<price:
        return {"error":"Insufficient balance. Price is ₦{:,}. Top up first.".format(price)}
    if not deduct_balance(uid,price):
        return {"error":"Insufficient balance. Top up first."}
    try:
        r=requests.get(CK+"/APIDatabundleV1.asp",params={
            "UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":network,
            "DataPlan":plan_code,"MobileNumber":phone,
            "RequestID":uuid.uuid4().hex[:20],
            "CallBackURL":"https://example.com/callback"},timeout=35)
        result=r.json();print("Buy data result:",str(result)[:300],flush=True)
    except Exception as e:
        add_balance(uid,price);print("Buy data error:",type(e).__name__,flush=True)
        return {"error":"Data delivery failed. ₦{:,} refunded to wallet.".format(price)}
    if delivered(result):
        return {"message":"Data delivered: {} to {}\nCharged: ₦{:,}".format(plan["name"],phone,price)}
    add_balance(uid,price)
    return {"error":"Data delivery failed. ₦{:,} refunded to wallet.".format(price)}
