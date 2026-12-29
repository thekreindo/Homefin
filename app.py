"""Hogar Local v0.1. Local-only HTTP application. Never expose to the Internet."""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("HOGAR_DATA", ROOT/"data"))
DATA.mkdir(parents=True, exist_ok=True)
DB=DATA/"hogar.sqlite3"
APP=FastAPI(title="Hogar Local",docs_url=None,redoc_url=None,openapi_url=None)
APP.mount("/static", StaticFiles(directory=ROOT/"static"), name="static")
ORIGINS={"http://127.0.0.1:8765","http://localhost:8765"}
TYPES={"efectivo","debito","cartera","ahorro"}
KINDS={"income","expense","transfer"}
CAT=["Alimentación","Vivienda","Servicios","Transporte","Salud","Entretenimiento","Suscripciones","Educación","Otros","Sueldo"]
MONEY_LIMIT=100_000_000_000
@contextmanager
def conn():
    c=sqlite3.connect(DB,timeout=15)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:yield c
    finally:c.close()
def initialize():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,salary INTEGER NOT NULL CHECK(salary>=0));
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY,owner INTEGER REFERENCES users(id),name TEXT NOT NULL,kind TEXT NOT NULL,opening INTEGER NOT NULL,opening_date TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')),CHECK((scope='shared' AND owner IS NULL) OR (scope='personal' AND owner IS NOT NULL)));
        CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,created_by INTEGER NOT NULL REFERENCES users(id),date TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('income','expense','transfer')),account_id INTEGER NOT NULL REFERENCES accounts(id),target_id INTEGER REFERENCES accounts(id),amount INTEGER NOT NULL CHECK(amount>0),category TEXT NOT NULL,description TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')),voided INTEGER NOT NULL DEFAULT 0 CHECK(voided IN (0,1)),source TEXT NOT NULL DEFAULT 'manual',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,CHECK((kind='transfer' AND target_id IS NOT NULL AND target_id != account_id) OR (kind!='transfer' AND target_id IS NULL)));
        CREATE INDEX IF NOT EXISTS ix_mov_date ON transactions(date,scope,voided);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor INTEGER NOT NULL REFERENCES users(id),event TEXT NOT NULL,ref_id INTEGER NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS preferences(user_id INTEGER PRIMARY KEY REFERENCES users(id),palette TEXT NOT NULL);
        """)
initialize()

@APP.middleware("http")
async def security(request:Request, call_next):
    host=request.headers.get("host","")
    if host not in {"127.0.0.1:8765","localhost:8765"}:
        return JSONResponse({"detail":"Acceso local únicamente"},status_code=403)
    if request.method not in {"GET","HEAD","OPTIONS"} and request.headers.get("origin") not in ORIGINS:
        return JSONResponse({"detail":"Origen no autorizado"},status_code=403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    return response

def error(msg,status=400): raise HTTPException(status_code=status,detail=msg)
def text(value,limit=100,required=True):
    if not isinstance(value,str): error("Texto inválido")
    v=value.strip()
    if len(v)>limit or (required and not v): error("Texto vacío o demasiado largo")
    return v
def cents(v,positive=False):
    try:
        x=Decimal(str(v))
        if not x.is_finite() or x*100!=(x*100).to_integral_value(): raise ValueError()
        n=int(x*100)
        if abs(n)>MONEY_LIMIT or (positive and n<=0): raise ValueError()
        return n
    except (ValueError,InvalidOperation,OverflowError):error("Importe inválido; usa MXN con hasta dos decimales.")
def valid_date(v):
    try:
        if not isinstance(v,str) or date.fromisoformat(v).isoformat()!=v:raise ValueError()
        return v
    except ValueError:error("Fecha inválida (AAAA-MM-DD).")
def hashpw(password):
    salt=secrets.token_bytes(16)
    key=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,600_000)
    return salt.hex()+":"+key.hex()
def checkpw(p,stored):
    try:
        salt,key=map(bytes.fromhex,stored.split(":"))
        return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256",p.encode(),salt,600_000),key)
    except (ValueError,AttributeError):return False
def get_user(request,csrf=False):
    token=request.cookies.get("hogar_session","")
    if not token or len(token)>150:error("Inicia sesión",401)
    with conn() as c:
        r=c.execute("SELECT u.*,s.csrf,s.expires FROM sessions s JOIN users u ON u.id=s.user_id WHERE token=?",(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not r or r["expires"]<=time.time():error("Sesión caducada",401)
    if csrf and not hmac.compare_digest(r["csrf"],request.headers.get("x-csrf-token","")):error("Solicitud no autorizada",403)
    return r
def read_account(c,id,uid):
    try:id=int(id)
    except (ValueError,TypeError):error("Cuenta inválida")
    r=c.execute("SELECT * FROM accounts WHERE id=? AND (scope='shared' OR owner=?)",(id,uid)).fetchone()
    if not r:error("Cuenta no disponible",404)
    return r
def remember(c,uid,event,id):c.execute("INSERT INTO audit(actor,event,ref_id) VALUES(?,?,?)",(uid,event,id))
def check_transaction(c,d,uid):
    kind=d.get("kind")
    if kind not in KINDS:error("Tipo inválido")
    a=read_account(c,d.get("account_id"),uid)
    scope=d.get("scope")
    if scope not in {"personal","shared"}:error("Ámbito inválido")
    if a["scope"]=="shared" and scope!="shared":error("Una cuenta común requiere ámbito compartido.")
    dt=valid_date(d.get("date"))
    if dt<a["opening_date"]:error("La fecha es anterior al saldo inicial de la cuenta.")
    target=None
    if kind=="transfer":
        t=read_account(c,d.get("target_id"),uid)
        if t["id"]==a["id"]:error("Elige dos cuentas diferentes.")
        if dt<t["opening_date"]:error("Fecha anterior al saldo inicial de la cuenta destino.")
        target=t["id"]
        expected="shared" if "shared" in (a["scope"],t["scope"]) else "personal"
        if scope!=expected:error("El ámbito de transferencia debe corresponder a las cuentas.")
    amount=cents(d.get("amount"),True)
    category=text(d.get("category","Transferencia" if kind=="transfer" else "Otros"),70)
    description=text(d.get("description",""),200,False)
    return dict(kind=kind,account_id=a["id"],target_id=target,amount=amount,scope=scope,date=dt,category=category,description=description)
def insert_transaction(c,t,uid,source="manual"):
    cur=c.execute("INSERT INTO transactions(created_by,date,kind,account_id,target_id,amount,category,description,scope,source) VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,t["date"],t["kind"],t["account_id"],t["target_id"],t["amount"],t["category"],t["description"],t["scope"],source))
    remember(c,uid,"create_transaction",cur.lastrowid)
    return cur.lastrowid
@APP.get("/")
def home():return FileResponse(ROOT/"static"/"index.html")
@APP.get("/api/status")
def status():
    with conn() as c:return {"setup":c.execute("SELECT COUNT(*) FROM users").fetchone()[0]==2}
@APP.post("/api/setup")
def setup(d:dict):
    users=d.get("users",[])
    if not isinstance(users,list) or len(users)!=2:error("Se requieren dos perfiles.")
    validated=[]
    for u in users:
        if not isinstance(u,dict):error("Usuario inválido")
        name=text(u.get("name"),50);username=text(u.get("username"),40).lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,40}",username):error("Usuario: 3 a 40 letras sin acento, números, punto o guion.")
        password=text(u.get("password"),128)
        if len(password)<12:error("Cada contraseña debe tener al menos 12 caracteres.")
        salary=cents(u.get("salary",0))
        if salary<0:error("Sueldo no negativo.")
        validated.append((name,username,hashpw(password),salary))
    if validated[0][1]==validated[1][1]:error("Los nombres de usuario deben ser distintos.")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT COUNT(*) FROM users").fetchone()[0]:error("La aplicación ya está configurada.",409)
        c.executemany("INSERT INTO users(name,username,password,salary) VALUES(?,?,?,?)",validated)
    return {"ok":True}
failures={}
@APP.post("/api/login")
def login(d:dict):
    username=text(d.get("username"),40).lower();password=text(d.get("password"),128)
    # Local throttle; not a substitute for remote production security.
    key="local";now=time.time()
    if failures.get(key,(0,0))[1]>now:error("Demasiados intentos. Espera un minuto.",429)
    with conn() as c:
        user=c.execute("SELECT * FROM users WHERE username=?",(username,)).fetchone()
        if not user or not checkpw(password,user["password"]):
            count=failures.get(key,(0,0))[0]+1
            failures[key]=(0,now+60) if count>=5 else (count,0)
            error("Usuario o contraseña incorrectos.",401)
        failures.pop(key,None);token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<?",(int(now),))
        c.execute("INSERT INTO sessions VALUES(?,?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),user["id"],csrf,int(now+12*3600)))
    res=JSONResponse({"ok":True})
    res.set_cookie("hogar_session",token,httponly=True,samesite="strict",max_age=43200,path="/")
    return res
@APP.post("/api/logout")
def logout(request:Request):
    get_user(request,True)
    with conn() as c:c.execute("DELETE FROM sessions WHERE token=?",(hashlib.sha256(request.cookies["hogar_session"].encode()).hexdigest(),))
    res=JSONResponse({"ok":True});res.delete_cookie("hogar_session");return res
@APP.get("/api/me")
def me(request:Request):
    u=get_user(request)
    with conn() as c:p=c.execute("SELECT palette FROM preferences WHERE user_id=?",(u["id"],)).fetchone()
    return {k:u[k] for k in ("id","name","username","salary","csrf")}|{"palette":json.loads(p[0]) if p else None}
@APP.put("/api/salary")
def salary(d:dict,request:Request):
    u=get_user(request,True);n=cents(d.get("salary"))
    if n<0:error("Sueldo no negativo.")
    with conn() as c:c.execute("UPDATE users SET salary=? WHERE id=?",(n,u["id"]))
    return {"ok":True}
@APP.put("/api/preferences")
def pref(d:dict,request:Request):
    u=get_user(request,True);p=d.get("palette");j=json.dumps(p,ensure_ascii=False)
    if not isinstance(p,dict) or len(j)>8192 or p.get("format")!="hogar.palette.v1":error("Cartucho inválido.")
    # Palette is treated as inert JSON; client performs strict color validation.
    with conn() as c:c.execute("INSERT INTO preferences VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET palette=excluded.palette",(u["id"],j))
    return {"ok":True}
@APP.get("/api/accounts")
def accounts(request:Request):
    u=get_user(request)
    with conn() as c:
        rows=c.execute("""SELECT a.*,opening+COALESCE((SELECT SUM(CASE WHEN t.account_id=a.id AND t.kind='income' THEN t.amount WHEN t.account_id=a.id AND t.kind IN ('expense','transfer') THEN -t.amount WHEN t.target_id=a.id AND t.kind='transfer' THEN t.amount ELSE 0 END) FROM transactions t WHERE t.voided=0 AND (t.account_id=a.id OR t.target_id=a.id)),0) balance FROM accounts a WHERE a.scope='shared' OR a.owner=? ORDER BY a.scope,a.id""",(u["id"],)).fetchall()
    return [dict(r) for r in rows]
@APP.post("/api/accounts")
def create_account(d:dict,request:Request):
    u=get_user(request,True);name=text(d.get("name"),70);kind=d.get("kind");scope=d.get("scope");opening=cents(d.get("opening",0));dt=valid_date(d.get("opening_date"))
    if kind not in TYPES or scope not in {"personal","shared"}:error("Tipo o ámbito inválido.")
    with conn() as c:
        cur=c.execute("INSERT INTO accounts(owner,name,kind,opening,opening_date,scope) VALUES(?,?,?,?,?,?)",(u["id"] if scope=="personal" else None,name,kind,opening,dt,scope));remember(c,u["id"],"create_account",cur.lastrowid)
    return {"id":cur.lastrowid}
def movements(c,uid,scope,month):
    return [dict(r) for r in c.execute("""SELECT t.id,t.date,t.kind,t.amount,t.category,t.description,t.scope,t.created_by,t.source,CASE WHEN a.owner IS NULL OR a.owner=? THEN a.name ELSE 'Cuenta personal de la pareja' END account,CASE WHEN b.owner IS NULL OR b.owner=? THEN b.name ELSE 'Cuenta personal de la pareja' END target FROM transactions t JOIN accounts a ON a.id=t.account_id LEFT JOIN accounts b ON b.id=t.target_id WHERE t.voided=0 AND t.scope=? AND (t.scope='shared' OR t.created_by=?) AND substr(t.date,1,7)=? ORDER BY t.date DESC,t.id DESC""",(uid,uid,scope,uid,month))]
def month_ok(m):
    if not isinstance(m,str) or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])",m):error("Periodo inválido")
    return m
@APP.get("/api/movements")
def all_movements(request:Request,scope:str="shared",month:str="2026-12"):
    u=get_user(request);month_ok(month)
    if scope not in {"shared","personal"}:error("Ámbito inválido")
    with conn() as c:return movements(c,u["id"],scope,month)
@APP.post("/api/movements")
def create_movement(d:dict,request:Request):
    u=get_user(request,True)
    with conn() as c:
        t=check_transaction(c,d,u["id"]);id=insert_transaction(c,t,u["id"])
    return {"id":id}
@APP.delete("/api/movements/{id}")
def void_movement(id:int,request:Request):
    u=get_user(request,True)
    with conn() as c:
        cur=c.execute("UPDATE transactions SET voided=1 WHERE id=? AND created_by=? AND voided=0",(id,u["id"]))
        if not cur.rowcount:error("Movimiento no disponible",404)
        remember(c,u["id"],"void_transaction",id)
    return {"ok":True}
@APP.get("/api/summary")
def summary(request:Request,scope:str="shared",month:str="2026-12"):
    u=get_user(request);month_ok(month)
    if scope not in {"shared","personal"}:error("Ámbito inválido")
    with conn() as c:
        rows=movements(c,u["id"],scope,month)
        income=sum(r["amount"] for r in rows if r["kind"]=="income")
        expense=sum(r["amount"] for r in rows if r["kind"]=="expense")
        cats={}
        for r in rows:
            if r["kind"]=="expense":cats[r["category"]]=cats.get(r["category"],0)+r["amount"]
    ac=[a for a in accounts(request) if a["scope"]==scope]
    return {"income":income,"expense":expense,"net":income-expense,"liquid":sum(a["balance"] for a in ac),"categories":sorted(cats.items(),key=lambda x:-x[1]),"accounts":ac,"recent":rows[:5]}
@APP.get("/api/pair")
def pair(request:Request,month:str="2026-12"):
    get_user(request);month_ok(month)
    with conn() as c:
        us=[dict(r) for r in c.execute("SELECT id,name,salary FROM users ORDER BY id")]
        result={u["id"]:0 for u in us}
        rows=c.execute("""SELECT t.*,a.owner src_owner,a.scope src_scope,b.owner dst_owner,b.scope dst_scope FROM transactions t JOIN accounts a ON a.id=t.account_id LEFT JOIN accounts b ON b.id=t.target_id WHERE t.voided=0 AND t.scope='shared' AND substr(t.date,1,7)=?""",(month,)).fetchall()
        for r in rows:
            if r["kind"]=="expense" and r["src_scope"]=="personal":result[r["src_owner"]]+=r["amount"]
            if r["kind"]=="transfer" and r["src_scope"]=="personal" and r["dst_scope"]=="shared":result[r["src_owner"]]+=r["amount"]
            if r["kind"]=="transfer" and r["src_scope"]=="shared" and r["dst_scope"]=="personal":result[r["dst_owner"]]-=r["amount"]
        total=sum(result.values());salarysum=sum(u["salary"] for u in us)
        for u in us:u["contribution"]=result[u["id"]]
        if salarysum>0 and total>=0:
            a=(total*us[0]["salary"]+salarysum//2)//salarysum
            for u,goal in zip(us,[a,total-a]):u.update(target=goal,balance=u["contribution"]-goal)
        else:
            for u in us:u.update(target=None,balance=None)
    return {"users":us,"total":total,"policy":"Financiación neta registrada del periodo; usa los sueldos mensuales actuales. No es un presupuesto ni historial de políticas."}
def csv_rows(c,d,uid):
    raw=d.get("csv")
    if not isinstance(raw,str) or len(raw.encode())>1_000_000:error("CSV limitado a 1 MB.")
    try:
        reader=csv.DictReader(io.StringIO(raw.lstrip("\ufeff")));need={"date","kind","amount","description","category"}
        if not reader.fieldnames or not need.issubset(set(reader.fieldnames)):error("Encabezados requeridos: date,kind,amount,description,category")
        rows=[];seen=set()
        for i,r in enumerate(reader):
            if i>=1000:error("Máximo 1,000 filas por importación.")
            if r.get("kind") not in {"income","expense"}:error(f"Fila {i+2}: solo income o expense.")
            t=check_transaction(c,{**r,"account_id":d.get("account_id"),"scope":d.get("scope")},uid)
            key=(t["account_id"],t["date"],t["kind"],t["amount"],t["description"])
            exists=c.execute("SELECT 1 FROM transactions WHERE account_id=? AND date=? AND kind=? AND amount=? AND description=? AND voided=0",key).fetchone()
            rows.append({"index":i,"duplicate":bool(exists or key in seen),**t});seen.add(key)
        return rows
    except csv.Error:error("CSV inválido.")
@APP.post("/api/import/preview")
def preview(d:dict,request:Request):
    u=get_user(request,True)
    with conn() as c:return csv_rows(c,d,u["id"])
@APP.post("/api/import/commit")
def commit(d:dict,request:Request):
    u=get_user(request,True)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");rows=csv_rows(c,d,u["id"]);selected=d.get("selected")
        if not isinstance(selected,list) or any(not isinstance(i,int) for i in selected):error("Selecciona las filas.")
        allowed=set(selected);count=0;skipped=0
        for t in rows:
            if t["index"] not in allowed:continue
            if t["duplicate"] and d.get("allow_duplicates") is not True:skipped+=1;continue
            insert_transaction(c,t,u["id"],"csv");count+=1
    return {"imported":count,"skipped":skipped}
@APP.get("/api/export")
def export(request:Request,scope:str,month:str):
    u=get_user(request);month_ok(month)
    if scope not in {"shared","personal"}:error("Ámbito inválido.")
    with conn() as c:rows=movements(c,u["id"],scope,month)
    out=io.StringIO();w=csv.writer(out);w.writerow(["date","kind","amount","description","category","account","target"])
    def safe(s):
        return "'"+s if isinstance(s,str) and s.startswith(("=","+","-","@","\t","\r")) else s
    for r in rows:w.writerow([r["date"],r["kind"],f'{Decimal(r["amount"])/100:.2f}',safe(r["description"]),safe(r["category"]),safe(r["account"]),safe(r["target"])])
    return Response("\ufeff"+out.getvalue(),media_type="text/csv; charset=utf-8",headers={"Content-Disposition":f"attachment; filename=hogar-{scope}-{month}.csv"})
