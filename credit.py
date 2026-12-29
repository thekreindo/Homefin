"""Local credit-card module. Statement snapshots and forecasts never write the cash ledger."""
import base64
import calendar
import csv
import hashlib
import io
import re
import unicodedata
from datetime import date
from fastapi import Request

def month_add(d,n,anchor=None):
    y,m=divmod(d.year*12+d.month-1+n,12)
    return date(y,m+1,min(anchor or d.day,calendar.monthrange(y,m+1)[1]))

def installment_amounts(total,n):
    # Exact cent distribution, with the residual cents on the last installments.
    q,r=divmod(total,n)
    return [q]*(n-r)+[q+1]*r

def normalize(s):
    return ''.join(x for x in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(x))

def pdf_date(s):
    s=normalize(s).strip()
    m=re.search(r'\b(\d{4})-(\d{2})-(\d{2})\b',s)
    if m:
        try:return date(*map(int,m.groups())).isoformat()
        except ValueError:return None
    m=re.search(r'\b(\d{1,2})[ /.-]+(\d{1,2}|[a-z]{3,10})[ /.-]+(\d{4})\b',s)
    if not m:return None
    day,month,year=m.groups()
    months=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
    try:return date(int(year),int(month) if month.isdigit() else months.index(month[:3])+1,int(day)).isoformat()
    except ValueError:return None

MONEY=re.compile(r'(?<![\d/.,])(?:\$\s*)?((?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})(?![\d/.,])')
def pdf_suggestions(raw):
    # Only labelled values, never guess from an arbitrary amount in a statement.
    fields={};plans=[];charges=[]
    labels={'cut_date':r'fecha (?:de )?corte','due_date':r'fecha limite (?:de )?pago|fecha (?:de )?vencimiento',
            'minimum_plus':r'pago minimo\s*\+\s*compras y cargos diferidos a meses','no_interest':r'pago para no generar intereses','minimum':r'pago minimo(?!\s*\+)','statement_balance':r'saldo al corte|saldo nuevo|saldo total al corte|saldo deudor total'}
    lines=raw.splitlines()
    section=None
    for i,line in enumerate(lines):
        normalized=normalize(line)
        for k,pattern in labels.items():
            m=re.search(pattern,normalized)
            if not m:continue
            suffix=line[m.end():]
            values=[suffix,lines[i+1] if i+1<len(lines) and not re.search(r'[a-zA-Z]{4,}',lines[i+1]) else '']
            for v in values:
                if k.endswith('_date'):val=pdf_date(v)
                else:
                    found=list(MONEY.finditer(v));val=found[0].group(1).replace(',','') if len(found)==1 else None
                    if k=='statement_balance' and val and re.search(r'-\s*$',v[:found[0].start()]):val='-'+val
                if val:
                    if k not in fields:fields[k]=val
                    elif fields[k]!=val:fields[k]=None
                    break
        # The universal Mexican statement separates interest-free and interest-bearing tables.
        if re.search(r'(?:compras|cargos).*diferid[oa]s?.*meses sin intereses',normalized):section='msi'
        elif re.search(r'(?:compras|cargos).*diferid[oa]s?.*meses con intereses',normalized):section='fixed'
        elif re.search(r'cargos,? abonos|cargos y abonos|compras y cargos regulares',normalized):section='regular'
        # Candidate rows always require confirmation. Do not treat interest-bearing plans as MSI.
        if len(plans)<100 and section in (None,'msi','fixed'):
            # Match the ratio after monetary columns, not the purchase date.
            amounts=[a for a in MONEY.finditer(line) if not re.match(r'\s*%',line[a.end():])]
            if amounts:
                suffix=normalized[amounts[-1].end():]
                m=re.search(r'(?<![\d/])(\d{1,2})\s*(?:/| de )\s*(\d{1,3})(?![\d/])',suffix)
                if m and 1<=int(m[1])<=int(m[2])<=120 and int(m[2])>=2:
                    candidates=[a.group(1).replace(',','') for a in amounts]
                    purchase_date=pdf_date(line[:amounts[0].start()])
                    prefix=line[:amounts[0].start()].strip()
                    # The universal columns are original, pending, required, installment no.
                    recognized=(section=='msi' and len(candidates)==3) or (section=='fixed' and len(candidates)==5)
                    plans.append({'line':line[:260],'billed':int(m[1]),'installments':int(m[2]),'amount_candidates':candidates,
                        'purchase_date':purchase_date,'name':prefix[:100],
                        'original':candidates[0] if recognized else None,'reported_pending':candidates[1] if recognized else None,'reported_monthly':candidates[-1] if recognized else None,'plan_type':'fixed' if section=='fixed' else 'msi',
                        'recognized':recognized})
        if section=='regular' and len(charges)<500:
            amounts=[a for a in MONEY.finditer(line) if not re.match(r'\s*%',line[a.end():])]
            if len(amounts)==1:
                start=line[:amounts[0].start()].strip();dt=pdf_date(start)
                if dt:
                    # A signed amount/description is only a candidate, never an automatic transaction.
                    typ='payment' if re.search(r'\b(pago|abono)\b',normalize(start)) else 'refund' if re.search(r'devoluci[oó]n|bonificaci[oó]n',start,re.I) or re.search(r'-\s*\$?\s*$',start) else 'charge'
                    charges.append({'date':dt,'type':typ,'amount':amounts[0].group(1).replace(',',''),'description':start[:200]})
    return {'charge_candidates':charges,'fields':{k:v for k,v in fields.items() if v is not None},'installment_candidates':plans}

def register_credit(app,g):
    conn=g['conn']; error=g['error']; text=g['text']; cents=g['cents']; valid_date=g['valid_date']; user=g['get_user']; read_account=g['read_account']; balance=g['account_balance']; record=g['record_edit']; insert=g['insert_transaction']; check=g['check_transaction']; scope_ok=g['scope_ok']; bounds=g['month_bounds']
    def number(v,lo,hi):
        try:
            if isinstance(v,bool) or not re.fullmatch(r'\d+',str(v)):raise ValueError
            n=int(v)
            if not lo<=n<=hi:raise ValueError
            return n
        except (ValueError,TypeError):error(f'Número entero entre {lo} y {hi}.')
    def nonnegative(v):
        n=cents(v)
        if n<0:error('El importe debe ser mayor o igual a cero.')
        return n
    def card(c,id,uid,active=False):
        a=read_account(c,id,uid,active=active)
        meta=c.execute('SELECT * FROM credit_cards WHERE account_id=?',(a['id'],)).fetchone()
        if not meta:error('Tarjeta no disponible.',404)
        return dict(a)|dict(meta)
    def card_values(d):
        name=text(d.get('name'),70);bank=text(d.get('bank'),70);last4=text(d.get('last4',''),4,False)
        if last4 and not re.fullmatch(r'\d{4}',last4):error('Introduce únicamente los cuatro últimos dígitos.')
        return name,bank,last4,cents(d.get('credit_limit'),True),number(d.get('cut_day'),1,31),number(d.get('due_day'),1,31)
    def statement(c,id,uid,active=False):
        s=c.execute('SELECT * FROM credit_statements WHERE id=?',(id,)).fetchone()
        if not s:error('Estado de cuenta no disponible.',404)
        a=card(c,s['account_id'],uid,active)
        return dict(s),a
    def plan_values(d):
        ref=text(d.get('ref'),80);name=text(d.get('name'),100);original=cents(d.get('original'),True)
        n=number(d.get('installments'),2,120);billed=number(d.get('billed'),0,n)
        if original<n:error('Importe menor que el número de mensualidades.')
        nxt=valid_date(d.get('next_due'))
        typ=d.get('plan_type','msi')
        if typ not in ('msi','fixed'):error('Tipo de plan inválido.')
        monthly=cents(d.get('monthly_payment'),True) if typ=='fixed' or d.get('monthly_payment') not in (None,'') else None
        principal=nonnegative(d.get('principal_pending')) if d.get('principal_pending') not in (None,'') else None
        if principal is not None and principal>original:error('El principal no facturado no puede exceder el original.')
        if typ=='msi' and principal is not None and billed==n and principal!=0:error('Un plan totalmente facturado no puede tener principal futuro.')
        return ref,name,original,n,billed,nxt,typ,monthly,principal
    def plan_amounts(p):
        if p['plan_type']=='fixed':return [p['monthly_payment']]*p['installments']
        n=p['installments'];b=p['billed'];base=installment_amounts(p['original'],n)
        pending=p['principal_pending']
        if pending is None or b==n:return base
        remain=n-b;monthly=p['monthly_payment']
        # Bank-reported future principal is authoritative. Use the stated payment until
        # the final residual if feasible, otherwise spread principal evenly.
        last=pending-(remain-1)*monthly if monthly is not None else 0
        future=[monthly]*(remain-1)+[last] if monthly is not None and 0<=last<=2*monthly else installment_amounts(pending,remain)
        return base[:b]+future
    def plans(c,aid):
        out=[]
        for r in c.execute('SELECT * FROM credit_plans WHERE account_id=? ORDER BY id',(aid,)):
            p=dict(r);am=plan_amounts(p);p['remaining']=sum(am[p['billed']:]);p['monthly']=am[p['billed']] if p['billed']<p['installments'] else 0;p['unbilled_principal']=p['remaining'] if p['plan_type']=='msi' else p['principal_pending'] if p['billed']<p['installments'] else 0
            out.append(p)
        return out
    def statement_info(c,s):
        p=dict(s);p['paid']=c.execute('SELECT COALESCE(SUM(t.amount),0) FROM credit_payment_links l JOIN transactions t ON t.id=l.transaction_id WHERE l.statement_id=? AND t.voided=0 AND t.date<=?',(p['id'],date.today().isoformat())).fetchone()[0]
        p['pending']=max(0,p['no_interest']-p['paid']);p['minimum_pending']=max(0,p['minimum']-p['paid'])
        p['paid_by_due']=c.execute('SELECT COALESCE(SUM(t.amount),0) FROM credit_payment_links l JOIN transactions t ON t.id=l.transaction_id WHERE l.statement_id=? AND t.voided=0 AND t.date<=?',(p['id'],min(p['due_date'],date.today().isoformat()))).fetchone()[0]
        p['superseded']=bool(c.execute('SELECT 1 FROM credit_statements WHERE account_id=? AND cut_date>?',(p['account_id'],p['cut_date'])).fetchone())
        p['status']='paid_late' if not p['pending'] and p['paid_by_due']<p['no_interest'] else 'paid' if not p['pending'] else 'superseded' if p['superseded'] else 'overdue' if p['due_date']<date.today().isoformat() else 'due'
        return p
    def overview(c,uid,scope,month):
        first,last=bounds(month);result={'cards':[],'due':[],'estimates':[],'cutoffs':[],'overdue':[],'pending':0,'estimated':0,'debt':0}
        for a in c.execute('SELECT a.*,cc.*,COALESCE(ac.archived,0) archived FROM accounts a JOIN credit_cards cc ON cc.account_id=a.id LEFT JOIN account_control ac ON ac.account_id=a.id WHERE a.scope=? AND (a.owner IS NULL OR a.owner=?) ORDER BY a.id',(scope,uid)).fetchall():
            aid=a['id'];row=dict(a);row['balance']=balance(c,aid)['balance'];row['debt']=max(0,-row['balance']);result['debt']+=row['debt']
            ps=plans(c,aid);row['plans']=ps;row['unbilled']=sum(p['unbilled_principal'] or 0 for p in ps);row['available_estimate']=None if any(p['unbilled_principal'] is None for p in ps) else row['credit_limit']-row['debt']-row['unbilled']
            ss=[statement_info(c,s) for s in c.execute('SELECT * FROM credit_statements WHERE account_id=? ORDER BY cut_date DESC',(aid,))]
            row['statements']=ss
            due_month=False
            for s in ss:
                v={**s,'name':a['name']}
                if first.isoformat()<=s['due_date']<=last.isoformat():
                    result['due'].append(v);due_month=True
                    if not s['superseded']:result['pending']+=s['pending']
                elif s['due_date']<first.isoformat() and not s['superseded'] and s['pending'] and s['due_date']<date.today().isoformat():result['overdue'].append(v)
            if not a['archived']:
                cut=date(first.year,first.month,min(a['cut_day'],last.day)).isoformat()
                result['cutoffs'].append({'name':a['name'],'date':cut,'account_id':aid})
                for p in ps:
                    am=plan_amounts(p)
                    for i in range(p['billed'],p['installments']):
                        dt=date.fromisoformat(p['next_due']) if i==p['billed'] else month_add(date.fromisoformat(p['next_due']),i-p['billed'],a['due_day'])
                        if first<=dt<=last:
                            result['estimates'].append({'account_id':aid,'name':p['name'],'card_name':a['name'],'date':dt.isoformat(),'amount':am[i],'number':i+1,'total':p['installments'],'plan_type':p['plan_type'],'covered_by_statement':due_month})
                            if not due_month:result['estimated']+=am[i]
            result['cards'].append(row)
        return result
    @app.get('/api/credit')
    def list_cards(request:Request,scope:str='shared',month:str=date.today().isoformat()[:7]):
        uid=user(request)['id'];scope_ok(scope)
        with conn() as c:return overview(c,uid,scope,month)
    @app.post('/api/credit')
    def create_card(d:dict,request:Request):
        uid=user(request,True)['id'];name,bank,last4,limit,cut,due=card_values(d);scope=d.get('scope');scope_ok(scope)
        opening=-cents(d.get('opening_debt',0));dt=valid_date(d.get('opening_date'))
        if dt>date.today().isoformat():error('La fecha inicial no puede ser futura.')
        with conn() as c:
            c.execute('BEGIN IMMEDIATE')
            aid=c.execute("SELECT MAX(COALESCE((SELECT MAX(id) FROM accounts),0),COALESCE((SELECT MAX(ref_id) FROM edit_history WHERE event='delete_account'),0))+1").fetchone()[0]
            c.execute("INSERT INTO accounts VALUES(?,?,?,?,?,?,?)",(aid,uid if scope=='personal' else None,name,'credito',opening,dt,scope))
            c.execute('INSERT INTO credit_cards VALUES(?,?,?,?,?,?)',(aid,bank,last4,limit,cut,due));record(c,uid,'create_credit_card',aid,{}, {'name':name,'scope':scope,'opening':opening})
        return {'id':aid}
    @app.put('/api/credit/{aid}')
    def edit_card(aid:int,d:dict,request:Request):
        uid=user(request,True)['id'];name,bank,last4,limit,cut,due=card_values(d)
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');a=card(c,aid,uid)
            opening=a['opening']
            if 'opening_debt' in d:
                opening=-cents(d['opening_debt'])
                if cents(d.get('expected_opening'))!=a['opening']:error('Saldo inicial cambió. Recarga.',409)
                if opening!=a['opening']:text(d.get('reason'),200)
            c.execute('UPDATE accounts SET name=?,opening=? WHERE id=?',(name,opening,aid))
            c.execute('UPDATE credit_cards SET bank=?,last4=?,credit_limit=?,cut_day=?,due_day=? WHERE account_id=?',(bank,last4,limit,cut,due,aid))
            record(c,uid,'edit_credit_card',aid,a,card(c,aid,uid)|{'reason':d.get('reason','')})
        return {'ok':True}
    @app.post('/api/credit/{aid}/pdf')
    def read_pdf(aid:int,d:dict,request:Request):
        uid=user(request,True)['id']
        with conn() as c:card(c,aid,uid,True)
        raw=d.get('pdf')
        if not isinstance(raw,str) or len(raw)>14_000_000:error('PDF limitado a 10 MB.')
        try:
            data=base64.b64decode(raw,validate=True)
            if len(data)>10_000_000 or not data.startswith(b'%PDF-'):raise ValueError
            from pypdf import PdfReader
            pdf=PdfReader(io.BytesIO(data))
            if pdf.is_encrypted:error('PDF protegido: desbloquéalo localmente antes de importar.')
            if len(pdf.pages)>40:error('Máximo 40 páginas por estado.')
            raw_text='\n'.join(page.extract_text() or '' for page in pdf.pages)
            # PDF generators sometimes emit fields in reading order, sometimes in columns.
            # Try layout-preserving extraction too, retaining the stronger *review* draft.
            try:
                layout='\n'.join(page.extract_text(extraction_mode='layout') or '' for page in pdf.pages)
                def score(raw):
                    v=pdf_suggestions(raw)
                    return len(v['fields'])*3+sum(2 if x['recognized'] else 1 for x in v['installment_candidates'])+min(10,len(v['charge_candidates']))
                if len(layout)<=250_000 and score(layout)>score(raw_text):raw_text=layout
            except Exception:pass
            if len(raw_text)>250_000:error('Texto extraído demasiado extenso.')
        except Exception as e:
            from fastapi import HTTPException
            if isinstance(e,HTTPException):raise
            if isinstance(e,ImportError):error('Falta instalar pypdf. Reinicia mediante Iniciar_Hogar.bat.')
            error('No se pudo leer el PDF localmente.')
        if not raw_text.strip():error('El PDF no tiene texto seleccionable. Usa los datos impresos o un CSV; no hay OCR.')
        from bank_pdf import read_document
        try:precise=read_document(data,'credit')
        except Exception:precise=None
        return (precise or pdf_suggestions(raw_text))|{'text':raw_text,'source_hash':hashlib.sha256(data).hexdigest()}
    def statement_values(d):
        cut=valid_date(d.get('cut_date'));due=valid_date(d.get('due_date'))
        if cut>date.today().isoformat() or due<cut:error('Fecha de corte futura o vencimiento anterior al corte.')
        return cut,due,cents(d.get('statement_balance')),nonnegative(d.get('minimum')),nonnegative(d.get('no_interest')),nonnegative(d.get('minimum_plus')) if d.get('minimum_plus') not in ('',None) else None
    @app.post('/api/credit/{aid}/statements')
    def new_statement(aid:int,d:dict,request:Request):
        uid=user(request,True)['id'];cut,due,total,minimum,full,minimum_plus=statement_values(d)
        source=d.get('source_hash') or None
        if source and (not isinstance(source,str) or not re.fullmatch(r'[a-f0-9]{64}',source)):error('Huella de archivo inválida.')
        if minimum>full or (minimum_plus is not None and not minimum<=minimum_plus<=full):error('Revisa mínimo, mínimo más mensualidades y pago para no generar intereses.')
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');card(c,aid,uid,True)
            if c.execute('SELECT 1 FROM credit_statements WHERE account_id=? AND (cut_date=? OR source_hash=?)',(aid,cut,source)).fetchone():error('Estado de cuenta ya registrado. Edita el existente.',409)
            id=c.execute('INSERT INTO credit_statements(account_id,cut_date,due_date,statement_balance,minimum,minimum_plus,no_interest,created_by,source_hash) VALUES(?,?,?,?,?,?,?,?,?)',(aid,cut,due,total,minimum,minimum_plus,full,uid,source)).lastrowid
            record(c,uid,'create_credit_statement',id,{}, {'account_id':aid,'cut_date':cut,'due_date':due,'no_interest':full})
            reviewed=d.get('plans',[])
            if not isinstance(reviewed,list) or len(reviewed)>100 or any(not isinstance(x,dict) for x in reviewed):error('Planes inválidos.')
            seen=set()
            for item in reviewed:
                v=plan_values(item)
                if v[0].casefold() in seen:error('Dos mensualidades tienen la misma referencia. Diferéncialas.')
                seen.add(v[0].casefold())
                old=c.execute('SELECT * FROM credit_plans WHERE account_id=? AND ref=? COLLATE NOCASE',(aid,v[0])).fetchone()
                if old:
                    if old['original']!=v[2] or old['installments']!=v[3] or old['billed']>v[4] or old['plan_type']!=v[6]:error('El plan coincide con otro que tiene condiciones distintas o más avanzadas; edítalo manualmente.',409)
                    c.execute('UPDATE credit_plans SET name=?,billed=?,next_due=?,monthly_payment=?,principal_pending=?,updated_by=? WHERE id=?',(v[1],v[4],v[5],v[7],v[8],uid,old['id']))
                    record(c,uid,'update_credit_plan_from_statement',old['id'],dict(old),dict(c.execute('SELECT * FROM credit_plans WHERE id=?',(old['id'],)).fetchone()))
                else:
                    pid=c.execute('INSERT INTO credit_plans(account_id,ref,name,original,installments,billed,next_due,plan_type,monthly_payment,principal_pending,updated_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(aid,*v,uid)).lastrowid
                    record(c,uid,'create_credit_plan',pid,{}, {'account_id':aid,'ref':v[0],'original':v[2]})
        return {'id':id}
    @app.put('/api/credit/statements/{id}')
    def edit_statement(id:int,d:dict,request:Request):
        uid=user(request,True)['id'];cut,due,total,minimum,full,minimum_plus=statement_values(d)
        if minimum>full or (minimum_plus is not None and not minimum<=minimum_plus<=full):error('Revisa mínimo, mínimo más mensualidades y pago para no generar intereses.')
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');s,a=statement(c,id,uid,True)
            if c.execute('SELECT 1 FROM credit_statements WHERE account_id=? AND cut_date=? AND id!=?',(a['id'],cut,id)).fetchone():error('Ya existe un estado de ese corte.',409)
            if c.execute('SELECT 1 FROM credit_payment_links l JOIN transactions t ON t.id=l.transaction_id WHERE l.statement_id=? AND t.date<?',(id,cut)).fetchone():error('Desvincula primero los abonos anteriores al nuevo corte.',409)
            if c.execute('SELECT 1 FROM credit_import_rows l JOIN transactions t ON t.id=l.transaction_id WHERE l.statement_id=? AND t.date>?',(id,cut)).fetchone():error('Hay cargos importados posteriores al nuevo corte.',409)
            c.execute('UPDATE credit_statements SET cut_date=?,due_date=?,statement_balance=?,minimum=?,minimum_plus=?,no_interest=? WHERE id=?',(cut,due,total,minimum,minimum_plus,full,id))
            record(c,uid,'edit_credit_statement',id,s,statement(c,id,uid)[0])
        return {'ok':True}
    @app.delete('/api/credit/statements/{id}')
    def delete_statement(id:int,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');s,a=statement(c,id,uid,True)
            if c.execute('SELECT 1 FROM credit_payment_links WHERE statement_id=? UNION ALL SELECT 1 FROM credit_import_rows WHERE statement_id=?',(id,id)).fetchone():error('Desvincula abonos y anula los cargos importados antes de quitar el estado.',409)
            record(c,uid,'delete_credit_statement',id,s,{})
            c.execute('DELETE FROM credit_statements WHERE id=?',(id,))
        return {'ok':True}
    @app.get('/api/credit/statements/{id}/payments')
    def payments(id:int,request:Request):
        uid=user(request)['id']
        with conn() as c:
            s,a=statement(c,id,uid)
            rs=c.execute("SELECT t.id,t.date,t.amount,t.created_by,CASE WHEN x.owner IS NULL OR x.owner=? THEN x.name ELSE 'Cuenta personal de la pareja' END account,l.statement_id FROM transactions t JOIN accounts x ON x.id=t.account_id LEFT JOIN credit_payment_links l ON l.transaction_id=t.id WHERE t.kind='transfer' AND t.target_id=? AND t.voided=0 AND t.date>=? AND t.date<=? AND (l.statement_id IS NULL OR l.statement_id=?) ORDER BY t.date DESC",(uid,a['id'],s['cut_date'],date.today().isoformat(),id))
            return [dict(r) for r in rs]
    @app.post('/api/credit/statements/{id}/payments')
    def pay(id:int,d:dict,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');s,a=statement(c,id,uid,True)
            if d.get('transaction_id'):
                tid=number(d['transaction_id'],1,10**12)
                t=c.execute("SELECT * FROM transactions WHERE id=? AND kind='transfer' AND target_id=? AND voided=0 AND date BETWEEN ? AND ?",(tid,a['id'],s['cut_date'],date.today().isoformat())).fetchone()
                if not t:error('Abono no disponible.',404)
            else:
                dt=valid_date(d.get('date'))
                if not s['cut_date']<=dt<=date.today().isoformat():error('El abono debe ser real y posterior o igual al corte.')
                src=read_account(c,d.get('account_id'),uid,True);sc='shared' if 'shared' in (src['scope'],a['scope']) else 'personal'
                t=check(c,{'kind':'transfer','account_id':src['id'],'target_id':a['id'],'date':dt,'scope':sc,'amount':d.get('amount'),'category':'Pago tarjeta','description':'Abono a tarjeta'},uid)
                if c.execute("SELECT 1 FROM transactions WHERE voided=0 AND kind='transfer' AND target_id=? AND account_id=? AND date=? AND amount=?",(a['id'],src['id'],dt,t['amount'])).fetchone():error('Posible abono duplicado; vincula la transferencia existente.',409)
                tid=insert(c,t,uid,'credit_payment')
            if c.execute('SELECT 1 FROM credit_payment_links WHERE transaction_id=?',(tid,)).fetchone():error('Abono ya vinculado.',409)
            c.execute('INSERT INTO credit_payment_links VALUES(?,?)',(id,tid));record(c,uid,'link_credit_payment',id,{}, {'transaction_id':tid})
        return {'id':tid}
    @app.delete('/api/credit/statements/{id}/payments/{tid}')
    def unlink(id:int,tid:int,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');statement(c,id,uid,True)
            if not c.execute('DELETE FROM credit_payment_links WHERE statement_id=? AND transaction_id=?',(id,tid)).rowcount:error('Abono no vinculado.',404)
            record(c,uid,'unlink_credit_payment',id,{'transaction_id':tid},{})
        return {'ok':True}
    @app.post('/api/credit/{aid}/plans')
    def create_plan(aid:int,d:dict,request:Request):
        uid=user(request,True)['id'];v=plan_values(d)
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');card(c,aid,uid,True)
            if c.execute('SELECT 1 FROM credit_plans WHERE account_id=? AND ref=? COLLATE NOCASE',(aid,v[0])).fetchone():error('Referencia de compra ya registrada; actualiza el plan existente.',409)
            id=c.execute('INSERT INTO credit_plans(account_id,ref,name,original,installments,billed,next_due,plan_type,monthly_payment,principal_pending,updated_by) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(aid,*v,uid)).lastrowid
            record(c,uid,'create_credit_plan',id,{}, {'account_id':aid,'ref':v[0],'original':v[2]})
        return {'id':id}
    @app.put('/api/credit/{aid}/plans/{id}')
    def edit_plan(aid:int,id:int,d:dict,request:Request):
        uid=user(request,True)['id'];v=plan_values(d)
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');card(c,aid,uid,True)
            old=c.execute('SELECT * FROM credit_plans WHERE account_id=? AND id=?',(aid,id)).fetchone()
            if not old:error('Plan no disponible.',404)
            if c.execute('SELECT 1 FROM credit_plans WHERE account_id=? AND ref=? COLLATE NOCASE AND id!=?',(aid,v[0],id)).fetchone():error('Referencia duplicada.',409)
            c.execute('UPDATE credit_plans SET ref=?,name=?,original=?,installments=?,billed=?,next_due=?,plan_type=?,monthly_payment=?,principal_pending=?,updated_by=? WHERE id=?',(*v,uid,id))
            record(c,uid,'edit_credit_plan',id,dict(old),dict(c.execute('SELECT * FROM credit_plans WHERE id=?',(id,)).fetchone()))
        return {'ok':True}
    @app.delete('/api/credit/{aid}/plans/{id}')
    def delete_plan(aid:int,id:int,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');card(c,aid,uid,True)
            old=c.execute('SELECT * FROM credit_plans WHERE account_id=? AND id=?',(aid,id)).fetchone()
            if not old:error('Plan no disponible.',404)
            record(c,uid,'delete_credit_plan',id,dict(old),{})
            c.execute('DELETE FROM credit_plans WHERE id=?',(id,))
        return {'ok':True}
    def import_rows(c,id,uid,d):
        s,a=statement(c,id,uid,True);raw=d.get('csv')
        if not isinstance(raw,str) or len(raw.encode())>1_000_000:error('CSV limitado a 1 MB.')
        reader=csv.DictReader(io.StringIO(raw.lstrip('\ufeff')))
        if not reader.fieldnames or not {'date','type','amount','description','category','scope'}.issubset(reader.fieldnames):error('Encabezados: date,type,amount,description,category,scope; type=charge/refund/payment.')
        out=[];seen=set()
        for i,r in enumerate(reader):
            if i>=1000:error('Máximo 1000 filas.')
            typ=r.get('type');dt=valid_date(r.get('date'));amount=cents(r.get('amount'),True);desc=text(r.get('description'),200);cat=text(r.get('category'),70);scope=r.get('scope');scope_ok(scope)
            if dt>s['cut_date'] or dt<a['opening_date']:error(f'Fila {i+2}: fecha fuera de cobertura hasta el corte.')
            if a['scope']=='shared' and scope!='shared':error('La tarjeta del hogar requiere ámbito Hogar.')
            # Payment rows must be linked to actual cash transfers separately, never imported as income.
            key=hashlib.sha256(repr((dt,typ,amount,normalize(desc))).encode()).hexdigest()
            if (typ not in ('charge','refund','payment')):error(f'Fila {i+2}: tipo inválido.')
            kind='income' if typ=='refund' else 'expense'
            duplicate=key in seen or bool(c.execute('SELECT 1 FROM credit_import_rows WHERE account_id=? AND row_key=?',(a['id'],key)).fetchone()) or bool(c.execute('SELECT 1 FROM transactions WHERE account_id=? AND date=? AND amount=? AND kind=? AND voided=0',(a['id'],dt,amount,kind)).fetchone())
            seen.add(key)
            out.append({'index':i,'date':dt,'type':typ,'kind':kind,'amount':amount,'description':desc,'category':'Devolución de tarjeta' if typ=='refund' else cat,'scope':scope,'duplicate':duplicate,'row_key':key,'account_id':a['id'],'target_id':None})
        return out
    @app.post('/api/credit/statements/{id}/import/preview')
    def preview(id:int,d:dict,request:Request):
        uid=user(request,True)['id']
        with conn() as c:return import_rows(c,id,uid,d)
    @app.post('/api/credit/statements/{id}/import/commit')
    def commit(id:int,d:dict,request:Request):
        uid=user(request,True)['id'];selected=d.get('selected')
        if not isinstance(selected,list) or any(type(i)!=int for i in selected):error('Selecciona filas.')
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');rows=import_rows(c,id,uid,d);count=0;skipped=0
            for r in rows:
                if r['index'] not in selected:continue
                if r['type']=='payment' or r['duplicate']:skipped+=1;continue
                tid=insert(c,r,uid,'credit_statement')
                c.execute('INSERT INTO credit_import_rows(account_id,statement_id,row_key,transaction_id) VALUES(?,?,?,?)',(r['account_id'],id,r['row_key'],tid));count+=1
        return {'imported':count,'skipped':skipped}
    return overview
