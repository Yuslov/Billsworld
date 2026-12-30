import os, uuid, requests
from wallet import bal, deduct_balance
VTU_USER_ID=os.environ.get("VTU_USER_ID","")
VTU_API_KEY=os.environ.get("VTU_API_KEY","")
CK="https://www.nellobytesystems.com"
NETWORKS={"01":"MTN","02":"Glo","03":"9mobile","04":"Airtel"}
def delivered(result):
 s=str(result).upper()
 return "ORDER_COMPLETED" in s or "ORDER_RECEIVED" in s
def buy_airtime(uid,code,phone,amount):
 charge=int(amount)  # exact: 50 for 50, 100 for 100
 if bal(uid)<charge:
  return {"error":f"Insufficient balance. Need NGN {charge:,}, balance NGN {bal(uid):,}"}
 params={"UserID":VTU_USER_ID,"APIKey":VTU_API_KEY,"MobileNetwork":code,"Amount":amount,"MobileNumber":phone,"RequestID":uuid.uuid4().hex[:20],"CallBackURL":"https://example.com/callback"}
 result=requests.get(f"{CK}/APIAirtimeV1.asp",params=params,timeout=30).json()
 print("airtime result",result,flush=True)
 if not delivered(result):
  return {"error":f"Airtime failed: {str(result)[:180]} Balance not charged."}
 deduct_balance(uid,charge)
 return {"message":f"Delivered {NETWORKS[code]} NGN {amount:,} airtime to {phone}","balance":bal(uid)}
