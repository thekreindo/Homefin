"""Migration and HTTP regression tests. Never writes to the user's database."""
import os,tempfile,sqlite3,unittest,json
from pathlib import Path
from datetime import date,timedelta
from concurrent.futures import ThreadPoolExecutor
_module_tmp=tempfile.TemporaryDirectory()
if "app" not in __import__("sys").modules:os.environ["HOGAR_DATA"]=_module_tmp.name
import app
from fastapi.testclient import TestClient
BASE="http://127.0.0.1:8765"

class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=(app.DATA,app.DB)
        app.DATA=Path(self.tmp.name);app.DB=app.DATA/"hogar.sqlite3"
        app.initialize()
        self.a,self.b,self.anon=[TestClient(app.APP,base_url=BASE,headers={"Origin":BASE}) for _ in range(3)]
        users=[{"name":"A","username":"person_a","password":"test-password-a","salary":"25000"},{"name":"B","username":"person_b","password":"test-password-b","salary":"15000"}]
        self.assertEqual(self.a.post("/api/setup",json={"users":users}).status_code,200)
        for c,u in zip((self.a,self.b),users):
            self.assertEqual(c.post("/api/login",json=u).status_code,200)
            c.headers["X-CSRF-Token"]=c.get("/api/me").json()["csrf"]
        self.day=date.today().isoformat();self.month=self.day[:7]
        def account(client,name,scope):
            return self.ok(client.post("/api/accounts",json={"name":name,"kind":"debito","scope":scope,"opening":"10000","opening_date":"2020-01-01"}))["id"]
        self.aa=account(self.a,"Privada A","personal");self.bb=account(self.b,"Privada B","personal");self.j=account(self.a,"Común","shared")
    def tearDown(self):
        for c in (self.a,self.b,self.anon):c.close()
        app.DATA,app.DB=self.old
        self.tmp.cleanup()
    def ok(self,r):
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def rule(self,**kw):
        return {"name":"Renta","amount":"8500","variable":False,"frequency":"monthly","start_date":self.day,"category":"Vivienda","scope":"shared","account_id":self.j,"reminder_days":3}|kw
    def create(self,**kw):
        return self.ok(self.a.post("/api/recurring",json=self.rule(**kw)))["id"]
    def plan(self,client,scope="shared",month=None):
        return self.ok(client.get("/api/recurring",params={"scope":scope,"month":month or self.month}))
    def pay(self,client,id,**kw):
        return client.post(f"/api/recurring/{id}/confirm",json={"due_date":self.day,"payment_date":self.day,"account_id":self.j,"amount":"8500"}|kw)
    def balance(self,client,acct):
        return next(x["balance"] for x in self.ok(client.get("/api/accounts")) if x["id"]==acct)
    def test_calendar_and_confirmation(self):
        id=self.create();before=self.balance(self.a,self.j)
        self.assertEqual(self.a.post("/api/recurring",json=self.rule()).status_code,409)
        item=self.plan(self.a)["items"][0]
        self.assertEqual(item["status"],"due")
        self.assertEqual(self.balance(self.a,self.j),before)
        self.assertEqual(self.ok(self.a.get("/api/summary",params={"scope":"shared","month":self.month}))["planning"]["pending"],850000)
        self.assertEqual(self.pay(self.a,id,amount="450",payment_date=(date.today()+timedelta(days=1)).isoformat()).status_code,400)
        self.assertEqual(self.pay(self.a,id,due_date=(date.today()+timedelta(days=1)).isoformat()).status_code,404)
        # A concurrent retry from the other profile must not double debit.
        with ThreadPoolExecutor(2) as pool:
            futures=[pool.submit(self.pay,c,id) for c in (self.a,self.b)]
            results=[f.result() for f in futures]
        self.assertEqual(sorted(r.status_code for r in results),[200,409])
        winner=self.a if results[0].status_code==200 else self.b
        tx=next(r.json()["id"] for r in results if r.status_code==200)
        self.assertEqual(self.balance(self.a,self.j),before-850000)
        self.assertEqual(self.plan(self.b)["items"][0]["status"],"paid")
        self.assertEqual(self.pay(self.a,id).status_code,409)
        # A CSV description differing from the recorded recurring charge still warns.
        csv={"account_id":self.j,"scope":"shared","csv":f"date,kind,amount,description,category\n{self.day},expense,8500,RENT BANK,Vivienda"}
        self.assertTrue(self.ok(self.a.post("/api/import/preview",json=csv))[0]["duplicate"])
        self.assertEqual(self.ok(self.a.post("/api/import/commit",json=csv|{"selected":[0]}))["imported"],0)
        self.assertEqual(self.ok(winner.delete(f"/api/movements/{tx}")),{"ok":True})
        self.assertEqual(self.plan(self.a)["items"][0]["status"],"due")
        self.assertEqual(self.balance(self.a,self.j),before)
    def test_link_and_privacy(self):
        private=self.create(name="SECRETO",scope="personal",account_id=self.aa,amount="99")
        shared=self.create(name="Luz",account_id=self.aa,variable=True,amount="400")
        self.assertNotIn("SECRETO",str(self.plan(self.b,"personal")))
        self.assertNotIn("SECRETO",str(self.plan(self.b)))
        r=self.plan(self.b)["rules"][0]
        self.assertIsNone(r["account_id"]);self.assertNotIn("Privada A",str(r))
        self.assertEqual(self.pay(self.b,private,account_id=self.bb).status_code,404)
        self.assertEqual(self.pay(self.b,shared,account_id=self.aa).status_code,404)
        self.assertEqual(self.b.post(f"/api/recurring/{shared}/stop",json={"from_date":self.day}).status_code,403)
        self.assertEqual(self.anon.get("/api/recurring").status_code,401)
        self.assertEqual(self.a.post("/api/recurring",json=self.rule(),headers={"X-CSRF-Token":"bad"}).status_code,403)
        # Import variable amount before linking; never create a second expense.
        csv={"account_id":self.bb,"scope":"shared","csv":f"date,kind,amount,description,category\n{self.day},expense,438.75,CFE,Servicios"}
        self.assertEqual(self.ok(self.b.post("/api/import/commit",json=csv|{"selected":[0]}))["imported"],1)
        before=self.balance(self.b,self.bb)
        cands=self.ok(self.b.get(f"/api/recurring/{shared}/candidates",params={"due_date":self.day,"payment_date":self.day,"account_id":self.bb}))
        tx=cands[0]["id"]
        self.assertEqual(self.pay(self.b,shared,account_id=self.bb,amount="438.75").status_code,409)
        self.ok(self.pay(self.b,shared,account_id=self.bb,amount="438.75",transaction_id=tx))
        self.assertEqual(self.balance(self.b,self.bb),before)
        item=self.plan(self.a)["items"][0]
        self.assertEqual(item["paid_amount"],43875);self.assertNotIn("Privada B",str(item))
        second=self.create(name="Otro servicio",amount="438.75")
        self.assertEqual(self.pay(self.b,second,account_id=self.bb,amount="438.75",transaction_id=tx).status_code,409)
        pair=self.ok(self.a.get("/api/pair",params={"month":self.month}))
        self.assertEqual(pair["total"],43875)
        self.assertEqual(sum(x["target"] for x in pair["users"]),43875)
    def test_stop_and_overdue(self):
        prev=date.today().replace(day=1)-timedelta(days=1)
        id=self.create(start_date=prev.isoformat(),frequency="monthly",amount="100")
        self.assertEqual(self.plan(self.a)["overdue"][0]["due_date"],prev.isoformat())
        self.ok(self.a.post(f"/api/recurring/{id}/stop",json={"from_date":self.day}))
        self.assertTrue(all(x["due_date"]<self.day for x in self.plan(self.a)["items"]))
        self.assertEqual(self.plan(self.a)["overdue"][0]["due_date"],prev.isoformat())
        self.assertEqual(self.a.post("/api/recurring",json=self.rule(scope="personal")).status_code,400)
    def test_date_anchors(self):
        def dates(freq,start,last):
            return [x.isoformat() for x in app.due_dates(dict(start_date=start,end_date=None,frequency=freq),date.fromisoformat(start),date.fromisoformat(last))]
        self.assertEqual(dates("monthly","2024-01-31","2024-04-30"),["2024-01-31","2024-02-29","2024-03-31","2024-04-30"])
        self.assertEqual(dates("bimonthly","2025-12-31","2026-04-30"),["2025-12-31","2026-02-28","2026-04-30"])
        self.assertEqual(dates("fortnightly","2026-01-01","2026-01-31"),["2026-01-01","2026-01-15","2026-01-29"])
        self.assertEqual(dates("yearly","2024-02-29","2025-03-01"),["2024-02-29","2025-02-28"])

class MigrationTests(unittest.TestCase):
    def test_v01_migration_preserves_data(self):
        with tempfile.TemporaryDirectory() as d:
            old=app.DATA,app.DB
            app.DATA=Path(d);app.DB=app.DATA/"hogar.sqlite3"
            try:
                with sqlite3.connect(app.DB) as c:
                    c.executescript(Path(__file__).with_name("schema_v01_test.sql").read_text())
                    c.execute("INSERT INTO users VALUES(1,'A','alpha',?,2500000)",(app.hashpw("original-password"),))
                    c.execute("INSERT INTO users VALUES(2,'B','beta',?,1500000)",(app.hashpw("original-password-b"),))
                    c.execute("INSERT INTO accounts VALUES(1,1,'Privada','debito',10000,'2026-01-01','personal')")
                    c.execute("INSERT INTO transactions(id,created_by,date,kind,account_id,amount,category,description,scope) VALUES(1,1,'2026-01-02','expense',1,500,'Otros','Antes','personal')")
                    c.execute("INSERT INTO preferences VALUES(1,?)",(json.dumps({"format":"hogar.palette.v1","name":"Bosque"}),))
                    c.execute("INSERT INTO audit(actor,event,ref_id) VALUES(1,'create_transaction',1)")
                    c.execute("INSERT INTO sessions VALUES('token',1,'csrf',9999999999)")
                    tables=["users","accounts","transactions","preferences","audit","sessions"]
                    original={t:c.execute("SELECT * FROM "+t).fetchall() for t in tables}
                app.initialize()
                with sqlite3.connect(app.DB) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],3)
                    self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                backups=list((app.DATA/"respaldos").glob("antes-v021-*.sqlite3"));self.assertEqual(len(backups),1)
                with sqlite3.connect(backups[0]) as c:
                    self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0],0)
                    for t in tables:self.assertEqual(c.execute("SELECT * FROM "+t).fetchall(),original[t])
                app.initialize()
                self.assertEqual(len(list((app.DATA/"respaldos").glob("antes-v021-*.sqlite3"))),1)
            finally:app.DATA,app.DB=old
if __name__=="__main__":unittest.main()
