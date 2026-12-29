"""V0.3 planning and financing regressions; isolated SQLite fixtures only."""
import unittest,json,sqlite3,tempfile
from pathlib import Path
from datetime import date,timedelta
import test_planning as tp
import app

class PairTests(unittest.TestCase):
    setUp=tp.PlanningTests.setUp
    tearDown=tp.PlanningTests.tearDown
    ok=tp.PlanningTests.ok
    rule=tp.PlanningTests.rule
    create=tp.PlanningTests.create
    pay=tp.PlanningTests.pay
    balance=tp.PlanningTests.balance

    def pair(self,c=None,m=None):
        return self.ok((c or self.a).get("/api/pair",params={"month":m or self.month}))
    def item(self,kind,name,amount,c=None,m=None):
        return self.ok((c or self.a).post("/api/pair/items",json={"month":m or self.month,"kind":kind,"name":name,"amount":amount}))["id"]
    def expense(self,c,account,amount,category="Vivienda",dt=None,scope="shared"):
        return self.ok(c.post("/api/movements",json={"date":dt or self.day,"kind":"expense","account_id":account,"amount":amount,"category":category,"description":"Prueba","scope":scope}))["id"]
    def transfer(self,c,src,dst,amount,dt=None):
        return self.ok(c.post("/api/movements",json={"date":dt or self.day,"kind":"transfer","account_id":src,"target_id":dst,"amount":amount,"category":"Transferencia","description":"Prueba","scope":"shared"}))["id"]
    def test_monthly_plan_and_real_financing_separate(self):
        r=self.create(name="Renta",amount="8500")
        self.create(name="Personal",amount="999",scope="personal",account_id=self.aa)
        self.item("budget","Vivienda","3000")
        self.item("saving","Vacaciones","1500")
        d=self.pair(self.b)
        self.assertNotIn("Privada A",json.dumps(d))
        self.assertEqual(d["plan"]["gross"],1300000)
        self.assertEqual(d["plan"]["recurring_total"],850000)
        self.assertEqual([u["planned_target"] for u in d["users"]],[812500,487500])
        self.assertEqual(d["total"],0)
        self.assertEqual([u["pending"] for u in d["users"]],[812500,487500])
        self.assertEqual(sum(d["plan"]["halves"]),1300000)
        for u in d["users"]:self.assertEqual(sum(x["target"] for x in u["halves"]),u["planned_target"])
        # Funding: transfer + direct shared expense - reimbursement; spending from common is not funding.
        self.transfer(self.a,self.aa,self.j,"5000")
        self.expense(self.b,self.bb,"500");self.expense(self.a,self.j,"200")
        self.ok(self.pay(self.a,r,amount="9000"))
        self.transfer(self.a,self.j,self.aa,"100")
        self.expense(self.a,self.aa,"10",category="Privado",scope="personal")
        d=self.pair()
        self.assertEqual(d["total"],540000)
        self.assertEqual([u["contribution"] for u in d["users"]],[490000,50000])
        self.assertEqual([u["balance"] for u in d["users"]],[152500,-152500])
        self.assertEqual(d["plan"]["gross"],1300000)
        self.assertEqual(d["plan"]["recurring_spent"],900000)
        self.assertEqual(d["plan"]["recurring_paid_due"],900000)
        self.assertEqual(d["plan"]["variable_spent"],70000)
        self.assertEqual(d["plan"]["budgets"][0]["spent"],70000)
        self.assertNotIn("Privado",json.dumps(d))
        self.assertEqual(d["history"][-1]["total"],540000)
        self.assertEqual([u["pending"] for u in d["users"]],[322500,437500])

    def test_prepaid_overdue_skipped_and_prior_funds(self):
        nxt=app.shift_month(self.month,1);due=nxt+"-01"
        r=self.create(name="Anticipado",amount="1000",start_date=due)
        self.ok(self.pay(self.a,r,due_date=due,amount="900",payment_date=self.day))
        prior=self.create(name="Atrasado",amount="200",start_date=self.day,end_date=self.day)
        # For a future selected month this remains an outstanding older due if today's due has not yet expired.
        skipped=self.create(name="Omitido",amount="300",start_date=due)
        self.ok(self.a.post(f"/api/recurring/{skipped}/occurrence/action",json={"action":"skip","due_date":due}))
        self.item("budget","Despensa","800",m=nxt)
        self.item("saving","Reserva","200",m=nxt)
        self.ok(self.a.put("/api/pair/policy",json={"month":nxt,"action":"prior_funds","prior_funds":"250"}))
        d=self.pair(m=nxt)
        self.assertEqual(d["plan"]["recurring_total"],100000)
        self.assertEqual(d["plan"]["prepaid"],100000)
        self.assertEqual(d["plan"]["gross"],200000)
        self.assertEqual(d["plan"]["funding"],75000)
        self.assertEqual(d["plan"]["halves"],[25000,50000])
        self.assertEqual(d["total"],0)
        # Excess planned carryover is capped, never creates negative targets.
        self.ok(self.a.put("/api/pair/policy",json={"month":nxt,"action":"prior_funds","prior_funds":"5000"}))
        d=self.pair(m=nxt)
        self.assertEqual(d["plan"]["funding"],0)
        self.assertEqual(d["plan"]["prior_applied"],100000)

    def test_snapshot_salary_history_and_copy_edit_delete(self):
        id=self.item("budget","Despensa","1000")
        self.assertTrue(self.pair()["policy_fixed"])
        self.ok(self.a.put("/api/salary",json={"salary":"15000"}))
        d=self.pair()
        self.assertEqual([u["salary"] for u in d["users"]],[2500000,1500000])
        self.assertEqual(d["users"][0]["current_salary"],1500000)
        self.assertEqual([u["planned_target"] for u in d["users"]],[62500,37500])
        self.ok(self.b.put("/api/pair/items/"+str(id),json={"month":self.month,"kind":"budget","name":"Despensa mensual","amount":"1200"}))
        nxt=app.shift_month(self.month,1)
        self.ok(self.a.put("/api/pair/policy",json={"month":self.month,"action":"prior_funds","prior_funds":"100"}))
        self.ok(self.a.post("/api/pair/copy",json={"month":nxt}))
        d=self.pair(m=nxt)
        self.assertEqual(d["plan"]["budget_total"],120000)
        self.assertEqual(d["plan"]["prior_funds"],0)
        self.assertEqual([u["salary"] for u in d["users"]],[1500000,1500000])
        self.assertEqual(self.a.post("/api/pair/copy",json={"month":nxt}).status_code,409)
        self.ok(self.a.put("/api/pair/policy",json={"month":self.month,"action":"salaries"}))
        self.assertEqual([u["salary"] for u in self.pair()["users"]],[1500000,1500000])
        self.assertEqual(self.a.delete(f"/api/pair/items/{id}",params={"month":nxt}).status_code,404)
        self.ok(self.b.delete(f"/api/pair/items/{id}",params={"month":self.month}))
        self.assertEqual(self.pair()["plan"]["budget_total"],0)
        self.assertEqual(self.pair(m=nxt)["plan"]["budget_total"],120000)

    def test_rounding_zero_salary_future_and_permissions(self):
        self.assertEqual(self.anon.get("/api/pair",params={"month":self.month}).status_code,401)
        payload={"month":self.month,"kind":"budget","name":"Otro","amount":"0.01"}
        self.assertEqual(self.a.post("/api/pair/items",json=payload,headers={"X-CSRF-Token":"bad"}).status_code,403)
        self.item("budget","Otro","0.01");self.item("saving","Meta 1","0.01");self.item("saving","Meta 2","0.01")
        self.assertEqual(self.a.post("/api/pair/items",json=payload|{"name":"OTRO"}).status_code,409)
        d=self.pair()
        self.assertEqual(d["plan"]["funding"],3)
        self.assertEqual(sum(u["planned_target"] for u in d["users"]),3)
        for u in d["users"]:self.assertEqual(sum(h["target"] for h in u["halves"]),u["planned_target"])
        self.assertEqual(sum(sum(s["shares"]) for s in d["plan"]["savings"]),2)
        self.ok(self.a.put("/api/salary",json={"salary":"0"}));self.ok(self.b.put("/api/salary",json={"salary":"0"}))
        self.ok(self.a.put("/api/pair/policy",json={"month":self.month,"action":"salaries"}))
        d=self.pair()
        self.assertEqual([u["planned_target"] for u in d["users"]],[None,None])
        self.assertEqual([u["pending"] for u in d["users"]],[None,None])
        nxt=app.shift_month(self.month,1)
        self.transfer(self.a,self.aa,self.j,"100",dt=nxt+"-01")
        self.assertEqual(self.pair(m=nxt)["total"],0)
        self.assertEqual(self.a.get("/api/pair",params={"month":"0000-01"}).status_code,400)

class MigrationV022Tests(unittest.TestCase):
    def test_preserve_v022_records(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB;app.DATA=Path(d);app.DB=app.DATA/"hogar.sqlite3"
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name("schema_v022_test.sql").read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha','hash',2350000)")
                    c.execute("INSERT INTO users VALUES(2,'B','beta','hash',1650000)")
                    c.execute("INSERT INTO accounts VALUES(1,NULL,'Común','debito',100000,'2026-01-01','shared')")
                    c.execute("INSERT INTO account_adjustments(account_id,actor,date,delta,prior_balance,target_balance,reason) VALUES(1,1,'2026-01-02',-1000,100000,99000,'Prueba')")
                    c.execute("INSERT INTO transactions(id,created_by,date,kind,account_id,amount,category,description,scope) VALUES(1,1,'2026-01-03','expense',1,5000,'Vivienda','Renta','shared')")
                    c.execute("INSERT INTO recurring VALUES(1,1,'Renta',5000,0,'monthly','2026-01-03',NULL,'Vivienda','shared',1,3)")
                    c.execute("INSERT INTO recurring_payments VALUES(1,'2026-01-03',1)")
                    snap=json.dumps({"name":"Renta","amount":5000,"category":"Vivienda","account_id":1,"variable":0,"frequency":"monthly","reminder_days":3})
                    c.execute("INSERT INTO recurring_paid_snapshot VALUES(1,1,'2026-01-03','2026-01-03',?)",(snap,))
                    tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    original={t:c.execute("SELECT * FROM "+t).fetchall() for t in tables}
                app.initialize()
                with app.conn() as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],6)
                    self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                    for t in tables:self.assertEqual([tuple(r) for r in c.execute("SELECT * FROM "+t)],original[t])
                    self.assertEqual(app.account_balance(c,1)["balance"],94000)
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM pair_months").fetchone()[0],0)
                backups=list((app.DATA/"respaldos").glob("antes-v04-*.sqlite3"));self.assertEqual(len(backups),1)
                with sqlite3.connect(backups[0]) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],4)
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                app.initialize()
                self.assertEqual(len(list((app.DATA/"respaldos").glob("antes-v04-*.sqlite3"))),1)
            finally:app.DATA,app.DB=old

if __name__=="__main__":unittest.main()
