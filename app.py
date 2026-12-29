"""Hogar Local v0.2. Local-only HTTP application. Never expose to the Internet."""
from __future__ import annotations
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3, time
from datetime import date, datetime, timedelta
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
        version=c.execute("PRAGMA user_version").fetchone()[0]
        if version>2:raise RuntimeError("La base pertenece a una versión posterior.")
        if version<2 and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            dest=DATA/"respaldos"/("antes-v02-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
            dest.parent.mkdir(parents=True,exist_ok=True)
            with sqlite3.connect(dest) as backup:
                c.backup(backup)
                if backup.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise RuntimeError("Respaldo de migración inválido.")
        c.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,username TEXT UNIQUE NOT NULL,password TEXT NOT NULL,salary INTEGER NOT NULL CHECK(salary>=0));
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY,owner INTEGER REFERENCES users(id),name TEXT NOT NULL,kind TEXT NOT NULL,opening INTEGER NOT NULL,opening_date TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')),CHECK((scope='shared' AND owner IS NULL) OR (scope='personal' AND owner IS NOT NULL)));
        CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,created_by INTEGER NOT NULL REFERENCES users(id),date TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('income','expense','transfer')),account_id INTEGER NOT NULL REFERENCES accounts(id),target_id INTEGER REFERENCES accounts(id),amount INTEGER NOT NULL CHECK(amount>0),category TEXT NOT NULL,description TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')),voided INTEGER NOT NULL DEFAULT 0 CHECK(voided IN (0,1)),source TEXT NOT NULL DEFAULT 'manual',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,CHECK((kind='transfer' AND target_id IS NOT NULL AND target_id != account_id) OR (kind!='transfer' AND target_id IS NULL)));
        CREATE INDEX IF NOT EXISTS ix_mov_date ON transactions(date,scope,voided);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor INTEGER NOT NULL REFERENCES users(id),event TEXT NOT NULL,ref_id INTEGER NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS preferences(user_id INTEGER PRIMARY KEY REFERENCES users(id),palette TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS recurring(id INTEGER PRIMARY KEY,created_by INTEGER NOT NULL REFERENCES users(id),name TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),variable INTEGER NOT NULL CHECK(variable IN (0,1)),frequency TEXT NOT NULL CHECK(frequency IN ('weekly','fortnightly','monthly','bimonthly','quarterly','yearly')),start_date TEXT NOT NULL,end_date TEXT,category TEXT NOT NULL,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')),account_id INTEGER NOT NULL REFERENCES accounts(id),reminder_days INTEGER NOT NULL CHECK(reminder_days BETWEEN 0 AND 30));
        CREATE TABLE IF NOT EXISTS recurring_payments(rule_id INTEGER NOT NULL REFERENCES recurring(id),due_date TEXT NOT NULL,transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id),PRIMARY KEY(rule_id,due_date));
        CREATE INDEX IF NOT EXISTS ix_recurring_scope ON recurring(scope,created_by);
        PRAGMA user_version=2;
        COMMIT;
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
        c.execute("BEGIN IMMEDIATE")
        t=check_transaction(c,d,u["id"])
        if t["kind"]=="expense" and recurring_duplicate(c,t) and d.get("allow_duplicates") is not True:error("Posible pago recurrente ya registrado. Revisa el calendario o confirma que es otro gasto.",409)
        id=insert_transaction(c,t,u["id"])
    return {"id":id}
@APP.delete("/api/movements/{id}")
def void_movement(id:int,request:Request):
    u=get_user(request,True)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        cur=c.execute("UPDATE transactions SET voided=1 WHERE id=? AND created_by=? AND voided=0",(id,u["id"]))
        if not cur.rowcount:error("Movimiento no disponible",404)
        c.execute("DELETE FROM recurring_payments WHERE transaction_id=?",(id,))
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
    with conn() as c:plan=planning_totals(c,u["id"],scope,month)
    return {"planning":plan,"income":income,"expense":expense,"net":income-expense,"liquid":sum(a["balance"] for a in ac),"categories":sorted(cats.items(),key=lambda x:-x[1]),"accounts":ac,"recent":rows[:5]}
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
            rows.append({"index":i,"duplicate":bool(exists or key in seen or (t["kind"]=="expense" and recurring_duplicate(c,t))),**t});seen.add(key)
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

# Planning never creates a ledger entry until a payment is confirmed.
import calendar
FREQUENCIES={"weekly":7,"fortnightly":14,"monthly":1,"bimonthly":2,"quarterly":3,"yearly":12}
def plan_date(v):
    v=valid_date(v)
    if not "2000-01-01"<=v<="2100-12-31":error("La planificación admite fechas de 2000 a 2100.")
    return v

def month_bounds(month):
    month_ok(month)
    first=date.fromisoformat(plan_date(month+"-01"))
    return first,date(first.year,first.month,calendar.monthrange(first.year,first.month)[1])

def due_dates(rule,first,last):
    """Calendar anchored to the original day (Jan 31 -> Feb 28 -> Mar 31)."""
    start=date.fromisoformat(rule["start_date"])
    if rule["end_date"]:last=min(last,date.fromisoformat(rule["end_date"]))
    if last<start or last<first:return
    freq=rule["frequency"];step=FREQUENCIES[freq]
    if freq in {"weekly","fortnightly"}:
        k=max(0,((first-start).days+step-1)//step)
        d=start+timedelta(days=k*step)
        while d<=last:
            yield d
            d+=timedelta(days=step)
    else:
        base=start.year*12+start.month-1
        k=max(0,((first.year*12+first.month-1-base)//step))
        while True:
            y,m=divmod(base+k*step,12);m+=1
            d=date(y,m,min(start.day,calendar.monthrange(y,m)[1]))
            if d>last:break
            if d>=first:yield d
            k+=1

def scope_ok(scope):
    if not isinstance(scope,str) or scope not in {"personal","shared"}:error("Ámbito inválido")
    return scope

def visible_rules(c,uid,scope):
    return c.execute("""SELECT r.*,a.owner account_owner,a.name account_name FROM recurring r
        JOIN accounts a ON a.id=r.account_id WHERE r.scope=? AND (r.scope='shared' OR r.created_by=?)
        ORDER BY r.name,r.id""",(scope,uid)).fetchall()

def get_rule(c,uid,id):
    r=c.execute("""SELECT r.*,a.owner account_owner,a.name account_name FROM recurring r
        JOIN accounts a ON a.id=r.account_id WHERE r.id=? AND (r.scope='shared' OR r.created_by=?)""",(id,uid)).fetchone()
    if not r:error("Compromiso no disponible",404)
    return r

def public_rule(r,uid):
    result={k:r[k] for k in ("id","created_by","name","amount","variable","frequency","start_date","end_date","category","scope","reminder_days")}
    allowed=r["account_owner"] in (None,uid)
    return result|{"account_id":r["account_id"] if allowed else None,"account_name":r["account_name"] if allowed else "Cuenta personal de la pareja"}

def check_due(r,due):
    d=date.fromisoformat(plan_date(due))
    if not list(due_dates(r,d,d)):error("Vencimiento no válido para este compromiso",404)
    return d

def recurring_duplicate(c,t):
    return c.execute("""SELECT 1 FROM recurring_payments p JOIN transactions t ON t.id=p.transaction_id
        WHERE t.voided=0 AND t.account_id=? AND t.date=? AND t.amount=? LIMIT 1""",
        (t["account_id"],t["date"],t["amount"])).fetchone() is not None

def schedule(c,uid,scope,month):
    first,last=month_bounds(month)
    now=date.today()
    rows=[];overdue=[]
    rules=visible_rules(c,uid,scope)
    paid={(p["rule_id"],p["due_date"]):p for p in c.execute("""SELECT p.*,t.date paid_date,t.amount paid_amount,t.created_by,t.account_id,a.owner account_owner,a.name account_name
        FROM recurring_payments p JOIN recurring r ON r.id=p.rule_id JOIN transactions t ON t.id=p.transaction_id JOIN accounts a ON a.id=t.account_id
        WHERE r.scope=? AND (r.scope='shared' OR r.created_by=?) AND t.voided=0 AND p.due_date<=?""",(scope,uid,last.isoformat()))}
    for r in rules:
        public=public_rule(r,uid)
        for d in due_dates(r,date.fromisoformat(r["start_date"]),last):
            key=(r["id"],d.isoformat());payment=paid.get(key)
            if d<first and (payment or d>=now):continue
            state="paid" if payment else "overdue" if d<now else "due" if d<=now+timedelta(days=r["reminder_days"]) else "scheduled"
            item=public|{"due_date":d.isoformat(),"status":state}
            if payment:
                item.update(paid_date=payment["paid_date"],paid_amount=payment["paid_amount"],transaction_id=payment["transaction_id"],paid_account=payment["account_name"] if payment["account_owner"] in (None,uid) else "Cuenta personal de la pareja")
            (overdue if d<first else rows).append(item)
    rows.sort(key=lambda x:(x["due_date"],x["name"]))
    overdue.sort(key=lambda x:(x["due_date"],x["name"]))
    return {"rules":[public_rule(r,uid) for r in rules],"items":rows,"overdue":overdue}

def planning_totals(c,uid,scope,month):
    if not "2000-01"<=month<="2100-12":return {"pending":0,"overdue_previous":0,"count":0,"reminders":0}
    s=schedule(c,uid,scope,month)
    pending=[x for x in s["items"] if x["status"]!="paid"]
    return {"pending":sum(x["amount"] for x in pending),"overdue_previous":sum(x["amount"] for x in s["overdue"]),"count":len(pending)+len(s["overdue"]),"reminders":sum(x["status"] in {"due","overdue"} for x in pending)+len(s["overdue"])}

@APP.get("/api/recurring")
def list_recurring(request:Request,scope:str="shared",month:str=date.today().isoformat()[:7]):
    u=get_user(request);scope_ok(scope)
    with conn() as c:return schedule(c,u["id"],scope,month)

@APP.post("/api/recurring")
def create_recurring(d:dict,request:Request):
    u=get_user(request,True);uid=u["id"]
    name=text(d.get("name"),80);amount=cents(d.get("amount"),True);category=text(d.get("category"),70)
    frequency=d.get("frequency");scope=scope_ok(d.get("scope"))
    if not isinstance(frequency,str) or frequency not in FREQUENCIES:error("Frecuencia inválida")
    if not isinstance(d.get("variable"),bool):error("Tipo de importe inválido")
    start=plan_date(d.get("start_date"));end=plan_date(d["end_date"]) if d.get("end_date") else None
    if end and end<start:error("La finalización debe ser posterior o igual al inicio.")
    try:
        reminder=int(d.get("reminder_days",3))
        if not 0<=reminder<=30:raise ValueError()
    except (ValueError,TypeError):error("Recordatorio entre 0 y 30 días.")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        a=read_account(c,d.get("account_id"),uid)
        if a["scope"]=="shared" and scope!="shared":error("Una cuenta común requiere ámbito compartido.")
        if start<a["opening_date"]:error("El inicio es anterior al saldo inicial de la cuenta.")
        if c.execute("""SELECT 1 FROM recurring WHERE scope=? AND (scope='shared' OR created_by=?) AND account_id=? AND name=? COLLATE NOCASE AND amount=? AND frequency=? AND start_date=? AND (end_date IS NULL OR end_date>=?)""",(scope,uid,a["id"],name,amount,frequency,start,start)).fetchone():error("Ya existe una regla equivalente para esta cuenta y fecha. Usa un nombre distinto si son dos compromisos.",409)
        cur=c.execute("""INSERT INTO recurring(created_by,name,amount,variable,frequency,start_date,end_date,category,scope,account_id,reminder_days)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(uid,name,amount,int(d["variable"]),frequency,start,end,category,scope,a["id"],reminder))
        remember(c,uid,"create_recurring",cur.lastrowid)
        return {"id":cur.lastrowid}

@APP.post("/api/recurring/{id}/stop")
def stop_recurring(id:int,d:dict,request:Request):
    u=get_user(request,True);uid=u["id"]
    stop=plan_date(d.get("from_date"))
    if stop<date.today().isoformat():error("No puedes eliminar vencimientos pasados.")
    end=(date.fromisoformat(stop)-timedelta(days=1)).isoformat()
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=get_rule(c,uid,id)
        if r["created_by"]!=uid:error("Solo el creador puede finalizar el compromiso.",403)
        if r["end_date"] and end>=r["end_date"]:error("El compromiso ya finaliza en esa fecha o antes.",409)
        if c.execute("SELECT 1 FROM recurring_payments WHERE rule_id=? AND due_date>=?",(id,stop)).fetchone():error("Hay un pago confirmado después de la fecha elegida.",409)
        c.execute("UPDATE recurring SET end_date=? WHERE id=?",(end,id));remember(c,uid,"stop_recurring",id)
    return {"ok":True}

@APP.get("/api/recurring/{id}/candidates")
def recurring_candidates(id:int,request:Request,due_date:str,account_id:int,payment_date:str):
    u=get_user(request);uid=u["id"]
    with conn() as c:
        r=get_rule(c,uid,id);check_due(r,due_date);read_account(c,account_id,uid);valid_date(payment_date)
        return [dict(x) for x in c.execute("""SELECT t.id,t.amount,t.description,t.category,CASE WHEN p.transaction_id IS NULL THEN 0 ELSE 1 END linked
            FROM transactions t LEFT JOIN recurring_payments p ON p.transaction_id=t.id WHERE t.account_id=? AND t.scope=? AND t.date=? AND t.kind='expense' AND t.voided=0 ORDER BY t.id DESC""",(account_id,r["scope"],payment_date))]

@APP.post("/api/recurring/{id}/confirm")
def confirm_recurring(id:int,d:dict,request:Request):
    u=get_user(request,True);uid=u["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=get_rule(c,uid,id);due=check_due(r,d.get("due_date")).isoformat()
        if c.execute("SELECT 1 FROM recurring_payments WHERE rule_id=? AND due_date=?",(id,due)).fetchone():error("Este vencimiento ya está pagado.",409)
        t=check_transaction(c,{"kind":"expense","scope":r["scope"],"category":r["category"],"description":d.get("description",r["name"]),"account_id":d.get("account_id"),"date":d.get("payment_date"),"amount":d.get("amount")},uid)
        if t["date"]>date.today().isoformat():error("Confirma únicamente pagos ya realizados.")
        existing=d.get("transaction_id")
        if existing not in (None,""):
            try:existing=int(existing)
            except (ValueError,TypeError):error("Movimiento inválido")
            tx=c.execute("SELECT * FROM transactions WHERE id=? AND account_id=? AND scope=? AND date=? AND amount=? AND kind='expense' AND voided=0",(existing,t["account_id"],t["scope"],t["date"],t["amount"])).fetchone()
            if not tx:error("Movimiento no disponible o no coincide con el pago",404)
            if c.execute("SELECT 1 FROM recurring_payments WHERE transaction_id=?",(existing,)).fetchone():error("Este movimiento ya está vinculado a otro vencimiento.",409)
            txid=existing
        else:
            duplicate=c.execute("SELECT 1 FROM transactions WHERE account_id=? AND date=? AND amount=? AND kind='expense' AND voided=0",(t["account_id"],t["date"],t["amount"])).fetchone()
            if duplicate and d.get("allow_duplicates") is not True:error("Hay un gasto del mismo importe y fecha. Vincúlalo o confirma que son pagos distintos.",409)
            txid=insert_transaction(c,t,uid,"recurring")
        c.execute("INSERT INTO recurring_payments VALUES(?,?,?)",(id,due,txid));remember(c,uid,"confirm_recurring",id)
    return {"id":txid,"ok":True}
