"""Regression tests for v0.2.1 corrections; isolated temporary databases."""
import unittest,json,sqlite3,tempfile
from pathlib import Path
from datetime import date,timedelta
import test_planning as tp
import app

class EditTests(unittest.TestCase):
    setUp=tp.PlanningTests.setUp
    tearDown=tp.PlanningTests.tearDown
    ok=tp.PlanningTests.ok
    rule=tp.PlanningTests.rule
    create=tp.PlanningTests.create
    plan=tp.PlanningTests.plan
    pay=tp.PlanningTests.pay
    balance=tp.PlanningTests.balance

    def test_rule_edit_history_and_payment_correction(self):
        id=self.create(name="Renta",amount="8500")
        tx=self.ok(self.pay(self.a,id))["id"]
        self.assertEqual(self.balance(self.a,self.j),150000)
        self.assertEqual(self.b.put(f"/api/recurring/{id}",json=self.rule(mode="all",amount="9000")).status_code,403)
        self.ok(self.a.put(f"/api/recurring/{id}",json=self.rule(mode="all",amount="9000",name="Renta nueva")))
        item=self.plan(self.a)["items"][0]
        self.assertEqual((item["amount"],item["paid_amount"],item["name"]),(850000,850000,"Renta"))
        self.assertEqual(self.plan(self.a)["rules"][0]["amount"],900000)
        data={"date":self.day,"kind":"expense","account_id":self.aa,"amount":"8600","category":"Vivienda","description":"Renta corregida","scope":"shared"}
        self.assertEqual(self.b.put(f"/api/movements/{tx}",json=data).status_code,404)
        self.assertEqual(self.a.put(f"/api/movements/{tx}",json=data|{"kind":"income"}).status_code,400)
        self.ok(self.a.put(f"/api/movements/{tx}",json=data))
        self.assertEqual(self.balance(self.a,self.j),1000000)
        self.assertEqual(self.balance(self.a,self.aa),140000)
        item=self.plan(self.b)["items"][0]
        self.assertEqual(item["paid_amount"],860000);self.assertNotIn("Privada A",str(item))
        self.assertEqual(self.ok(self.a.get("/api/pair",params={"month":self.month}))["total"],860000)
        self.assertEqual(self.pay(self.a,id).status_code,409)
        count=self.ok(self.a.get("/api/movements",params={"month":self.month,"scope":"shared"}))
        self.assertEqual(len(count),1)
        self.assertEqual(self.a.put(f"/api/recurring/{id}",json=self.rule(mode="all",frequency="weekly")).status_code,409)
        cut=(date.today()+timedelta(days=1)).isoformat()
        new=self.ok(self.a.put(f"/api/recurring/{id}",json=self.rule(mode="future",from_date=cut,start_date=cut,frequency="monthly",name="Renta nueva",amount="9000")))["id"]
        self.assertNotEqual(id,new)
        self.assertEqual(self.plan(self.a)["items"][0]["status"],"paid")
        self.ok(self.a.delete(f"/api/movements/{tx}"))
        history=self.ok(self.a.get(f"/api/recurring/{id}/history"))
        self.assertEqual(history[0]["voided"],1)
        with app.conn() as c:
            changes=c.execute("SELECT event,before_json,after_json FROM edit_history WHERE event='edit_transaction'").fetchall()
            self.assertEqual(len(changes),1)
            self.assertEqual(json.loads(changes[0]["before_json"])["amount"],850000)
            self.assertEqual(json.loads(changes[0]["after_json"])["amount"],860000)

    def test_single_occurrence_move_skip_reset(self):
        id=self.create(name="Servicio",amount="100")
        nextmonth=(date.today().replace(day=28)+timedelta(days=4)).replace(day=1).isoformat()
        # Move by one month boundary, but not onto the next scheduled date.
        target=nextmonth
        if date.today().day==1:target=(date.fromisoformat(nextmonth)+timedelta(days=1)).isoformat()
        draft={"due_date":self.day,"effective_date":target,"name":"Servicio corregido","amount":"150","category":"Servicios","account_id":self.j}
        self.assertEqual(self.b.put(f"/api/recurring/{id}/occurrence",json=draft).status_code,403)
        self.ok(self.a.put(f"/api/recurring/{id}/occurrence",json=draft))
        self.assertFalse(any(x["due_date"]==self.day for x in self.plan(self.a)["items"]))
        item=next(x for x in self.plan(self.a,month=target[:7])["items"] if x["due_date"]==self.day)
        self.assertEqual((item["effective_date"],item["amount"]),(target,15000))
        self.ok(self.a.post(f"/api/recurring/{id}/occurrence/action",json={"due_date":self.day,"action":"skip"}))
        item=next(x for x in self.plan(self.a,month=target[:7])["items"] if x["due_date"]==self.day)
        self.assertEqual(item["status"],"skipped");self.assertEqual(self.pay(self.a,id,amount="150").status_code,409)
        self.ok(self.a.post(f"/api/recurring/{id}/occurrence/action",json={"due_date":self.day,"action":"reset"}))
        self.assertEqual(self.plan(self.a)["items"][0]["amount"],10000)
        self.assertEqual(self.plan(self.a)["items"][0]["effective_date"],self.day)
        self.assertEqual(self.balance(self.a,self.j),1000000)

    def test_pause_archive_privacy_and_account_edit(self):
        id=self.create(name="Suscripción personal",scope="personal",account_id=self.aa,amount="100")
        self.assertEqual(self.b.post(f"/api/recurring/{id}/state",json={"action":"pause"}).status_code,404)
        self.ok(self.a.post(f"/api/recurring/{id}/state",json={"action":"pause"}))
        self.assertEqual(self.plan(self.a,"personal")["items"][0]["status"],"paused")
        self.assertEqual(self.pay(self.a,id,account_id=self.aa,amount="100").status_code,409)
        self.ok(self.a.post(f"/api/recurring/{id}/state",json={"action":"resume"}))
        self.assertEqual(self.plan(self.a,"personal")["items"][0]["status"],"due")
        tx=self.ok(self.pay(self.a,id,account_id=self.aa,amount="100"))["id"]
        self.ok(self.a.post(f"/api/recurring/{id}/state",json={"action":"archive"}))
        self.assertEqual(self.plan(self.a,"personal")["items"][0]["status"],"paid")
        self.assertEqual(self.b.get(f"/api/recurring/{id}/history").status_code,404)
        self.assertEqual(self.b.put(f"/api/accounts/{self.aa}",json={"name":"Intruso","kind":"ahorro"}).status_code,404)
        self.ok(self.a.put(f"/api/accounts/{self.aa}",json={"name":"Nueva privada","kind":"ahorro"}))
        self.assertEqual(self.balance(self.a,self.aa),990000)
        self.ok(self.a.delete(f"/api/movements/{tx}"))
        self.assertEqual(self.plan(self.a,"personal")["items"],[])
        self.ok(self.a.post(f"/api/recurring/{id}/state",json={"action":"restore"}))
        self.assertEqual(self.plan(self.a,"personal")["items"][0]["status"],"due")

    def test_edit_unpaid_rule_and_ordinary_movement(self):
        id=self.create(name="Error",amount="100")
        self.ok(self.a.put(f"/api/recurring/{id}",json=self.rule(mode="all",frequency="weekly",name="Correcto",amount="125")))
        self.assertEqual(self.plan(self.a)["items"][0]["amount"],12500)
        data={"date":self.day,"kind":"expense","account_id":self.aa,"amount":"20","category":"Otros","description":"Compra","scope":"personal"}
        tx=self.ok(self.a.post("/api/movements",json=data))["id"]
        self.assertEqual(self.b.get(f"/api/movements/{tx}").status_code,404)
        self.assertEqual(self.a.put(f"/api/movements/{tx}",json=data|{"amount":"35"},headers={"X-CSRF-Token":"bad"}).status_code,403)
        self.ok(self.a.put(f"/api/movements/{tx}",json=data|{"amount":"35"}))
        self.assertEqual(self.balance(self.a,self.aa),996500)
        other=self.ok(self.a.post("/api/movements",json=data|{"amount":"40"}))["id"]
        self.assertEqual(self.a.put(f"/api/movements/{other}",json=data|{"amount":"35"}).status_code,409)

class MigrationV02Tests(unittest.TestCase):
    def test_preserve_v02_snapshot_and_tables(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB
            app.DATA=Path(d);app.DB=app.DATA/"hogar.sqlite3"
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name("schema_v02_test.sql").read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha','hash',1000000)")
                    c.execute("INSERT INTO users VALUES(2,'B','beta','hash',1000000)")
                    c.execute("INSERT INTO accounts VALUES(1,NULL,'Común','debito',100000,'2026-01-01','shared')")
                    c.execute("INSERT INTO recurring VALUES(1,1,'Renta',5000,0,'monthly','2026-01-01',NULL,'Vivienda','shared',1,3)")
                    c.execute("INSERT INTO transactions(id,created_by,date,kind,account_id,amount,category,description,scope) VALUES(1,1,'2026-01-01','expense',1,5000,'Vivienda','Renta','shared')")
                    c.execute("INSERT INTO recurring_payments VALUES(1,'2026-01-01',1)")
                    tables=["users","sessions","accounts","transactions","audit","preferences","recurring","recurring_payments"]
                    original={t:c.execute("SELECT * FROM "+t).fetchall() for t in tables}
                app.initialize()
                with sqlite3.connect(app.DB) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],4)
                    self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                    snap=c.execute("SELECT details FROM recurring_paid_snapshot").fetchone()[0]
                    self.assertEqual(json.loads(snap)["amount"],5000)
                backups=list((app.DATA/"respaldos").glob("antes-v022-*.sqlite3"));self.assertEqual(len(backups),1)
                with sqlite3.connect(backups[0]) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],2)
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                app.initialize()
                with sqlite3.connect(app.DB) as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM recurring_paid_snapshot").fetchone()[0],1)
            finally:app.DATA,app.DB=old

if __name__=="__main__":unittest.main()
