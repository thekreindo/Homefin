"""Credit module integration tests, synthetic statements only."""
import base64
import json
import sqlite3
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
import test_planning as tp
import app
from credit import pdf_suggestions,installment_amounts,month_add

def test_pdf_bytes(lines):
    # A minimal searchable one-page PDF, no third-party fixture or personal data.
    stream='BT /F1 9 Tf 40 780 Td 13 TL '+ ' '.join('('+line.replace('\\','\\\\').replace('(','\\(').replace(')','\\)')+') Tj T*' for line in lines)+' ET'
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',f'<< /Length {len(stream.encode())} >>\nstream\n{stream}\nendstream'.encode()]
    out=bytearray(b'%PDF-1.4\n');offsets=[0]
    for i,o in enumerate(objects,1):
        offsets.append(len(out));out.extend(f'{i} 0 obj\n'.encode()+o+b'\nendobj\n')
    start=len(out);out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for x in offsets[1:]:out.extend(f'{x:010d} 00000 n \n'.encode())
    out.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(out)

class CreditTests(unittest.TestCase):
    setUp=tp.PlanningTests.setUp
    tearDown=tp.PlanningTests.tearDown
    ok=tp.PlanningTests.ok
    balance=tp.PlanningTests.balance
    create=tp.PlanningTests.create
    rule=tp.PlanningTests.rule
    pay=tp.PlanningTests.pay
    def card(self,scope='shared',opening='1000',name='Tarjeta ficticia'):
        return self.ok(self.a.post('/api/credit',json={'name':name,'bank':'Banco ficticio','last4':'1234','credit_limit':'10000','cut_day':10,'due_day':25,'scope':scope,'opening_debt':opening,'opening_date':'2020-01-01'}))['id']
    def list(self,client=None,scope='shared',month=None):
        return self.ok((client or self.a).get('/api/credit',params={'scope':scope,'month':month or self.month}))
    def statement(self,id,**kw):
        return self.ok(self.a.post(f'/api/credit/{id}/statements',json={'cut_date':self.day,'due_date':self.day,'statement_balance':'1000','minimum':'100','minimum_plus':'200','no_interest':'800'}|kw))['id']
    def move(self,id,kind,amount,**kw):
        return self.ok(self.a.post('/api/movements',json={'account_id':id,'kind':kind,'amount':amount,'date':self.day,'scope':'shared','category':'Otros','description':'Prueba'}|kw))['id']
    def test_credit_ledger_cash_privacy_and_pair(self):
        card=self.card();private=self.card('personal',name='SECRETO')
        self.assertEqual(self.balance(self.a,card),-100000)
        self.assertNotIn('SECRETO',json.dumps(self.list(self.b,'personal')))
        self.assertEqual(self.b.get('/api/accounts').status_code,200)
        self.assertNotIn('SECRETO',self.b.get('/api/accounts').text)
        self.assertEqual(self.b.post(f'/api/credit/{private}/statements',json={'cut_date':self.day,'due_date':self.day,'statement_balance':'0','minimum':'0','no_interest':'0'}).status_code,404)
        self.move(card,'expense','500')
        self.move(card,'income','100',category='Devolución de tarjeta')
        self.assertEqual(self.a.post('/api/movements',json={'account_id':card,'kind':'income','amount':'100','date':self.day,'scope':'shared','category':'Otros'}).status_code,400)
        self.move(self.aa,'transfer','300',target_id=card)
        self.move(private,'expense','200')
        d=self.ok(self.a.get('/api/summary',params={'scope':'shared','month':self.month}))
        self.assertEqual(d['liquid'],1000000)
        self.assertEqual(d['credit_debt'],110000)
        self.assertEqual(d['net_worth'],890000)
        self.assertEqual(d['income'],0)
        self.assertEqual(d['expense'],60000)
        pair=self.ok(self.b.get('/api/pair',params={'month':self.month}))
        self.assertEqual(pair['total'],50000) # personal cash paid to shared card, plus personal card liability assumed.
        self.assertNotIn('SECRETO',json.dumps(pair))
        self.move(self.aa,'transfer','200',scope='personal',target_id=private)
        self.assertEqual(self.ok(self.a.get('/api/pair',params={'month':self.month}))['total'],50000)
    def test_statement_partial_link_unlink_void_duplicate(self):
        card=self.card();sid=self.statement(card)
        self.assertEqual(self.a.post(f'/api/credit/{card}/statements',json={'cut_date':self.day,'due_date':self.day,'statement_balance':'1000','minimum':'100','no_interest':'800'}).status_code,409)
        self.assertEqual(self.list()['pending'],80000)
        t=self.ok(self.a.post(f'/api/credit/statements/{sid}/payments',json={'account_id':self.j,'date':self.day,'amount':'300'}))['id']
        self.assertEqual(self.balance(self.a,card),-70000)
        self.assertEqual(self.list()['pending'],50000)
        self.assertEqual(self.a.post(f'/api/credit/statements/{sid}/payments',json={'account_id':self.j,'date':self.day,'amount':'300'}).status_code,409)
        self.assertEqual(self.a.post(f'/api/credit/statements/{sid}/payments',json={'transaction_id':t}).status_code,409)
        self.ok(self.a.delete(f'/api/credit/statements/{sid}/payments/{t}'))
        self.assertEqual(self.balance(self.a,card),-70000);self.assertEqual(self.list()['pending'],80000)
        self.ok(self.a.post(f'/api/credit/statements/{sid}/payments',json={'transaction_id':t}))
        self.ok(self.a.delete(f'/api/movements/{t}'))
        self.assertEqual(self.balance(self.a,card),-100000);self.assertEqual(self.list()['pending'],80000)
        self.assertEqual(self.ok(self.a.get('/api/recurring',params={'scope':'shared','month':self.month}))['credit']['pending'],80000)
        self.assertEqual(self.ok(self.a.get('/api/pair',params={'month':self.month}))['credit']['pending'],80000)
    def test_pdf_and_monthly_projection_atomic_review(self):
        card=self.card();due=app.shift_month(self.month,1)+'-25';future=app.shift_month(self.month,2)+'-25'
        lines=[f'Fecha de corte: {self.day}',f'Fecha limite de pago: {due}','Saldo total al corte: $5,000.00','Pago para no generar intereses: $1,500.00','Pago minimo: $100.00','Pago minimo + compras y cargos diferidos a meses: $450.00','COMPRAS Y CARGOS DIFERIDOS A MESES SIN INTERESES','2026-01-01 COMPUTADORA $1,000.01 $666.67 $333.34 1/3','COMPRAS Y CARGOS DIFERIDOS A MESES CON INTERESES','2026-01-02 COMPRA $500.00 $400.00 $5.00 $0.80 $55.80 1/5 12.50%','CARGOS Y ABONOS','2026-01-02 TIENDA $100.00']
        pdf=base64.b64encode(test_pdf_bytes(lines)).decode()
        x=self.ok(self.a.post(f'/api/credit/{card}/pdf',json={'pdf':pdf}))
        self.assertEqual(x['fields']['no_interest'],'1500.00')
        self.assertEqual(x['fields']['minimum_plus'],'450.00')
        self.assertEqual(x['fields']['cut_date'],self.day)
        self.assertEqual(len(x['installment_candidates']),2,x)
        self.assertEqual(x['installment_candidates'][0]['original'],'1000.01')
        self.assertEqual(x['installment_candidates'][1]['plan_type'],'fixed')
        self.assertEqual(len(x['charge_candidates']),1)
        self.assertEqual(self.balance(self.a,card),-100000)
        msi={'ref':'compra-1','name':'Computadora','original':'1000.01','installments':3,'billed':1,'next_due':future}
        fixed={'ref':'compra-2','name':'Diferida','original':'500','installments':5,'billed':1,'next_due':future,'plan_type':'fixed','monthly_payment':'55.80'}
        sid=self.statement(card,due_date=due,no_interest='1500',source_hash=x['source_hash'],plans=[msi,fixed])
        d=self.list(month=future[:7]);self.assertEqual(d['estimated'],38914);self.assertEqual(d['cards'][0]['unbilled'],66668)
        self.assertIsNone(d['cards'][0]['available_estimate'])
        self.assertEqual(self.balance(self.a,card),-100000)
        self.assertEqual(installment_amounts(100001,3),[33333,33334,33334])
        self.assertEqual(month_add(date(2026,1,31),1).isoformat(),'2026-02-28')
        self.assertEqual(month_add(date(2026,2,28),1,31).isoformat(),'2026-03-31')
        self.assertEqual(self.a.post(f'/api/credit/{card}/plans',json=msi).status_code,409)
        self.assertEqual(self.list(month=due[:7])['pending'],150000)
        self.assertEqual(self.list(month=due[:7])['estimated'],0)
    def test_csv_preview_duplicates_and_correction(self):
        id=self.card();sid=self.statement(id)
        csv='date,type,amount,description,category,scope\n'+f'{self.day},charge,200,Compra,Otros,shared\n{self.day},refund,20,Reembolso,Otros,shared\n{self.day},payment,100,Abono,Otros,shared\n'
        url=f'/api/credit/statements/{sid}/import'
        self.assertEqual(len(self.ok(self.a.post(url+'/preview',json={'csv':csv}))),3)
        self.assertEqual(self.balance(self.a,id),-100000)
        r=self.ok(self.a.post(url+'/commit',json={'csv':csv,'selected':[0,1,2]}))
        self.assertEqual(r,{'imported':2,'skipped':1})
        self.assertEqual(self.balance(self.a,id),-118000)
        self.assertEqual(self.ok(self.a.post(url+'/commit',json={'csv':csv,'selected':[0,1]}))['imported'],0)
        self.assertEqual(self.a.delete(f'/api/credit/statements/{sid}').status_code,409)
        self.assertEqual(self.a.post(f'/api/accounts/{id}/state',json={'action':'archive'}).status_code,409)
        self.assertEqual(self.a.post(f'/api/import/preview',json={'account_id':id,'scope':'shared','csv':'date,kind,amount,description,category\n'}).status_code,400)
    def test_private_import_scope_can_be_corrected_without_duplicate(self):
        card=self.card(scope='personal');sid=self.statement(card)
        csv='date,type,amount,description,category,scope\n'+f'{self.day},charge,200,Compra,Otros,personal\n'
        url=f'/api/credit/statements/{sid}/import/commit'
        self.ok(self.a.post(url,json={'csv':csv,'selected':[0]}))
        row=self.ok(self.a.get('/api/movements',params={'scope':'personal','month':self.month}))[0]
        path=f"/api/movements/{row['id']}"
        old=self.ok(self.a.get(path))
        self.ok(self.a.put(path,json=old|{'scope':'shared','amount':'200'}))
        pair=self.ok(self.b.get('/api/pair',params={'month':self.month}))
        self.assertEqual(pair['total'],20000)
        self.assertEqual(pair['plan']['actual_expense'],20000)
        self.assertEqual(pair['credit']['cards'],[])
        self.assertEqual(self.balance(self.a,card),-120000)
        self.assertEqual(self.ok(self.a.post(url,json={'csv':csv,'selected':[0]}))['imported'],0)

    def test_access_guards_and_edit_delete(self):
        id=self.card(opening='0')
        self.assertEqual(self.anon.get('/api/credit').status_code,401)
        self.assertEqual(self.a.post(f'/api/credit/{id}/pdf',json={'pdf':'INVALID'},headers={'X-CSRF-Token':'bad'}).status_code,403)
        self.assertEqual(self.a.post(f'/api/credit/{id}/pdf',json={'pdf':'INVALID'}).status_code,400)
        self.ok(self.a.put(f'/api/credit/{id}',json={'name':'Corregida','bank':'Prueba','last4':'1234','credit_limit':'11000','cut_day':1,'due_day':20,'opening_debt':'25','expected_opening':'0','reason':'Prueba'}))
        self.assertEqual(self.balance(self.a,id),-2500)
        self.ok(self.a.delete(f'/api/accounts/{id}'))
        self.assertFalse(self.list()['cards'])

class MigrationCredit(unittest.TestCase):
    def test_v03_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB;app.DATA=Path(d);app.DB=app.DATA/'hogar.sqlite3'
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name('schema_v03_test.sql').read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha','hash',2500000)")
                    c.execute("INSERT INTO users VALUES(2,'B','beta','hash',1500000)")
                    c.execute("INSERT INTO accounts VALUES(1,NULL,'Común','debito',500000,'2020-01-01','shared')")
                    c.execute("INSERT INTO pair_months(month,first_user,second_user,first_salary,second_salary,updated_by) VALUES('2026-01',1,2,2500000,1500000,1)")
                    c.execute("INSERT INTO pair_plan_items(month,kind,name,amount,created_by,updated_by) VALUES('2026-01','saving','Prueba',100000,1,1)")
                    tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    rows={t:c.execute("SELECT * FROM "+t).fetchall() for t in tables}
                app.initialize()
                with app.conn() as c:
                    self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],7)
                    for t in tables:self.assertEqual([tuple(r) for r in c.execute("SELECT * FROM "+t)],rows[t])
                    self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(len(list((app.DATA/'respaldos').glob('antes-v05-*.sqlite3'))),1)
            finally:app.DATA,app.DB=old

if __name__=='__main__':unittest.main()
