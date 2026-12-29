"""Synthetic bank PDFs + daily cash forecast. No real banking records."""
import base64
import sqlite3
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path
import fitz
import test_planning as tp
import app
from bank_pdf import read_document
from daily import income_dates

def synthetic_debit():
    # Coordinate-based fictitious statement, public labels only. No real bank identifiers.
    d=fitz.open();p=d.new_page(width=612,height=792)
    def put(x,y,t):p.insert_text((x,y),t,fontsize=8)
    today=date.today();start=today.replace(day=1)
    fmt=lambda v:v.strftime('%d/%m/%Y')
    short=lambda v:f"{v.day:02d}/"+('ENE','FEB','MAR','ABR','MAY','JUN','JUL','AGO','SEP','OCT','NOV','DIC')[v.month-1]
    put(20,25,'BBVA');put(335,50,'Periodo');put(480,50,fmt(start));put(550,50,fmt(today));put(340,65,'Fecha de Corte');put(550,65,fmt(today))
    for y,label,amt in [(262,'Saldo Anterior','1000.00'),(276,'Depositos','300.00'),(290,'Retiros','200.00'),(304,'Saldo Final','1100.00')]:
        put(340,y,label);put(550,y,amt)
    for y,desc,amount,x in [(545,'TIENDA FICTICIA','200.00',390),(570,'DEPOSITO FICTICIO','300.00',433)]:
        put(15,y,short(today));put(59,y,short(today));put(110,y,desc);put(x,y,amount)
    return d.tobytes()

def synthetic_credit():
    d=fitz.open();d.new_page(width=612,height=792)
    p=d.new_page(width=612,height=792)
    def put(page,x,y,t):page.insert_text((x,y),t,fontsize=8)
    for x,y,t in [(20,25,'BBVA'),(310,82,'Periodo'),(470,82,'23-nov-2026'),(540,82,'22-dic-2026'),(310,94,'Fecha de corte'),(540,94,'22-dic-2026'),(310,142,'Fecha limite de pago:'),(540,140,'11-ene-2027'),(310,176,'Pago minimo + compras y cargo diferidos a meses:'),(550,176,'350.00'),(310,190,'Pago minimo:'),(550,190,'50.00'),(15,506,'PAGO PARA NO GENERAR INTERESES'),(203,506,'500.00'),(310,638,'Saldo deudor total'),(550,638,'800.00')]:put(p,x,y,t)
    d.new_page(width=612,height=792);p=d.new_page(width=612,height=792)
    put(p,20,72,'COMPRAS Y CARGOS DIFERIDOS A MESES SIN INTERESES Tarjeta titular')
    for x,t in [(20,'01-nov-2026'),(100,'COMPRA PRUEBA'),(318,'1000.00'),(380,'650.00'),(435,'90.00'),(496,'2 de 10'),(555,'0.00%')]:put(p,x,144,t)
    put(p,20,222,'CARGOS, COMPRAS Y ABONOS REGULARES (NO A MESES) TARJETA TITULAR')
    for y,items in [(282,[(37,'01-dic-2026'),(124,'01-dic-2026'),(185,'PAGO TARJETA'),(520,'-'),(545,'300.00')]),(320,[(37,'22-dic-2026'),(124,'23-dic-2026'),(185,'COMPRA 2 de 10'),(520,'+'),(545,'90.00')]),(340,[(37,'22-dic-2026'),(124,'23-dic-2026'),(185,'FINAL 3 de 3'),(520,'+'),(545,'100.00')])]:
        for x,t in items:put(p,x,y,t)
    return d.tobytes()

class DailyTests(unittest.TestCase):
    setUp=tp.PlanningTests.setUp
    tearDown=tp.PlanningTests.tearDown
    ok=tp.PlanningTests.ok
    create=tp.PlanningTests.create
    rule=tp.PlanningTests.rule
    pay=tp.PlanningTests.pay
    balance=tp.PlanningTests.balance
    def plan(self,scope='personal',client=None):return self.ok((client or self.a).get('/api/daily/forecast',params={'scope':scope}))
    def income(self,**kw):
        return self.ok(self.a.post('/api/daily/incomes',json={'account_id':self.aa,'name':'Nómina ficticia','amount':'5000','frequency':'monthly','start_date':(date.today()+timedelta(days=5)).isoformat()}|kw))['id']
    def test_daily_cash_until_income_and_privacy(self):
        id=self.income();due=(date.today()+timedelta(days=2)).isoformat()
        self.create(start_date=due,account_id=self.aa,scope='personal',amount='2500',name='Pago privado')
        self.create(start_date=due,account_id=self.j,scope='shared',amount='1000',name='Pago hogar')
        d=self.plan();self.assertEqual(d['cash'],1000000);self.assertEqual(d['available'],750000);self.assertEqual(d['pending_before'],250000)
        self.assertEqual(d['next_income'],(date.today()+timedelta(days=5)).isoformat())
        self.assertNotIn('Pago privado',str(self.plan(client=self.b)))
        self.assertNotIn('Nómina ficticia',str(self.plan(client=self.b)))
        self.assertNotIn('Pago hogar',str(d)) # shared account excluded
        self.assertEqual(self.plan('shared')['pending_before'],100000)
        self.assertEqual(self.b.delete('/api/daily/incomes/'+str(id)).status_code,404)
        self.ok(self.a.delete('/api/daily/incomes/'+str(id)));self.assertIsNone(self.plan()['next_income'])
    def test_credit_cash_no_double_count_and_future_movements(self):
        c=self.ok(self.a.post('/api/credit',json={'name':'Tarjeta personal','bank':'Prueba','last4':'','scope':'personal','credit_limit':'10000','cut_day':1,'due_day':15,'opening_debt':'1000','opening_date':'2020-01-01'}))['id']
        today=date.today();due=(today+timedelta(days=2)).isoformat()
        self.income()
        self.create(start_date=due,account_id=c,scope='personal',amount='500',name='Cargo a crédito')
        self.ok(self.a.post(f'/api/credit/{c}/statements',json={'cut_date':self.day,'due_date':due,'statement_balance':'1000','minimum':'100','no_interest':'800'}))
        self.ok(self.a.post('/api/movements',json={'account_id':self.aa,'kind':'expense','amount':'100','scope':'personal','date':due,'category':'Otros','description':'Futuro registrado'}))
        d=self.plan();self.assertEqual(d['cash'],1000000)
        self.assertEqual(d['pending_before'],90000);self.assertEqual(d['available'],910000)
        self.assertNotIn('Cargo a crédito',str(d))
    def test_pdf_debit_review_link_idempotent(self):
        r=read_document(synthetic_debit(),'debit');self.assertIsNotNone(r);self.assertTrue(r['reconciled']);self.assertEqual(len(r['rows']),2)
        data={'account_id':self.aa,'pdf':base64.b64encode(synthetic_debit()).decode()}
        d=self.ok(self.a.post('/api/daily/debit/preview',json=data));self.assertTrue(d['reconciled'])
        self.assertEqual(self.balance(self.a,self.aa),1000000)
        r=self.ok(self.a.post('/api/daily/debit/commit',json=data|{'choices':[{'index':0,'mode':'expense','scope':'personal','category':'Otros'}]}))
        self.assertEqual(r['imported'],1);self.assertEqual(self.balance(self.a,self.aa),980000)
        again=self.ok(self.a.post('/api/daily/debit/commit',json=data|{'choices':[{'index':0,'mode':'expense','scope':'personal','category':'Otros'}]}))
        self.assertEqual(again['imported'],0)
        # Link a pre-existing deposit rather than add a second.
        tid=self.ok(self.a.post('/api/movements',json={'account_id':self.aa,'kind':'income','amount':'300','scope':'personal','date':self.day,'category':'Otros','description':'Depósito real'}))['id']
        d=self.ok(self.a.post('/api/daily/debit/preview',json=data));self.assertTrue(d['rows'][0]['imported']);self.assertEqual(d['rows'][1]['matches'][0]['id'],tid)
        linked=self.ok(self.a.post('/api/daily/debit/commit',json=data|{'choices':[{'index':1,'mode':'link','transaction_id':tid}]}))
        self.assertEqual(linked['linked'],1);self.assertEqual(self.balance(self.a,self.aa),1010000)
        self.assertEqual(self.b.post('/api/daily/debit/preview',json=data).status_code,404)
    def test_imported_expense_can_move_to_household_without_duplicate(self):
        data={'account_id':self.aa,'pdf':base64.b64encode(synthetic_debit()).decode()}
        choices=[{'index':0,'mode':'expense','scope':'personal','category':'Otros'}]
        self.ok(self.a.post('/api/daily/debit/commit',json=data|{'choices':choices}))
        row=self.ok(self.a.get('/api/movements',params={'scope':'personal','month':self.month}))[0]
        tid=row['id']; url=f'/api/movements/{tid}'
        old=self.ok(self.a.get(url)); payload=old|{'amount':str(old['amount']/100),'scope':'shared'}
        self.assertEqual(self.b.put(url,json=payload).status_code,404)
        self.ok(self.a.put(url,json=payload))
        pair=self.ok(self.b.get('/api/pair',params={'month':self.month}))
        self.assertEqual(pair['plan']['actual_expense'],20000)
        self.assertEqual(pair['total'],20000)
        self.assertEqual(self.balance(self.a,self.aa),980000)
        self.assertEqual(self.ok(self.a.post('/api/daily/debit/commit',json=data|{'choices':choices}))['imported'],0)
        self.assertEqual(self.a.put(url,json=payload|{'amount':'300'}).status_code,409)
        self.ok(self.a.put(url,json=payload|{'scope':'personal'}))
        self.assertEqual(self.ok(self.b.get('/api/pair',params={'month':self.month}))['total'],0)

    def test_bbva_credit_layout_and_final_installment(self):
        r=read_document(synthetic_credit(),'credit')
        self.assertEqual(r['fields']['due_date'],'2027-01-11')
        self.assertEqual(r['fields']['no_interest'],'500.00')
        self.assertEqual(r['fields']['statement_balance'],'800.00')
        self.assertEqual(len(r['installment_candidates']),1)
        self.assertEqual(len(r['charge_candidates']),2)
        self.assertEqual(r['charge_candidates'][1]['date'],'2026-12-22')
        self.assertEqual(r['charge_candidates'][1]['posted_date'],'2026-12-23')
    def test_semimonthly_clamp(self):
        r={'frequency':'semimonthly','start_date':'2027-01-01','end_date':None}
        self.assertEqual([x.isoformat() for x in income_dates(r,date(2027,2,1),date(2027,3,15))],['2027-02-15','2027-02-28','2027-03-15'])
    def test_msi_reported_principal(self):
        c=self.ok(self.a.post('/api/credit',json={'name':'Tarjeta','bank':'Prueba','last4':'','scope':'personal','credit_limit':'10000','cut_day':1,'due_day':15,'opening_debt':'0','opening_date':'2020-01-01'}))['id']
        due=(date.today()+timedelta(days=10)).isoformat()
        self.ok(self.a.post(f'/api/credit/{c}/plans',json={'name':'Compra','ref':'Prueba','original':'1200','installments':12,'billed':9,'next_due':due,'plan_type':'msi','monthly_payment':'101.20','principal_pending':'299.70'}))
        p=self.ok(self.a.get('/api/credit',params={'scope':'personal','month':due[:7]}))['cards'][0]['plans'][0]
        self.assertEqual(p['remaining'],29970);self.assertEqual(p['monthly'],10120)

class MigrationDaily(unittest.TestCase):
    def test_v04_preserve(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB;app.DATA=Path(d);app.DB=app.DATA/'hogar.sqlite3'
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name('schema_v04_test.sql').read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha','hash',1000000)")
                    c.execute("INSERT INTO accounts VALUES(1,1,'Crédito','credito',-10000,'2020-01-01','personal')")
                    c.execute("INSERT INTO credit_cards VALUES(1,'Prueba','1234',100000,1,15)")
                    c.execute("INSERT INTO credit_statements(account_id,cut_date,due_date,statement_balance,minimum,no_interest,created_by) VALUES(1,'2026-01-01','2026-01-15',10000,1000,10000,1)")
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
