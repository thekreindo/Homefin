"""Local, conservative BBVA Mexico statement reader using text positions.
No remote calls. Real statements are never fixtures or committed data.
"""
from datetime import date
from decimal import Decimal
import re
import unicodedata

MONTHS={m:i+1 for i,m in enumerate(('ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'))}
MONEY=re.compile(r'^\$?([\d,]+\.\d{2})$')
SHORT=re.compile(r'^(\d{1,2})/([A-Za-zÁÉÍÓÚáéíóú]{3})$')
LONG=re.compile(r'^(\d{1,2})[-/]([A-Za-zÁÉÍÓÚáéíóú]{3}|\d{2})[-/](\d{4})$')
def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))
def money(s):
    m=MONEY.fullmatch(s)
    return int(Decimal(m[1].replace(',',''))*100) if m else None
def decimal(c):return f'{Decimal(c)/100:.2f}'
def parse_date(s,cut=None):
    m=LONG.fullmatch(s)
    if m:
        d,mn,y=m.groups();mo=int(mn) if mn.isdigit() else MONTHS.get(norm(mn))
        try:return date(int(y),mo,int(d))
        except (ValueError,TypeError):return None
    m=SHORT.fullmatch(s)
    if m and cut:
        d,mo=m.groups();mo=MONTHS.get(norm(mo))
        if mo:
            try:return date(cut.year-(mo>cut.month),mo,int(d))
            except ValueError:return None
    return None

def lines(page):
    """Group words along the same visual baseline, independent of extracted word order."""
    words=sorted(page.get_text('words'),key=lambda w:((w[1]+w[3])/2,w[0]))
    bins=[]
    for w in words:
        y=(w[1]+w[3])/2
        if bins and abs(y-bins[-1][0])<=2.8:bins[-1][1].append(w)
        else:bins.append((y,[w]))
    return [(y,sorted(ws,key=lambda w:w[0])) for y,ws in bins]

def texts(ws):return ' '.join(w[4] for w in ws)
def safe_description(s):return re.sub(r'(?<!\d)\d{8,}(?!\d)','[ref]',s)
def extract_amount(ws,lo=0,hi=10000):
    values=[money(w[4]) for w in ws if lo<=w[2]<=hi and money(w[4]) is not None]
    return values[-1] if values else None

def classify(desc,kind):
    n=norm(desc)
    if kind=='income':
        if re.search(r'\bnomina\b',n):return 'income','Sueldo'
        return 'review','Otros'
    if re.search(r'pago.*(?:tarjeta|tdc)|(?:tarjeta|tdc).*pago|pago.*credito',n):return 'payment','Pago tarjeta'
    if re.search(r'\b(?:spei|traspaso|transferencia|retiro)\b',n):return 'review','Otros'
    rules=[(r'uber|didi|metrobus|metro\b|transporte|gasolin','Transporte'),(r'supermercado|walmart|soriana|chedraui|bodega aurrera|costco','Alimentación'),(r'farmacia|hospital|medic','Salud'),(r'netflix|spotify|prime video|youtube|suscripcion','Suscripciones'),(r'colegiatura|universidad|escuela','Educación')]
    for pat,cat in rules:
        if re.search(pat,n):return 'expense',cat
    return 'review','Otros'

def read_bbva_debit(pdf):
    if not pdf.page_count:return None
    top=lines(pdf[0]);header={};cut=None;start=None
    for y,ws in top:
        label=norm(texts(ws))
        if 'fecha de corte' in label:
            ds=[parse_date(w[4]) for w in ws];cut=next((d for d in reversed(ds) if d),cut)
        if re.search(r'\bperiodo\b',label) and y<100:
            ds=[parse_date(w[4]) for w in ws];ds=[d for d in ds if d]
            if len(ds)>=2:start=ds[0]
        for key,pat in [('opening','saldo anterior'),('credits','depositos'),('debits','retiros'),('closing','saldo final')]:
            if pat in label and 200<y<350: 
                val=extract_amount(ws,500,610)
                if val is not None:header[key]=val
    if not cut or not start or set(header)!={'opening','credits','debits','closing'}:return None
    rows=[]
    for pi,page in enumerate(pdf):
        for y,ws in lines(page):
            # debit layout columns: operation, settlement, text, charge, credit, ledger balances.
            if pi==0 and y<500:continue
            ds=[(w,parse_date(w[4],cut)) for w in ws if w[2]<101]
            ds=[(w,d) for w,d in ds if d]
            if len(ds)!=2:continue
            op,posted=ds[0][1],ds[1][1]
            if not start<=posted<=cut:continue
            deb=extract_amount(ws,385,421);cre=extract_amount(ws,422,462)
            if (deb is None)==(cre is None):continue
            desc=texts([w for w in ws if 100<=w[0]<372]).strip()
            if not desc:continue
            direction='expense' if deb is not None else 'income';amount=deb if deb is not None else cre
            if not amount:continue
            suggestion,category=classify(desc,direction)
            rows.append({'date':posted.isoformat(),'operation_date':op.isoformat(),'amount':amount,'direction':direction,'description':safe_description(desc)[:140],'suggestion':suggestion,'category':category,'page':pi+1})
    charges=sum(r['amount'] for r in rows if r['direction']=='expense');credits=sum(r['amount'] for r in rows if r['direction']=='income')
    return {'format':'BBVA débito','start_date':start.isoformat(),'cut_date':cut.isoformat(),**header,'rows':rows,'extracted_debits':charges,'extracted_credits':credits,'reconciled':charges==header['debits'] and credits==header['credits'] and header['opening']+credits-charges==header['closing']}

def read_bbva_credit(pdf):
    if pdf.page_count<2:return None
    fields={};plans=[];charges=[];period=None;cut=None;section=None
    # BBVA credit cover/payment summary: right box, due date, minimums; bottom-left PPNI.
    summary_lines=lines(pdf[1])
    for y,ws in summary_lines:
        label=norm(texts(ws));ds=[parse_date(w[4]) for w in ws];ds=[d for d in ds if d]
        if 'fecha de corte' in label and ds:cut=ds[-1];fields['cut_date']=cut.isoformat()
        if 'periodo' in label and len(ds)>=2 and y<110:period=ds[0]
        if 'fecha limite de pago' in label:
            ds=[parse_date(w[4].strip(',;')) for yy,ww in summary_lines if abs(yy-y)<=7 for w in ww if w[0]>450];ds=[d for d in ds if d]
            if ds:fields['due_date']=ds[-1].isoformat()
        if y<220 and 'pago minimo' in label:
            val=extract_amount(ws,500,610)
            if val is not None:fields['minimum_plus' if '+' in label else 'minimum']=decimal(val)
        if 'pago para no generar intereses' in label and y>420:
            val=extract_amount(ws,170,260)
            if val is not None:fields['no_interest']=decimal(val)
        if 'saldo deudor total' in label and y>350:
            val=extract_amount(ws,500,610)
            if val is not None:fields['statement_balance']=decimal(val)
    if not cut or not period or 'statement_balance' not in fields:return None
    for pi,page in enumerate(pdf):
        if pi<2:continue
        for y,ws in lines(page):
            label=norm(texts(ws))
            if 'compras y cargos diferidos a meses sin intereses' in label and 'tarjeta' in label:section='msi';continue
            if 'compras y cargos diferidos a meses con intereses' in label and 'tarjeta' in label:section='fixed';continue
            if 'tarjeta' in label and ('cargos' in label and 'abonos' in label and 'regulares' in label):section='regular';continue
            if 'notas aclaratorias' in label:section=None
            if section in ('msi','fixed'):
                ds=[(w,parse_date(w[4])) for w in ws if w[0]<100];ds=[(w,d) for w,d in ds if d]
                if len(ds)!=1:continue
                ratio=re.search(r'\b(\d{1,2})\s+de\s+(\d{1,3})\b',label)
                if not ratio:continue
                billed,total=map(int,ratio.groups())
                if not 1<=billed<=total<=120 or total<2:continue
                amounts=[money(w[4]) for w in ws if money(w[4]) is not None and w[0]>280]
                if len(amounts)!=(3 if section=='msi' else 5):continue
                name=safe_description(texts([w for w in ws if 80<=w[0]<280]).strip())[:100]
                if not name:continue
                plans.append({'line':f'{ds[0][1].isoformat()} {name} · {billed}/{total}','billed':billed,'installments':total,'amount_candidates':[decimal(v) for v in amounts],'purchase_date':ds[0][1].isoformat(),'name':name,'original':decimal(amounts[0]),'reported_pending':decimal(amounts[1]),'reported_monthly':decimal(amounts[-1]),'plan_type':section,'recognized':True})
            elif section=='regular':
                ds=[(w,parse_date(w[4])) for w in ws if w[0]<190];ds=[(w,d) for w,d in ds if d]
                if len(ds)!=2:continue
                op,posted=ds[0][1],ds[1][1]
                val=extract_amount(ws,500,610)
                if val is None:continue
                name=safe_description(texts([w for w in ws if 180<=w[0]<500]).strip())[:150]
                signs=[w[4] for w in ws if w[0]>500 and w[4] in ('+','-')]
                if not signs or not name:continue
                ratio=re.search(r'\b(\d{1,2})\s*(?:de|/)\s*(\d{1,3})\b',norm(name))
                installment=signs[0]=='+' and ratio and op==cut and (posted-cut).days in (0,1)
                if installment:
                    b,n=map(int,ratio.groups())
                    matched=any(p['billed']==b and p['installments']==n and p['reported_monthly']==decimal(val) for p in plans)
                    if matched:continue  # current installment already represented by reviewed MSI table
                elif not period<=posted<=cut:continue
                typ='charge' if signs[0]=='+' else 'payment' if re.search(r'\bpago\b|\babono\b',norm(name)) else 'refund'
                charges.append({'date':(op if installment else posted).isoformat(),'operation_date':op.isoformat(),'posted_date':posted.isoformat(),'type':typ,'amount':decimal(val),'description':name,'page':pi+1})
    return {'format':'BBVA crédito','fields':fields,'installment_candidates':plans,'charge_candidates':charges}

def read_document(data,kind):
    import fitz
    with fitz.open(stream=data,filetype='pdf') as pdf:
        if pdf.is_encrypted:raise ValueError('PDF protegido')
        if pdf.page_count>40:raise ValueError('Máximo 40 páginas')
        # Only run the issuer-specific parser when the document identifies BBVA.
        if not any('bbva' in norm(pdf[i].get_text()) for i in range(min(2,pdf.page_count))):return None
        return read_bbva_debit(pdf) if kind=='debit' else read_bbva_credit(pdf)
