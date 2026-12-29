"""Regression tests for v0.2.2 account corrections and lifecycle."""
import unittest,json,sqlite3,tempfile
from pathlib import Path
from datetime import date,timedelta
import test_planning as tp
import app

class AccountTests(unittest.TestCase):
    setUp=tp.PlanningTests.setUp
    tearDown=tp.PlanningTests.tearDown
    ok=tp.PlanningTests.ok
    rule=tp.PlanningTests.rule
    create=tp.PlanningTests.create
    plan=tp.PlanningTests.plan
    pay=tp.PlanningTests.pay
    balance=tp.PlanningTests.balance

    def account(self,client,id):
        return next(x for x in self.ok(client.get("/api/accounts")) if x["id"]==id)
    def new(self,client,name,scope="personal",opening="0"):
        return self.ok(client.post("/api/accounts",json={"name":name,"kind":"debito","scope":scope,"opening":opening,"opening_date":"2020-01-01"}))["id"]
    def expense(self,client,id,amount="20",scope="personal",dt=None):
        return client.post("/api/movements",json={"date":dt or self.day,"kind":"expense","account_id":id,"amount":amount,"category":"Otros","description":"Prueba","scope":scope})
    def test_correct_opening_without_income_or_expense(self):
        original=self.balance(self.a,self.aa)
        self.ok(self.expense(self.a,self.aa,"100"))
        data={"name":"Privada A","kind":"debito","opening":"12500","expected_opening":"10000","reason":"Error de captura"}
        self.assertEqual(self.b.put(f"/api/accounts/{self.aa}",json=data).status_code,404)
        self.assertEqual(self.a.put(f"/api/accounts/{self.aa}",json=data,headers={"X-CSRF-Token":"bad"}).status_code,403)
        result=self.ok(self.a.put(f"/api/accounts/{self.aa}",json=data))
        self.assertEqual(result["balance"],original-10000+250000)
        self.assertEqual(self.account(self.a,self.aa)["opening"],1250000)
        self.assertEqual(self.a.put(f"/api/accounts/{self.aa}",json=data).status_code,409)
        summary=self.ok(self.a.get("/api/summary",params={"scope":"personal","month":self.month}))
        self.assertEqual((summary["income"],summary["expense"],summary["adjustments"]),(0,10000,0))
        self.assertEqual(self.ok(self.a.get(f"/api/accounts/{self.aa}/opening-history"))[0]["difference"],250000)
        self.assertEqual(self.b.get(f"/api/accounts/{self.aa}/opening-history").status_code,404)
        with app.conn() as c:
            e=c.execute("SELECT * FROM edit_history WHERE event='correct_opening'").fetchone()
            self.assertEqual(json.loads(e["before_json"])["opening"],1000000)
            self.assertEqual(json.loads(e["after_json"])["difference"],250000)

    def test_reconcile_history_and_stale_guard(self):
        a=self.j
        self.ok(self.expense(self.a,a,"100",scope="shared"))
        data={"target_balance":"10150.25","expected_balance":"9900","reason":"Diferencia de conciliación"}
        x=self.ok(self.a.post(f"/api/accounts/{a}/reconcile",json=data))
        self.assertEqual((x["adjustment"],x["balance"]),(25025,1015025))
        self.assertEqual(self.a.post(f"/api/accounts/{a}/reconcile",json=data).status_code,409)
        x=self.ok(self.b.post(f"/api/accounts/{a}/reconcile",json=data|{"target_balance":"10000","expected_balance":"10150.25"}))
        self.assertEqual(x["adjustment"],-15025)
        self.assertEqual(self.account(self.a,a)["adjustment_total"],10000)
        self.assertEqual(self.ok(self.a.post(f"/api/accounts/{a}/reconcile",json=data|{"target_balance":"10000","expected_balance":"10000"}))["adjustment"],0)
        h=self.ok(self.b.get(f"/api/accounts/{a}/adjustments"))
        self.assertEqual(len(h),2)
        self.assertEqual(self.b.get(f"/api/accounts/{self.aa}/adjustments").status_code,404)
        summary=self.ok(self.a.get("/api/summary",params={"scope":"shared","month":self.month}))
        self.assertEqual((summary["income"],summary["expense"],summary["adjustments"],summary["liquid"]),(0,10000,10000,1000000))
        self.assertEqual(self.ok(self.a.get("/api/pair",params={"month":self.month}))["total"],0)
        self.assertEqual(self.a.delete(f"/api/accounts/{a}").status_code,409)
        future=(date.today()+timedelta(days=1)).isoformat()
        self.ok(self.expense(self.a,a,"1",scope="shared",dt=future))
        self.assertEqual(self.a.post(f"/api/accounts/{a}/reconcile",json=data|{"expected_balance":"9999"}).status_code,409)

    def test_delete_unused_archive_restore_and_movement_edit(self):
        unused=self.new(self.a,"Errónea",opening="500")
        self.assertTrue(self.account(self.a,unused)["can_delete"])
        self.assertEqual(self.b.delete(f"/api/accounts/{unused}").status_code,404)
        self.ok(self.a.delete(f"/api/accounts/{unused}"))
        self.assertNotIn(unused,[x["id"] for x in self.ok(self.a.get("/api/accounts"))])
        new=self.new(self.a,"Otra")
        self.assertGreater(new,unused)
        tx=self.ok(self.expense(self.a,self.aa))["id"]
        self.assertFalse(self.account(self.a,self.aa)["can_delete"])
        self.assertEqual(self.a.delete(f"/api/accounts/{self.aa}").status_code,409)
        self.ok(self.a.post(f"/api/accounts/{self.aa}/state",json={"action":"archive"}))
        self.assertEqual(self.account(self.a,self.aa)["archived"],1)
        summary=self.ok(self.a.get("/api/summary",params={"scope":"personal","month":self.month}))
        self.assertEqual(summary["archived_balance"],998000)
        self.assertEqual(summary["active_liquid"],0)
        self.assertEqual(summary["liquid"],998000)
        self.assertEqual(self.expense(self.a,self.aa).status_code,409)
        self.assertEqual(self.a.post("/api/recurring",json=self.rule(scope="personal",account_id=self.aa)).status_code,409)
        self.assertEqual(self.a.post("/api/movements",json={"date":self.day,"kind":"transfer","account_id":new,"target_id":self.aa,"amount":"20","scope":"personal","category":"Transferencia","description":""}).status_code,409)
        self.ok(self.a.put(f"/api/movements/{tx}",json={"date":self.day,"kind":"expense","account_id":self.aa,"amount":"25","scope":"personal","category":"Otros","description":"Corrección"}))
        self.assertEqual(self.balance(self.a,self.aa),997500)
        self.ok(self.a.post(f"/api/accounts/{self.aa}/state",json={"action":"restore"}))
        self.ok(self.expense(self.a,self.aa,"10"))
        self.ok(self.a.delete(f"/api/movements/{tx}"))
        self.assertFalse(self.account(self.a,self.aa)["can_delete"])

    def test_reassignment_preserves_paid_snapshot_and_blocks_partner(self):
        new=self.new(self.a,"Otra común",scope="shared")
        r=self.create(name="Renta",amount="100")
        tx=self.ok(self.pay(self.a,r,amount="100"))["id"]
        r2=self.create(name="Luz",amount="200")
        self.ok(self.a.put(f"/api/recurring/{r2}/occurrence",json={"due_date":self.day,"effective_date":self.day,"name":"Luz editada","amount":"210","category":"Servicios","account_id":self.j}))
        self.assertEqual(self.a.post(f"/api/accounts/{self.j}/state",json={"action":"archive"}).status_code,409)
        self.assertEqual(self.b.post(f"/api/accounts/{self.j}/reassign",json={"target_id":new}).status_code,403)
        self.assertEqual(len(self.ok(self.a.get(f"/api/accounts/{self.j}/commitments"))),2)
        self.ok(self.a.post(f"/api/accounts/{self.j}/reassign",json={"target_id":new}))
        self.assertEqual(self.account(self.a,self.j)["recurring_refs"],0)
        item=next(x for x in self.plan(self.a)["items"] if x["id"]==r)
        self.assertEqual(item["account_id"],self.j)
        self.assertEqual(item["transaction_id"],tx)
        un=next(x for x in self.plan(self.a)["items"] if x["id"]==r2)
        self.assertEqual(un["account_id"],new)
        self.ok(self.a.post(f"/api/accounts/{self.j}/state",json={"action":"archive"}))
        self.assertEqual(self.pay(self.a,r2,account_id=self.j,amount="210").status_code,409)
        self.ok(self.pay(self.a,r2,account_id=new,amount="210"))
        self.assertEqual(self.balance(self.a,self.j),990000)

    def test_archive_rule_restore_requires_live_account(self):
        r=self.create(scope="personal",account_id=self.aa,name="Personal")
        self.assertEqual(self.a.post(f"/api/accounts/{self.aa}/reassign",json={"target_id":self.j}).status_code,400)
        self.ok(self.a.post(f"/api/recurring/{r}/state",json={"action":"archive"}))
        self.ok(self.a.post(f"/api/accounts/{self.aa}/state",json={"action":"archive"}))
        self.assertEqual(self.a.post(f"/api/recurring/{r}/state",json={"action":"restore"}).status_code,409)
        self.ok(self.a.post(f"/api/accounts/{self.aa}/state",json={"action":"restore"}))
        self.ok(self.a.post(f"/api/recurring/{r}/state",json={"action":"restore"}))

class MigrationV021Tests(unittest.TestCase):
    def test_migrate_v021_without_changing_existing_tables(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB;app.DATA=Path(d);app.DB=app.DATA/"hogar.sqlite3"
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name("schema_v021_test.sql").read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha','hash',1000000)")
                    c.execute("INSERT INTO users VALUES(2,'B','beta','hash',1000000)")
                    c.execute("INSERT INTO accounts VALUES(1,NULL,'Común','debito',100000,'2026-01-01','shared')")
                    c.execute("INSERT INTO recurring VALUES(1,1,'Renta',5000,0,'monthly','2026-01-01',NULL,'Vivienda','shared',1,3)")
                    c.execute("INSERT INTO transactions(id,created_by,date,kind,account_id,amount,category,description,scope) VALUES(1,1,'2026-01-01','expense',1,5000,'Vivienda','Renta','shared')")
                    c.execute("INSERT INTO recurring_payments VALUES(1,'2026-01-01',1)")
                    snap=json.dumps({"name":"Renta","amount":5000,"category":"Vivienda","account_id":1,"variable":0,"frequency":"monthly","reminder_days":3})
                    c.execute("INSERT INTO recurring_paid_snapshot VALUES(1,1,'2026-01-01','2026-01-01',?)",(snap,))
                    c.execute("INSERT INTO recurring_overrides VALUES(1,'2026-02-01','2026-02-02','Renta',6000,'Vivienda',1,0)")
                    c.execute("INSERT INTO edit_history(actor,event,ref_id,before_json,after_json) VALUES(1,'edit_account',1,'{}','{}')")
                    tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    original={t:c.execute("SELECT * FROM "+t).fetchall() for t in tables}
                app.initialize()
                with sqlite3.connect(app.DB) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],4)
                    self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM account_adjustments").fetchone()[0],0)
                backups=list((app.DATA/"respaldos").glob("antes-v022-*.sqlite3"));self.assertEqual(len(backups),1)
                with sqlite3.connect(backups[0]) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],3)
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                with app.conn() as c:
                    self.assertEqual(app.account_balance(c,1)["balance"],95000)
                app.initialize()
                self.assertEqual(len(list((app.DATA/"respaldos").glob("antes-v022-*.sqlite3"))),1)
            finally:app.DATA,app.DB=old

if __name__=="__main__":unittest.main()
