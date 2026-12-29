"""Daily cash forecast and private bank PDF review. Projections never change the ledger."""
from datetime import date,timedelta
import calendar,base64,hashlib
from collections import defaultdict
from fastapi import Request
from bank_pdf import read_document

def income_dates(rule,first,last):
    start=date.fromisoformat(rule['start_date'])
    end=date.fromisoformat(rule['end_date']) if rule.get('end_date') else last
    if rule['frequency']=='semimonthly':
        m=date(first.year,first.month,1)
        while m<=last:
            for day in (15,calendar.monthrange(m.year,m.month)[1]):
                due=m.replace(day=day)
                if max(first,start)<=due<=min(last,end):yield due
            m=(m.replace(day=28)+timedelta(days=4)).replace(day=1)
    elif rule['frequency']=='monthly':
        m=date(first.year,first.month,1)
        while m<=last:
            due=m.replace(day=min(start.day,calendar.monthrange(m.year,m.month)[1]))
            if max(first,start)<=due<=min(last,end):yield due
            m=(m.replace(day=28)+timedelta(days=4)).replace(day=1)
    else:
        step=7 if rule['frequency']=='weekly' else 14
        offset=max(0,((first-start).days+step-1)//step)
        due=start+timedelta(days=offset*step)
        while due<=min(last,end):
            yield due
            due+=timedelta(days=step)

def register_daily(app,g):
    conn=g['conn'];error=g['error'];user=g['get_user'];read_account=g['read_account'];text=g['text'];cents=g['cents'];valid_date=g['valid_date'];scope_ok=g['scope_ok'];record=g['record_edit'];insert=g['insert_transaction'];check=g['check_transaction']
    def rules(c,uid,scope):
        return [dict(r) for r in c.execute('SELECT i.*,a.name account_name,COALESCE(ac.archived,0) archived FROM income_rules i JOIN accounts a ON a.id=i.account_id LEFT JOIN account_control ac ON ac.account_id=a.id WHERE i.scope=? AND (a.owner IS NULL OR a.owner=?) ORDER BY i.id',(scope,uid))]
    def rule_values(c,uid,d):
        a=read_account(c,d.get('account_id'),uid,True)
        if a['kind']=='credito':error('El ingreso se proyecta en una cuenta de efectivo, débito o ahorro.')
        start=valid_date(d.get('start_date'));end=valid_date(d['end_date']) if d.get('end_date') else None
        if end and end<start:error('La fecha final es anterior al inicio.')
        freq=d.get('frequency')
        if freq not in ('weekly','fortnightly','semimonthly','monthly'):error('Frecuencia inválida.')
        if start<a['opening_date']:error('Fecha anterior a la cuenta.')
        return a['id'],text(d.get('name'),70),cents(d.get('amount'),True),freq,start,end,a['scope']
    @app.get('/api/daily/incomes')
    def list_incomes(request:Request,scope:str='personal'):
        uid=user(request)['id'];scope_ok(scope)
        with conn() as c:return rules(c,uid,scope)
    @app.post('/api/daily/incomes')
    def new_income(d:dict,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');v=rule_values(c,uid,d)
            if c.execute('SELECT 1 FROM income_rules WHERE account_id=? AND name=? COLLATE NOCASE AND (end_date IS NULL OR end_date>=?)',(v[0],v[1],v[4])).fetchone():error('Ya hay un ingreso con ese nombre en esa cuenta.',409)
            id=c.execute('INSERT INTO income_rules(account_id,created_by,name,amount,frequency,start_date,end_date,scope) VALUES(?,?,?,?,?,?,?,?)',(v[0],uid,*v[1:])).lastrowid
            record(c,uid,'create_income_rule',id,{},dict(c.execute('SELECT * FROM income_rules WHERE id=?',(id,)).fetchone()))
        return {'id':id}
    @app.put('/api/daily/incomes/{id}')
    def edit_income(id:int,d:dict,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM income_rules WHERE id=? AND created_by=?',(id,uid)).fetchone()
            if not old:error('Ingreso no disponible.',404)
            v=rule_values(c,uid,d)
            if v[6]!=old['scope']:error('No se puede cambiar el ámbito.')
            if c.execute('SELECT 1 FROM income_rules WHERE id!=? AND account_id=? AND name=? COLLATE NOCASE AND (end_date IS NULL OR end_date>=?)',(id,v[0],v[1],v[4])).fetchone():error('Ingreso duplicado.',409)
            c.execute('UPDATE income_rules SET account_id=?,name=?,amount=?,frequency=?,start_date=?,end_date=?,scope=? WHERE id=?',(*v,id))
            record(c,uid,'edit_income_rule',id,dict(old),dict(c.execute('SELECT * FROM income_rules WHERE id=?',(id,)).fetchone()))
        return {'ok':True}
    @app.delete('/api/daily/incomes/{id}')
    def delete_income(id:int,request:Request):
        uid=user(request,True)['id']
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM income_rules WHERE id=? AND created_by=?',(id,uid)).fetchone()
            if not old:error('Ingreso no disponible.',404)
            record(c,uid,'delete_income_rule',id,dict(old),{});c.execute('DELETE FROM income_rules WHERE id=?',(id,))
        return {'ok':True}
    def forecast(c,uid,scope,days,today=None):
        now=today or date.today();end=now+timedelta(days=days);iso=now.isoformat()
        ac=[dict(r) for r in c.execute("SELECT a.* FROM accounts a LEFT JOIN account_control ac ON ac.account_id=a.id WHERE a.scope=? AND (a.owner IS NULL OR a.owner=?) AND a.kind!='credito' AND COALESCE(ac.archived,0)=0",(scope,uid))]
        ids={a['id'] for a in ac};opening=sum(a['opening'] for a in ac if a['opening_date']<=iso)
        actual=opening
        events=[];seen=set()
        def add(dt,name,amount,kind,identity):
            if identity in seen or not now<=dt<=end:return
            seen.add(identity);events.append({'date':dt.isoformat(),'name':name,'amount':amount,'kind':kind})
        for a in ac:
            if iso<a['opening_date']<=end.isoformat():add(date.fromisoformat(a['opening_date']),'Saldo inicial futuro',a['opening'],'recorded',('opening',a['id']))
        recorded_income=set()
        # Aggregate signed impact across selected liquid accounts, excluding same-scope internal transfers.
        for t in c.execute("SELECT t.*,a.owner src_owner,a.scope src_scope,b.owner dst_owner,b.scope dst_scope FROM transactions t JOIN accounts a ON a.id=t.account_id LEFT JOIN accounts b ON b.id=t.target_id WHERE t.voided=0 AND t.date<=?",(end.isoformat(),)):
            impact=0
            if t['account_id'] in ids:impact+=t['amount'] if t['kind']=='income' else -t['amount']
            if t['target_id'] in ids and t['kind']=='transfer':impact+=t['amount']
            if t['kind']=='income' and t['account_id'] in ids:recorded_income.add((t['account_id'],t['date'],t['amount']))
            if not impact:continue
            dt=date.fromisoformat(t['date'])
            if dt<=now:actual+=impact
            else:add(dt,'Movimiento registrado futuro',impact,'recorded',('tx',t['id']))
        for x in c.execute('SELECT * FROM account_adjustments WHERE date<=?',(end.isoformat(),)):
            if x['account_id'] in ids:
                if x['date']<=iso:actual+=x['delta']
                else:add(date.fromisoformat(x['date']),'Ajuste registrado futuro',x['delta'],'recorded',('adjust',x['id']))
        incomes=rules(c,uid,scope);nextpay=None
        for r in incomes:
            if r['archived'] or r['account_id'] not in ids:continue
            for dt in income_dates(r,now+timedelta(days=1),end):
                if nextpay is None or dt<nextpay:nextpay=dt
                if (r['account_id'],dt.isoformat(),r['amount']) not in recorded_income:add(dt,r['name'],r['amount'],'income',('income',r['id'],dt))
        # Only recurrent expenses assigned to selected liquid accounts; card purchases are covered by card payment estimates.
        m=now.replace(day=1)
        while m<=end:
            month=m.isoformat()[:7]
            for sc in (scope,) if scope=='shared' else ('personal','shared'):
                schedule=g['schedule'](c,uid,sc,month)
                for item in schedule['items']+schedule['overdue']:
                    if item['status'] not in ('scheduled','due','overdue') or item.get('account_id') not in ids:continue
                    dt=date.fromisoformat(item['effective_date'])
                    if dt<now:dt=now
                    add(dt,item['name'],-item['amount'],'bill',('bill',item['id'],item['due_date']))
            # A statement is a separate cash obligation. Prior superseded cuts do not double-count.
            cards=g['credit_overview'](c,uid,scope,month)
            for s in cards['due']+cards['overdue']:
                if s['superseded'] or not s['pending']:continue
                dt=max(now,date.fromisoformat(s['due_date']))
                add(dt,s['name']+' · pago tarjeta',-s['pending'],'card',('statement',s['id']))
            for s in cards['estimates']:
                if not s['covered_by_statement']:add(max(now,date.fromisoformat(s['date'])),s['card_name']+' · '+s['name'],-s['amount'],'installment',('installment',s['account_id'],s['name'],s['number'],s['date']))
            m=(m.replace(day=28)+timedelta(days=4)).replace(day=1)
        events.sort(key=lambda x:(x['date'],x['amount']>0,x['name']))
        groups=defaultdict(list)
        for e in events:groups[e['date']].append(e)
        horizon=nextpay or min(end,now+timedelta(days=30))
        running=actual;lowest=actual;daily=[];pending_before=0
        for i in range(days+1):
            dt=now+timedelta(days=i);es=groups[dt.isoformat()]
            outgoing=sum(e['amount'] for e in es if e['amount']<0);incoming=sum(e['amount'] for e in es if e['amount']>0)
            # conservative intra-day: expenses assumed before receipts; available before next income
            low=running+outgoing
            if dt<horizon or (not nextpay and dt<=horizon):
                lowest=min(lowest,low);pending_before-=outgoing
            running+=outgoing+incoming
            daily.append({'date':dt.isoformat(),'balance':running,'low':low,'events':es})
        return {'today':iso,'horizon':horizon.isoformat(),'next_income':nextpay.isoformat() if nextpay else None,'cash':actual,'available':max(0,lowest),'shortfall':max(0,-lowest),'lowest':lowest,'pending_before':pending_before,'daily':daily,'events':events,'incomes':incomes,'accounts':len(ac)}
    @app.get('/api/daily/forecast')
    def get_forecast(request:Request,scope:str='personal',days:int=62):
        uid=user(request)['id'];scope_ok(scope)
        if not 30<=days<=93:error('Horizonte de 30 a 93 días.')
        with conn() as c:return forecast(c,uid,scope,days)
    def debit_extract(d):
        raw=d.get('pdf')
        if not isinstance(raw,str) or len(raw)>14_000_000:error('PDF limitado a 10 MB.')
        try:
            data=base64.b64decode(raw,validate=True)
            if len(data)>10_000_000 or not data.startswith(b'%PDF-'):raise ValueError
            parsed=read_document(data,'debit')
        except Exception:error('No se pudo leer el PDF. Verifica que sea BBVA débito, sin contraseña y con texto.')
        if not parsed:error('No se reconoció el formato BBVA débito; usa CSV o captura manual.')
        parsed['source_hash']=hashlib.sha256(data).hexdigest()
        return parsed
    def matches(c,aid,r):
        if r['direction']=='expense':where="account_id=? AND kind IN ('expense','transfer')"
        else:where="(account_id=? AND kind='income' OR target_id=? AND kind='transfer')"
        args=(aid,) if r['direction']=='expense' else (aid,aid)
        return [dict(t) for t in c.execute("SELECT id,date,kind,amount,description,category,scope FROM transactions WHERE voided=0 AND "+where.join(['(',')'])+" AND date=? AND amount=?",(*args,r['date'],r['amount']))]
    def review(c,uid,d,p):
        a=read_account(c,d.get('account_id'),uid,True)
        if a['kind']!='debito':error('Selecciona una cuenta de débito.')
        for i,r in enumerate(p['rows']):
            existing=c.execute('SELECT transaction_id FROM bank_import_rows WHERE account_id=? AND source_hash=? AND row_index=?',(a['id'],p['source_hash'],i)).fetchone()
            r.update(index=i,imported=bool(existing),matches=matches(c,a['id'],r),covered=r['date']>=a['opening_date'] and r['date']<=date.today().isoformat())
        return a
    @app.post('/api/daily/debit/preview')
    def debit_preview(d:dict,request:Request):
        uid=user(request,True)['id'];p=debit_extract(d)
        with conn() as c:
            a=review(c,uid,d,p)
            return p|{'account':a['name'],'scope':a['scope'],'opening_date':a['opening_date']}
    @app.post('/api/daily/debit/commit')
    def debit_commit(d:dict,request:Request):
        uid=user(request,True)['id'];p=debit_extract(d);choices=d.get('choices')
        if not p['reconciled']:error('El PDF no reconcilia. No se permite importar automáticamente.',409)
        if not isinstance(choices,list) or len(choices)>1000 or any(not isinstance(x,dict) for x in choices):error('Selección inválida.')
        imported=linked=skipped=0
        with conn() as c:
            c.execute('BEGIN IMMEDIATE');a=review(c,uid,d,p);seen=set()
            for choice in choices:
                i=choice.get('index')
                if type(i)!=int or i<0 or i>=len(p['rows']) or i in seen:error('Fila inválida o repetida.')
                seen.add(i);r=p['rows'][i];mode=choice.get('mode')
                if mode=='skip' or r['imported']:skipped+=1;continue
                if not r['covered']:error('Movimiento fuera de la cobertura de la cuenta.')
                if mode=='link':
                    tid=choice.get('transaction_id')
                    if type(tid)!=int or not any(t['id']==tid for t in r['matches']):error('Movimiento existente incompatible.')
                    if c.execute('SELECT 1 FROM bank_import_rows WHERE account_id=? AND transaction_id=?',(a['id'],tid)).fetchone():error('Movimiento ya asociado a otra fila de esta cuenta.',409)
                    linked+=1
                else:
                    if matches(c,a['id'],r) and choice.get('allow_duplicate') is not True:error('Posible duplicado: vincula el movimiento existente o confirma una operación distinta.',409)
                    value={'date':r['date'],'amount':f"{r['amount']/100:.2f}",'description':text(choice.get('description',r['description']),200),'category':text(choice.get('category',r['category']),70)}
                    if mode in ('expense','income') and mode==r['direction']:
                        scope=choice.get('scope',a['scope'])
                        value.update(kind=mode,account_id=a['id'],scope=scope)
                    elif mode=='transfer':
                        b=read_account(c,choice.get('other_account'),uid,True)
                        src,dst=(a,b) if r['direction']=='expense' else (b,a)
                        value.update(kind='transfer',account_id=src['id'],target_id=dst['id'],scope='shared' if 'shared' in (src['scope'],dst['scope']) else 'personal',category='Transferencia')
                    else:error('Clasificación incompatible con el sentido de la operación.')
                    tid=insert(c,check(c,value,uid),uid,'bbva_pdf');imported+=1
                c.execute('INSERT INTO bank_import_rows VALUES(?,?,?,?)',(a['id'],p['source_hash'],i,tid));record(c,uid,'review_bank_pdf_row',tid,{}, {'index':i,'account_id':a['id'],'source_hash':p['source_hash'],'mode':mode})
        return {'imported':imported,'linked':linked,'skipped':skipped,'remaining':len(p['rows'])-sum(1 for r in p['rows'] if r['imported'])-imported-linked}
