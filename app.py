"""Hogar Local v0.5.1. Local-only HTTP application. Never expose to the Internet."""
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
        if version>7:raise RuntimeError("La base pertenece a una versión posterior.")
        if version<7 and c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
            dest=DATA/"respaldos"/("antes-v05-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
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
        CREATE TABLE IF NOT EXISTS recurring_control(rule_id INTEGER PRIMARY KEY REFERENCES recurring(id),archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)));
        CREATE TABLE IF NOT EXISTS recurring_pauses(id INTEGER PRIMARY KEY,rule_id INTEGER NOT NULL REFERENCES recurring(id),start_date TEXT NOT NULL,end_date TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS ix_open_pause ON recurring_pauses(rule_id) WHERE end_date IS NULL;
        CREATE TABLE IF NOT EXISTS recurring_overrides(rule_id INTEGER NOT NULL REFERENCES recurring(id),due_date TEXT NOT NULL,effective_date TEXT NOT NULL,name TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),category TEXT NOT NULL,account_id INTEGER NOT NULL REFERENCES accounts(id),skipped INTEGER NOT NULL DEFAULT 0 CHECK(skipped IN (0,1)),PRIMARY KEY(rule_id,due_date));
        CREATE TABLE IF NOT EXISTS recurring_paid_snapshot(transaction_id INTEGER PRIMARY KEY REFERENCES transactions(id),rule_id INTEGER NOT NULL REFERENCES recurring(id),due_date TEXT NOT NULL,effective_date TEXT NOT NULL,details TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS account_control(account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)));
        CREATE TABLE IF NOT EXISTS account_adjustments(id INTEGER PRIMARY KEY,account_id INTEGER NOT NULL REFERENCES accounts(id),actor INTEGER NOT NULL REFERENCES users(id),date TEXT NOT NULL,delta INTEGER NOT NULL CHECK(delta!=0),prior_balance INTEGER NOT NULL,target_balance INTEGER NOT NULL,reason TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,CHECK(target_balance=prior_balance+delta));
        CREATE INDEX IF NOT EXISTS ix_account_adjustments ON account_adjustments(account_id,date,id);
        CREATE TABLE IF NOT EXISTS pair_months(month TEXT PRIMARY KEY,first_user INTEGER NOT NULL REFERENCES users(id),second_user INTEGER NOT NULL REFERENCES users(id),first_salary INTEGER NOT NULL CHECK(first_salary>=0),second_salary INTEGER NOT NULL CHECK(second_salary>=0),prior_funds INTEGER NOT NULL DEFAULT 0 CHECK(prior_funds>=0),updated_by INTEGER NOT NULL REFERENCES users(id),updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS pair_plan_items(id INTEGER PRIMARY KEY AUTOINCREMENT,month TEXT NOT NULL REFERENCES pair_months(month),kind TEXT NOT NULL CHECK(kind IN ('budget','saving')),name TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),created_by INTEGER NOT NULL REFERENCES users(id),updated_by INTEGER NOT NULL REFERENCES users(id),updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_pair_items_month ON pair_plan_items(month,kind,id);
        CREATE TABLE IF NOT EXISTS credit_cards(account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, bank TEXT NOT NULL, last4 TEXT NOT NULL, credit_limit INTEGER NOT NULL CHECK(credit_limit>0), cut_day INTEGER NOT NULL CHECK(cut_day BETWEEN 1 AND 31), due_day INTEGER NOT NULL CHECK(due_day BETWEEN 1 AND 31));
        CREATE TABLE IF NOT EXISTS credit_statements(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES credit_cards(account_id),cut_date TEXT NOT NULL,due_date TEXT NOT NULL,statement_balance INTEGER NOT NULL,minimum INTEGER NOT NULL CHECK(minimum>=0),minimum_plus INTEGER CHECK(minimum_plus>=0),no_interest INTEGER NOT NULL CHECK(no_interest>=0),created_by INTEGER NOT NULL REFERENCES users(id),source_hash TEXT,UNIQUE(account_id,cut_date),UNIQUE(account_id,source_hash));
        CREATE TABLE IF NOT EXISTS credit_payment_links(statement_id INTEGER NOT NULL REFERENCES credit_statements(id),transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id),PRIMARY KEY(statement_id,transaction_id));
        CREATE TABLE IF NOT EXISTS credit_plans(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES credit_cards(account_id),ref TEXT NOT NULL,name TEXT NOT NULL,original INTEGER NOT NULL CHECK(original>0),installments INTEGER NOT NULL CHECK(installments BETWEEN 2 AND 120),billed INTEGER NOT NULL CHECK(billed>=0 AND billed<=installments),next_due TEXT NOT NULL,plan_type TEXT NOT NULL DEFAULT 'msi' CHECK(plan_type IN ('msi','fixed')),monthly_payment INTEGER CHECK(monthly_payment>0),principal_pending INTEGER CHECK(principal_pending>=0),updated_by INTEGER NOT NULL REFERENCES users(id),UNIQUE(account_id,ref));
        CREATE TABLE IF NOT EXISTS credit_import_rows(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES credit_cards(account_id),statement_id INTEGER NOT NULL REFERENCES credit_statements(id),row_key TEXT NOT NULL,transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id),UNIQUE(account_id,row_key));
        CREATE TABLE IF NOT EXISTS income_rules(id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES accounts(id),created_by INTEGER NOT NULL REFERENCES users(id),name TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),frequency TEXT NOT NULL CHECK(frequency IN ('weekly','fortnightly','semimonthly','monthly')),start_date TEXT NOT NULL,end_date TEXT,scope TEXT NOT NULL CHECK(scope IN ('personal','shared')));
        CREATE TABLE IF NOT EXISTS bank_import_rows(account_id INTEGER NOT NULL REFERENCES accounts(id),source_hash TEXT NOT NULL,row_index INTEGER NOT NULL,transaction_id INTEGER NOT NULL REFERENCES transactions(id),PRIMARY KEY(account_id,source_hash,row_index));
        CREATE TABLE IF NOT EXISTS edit_history(id INTEGER PRIMARY KEY,actor INTEGER NOT NULL REFERENCES users(id),event TEXT NOT NULL,ref_id INTEGER NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)
        for r in c.execute("""SELECT p.transaction_id,p.rule_id,p.due_date,r.name,r.amount,r.category,r.account_id,r.variable,r.frequency,r.reminder_days
            FROM recurring_payments p JOIN recurring r ON r.id=p.rule_id LEFT JOIN recurring_paid_snapshot s ON s.transaction_id=p.transaction_id WHERE s.transaction_id IS NULL""").fetchall():
            details={k:r[k] for k in ("name","amount","category","account_id","variable","frequency","reminder_days")}
            c.execute("INSERT INTO recurring_paid_snapshot VALUES(?,?,?,?,?)",(r["transaction_id"],r["rule_id"],r["due_date"],r["due_date"],json.dumps(details,ensure_ascii=False)))
        c.execute("PRAGMA user_version=7")
        c.execute("COMMIT")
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
def read_account(c,id,uid,active=False,previous_id=None):
    try:id=int(id)
    except (ValueError,TypeError):error("Cuenta inválida")
    r=c.execute("SELECT a.*,COALESCE(ac.archived,0) archived FROM accounts a LEFT JOIN account_control ac ON ac.account_id=a.id WHERE a.id=? AND (a.scope='shared' OR a.owner=?)",(id,uid)).fetchone()
    if not r:error("Cuenta no disponible",404)
    if active and r["archived"] and id!=previous_id:error("La cuenta está archivada. Restáurala o selecciona otra cuenta.",409)
    return r
def remember(c,uid,event,id):c.execute("INSERT INTO audit(actor,event,ref_id) VALUES(?,?,?)",(uid,event,id))
def check_transaction(c,d,uid,old=None):
    kind=d.get("kind")
    if kind not in KINDS:error("Tipo inválido")
    a=read_account(c,d.get("account_id"),uid,active=True,previous_id=old["account_id"] if old else None)
    scope=d.get("scope")
    if scope not in {"personal","shared"}:error("Ámbito inválido")
    if a["scope"]=="shared" and scope!="shared":error("Una cuenta común requiere ámbito compartido.")
    dt=valid_date(d.get("date"))
    if a["kind"]=="credito" and dt>date.today().isoformat():error("Los movimientos de tarjeta deben ser reales, no futuros.")
    if dt<a["opening_date"]:error("La fecha es anterior al saldo inicial de la cuenta.")
    target=None
    if a["kind"]=="credito" and kind=="transfer":error("No se admiten disposiciones de efectivo ni transferencias desde tarjetas en esta versión.")
    if a["kind"]=="credito" and kind=="income" and d.get("category")!="Devolución de tarjeta":error("Para devoluciones de una tarjeta usa la categoría Devolución de tarjeta; los abonos se registran como transferencias.")
    if kind=="transfer":
        t=read_account(c,d.get("target_id"),uid,active=True,previous_id=old["target_id"] if old else None)
        if t["id"]==a["id"]:error("Elige dos cuentas diferentes.")
        if t["kind"]=="credito" and dt>date.today().isoformat():error("Los abonos de tarjeta deben ser reales, no futuros.")
        if dt<t["opening_date"]:error("Fecha anterior al saldo inicial de la cuenta destino.")
        target=t["id"]
        if t["kind"]=="credito" and t["scope"]=="personal" and a["scope"]=="shared":error("No se admite pagar una tarjeta personal directamente con el fondo común; registra primero un reembolso al titular.")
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
# Reconciliation belongs to the balance ledger, NOT the income/expense ledger.
ACCOUNT_BALANCE_SQL="""SELECT a.*,COALESCE(ac.archived,0) archived,
    COALESCE((SELECT SUM(delta) FROM account_adjustments WHERE account_id=a.id),0) adjustment_total,
    a.opening+COALESCE((SELECT SUM(CASE WHEN t.account_id=a.id AND t.kind='income' THEN t.amount
    WHEN t.account_id=a.id AND t.kind IN ('expense','transfer') THEN -t.amount
    WHEN t.target_id=a.id AND t.kind='transfer' THEN t.amount ELSE 0 END) FROM transactions t WHERE t.voided=0
    AND (t.account_id=a.id OR t.target_id=a.id)),0)+COALESCE((SELECT SUM(delta) FROM account_adjustments WHERE account_id=a.id),0) balance
    FROM accounts a LEFT JOIN account_control ac ON ac.account_id=a.id"""
def account_balance(c,id):
    return c.execute(ACCOUNT_BALANCE_SQL+" WHERE a.id=?",(id,)).fetchone()

def account_rule_refs(c,id):
    # Include stopped-but-not-archived rules and exceptions, even those of the other profile.
    # This is conservative: archive a finished rule before archiving its account.
    return c.execute("""SELECT r.* FROM recurring r WHERE NOT EXISTS(SELECT 1 FROM recurring_control rc WHERE rc.rule_id=r.id AND rc.archived=1)
        AND (r.account_id=? OR EXISTS(SELECT 1 FROM recurring_overrides o WHERE o.rule_id=r.id AND o.account_id=?)) ORDER BY r.id""",(id,id)).fetchall()

def account_can_delete(c,id):
    if c.execute("SELECT 1 FROM income_rules WHERE account_id=? UNION ALL SELECT 1 FROM bank_import_rows WHERE account_id=?",(id,id)).fetchone():return False
    if c.execute("SELECT 1 FROM credit_statements WHERE account_id=? UNION ALL SELECT 1 FROM credit_plans WHERE account_id=?",(id,id)).fetchone():return False
    if c.execute("""SELECT 1 FROM transactions WHERE account_id=? OR target_id=? UNION ALL
        SELECT 1 FROM account_adjustments WHERE account_id=? UNION ALL SELECT 1 FROM recurring WHERE account_id=? UNION ALL
        SELECT 1 FROM recurring_overrides WHERE account_id=? LIMIT 1""",(id,id,id,id,id)).fetchone():return False
    # Paid snapshots can retain a former habitual account after reassignment.
    for s in c.execute("SELECT details FROM recurring_paid_snapshot"):
        try:
            if json.loads(s[0]).get("account_id")==id:return False
        except (ValueError,AttributeError):return False
    return True

@APP.get("/api/accounts")
def accounts(request:Request):
    u=get_user(request)
    with conn() as c:
        rows=c.execute(ACCOUNT_BALANCE_SQL+" WHERE a.scope='shared' OR a.owner=? ORDER BY a.scope,archived,a.id",(u["id"],)).fetchall()
        return [dict(r)|{"can_delete":account_can_delete(c,r["id"]),"recurring_refs":len(account_rule_refs(c,r["id"]))} for r in rows]
@APP.post("/api/accounts")
def create_account(d:dict,request:Request):
    u=get_user(request,True);name=text(d.get("name"),70);kind=d.get("kind");scope=d.get("scope");opening=cents(d.get("opening",0));dt=valid_date(d.get("opening_date"))
    if kind not in TYPES or scope not in {"personal","shared"}:error("Tipo o ámbito inválido.")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        next_id=c.execute("SELECT MAX(COALESCE((SELECT MAX(id) FROM accounts),0),COALESCE((SELECT MAX(ref_id) FROM edit_history WHERE event='delete_account'),0))+1").fetchone()[0]
        cur=c.execute("INSERT INTO accounts(id,owner,name,kind,opening,opening_date,scope) VALUES(?,?,?,?,?,?,?)",(next_id,u["id"] if scope=="personal" else None,name,kind,opening,dt,scope));remember(c,u["id"],"create_account",cur.lastrowid)
    return {"id":cur.lastrowid}
def movements(c,uid,scope,month):
    return [dict(r) for r in c.execute("""SELECT t.id,t.date,t.kind,t.amount,t.category,t.description,t.scope,t.created_by,t.source,a.kind account_kind,CASE WHEN a.owner IS NULL OR a.owner=? THEN a.name ELSE 'Cuenta personal de la pareja' END account,CASE WHEN b.owner IS NULL OR b.owner=? THEN b.name ELSE 'Cuenta personal de la pareja' END target FROM transactions t JOIN accounts a ON a.id=t.account_id LEFT JOIN accounts b ON b.id=t.target_id WHERE t.voided=0 AND t.scope=? AND (t.scope='shared' OR t.created_by=?) AND substr(t.date,1,7)=? ORDER BY t.date DESC,t.id DESC""",(uid,uid,scope,uid,month))]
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
        if t["kind"] in ("expense","income") and c.execute("SELECT 1 FROM accounts WHERE id=? AND kind='credito'",(t["account_id"],)).fetchone():
            if c.execute("SELECT 1 FROM transactions WHERE voided=0 AND account_id=? AND kind=? AND date=? AND amount=?",(t["account_id"],t["kind"],t["date"],t["amount"])).fetchone() and d.get("allow_duplicates") is not True:error("Posible cargo o devolución duplicado. Revisa Movimientos.",409)
        if t["kind"]=="transfer" and c.execute("SELECT 1 FROM accounts WHERE id=? AND kind='credito'",(t["target_id"],)).fetchone():
            if t["date"]>date.today().isoformat():error("El abono debe corresponder a un pago realizado.")
            if c.execute("SELECT 1 FROM transactions WHERE kind='transfer' AND voided=0 AND account_id=? AND target_id=? AND date=? AND amount=?",(t["account_id"],t["target_id"],t["date"],t["amount"])).fetchone() and d.get("allow_duplicates") is not True:error("Posible abono duplicado. Revisa Movimientos.",409)
        id=insert_transaction(c,t,u["id"])
    return {"id":id}
@APP.delete("/api/movements/{id}")
def void_movement(id:int,request:Request):
    u=get_user(request,True)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        cur=c.execute("UPDATE transactions SET voided=1 WHERE id=? AND created_by=? AND voided=0",(id,u["id"]))
        if not cur.rowcount:error("Movimiento no disponible",404)
        c.execute("DELETE FROM credit_payment_links WHERE transaction_id=?",(id,))
        c.execute("DELETE FROM credit_import_rows WHERE transaction_id=?",(id,))
        c.execute("DELETE FROM bank_import_rows WHERE transaction_id=?",(id,))
        link=c.execute("SELECT * FROM recurring_payments WHERE transaction_id=?",(id,)).fetchone()
        if link:record_edit(c,u["id"],"unlink_voided_payment",id,dict(link),{})
        c.execute("DELETE FROM recurring_payments WHERE transaction_id=?",(id,))
        remember(c,u["id"],"void_transaction",id)
    return {"ok":True}
@APP.get("/api/summary")
def summary(request:Request,scope:str="shared",month:str="2026-12"):
    u=get_user(request);month_ok(month)
    if scope not in {"shared","personal"}:error("Ámbito inválido")
    with conn() as c:
        rows=movements(c,u["id"],scope,month)
        income=sum(r["amount"] for r in rows if r["kind"]=="income" and r["account_kind"]!="credito")
        expense=sum(r["amount"]*(1 if r["kind"]=="expense" else -1) for r in rows if r["kind"]=="expense" or (r["kind"]=="income" and r["account_kind"]=="credito"))
        cats={}
        for r in rows:
            if r["kind"]=="expense":cats[r["category"]]=cats.get(r["category"],0)+r["amount"]
            elif r["kind"]=="income" and r["account_kind"]=="credito":cats[r["category"]]=cats.get(r["category"],0)-r["amount"]
    ac=[a for a in accounts(request) if a["scope"]==scope]
    with conn() as c:
        plan=planning_totals(c,u["id"],scope,month)
        credit=credit_overview(c,u["id"],scope,month)
        adjustments=c.execute("""SELECT COALESCE(SUM(x.delta),0) FROM account_adjustments x JOIN accounts a ON a.id=x.account_id
            WHERE a.scope=? AND (a.scope='shared' OR a.owner=?) AND substr(x.date,1,7)=?""",(scope,u["id"],month)).fetchone()[0]
    return {"credit":credit,"net_worth":sum(a["balance"] for a in ac),"credit_debt":sum(max(0,-a["balance"]) for a in ac if a["kind"]=="credito"),"planning":plan,"adjustments":adjustments,"archived_balance":sum(a["balance"] for a in ac if a["archived"] and a["kind"]!="credito"),"active_liquid":sum(a["balance"] for a in ac if not a["archived"] and a["kind"]!="credito"),"income":income,"expense":expense,"net":income-expense,"liquid":sum(a["balance"] for a in ac if a["kind"]!="credito"),"categories":sorted(cats.items(),key=lambda x:-x[1]),"accounts":ac,"recent":rows[:5]}
# The household plan is intentionally separate from the cash ledger.
def pair_month(month):
    first,last=month_bounds(month)
    return first,last

def shift_month(month,n):
    y,m=map(int,month.split("-"));k=y*12+m-1+n;y,m=divmod(k,12)
    return f"{y:04d}-{m+1:02d}"

def pair_users(c):
    us=[dict(r) for r in c.execute("SELECT id,name,salary FROM users ORDER BY id")]
    if len(us)!=2:error("Configura los dos perfiles del hogar.",409)
    return us

def allocate(amount,salaries):
    total=sum(salaries)
    if not total:return [None,None]
    first=(amount*salaries[0]+total//2)//total
    return [first,amount-first]

def pair_policy(c,month,uid,create=False):
    row=c.execute("SELECT * FROM pair_months WHERE month=?",(month,)).fetchone()
    if not row and create:
        us=pair_users(c)
        c.execute("INSERT INTO pair_months(month,first_user,second_user,first_salary,second_salary,updated_by) VALUES(?,?,?,?,?,?)",(month,us[0]["id"],us[1]["id"],us[0]["salary"],us[1]["salary"],uid))
        row=c.execute("SELECT * FROM pair_months WHERE month=?",(month,)).fetchone()
        record_edit(c,uid,"create_pair_policy",0,{"month":month},dict(row))
    return row

def financing_rows(c,first,last):
    # No future-dated entries or adjustments. Only genuine shared movements.
    return c.execute("""SELECT t.date,t.kind,t.amount,t.category,a.owner src_owner,a.scope src_scope,a.kind src_kind,b.owner dst_owner,b.scope dst_scope,
        CASE WHEN p.transaction_id IS NULL THEN 0 ELSE 1 END recurring
        FROM transactions t JOIN accounts a ON a.id=t.account_id LEFT JOIN accounts b ON b.id=t.target_id
        LEFT JOIN recurring_payments p ON p.transaction_id=t.id
        WHERE t.voided=0 AND t.scope='shared' AND t.date BETWEEN ? AND ? AND t.date<=? ORDER BY t.date,t.id""",
        (first,last,date.today().isoformat())).fetchall()

def financing(rows,ids):
    result={id:{"transfers":0,"direct":0,"refunds":0,"halves":[0,0]} for id in ids}
    for r in rows:
        id=None;kind=None;amount=r["amount"]
        if r["kind"]=="expense" and r["src_scope"]=="personal":id=r["src_owner"];kind="direct"
        elif r["kind"]=="income" and r["src_kind"]=="credito" and r["src_scope"]=="personal":id=r["src_owner"];kind="refunds"
        elif r["kind"]=="transfer" and r["src_scope"]=="personal" and r["dst_scope"]=="shared":id=r["src_owner"];kind="transfers"
        elif r["kind"]=="transfer" and r["src_scope"]=="shared" and r["dst_scope"]=="personal":id=r["dst_owner"];kind="refunds"
        if id in result:
            result[id][kind]+=amount
            result[id]["halves"][0 if int(r["date"][8:10])<=15 else 1]+=(-amount if kind=="refunds" else amount)
    for d in result.values():d["total"]=d["transfers"]+d["direct"]-d["refunds"]
    return result

def build_pair(c,uid,month):
    first,last=pair_month(month);us=pair_users(c);ids=[u["id"] for u in us]
    # GET never locks in salaries or writes a plan. A saved plan fixes the month's policy.
    policy=pair_policy(c,month,uid)
    salaries=[policy["first_salary"],policy["second_salary"]] if policy else [u["salary"] for u in us]
    sumsalary=sum(salaries)
    rows=financing_rows(c,first.isoformat(),last.isoformat())
    actual=financing(rows,ids);total=sum(x["total"] for x in actual.values())
    retrospective=allocate(total,salaries) if total>=0 else [None,None]
    # Actual expenses by date, excluding linked recurring payments from variable budgets.
    variable={};recurring_spent=0
    for r in rows:
        if r["kind"]!="expense" and not (r["kind"]=="income" and r["src_kind"]=="credito"):continue
        if r["recurring"]:recurring_spent+=r["amount"];continue
        key=r["category"].strip().casefold()
        entry=variable.setdefault(key,{"category":r["category"],"amount":0});entry["amount"]+=r["amount"] if r["kind"]=="expense" else -r["amount"]
    items=[dict(x) for x in c.execute("SELECT id,kind,name,amount FROM pair_plan_items WHERE month=? ORDER BY kind,id",(month,))]
    budgets=[];savings=[];budget_keys=set();cumulative=0;prev=[0,0]
    for x in items:
        if x["kind"]=="budget":
            key=x["name"].strip().casefold();budget_keys.add(key);spent=variable.get(key,{}).get("amount",0)
            budgets.append(x|{"spent":spent,"remaining":x["amount"]-spent})
        else:
            cumulative+=x["amount"];current=allocate(cumulative,salaries)
            savings.append(x|{"shares":[current[i]-prev[i] if current[i] is not None else None for i in range(2)]})
            prev=current
    unbudgeted=sorted([v for k,v in variable.items() if k not in budget_keys],key=lambda v:v["category"])
    s=schedule(c,uid,"shared",month)
    rec=[];rec_halves=[0,0];prepaid_halves=[0,0];paid_due=0
    for x in s["items"]:
        if x["status"] not in {"scheduled","due","overdue","paid"}:continue
        h=0 if int(x["effective_date"][8:10])<=15 else 1
        rec_halves[h]+=x["amount"]
        prepaid=x["status"]=="paid" and x["paid_date"]<first.isoformat()
        if prepaid:prepaid_halves[h]+=x["amount"]
        if x["status"]=="paid" and x["paid_date"]<=date.today().isoformat():paid_due+=x["paid_amount"]
        rec.append({k:x.get(k) for k in ("id","due_date","effective_date","name","amount","variable","status","paid_date","paid_amount")}|{"prepaid":prepaid})
    budget_total=sum(x["amount"] for x in budgets);saving_total=sum(x["amount"] for x in savings)
    # Split each monthly variable/goal item, rather than just the combined amount.
    extras=[sum(x["amount"]//2 for x in budgets+savings),sum(x["amount"]-x["amount"]//2 for x in budgets+savings)]
    gross_halves=[rec_halves[i]+extras[i] for i in range(2)];gross=sum(gross_halves)
    net_halves=[gross_halves[i]-prepaid_halves[i] for i in range(2)]
    prior=policy["prior_funds"] if policy else 0
    # Agreed reserves reduce the first half, then the second. Never infer this from today's shared balance.
    coverage=min(prior,sum(net_halves));first_coverage=min(coverage,net_halves[0])
    targets=[net_halves[0]-first_coverage,net_halves[1]-(coverage-first_coverage)]
    funding=sum(targets);share=allocate(funding,salaries);h1=allocate(targets[0],salaries)
    for i,u in enumerate(us):
        details=actual[u["id"]];goal=share[i];now_paid=details["total"];halves=[h1[i],goal-h1[i]] if goal is not None else [None,None]
        u.update(current_salary=u["salary"],salary=salaries[i],ratio=(salaries[i]/sumsalary if sumsalary else None),
            contribution=now_paid,transfers=details["transfers"],direct=details["direct"],refunds=details["refunds"],
            target=retrospective[i],balance=now_paid-retrospective[i] if retrospective[i] is not None else None,
            planned_target=goal,pending=max(0,goal-now_paid) if goal is not None else None,
            excess=max(0,now_paid-goal) if goal is not None else None,remaining_salary=salaries[i]-goal if goal is not None else None,
            halves=[{"target":halves[j],"contribution":details["halves"][j],"pending":max(0,halves[j]-details["halves"][j]) if halves[j] is not None else None} for j in range(2)])
    history=[]
    months=[shift_month(month,-i) for i in range(5,-1,-1) if shift_month(month,-i)>="2000-01"]
    if months:
        hist=financing_rows(c,months[0]+"-01",last.isoformat());by_month={}
        for r in hist:by_month.setdefault(r["date"][:7],[]).append(r)
        for m in months:
            f=financing(by_month.get(m,[]),ids)
            history.append({"month":m,"contributions":[f[id]["total"] for id in ids],"total":sum(f[id]["total"] for id in ids)})
    return {"credit":credit_overview(c,uid,"shared",month),"month":month,"users":us,"total":total,"policy":"Aportaciones netas registradas por fecha real. El objetivo se calcula sobre el plan del mes, sin generar pagos.",
        "policy_fixed":bool(policy),"policy_updated_at":policy["updated_at"] if policy else None,
        "plan":{"items":items,"budgets":budgets,"savings":savings,"unbudgeted":unbudgeted,"recurring":rec,
            "recurring_total":sum(rec_halves),"recurring_paid_due":paid_due,"recurring_spent":recurring_spent,
            "budget_total":budget_total,"saving_total":saving_total,"variable_spent":sum(v["amount"] for v in variable.values()),
            "gross":gross,"prepaid":sum(prepaid_halves),"prior_funds":prior,"prior_applied":coverage,"funding":funding,
            "halves":targets,"overdue_previous":sum(x["amount"] for x in s["overdue"]),
            "actual_expense":recurring_spent+sum(v["amount"] for v in variable.values())},"history":history}

@APP.get("/api/pair")
def pair(request:Request,month:str=date.today().isoformat()[:7]):
    uid=get_user(request)["id"];pair_month(month)
    with conn() as c:
        c.execute("BEGIN")
        return build_pair(c,uid,month)

def pair_item_values(d):
    kind=d.get("kind");name=text(d.get("name"),70);amount=cents(d.get("amount"),True)
    if kind not in ("budget","saving"):error("Elige presupuesto o meta de ahorro.")
    return kind,name,amount

def unique_pair_name(c,month,kind,name,exclude=0):
    rows=c.execute("SELECT id,name FROM pair_plan_items WHERE month=? AND kind=? AND id!=?",(month,kind,exclude))
    if any(r["name"].strip().casefold()==name.strip().casefold() for r in rows):error("Ya existe un concepto con ese nombre en el mes.",409)

@APP.post("/api/pair/items")
def create_pair_item(d:dict,request:Request):
    uid=get_user(request,True)["id"];month=d.get("month");pair_month(month);kind,name,amount=pair_item_values(d)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");pair_policy(c,month,uid,True);unique_pair_name(c,month,kind,name)
        cur=c.execute("INSERT INTO pair_plan_items(month,kind,name,amount,created_by,updated_by) VALUES(?,?,?,?,?,?)",(month,kind,name,amount,uid,uid))
        record_edit(c,uid,"create_pair_item",cur.lastrowid,{},{"month":month,"kind":kind,"name":name,"amount":amount})
        return {"id":cur.lastrowid}

@APP.put("/api/pair/items/{id}")
def edit_pair_item(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];month=d.get("month");pair_month(month);kind,name,amount=pair_item_values(d)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");old=c.execute("SELECT * FROM pair_plan_items WHERE id=? AND month=?",(id,month)).fetchone()
        if not old:error("Concepto no disponible en este mes.",404)
        unique_pair_name(c,month,kind,name,id)
        c.execute("UPDATE pair_plan_items SET kind=?,name=?,amount=?,updated_by=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(kind,name,amount,uid,id))
        record_edit(c,uid,"edit_pair_item",id,dict(old),{"month":month,"kind":kind,"name":name,"amount":amount})
    return {"ok":True}

@APP.delete("/api/pair/items/{id}")
def delete_pair_item(id:int,month:str,request:Request):
    uid=get_user(request,True)["id"];pair_month(month)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");old=c.execute("SELECT * FROM pair_plan_items WHERE id=? AND month=?",(id,month)).fetchone()
        if not old:error("Concepto no disponible en este mes.",404)
        record_edit(c,uid,"delete_pair_item",id,dict(old),{});c.execute("DELETE FROM pair_plan_items WHERE id=?",(id,))
    return {"ok":True}

@APP.put("/api/pair/policy")
def update_pair_policy(d:dict,request:Request):
    uid=get_user(request,True)["id"];month=d.get("month");pair_month(month);action=d.get("action")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");old=pair_policy(c,month,uid,True)
        if action=="salaries":
            us=pair_users(c)
            c.execute("UPDATE pair_months SET first_salary=?,second_salary=?,updated_by=?,updated_at=CURRENT_TIMESTAMP WHERE month=?",(us[0]["salary"],us[1]["salary"],uid,month))
        elif action=="prior_funds":
            n=cents(d.get("prior_funds"))
            if n<0:error("Los fondos previos no pueden ser negativos.")
            c.execute("UPDATE pair_months SET prior_funds=?,updated_by=?,updated_at=CURRENT_TIMESTAMP WHERE month=?",(n,uid,month))
        else:error("Acción inválida.")
        updated=pair_policy(c,month,uid)
        record_edit(c,uid,"edit_pair_policy",0,dict(old),dict(updated))
    return {"ok":True}

@APP.post("/api/pair/copy")
def copy_pair_plan(d:dict,request:Request):
    uid=get_user(request,True)["id"];month=d.get("month");pair_month(month)
    prev=shift_month(month,-1);pair_month(prev)
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM pair_plan_items WHERE month=?",(month,)).fetchone():error("El mes ya tiene conceptos. No se sobrescribirán.",409)
        rows=c.execute("SELECT kind,name,amount FROM pair_plan_items WHERE month=? ORDER BY id",(prev,)).fetchall()
        if not rows:error("El mes anterior no tiene presupuestos ni metas para copiar.",409)
        pair_policy(c,month,uid,True)
        for r in rows:
            cur=c.execute("INSERT INTO pair_plan_items(month,kind,name,amount,created_by,updated_by) VALUES(?,?,?,?,?,?)",(month,r["kind"],r["name"],r["amount"],uid,uid))
            record_edit(c,uid,"copy_pair_item",cur.lastrowid,{"month":prev},dict(r)|{"month":month})
    return {"ok":True,"count":len(rows)}

def csv_rows(c,d,uid):
    if read_account(c,d.get("account_id"),uid)["kind"]=="credito":error("Importa los estados de tarjeta desde Tarjetas, no desde el CSV de cuentas.")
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
    return c.execute("""SELECT r.*,a.owner account_owner,a.name account_name,COALESCE((SELECT archived FROM recurring_control WHERE rule_id=r.id),0) archived,EXISTS(SELECT 1 FROM recurring_pauses WHERE rule_id=r.id AND end_date IS NULL) paused FROM recurring r
        JOIN accounts a ON a.id=r.account_id WHERE r.scope=? AND (r.scope='shared' OR r.created_by=?)
        ORDER BY r.name,r.id""",(scope,uid)).fetchall()

def get_rule(c,uid,id):
    r=c.execute("""SELECT r.*,a.owner account_owner,a.name account_name,COALESCE((SELECT archived FROM recurring_control WHERE rule_id=r.id),0) archived,EXISTS(SELECT 1 FROM recurring_pauses WHERE rule_id=r.id AND end_date IS NULL) paused FROM recurring r
        JOIN accounts a ON a.id=r.account_id WHERE r.id=? AND (r.scope='shared' OR r.created_by=?)""",(id,uid)).fetchone()
    if not r:error("Compromiso no disponible",404)
    return r

def public_rule(r,uid):
    result={k:r[k] for k in ("id","created_by","name","amount","variable","frequency","start_date","end_date","category","scope","reminder_days","archived","paused")}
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

def recurrence_details(r):
    return {k:r[k] for k in ("name","amount","category","account_id","variable","frequency","reminder_days")}

def effective_occurrence(c,r,due):
    details=recurrence_details(r)
    override=c.execute("SELECT * FROM recurring_overrides WHERE rule_id=? AND due_date=?",(r["id"],due)).fetchone()
    effective=due
    if override:
        details.update({k:override[k] for k in ("name","amount","category","account_id")})
        effective=override["effective_date"]
    paused=c.execute("SELECT 1 FROM recurring_pauses WHERE rule_id=? AND start_date<=? AND (end_date IS NULL OR end_date>?)",(r["id"],effective,effective)).fetchone()
    return details,effective,bool(override and override["skipped"]),bool(paused)

def schedule(c,uid,scope,month):
    first,last=month_bounds(month)
    now=date.today()
    rows=[];overdue=[]
    rules=visible_rules(c,uid,scope)
    paid={(p["rule_id"],p["due_date"]):p for p in c.execute("""SELECT p.*,t.date paid_date,t.amount paid_amount,t.created_by paid_by,t.account_id,a.owner account_owner,a.name account_name,s.effective_date,s.details
        FROM recurring_payments p JOIN recurring r ON r.id=p.rule_id JOIN transactions t ON t.id=p.transaction_id JOIN accounts a ON a.id=t.account_id
        LEFT JOIN recurring_paid_snapshot s ON s.transaction_id=p.transaction_id
        WHERE r.scope=? AND (r.scope='shared' OR r.created_by=?) AND t.voided=0""",(scope,uid))}
    for r in rules:
        public=public_rule(r,uid)
        # Original due date is the stable identity, even if moved to another month.
        keys=set(d.isoformat() for d in due_dates(r,date.fromisoformat(r["start_date"]),last))
        keys.update(p[1] for p in paid if p[0]==r["id"])
        keys.update(x[0] for x in c.execute("SELECT due_date FROM recurring_overrides WHERE rule_id=? AND effective_date<=?",(r["id"],last.isoformat())))
        for key in sorted(keys):
            payment=paid.get((r["id"],key))
            if not payment and (r["archived"] or not list(due_dates(r,date.fromisoformat(key),date.fromisoformat(key)))):continue
            details,effective,skipped,paused=effective_occurrence(c,r,key)
            if payment and payment["details"]:
                details=json.loads(payment["details"]);effective=payment["effective_date"]
            d=date.fromisoformat(effective)
            if d>last:continue
            state="paid" if payment else "skipped" if skipped else "paused" if paused else "overdue" if d<now else "due" if d<=now+timedelta(days=details["reminder_days"]) else "scheduled"
            if d<first and (state!="overdue"):continue
            item=public|{k:v for k,v in details.items() if k!="account_id"}|{"due_date":key,"effective_date":effective,"status":state,"overridden":bool(c.execute("SELECT 1 FROM recurring_overrides WHERE rule_id=? AND due_date=?",(r["id"],key)).fetchone())}
            a=c.execute("SELECT name,owner FROM accounts WHERE id=?",(details["account_id"],)).fetchone()
            item.update(account_id=details["account_id"] if a["owner"] in (None,uid) else None,account_name=a["name"] if a["owner"] in (None,uid) else "Cuenta personal de la pareja")
            if payment:
                item.update(paid_date=payment["paid_date"],paid_amount=payment["paid_amount"],transaction_id=payment["transaction_id"],paid_by=payment["paid_by"],paid_account=payment["account_name"] if payment["account_owner"] in (None,uid) else "Cuenta personal de la pareja")
            (overdue if d<first else rows).append(item)
    rows.sort(key=lambda x:(x["effective_date"],x["name"]))
    overdue.sort(key=lambda x:(x["effective_date"],x["name"]))
    return {"rules":[public_rule(r,uid) for r in rules],"items":rows,"overdue":overdue}

def planning_totals(c,uid,scope,month):
    if not "2000-01"<=month<="2100-12":return {"pending":0,"overdue_previous":0,"count":0,"reminders":0}
    s=schedule(c,uid,scope,month)
    pending=[x for x in s["items"] if x["status"] in {"scheduled","due","overdue"}]
    return {"pending":sum(x["amount"] for x in pending),"overdue_previous":sum(x["amount"] for x in s["overdue"]),"count":len(pending)+len(s["overdue"]),"reminders":sum(x["status"] in {"due","overdue"} for x in pending)+len(s["overdue"])}

@APP.get("/api/recurring")
def list_recurring(request:Request,scope:str="shared",month:str=date.today().isoformat()[:7]):
    u=get_user(request);scope_ok(scope)
    with conn() as c:return schedule(c,u["id"],scope,month)|{"credit":credit_overview(c,u["id"],scope,month)}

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
        a=read_account(c,d.get("account_id"),uid,active=True)
        if a["scope"]=="shared" and scope!="shared":error("Una cuenta común requiere ámbito compartido.")
        if start<a["opening_date"]:error("El inicio es anterior al saldo inicial de la cuenta.")
        if c.execute("""SELECT 1 FROM recurring WHERE scope=? AND (scope='shared' OR created_by=?) AND account_id=? AND name=? COLLATE NOCASE AND amount=? AND frequency=? AND start_date=? AND (end_date IS NULL OR end_date>=?) AND NOT EXISTS(SELECT 1 FROM recurring_control rc WHERE rc.rule_id=recurring.id AND rc.archived=1)""",(scope,uid,a["id"],name,amount,frequency,start,start)).fetchone():error("Ya existe una regla equivalente para esta cuenta y fecha. Usa un nombre distinto si son dos compromisos.",409)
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
        if r["archived"]:error("El compromiso está archivado.",409)
        if r["end_date"] and end>=r["end_date"]:error("El compromiso ya finaliza en esa fecha o antes.",409)
        if c.execute("SELECT 1 FROM recurring_payments p LEFT JOIN recurring_paid_snapshot s ON s.transaction_id=p.transaction_id WHERE p.rule_id=? AND (p.due_date>=? OR s.effective_date>=?)",(id,stop,stop)).fetchone():error("Hay un pago confirmado después de la fecha elegida.",409)
        if c.execute("SELECT 1 FROM recurring_overrides WHERE rule_id=? AND (due_date>=? OR effective_date>=?)",(id,stop,stop)).fetchone():error("Restablece los vencimientos modificados desde esa fecha antes de finalizar.",409)
        c.execute("UPDATE recurring SET end_date=? WHERE id=?",(end,id));record_edit(c,uid,"stop_recurring",id,dict(r),{"end_date":end})
    return {"ok":True}

@APP.get("/api/recurring/{id}/candidates")
def recurring_candidates(id:int,request:Request,due_date:str,account_id:int,payment_date:str):
    u=get_user(request);uid=u["id"]
    with conn() as c:
        r=get_rule(c,uid,id);check_payable(c,r,due_date);read_account(c,account_id,uid,active=True);valid_date(payment_date)
        return [dict(x) for x in c.execute("""SELECT t.id,t.amount,t.description,t.category,CASE WHEN p.transaction_id IS NULL THEN 0 ELSE 1 END linked
            FROM transactions t LEFT JOIN recurring_payments p ON p.transaction_id=t.id WHERE t.account_id=? AND t.scope=? AND t.date=? AND t.kind='expense' AND t.voided=0 ORDER BY t.id DESC""",(account_id,r["scope"],payment_date))]

@APP.post("/api/recurring/{id}/confirm")
def confirm_recurring(id:int,d:dict,request:Request):
    u=get_user(request,True);uid=u["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=get_rule(c,uid,id);due=check_payable(c,r,d.get("due_date"));details,effective,_,_=effective_occurrence(c,r,due)
        if c.execute("SELECT 1 FROM recurring_payments WHERE rule_id=? AND due_date=?",(id,due)).fetchone():error("Este vencimiento ya está pagado.",409)
        t=check_transaction(c,{"kind":"expense","scope":r["scope"],"category":details["category"],"description":d.get("description",details["name"]),"account_id":d.get("account_id"),"date":d.get("payment_date"),"amount":d.get("amount")},uid)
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
        c.execute("INSERT INTO recurring_payments VALUES(?,?,?)",(id,due,txid))
        c.execute("INSERT INTO recurring_paid_snapshot VALUES(?,?,?,?,?)",(txid,id,due,effective,json.dumps(details,ensure_ascii=False)))
        remember(c,uid,"confirm_recurring",id)
    return {"id":txid,"ok":True}

# Corrections: every mutation is serialized and preserves before/after audit data.
def record_edit(c,uid,event,id,before,after):
    remember(c,uid,event,id)
    c.execute("INSERT INTO edit_history(actor,event,ref_id,before_json,after_json) VALUES(?,?,?,?,?)",
              (uid,event,id,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))

def owned_rule(c,uid,id):
    r=get_rule(c,uid,id)
    if r["created_by"]!=uid:error("Solo el creador puede modificar este compromiso.",403)
    return r

def check_payable(c,r,due):
    due=check_due(r,due).isoformat()
    if c.execute("SELECT 1 FROM recurring_payments WHERE rule_id=? AND due_date=?",(r["id"],due)).fetchone():error("Este vencimiento ya está pagado.",409)
    _,_,skipped,paused=effective_occurrence(c,r,due)
    if r["archived"] or skipped or paused:error("El vencimiento está omitido, pausado o archivado.",409)
    return due

def rule_values(c,d,uid):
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
    a=read_account(c,d.get("account_id"),uid,active=True)
    if a["scope"]=="shared" and scope!="shared":error("Una cuenta común requiere ámbito compartido.")
    if start<a["opening_date"]:error("El inicio es anterior al saldo inicial de la cuenta.")
    return dict(name=name,amount=amount,variable=int(d["variable"]),frequency=frequency,start_date=start,end_date=end,category=category,scope=scope,account_id=a["id"],reminder_days=reminder)

RULE_FIELDS=("name","amount","variable","frequency","start_date","end_date","category","scope","account_id","reminder_days")

def assert_distinct_rule(c,uid,v,exclude):
    if c.execute("""SELECT 1 FROM recurring WHERE id!=? AND scope=? AND (scope='shared' OR created_by=?) AND account_id=? AND name=? COLLATE NOCASE AND amount=? AND frequency=? AND start_date=?
                 AND (end_date IS NULL OR end_date>=?) AND NOT EXISTS(SELECT 1 FROM recurring_control rc WHERE rc.rule_id=recurring.id AND rc.archived=1)""",
                 (exclude,v["scope"],uid,v["account_id"],v["name"],v["amount"],v["frequency"],v["start_date"],v["start_date"])).fetchone():
        error("Ya existe una regla equivalente.",409)

@APP.put("/api/recurring/{id}")
def edit_recurring(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=owned_rule(c,uid,id)
        if r["archived"]:error("El compromiso está archivado.",409)
        v=rule_values(c,d,uid);mode=d.get("mode")
        assert_distinct_rule(c,uid,v,id)
        if mode=="all":
            # Preserve paid snapshots and keep original identity of historical due dates.
            history=c.execute("SELECT 1 FROM recurring_paid_snapshot WHERE rule_id=?",(id,)).fetchone()
            exceptions=c.execute("SELECT 1 FROM recurring_overrides WHERE rule_id=? UNION ALL SELECT 1 FROM recurring_pauses WHERE rule_id=? LIMIT 1",(id,id)).fetchone()
            changed_anchor=any(v[k]!=r[k] for k in ("start_date","end_date","frequency","scope"))
            if changed_anchor and (history or exceptions):error("Hay historial o excepciones. Cambia fechas, frecuencia o ámbito mediante «Desde una fecha».",409)
            c.execute("UPDATE recurring SET "+",".join(k+"=?" for k in RULE_FIELDS)+" WHERE id=?",(*[v[k] for k in RULE_FIELDS],id))
            record_edit(c,uid,"edit_recurring",id,dict(r),v)
            return {"id":id}
        if mode!="future":error("Selecciona el alcance de la edición.")
        cut=plan_date(d.get("from_date"))
        if cut<date.today().isoformat():error("Elige hoy o una fecha futura; para un vencimiento pasado usa la edición individual.")
        if v["start_date"]<cut:error("El primer nuevo vencimiento debe ser igual o posterior a la fecha de cambio.")
        if r["end_date"] and cut>r["end_date"]:error("La regla ya terminó antes de esa fecha.")
        if r["paused"]:error("Reactiva primero la regla pausada.",409)
        if c.execute("""SELECT 1 FROM recurring_payments p LEFT JOIN recurring_paid_snapshot s ON s.transaction_id=p.transaction_id
            WHERE p.rule_id=? AND (p.due_date>=? OR s.effective_date>=?)""",(id,cut,cut)).fetchone():
            error("Elige una fecha posterior a todos los vencimientos pagados.",409)
        if c.execute("SELECT 1 FROM recurring_overrides WHERE rule_id=? AND (due_date>=? OR effective_date>=?)",(id,cut,cut)).fetchone():
            error("Restablece los vencimientos individuales desde esa fecha antes de cambiar la regla.",409)
        end=(date.fromisoformat(cut)-timedelta(days=1)).isoformat()
        c.execute("UPDATE recurring SET end_date=? WHERE id=?",(end,id))
        cur=c.execute("INSERT INTO recurring(created_by,"+",".join(RULE_FIELDS)+") VALUES("+",".join("?" for _ in range(len(RULE_FIELDS)+1))+")",(uid,*[v[k] for k in RULE_FIELDS]))
        record_edit(c,uid,"split_recurring",id,dict(r),{"end_date":end,"new_rule_id":cur.lastrowid,"new_rule":v})
        return {"id":cur.lastrowid}

@APP.put("/api/recurring/{id}/occurrence")
def edit_occurrence(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=owned_rule(c,uid,id);due=check_payable(c,r,d.get("due_date"))
        before,effective,_,_=effective_occurrence(c,r,due)
        new_date=plan_date(d.get("effective_date"));name=text(d.get("name"),80);category=text(d.get("category"),70);amount=cents(d.get("amount"),True)
        a=read_account(c,d.get("account_id"),uid,active=True)
        if a["scope"]=="shared" and r["scope"]!="shared":error("Una cuenta común requiere ámbito compartido.")
        if new_date<a["opening_date"]:error("La fecha es anterior al saldo inicial de la cuenta.")
        if new_date!=due and list(due_dates(r,date.fromisoformat(new_date),date.fromisoformat(new_date))):error("La nueva fecha coincide con otro vencimiento de la misma regla.",409)
        if c.execute("SELECT 1 FROM recurring_overrides WHERE rule_id=? AND due_date!=? AND effective_date=?",(id,due,new_date)).fetchone():error("La nueva fecha coincide con otro vencimiento modificado.",409)
        c.execute("""INSERT INTO recurring_overrides VALUES(?,?,?,?,?,?,?,0) ON CONFLICT(rule_id,due_date) DO UPDATE SET effective_date=excluded.effective_date,name=excluded.name,amount=excluded.amount,category=excluded.category,account_id=excluded.account_id,skipped=0""",(id,due,new_date,name,amount,category,a["id"]))
        record_edit(c,uid,"edit_occurrence",id,before|{"due_date":due,"effective_date":effective},{"due_date":due,"effective_date":new_date,"name":name,"amount":amount,"category":category,"account_id":a["id"]})
    return {"ok":True}

@APP.post("/api/recurring/{id}/occurrence/action")
def occurrence_action(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];action=d.get("action")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=owned_rule(c,uid,id);due=check_due(r,d.get("due_date")).isoformat()
        if r["archived"] or c.execute("SELECT 1 FROM recurring_payments WHERE rule_id=? AND due_date=?",(id,due)).fetchone():error("No se puede modificar un vencimiento pagado o archivado.",409)
        old=c.execute("SELECT * FROM recurring_overrides WHERE rule_id=? AND due_date=?",(id,due)).fetchone()
        if action=="reset":
            if not old:error("No hay modificación que restablecer.",409)
            c.execute("DELETE FROM recurring_overrides WHERE rule_id=? AND due_date=?",(id,due))
        elif action=="skip":
            details,effective,skipped,paused=effective_occurrence(c,r,due)
            if skipped or paused:error("El vencimiento ya está omitido o pausado.",409)
            c.execute("""INSERT INTO recurring_overrides VALUES(?,?,?,?,?,?,?,1) ON CONFLICT(rule_id,due_date) DO UPDATE SET skipped=1""",(id,due,effective,details["name"],details["amount"],details["category"],details["account_id"]))
        else:error("Acción inválida.")
        record_edit(c,uid,action+"_occurrence",id,dict(old) if old else {"due_date":due},{"due_date":due,"action":action})
    return {"ok":True}

@APP.post("/api/recurring/{id}/state")
def recurring_state(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];action=d.get("action");now=date.today().isoformat()
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");r=owned_rule(c,uid,id)
        if action=="restore":
            if not r["archived"]:error("La regla no está archivada.",409)
            read_account(c,r["account_id"],uid,active=True)
            for o in c.execute("SELECT DISTINCT account_id FROM recurring_overrides WHERE rule_id=?",(id,)):
                read_account(c,o["account_id"],uid,active=True)
            assert_distinct_rule(c,uid,dict(r),id)
            c.execute("UPDATE recurring_control SET archived=0 WHERE rule_id=?",(id,))
        elif r["archived"]:error("La regla ya está archivada.",409)
        elif action=="pause":
            if r["paused"]:error("Ya está pausada.",409)
            if r["end_date"] and r["end_date"]<now:error("La regla ya terminó.",409)
            c.execute("INSERT INTO recurring_pauses(rule_id,start_date) VALUES(?,?)",(id,now))
        elif action=="resume":
            if not r["paused"]:error("No está pausada.",409)
            c.execute("UPDATE recurring_pauses SET end_date=? WHERE rule_id=? AND end_date IS NULL",(now,id))
        elif action=="archive":
            c.execute("INSERT INTO recurring_control VALUES(?,1) ON CONFLICT(rule_id) DO UPDATE SET archived=1",(id,))
        else:error("Acción inválida")
        record_edit(c,uid,action+"_recurring",id,dict(r),{"action":action,"date":now})
    return {"ok":True}

@APP.get("/api/recurring/{id}/history")
def recurring_history(id:int,request:Request):
    uid=get_user(request)["id"]
    with conn() as c:
        get_rule(c,uid,id)
        return [dict(x) for x in c.execute("""SELECT s.due_date,s.effective_date,t.id transaction_id,t.date,t.amount,t.category,t.description,t.created_by,t.voided,
            CASE WHEN a.owner IS NULL OR a.owner=? THEN a.name ELSE 'Cuenta personal de la pareja' END account
            FROM recurring_paid_snapshot s JOIN transactions t ON t.id=s.transaction_id JOIN accounts a ON a.id=t.account_id
            WHERE s.rule_id=? ORDER BY effective_date DESC,t.id DESC""",(uid,id))]

@APP.put("/api/accounts/{id}")
def edit_account(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];name=text(d.get("name"),70);kind=d.get("kind")
    if not isinstance(kind,str) or kind not in TYPES:error("Tipo inválido.")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");a=read_account(c,id,uid)
        if a["kind"]=="credito":error("Edita la tarjeta desde la pestaña Tarjetas.")
        opening=a["opening"]
        if "opening" in d:
            opening=cents(d["opening"])
            if cents(d.get("expected_opening"))!=a["opening"]:error("El saldo inicial cambió. Recarga la cuenta antes de editar.",409)
            if opening!=a["opening"]:
                reason=text(d.get("reason"),200)
                record_edit(c,uid,"correct_opening",id,{"opening":a["opening"],"balance":account_balance(c,id)["balance"]},{"opening":opening,"difference":opening-a["opening"],"reason":reason})
        c.execute("UPDATE accounts SET name=?,kind=?,opening=? WHERE id=?",(name,kind,opening,id))
        record_edit(c,uid,"edit_account",id,dict(a),{"name":name,"kind":kind,"opening":opening})
        return {"ok":True,"balance":account_balance(c,id)["balance"]}

@APP.get("/api/accounts/{id}/adjustments")
def account_adjustments(id:int,request:Request):
    uid=get_user(request)["id"]
    with conn() as c:
        read_account(c,id,uid)
        return [dict(x) for x in c.execute("SELECT id,actor,date,delta,prior_balance,target_balance,reason,created_at FROM account_adjustments WHERE account_id=? ORDER BY id DESC",(id,))]

@APP.get("/api/accounts/{id}/opening-history")
def opening_history(id:int,request:Request):
    uid=get_user(request)["id"]
    with conn() as c:
        read_account(c,id,uid)
        result=[]
        for x in c.execute("SELECT actor,created_at,before_json,after_json FROM edit_history WHERE event='correct_opening' AND ref_id=? ORDER BY id DESC",(id,)):
            old=json.loads(x["before_json"]);new=json.loads(x["after_json"])
            result.append({"actor":x["actor"],"date":x["created_at"],"before":old["opening"],"after":new["opening"],"difference":new["difference"],"reason":new["reason"]})
        return result

@APP.post("/api/accounts/{id}/reconcile")
def reconcile_account(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];target=cents(d.get("target_balance"));expected=cents(d.get("expected_balance"));reason=text(d.get("reason"),200)
    today=date.today().isoformat()
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");a=read_account(c,id,uid,active=True)
        if a["opening_date"]>today or c.execute("SELECT 1 FROM transactions WHERE voided=0 AND (account_id=? OR target_id=?) AND date>? LIMIT 1",(id,id,today)).fetchone():
            error("Hay una fecha inicial o movimientos futuros. Corrígelos antes de conciliar el saldo actual.",409)
        prior=account_balance(c,id)["balance"]
        if prior!=expected:error("El saldo cambió desde que abriste el formulario. Ciérralo, actualiza y vuelve a conciliar.",409)
        delta=target-prior
        if not delta:return {"ok":True,"adjustment":0,"balance":prior}
        cur=c.execute("INSERT INTO account_adjustments(account_id,actor,date,delta,prior_balance,target_balance,reason) VALUES(?,?,?,?,?,?,?)",(id,uid,today,delta,prior,target,reason))
        record_edit(c,uid,"reconcile_account",id,{"balance":prior},{"balance":target,"adjustment_id":cur.lastrowid,"delta":delta,"reason":reason})
        return {"ok":True,"adjustment":delta,"balance":target}

@APP.get("/api/accounts/{id}/commitments")
def account_commitments(id:int,request:Request):
    uid=get_user(request)["id"]
    with conn() as c:
        read_account(c,id,uid)
        return [{"id":r["id"],"name":r["name"],"scope":r["scope"],"created_by":r["created_by"],"can_reassign":r["created_by"]==uid} for r in account_rule_refs(c,id)]

@APP.post("/api/accounts/{id}/reassign")
def reassign_account(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");read_account(c,id,uid,active=True);target=read_account(c,d.get("target_id"),uid,active=True)
        if target["id"]==id:error("Elige una cuenta distinta.")
        refs=account_rule_refs(c,id)
        if not refs:error("No hay reglas que reasignar.",409)
        if any(r["created_by"]!=uid for r in refs):error("Hay reglas creadas por tu pareja. Su creador debe reasignarlas o archivarlas primero.",403)
        if target["scope"]=="shared" and any(r["scope"]=="personal" for r in refs):error("Una regla personal requiere una cuenta personal. Reasigna sus reglas de forma individual.")
        for r in refs:
            if r["account_id"]==id:
                v=dict(r)|{"account_id":target["id"]}
                assert_distinct_rule(c,uid,v,r["id"])
                c.execute("UPDATE recurring SET account_id=? WHERE id=?",(target["id"],r["id"]))
                record_edit(c,uid,"reassign_recurring_account",r["id"],{"account_id":id},{"account_id":target["id"]})
            for o in c.execute("SELECT * FROM recurring_overrides WHERE rule_id=? AND account_id=?",(r["id"],id)).fetchall():
                c.execute("UPDATE recurring_overrides SET account_id=? WHERE rule_id=? AND due_date=?",(target["id"],r["id"],o["due_date"]))
                record_edit(c,uid,"reassign_occurrence_account",r["id"],dict(o),dict(o)|{"account_id":target["id"]})
        return {"ok":True,"rules":len(refs)}

@APP.post("/api/accounts/{id}/state")
def account_state(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"];action=d.get("action")
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");a=read_account(c,id,uid)
        if action=="archive":
            if a["archived"]:error("La cuenta ya está archivada.",409)
            if a["kind"]=="credito" and (account_balance(c,id)["balance"]!=0 or c.execute("SELECT 1 FROM credit_plans WHERE account_id=? AND billed<installments",(id,)).fetchone()):error("Liquida el saldo y completa las mensualidades antes de archivar la tarjeta.",409)
            if c.execute("SELECT 1 FROM income_rules WHERE account_id=? AND (end_date IS NULL OR end_date>=?)",(id,date.today().isoformat())).fetchone():error("Finaliza antes sus ingresos programados.",409)
            if account_rule_refs(c,id):error("Reasigna o archiva primero sus gastos recurrentes asociados.",409)
            archived=1
        elif action=="restore":
            if not a["archived"]:error("La cuenta no está archivada.",409)
            archived=0
        else:error("Acción inválida.")
        c.execute("INSERT INTO account_control(account_id,archived) VALUES(?,?) ON CONFLICT(account_id) DO UPDATE SET archived=excluded.archived",(id,archived))
        record_edit(c,uid,action+"_account",id,dict(a),{"archived":archived})
        return {"ok":True}

@APP.delete("/api/accounts/{id}")
def delete_account(id:int,request:Request):
    uid=get_user(request,True)["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE");a=read_account(c,id,uid)
        if not account_can_delete(c,id):error("La cuenta tiene historial o compromisos. Archívala en lugar de eliminarla.",409)
        record_edit(c,uid,"delete_account",id,dict(a),{})
        c.execute("DELETE FROM accounts WHERE id=?",(id,))
        return {"ok":True}

@APP.get("/api/movements/{id}")
def movement_detail(id:int,request:Request):
    uid=get_user(request)["id"]
    with conn() as c:
        t=c.execute("SELECT * FROM transactions WHERE id=? AND created_by=? AND voided=0",(id,uid)).fetchone()
        if not t:error("Movimiento no disponible",404)
        return dict(t)|{"linked":bool(c.execute("SELECT 1 FROM recurring_payments WHERE transaction_id=?",(id,)).fetchone())}

@APP.put("/api/movements/{id}")
def edit_movement(id:int,d:dict,request:Request):
    uid=get_user(request,True)["id"]
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")
        old=c.execute("SELECT * FROM transactions WHERE id=? AND created_by=? AND voided=0",(id,uid)).fetchone()
        if not old:error("Movimiento no disponible",404)
        t=check_transaction(c,d,uid,old=old)
        if c.execute("SELECT 1 FROM credit_payment_links WHERE transaction_id=? UNION ALL SELECT 1 FROM credit_import_rows WHERE transaction_id=? UNION ALL SELECT 1 FROM bank_import_rows WHERE transaction_id=?",(id,id,id)).fetchone():
            # Reclassifying a purchase does not change its bank identity, amount or balance.
            fields=("date","kind","amount","account_id","target_id")
            if any(t[k]!=old[k] for k in fields) or (t["scope"]!=old["scope"] and old["kind"]!="expense" and not (old["kind"]=="income" and c.execute("SELECT 1 FROM accounts WHERE id=? AND kind='credito'",(old["account_id"],)).fetchone())):
                error("Movimiento vinculado a un estado de cuenta. Se puede cambiar el ámbito de una compra o devolución de tarjeta, sin alterar sus datos financieros.",409)
        linked=c.execute("SELECT 1 FROM recurring_payments WHERE transaction_id=?",(id,)).fetchone()
        if linked and (t["kind"]!="expense" or t["scope"]!=old["scope"] or t["date"]>date.today().isoformat()):error("El pago vinculado debe seguir siendo un gasto del mismo ámbito y fecha no futura.")
        key=("account_id","date","kind","amount","target_id")
        if any(t[k]!=old[k] for k in key) and c.execute("SELECT 1 FROM transactions WHERE id!=? AND account_id=? AND date=? AND kind=? AND amount=? AND target_id IS ? AND voided=0",(id,t["account_id"],t["date"],t["kind"],t["amount"],t["target_id"])).fetchone() and d.get("allow_duplicates") is not True:error("Posible duplicado. Revisa los movimientos antes de confirmar.",409)
        fields=("date","kind","account_id","target_id","amount","category","description","scope")
        c.execute("UPDATE transactions SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",(*[t[k] for k in fields],id))
        record_edit(c,uid,"edit_transaction",id,dict(old),t)
    return {"id":id,"ok":True}

# Credit account endpoints share the existing transaction ledger.
from credit import register_credit
credit_overview=register_credit(APP, globals())

from daily import register_daily
register_daily(APP, globals())
