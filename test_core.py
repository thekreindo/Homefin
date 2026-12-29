"""HTTP integration tests; writes only to a temporary SQLite database."""
import os,tempfile,unittest
tmp=tempfile.TemporaryDirectory()
os.environ["HOGAR_DATA"]=tmp.name
from fastapi.testclient import TestClient
from app import APP
BASE="http://127.0.0.1:8765"
class TestCore(unittest.TestCase):
    def test_household_flow(self):
        def client():return TestClient(APP,base_url=BASE,headers={"Origin":BASE})
        a,b,anon=client(),client(),client()
        self.assertEqual(anon.get("/api/accounts").status_code,401)
        users=[{"name":"Daniel Demo","username":"daniel","password":"demonstration-123","salary":"25000"},{"name":"Pareja Demo","username":"pareja","password":"demonstration-456","salary":"15000"}]
        self.assertEqual(a.post("/api/setup",json={"users":users}).status_code,200)
        self.assertEqual(a.post("/api/setup",json={"users":users}).status_code,409)
        for c,u in zip((a,b),users):
            self.assertEqual(c.post("/api/login",json=u).status_code,200)
            c.headers["X-CSRF-Token"]=c.get("/api/me").json()["csrf"]
        def account(c,name,scope,opening):
            r=c.post("/api/accounts",json={"name":name,"kind":"debito","scope":scope,"opening":opening,"opening_date":"2026-12-01"})
            self.assertEqual(r.status_code,200,r.text);return r.json()["id"]
        aa=account(a,"Cuenta privada A","personal","25000");bb=account(b,"Cuenta privada B","personal","15000");joint=account(a,"Revolut","shared","0")
        self.assertEqual({x["id"] for x in a.get("/api/accounts").json()},{aa,joint})
        self.assertEqual({x["id"] for x in b.get("/api/accounts").json()},{bb,joint})
        def mov(c,kind,account,amount,scope,desc,target=None):
            d={"date":"2026-12-15","kind":kind,"account_id":account,"amount":amount,"scope":scope,"category":"Otros","description":desc,"target_id":target}
            return c.post("/api/movements",json=d)
        self.assertEqual(mov(b,"expense",aa,"10","personal","invasion").status_code,404)
        private=mov(a,"expense",aa,"100","personal","COMPRA PRIVADA A").json()["id"]
        self.assertEqual(mov(a,"transfer",aa,"11250","shared","aporte",joint).status_code,200)
        self.assertEqual(mov(b,"transfer",bb,"6750","shared","aporte",joint).status_code,200)
        self.assertEqual(mov(a,"expense",joint,"1000","shared","gasto hogar").status_code,200)
        self.assertEqual(mov(a,"expense",aa,"450","shared","gasto común personal").status_code,200)
        self.assertEqual(b.delete(f"/api/movements/{private}").status_code,404)
        data=b.get("/api/movements?scope=personal&month=2026-12").json()
        self.assertNotIn("COMPRA PRIVADA A",str(data))
        data=b.get("/api/movements?scope=shared&month=2026-12").json()
        self.assertNotIn("Cuenta privada A",str(data));self.assertIn("gasto común personal",str(data))
        summary=a.get("/api/summary?scope=shared&month=2026-12").json()
        self.assertEqual(summary["income"],0)
        self.assertEqual(summary["expense"],145000)
        self.assertEqual(summary["liquid"],1700000)
        pair=a.get("/api/pair?month=2026-12").json()
        self.assertEqual(pair["total"],1845000)
        self.assertEqual(sum(u["balance"] for u in pair["users"]),0)
        balances={r["id"]:r["balance"] for r in a.get("/api/accounts").json()}
        self.assertEqual(balances[aa],1320000)
        csv={"account_id":aa,"scope":"personal","csv":"date,kind,amount,description,category\n2026-12-16,expense,12.50,Prueba CSV,Otros\n2026-12-16,expense,12.50,Prueba CSV,Otros"}
        prev=a.post("/api/import/preview",json=csv).json();self.assertEqual([x["duplicate"] for x in prev],[False,True])
        res=a.post("/api/import/commit",json={**csv,"selected":[0,1]}).json();self.assertEqual(res,{"imported":1,"skipped":1})
        prev=a.post("/api/import/preview",json=csv).json();self.assertTrue(all(x["duplicate"] for x in prev))
        self.assertNotIn("COMPRA PRIVADA A",b.get("/api/export?scope=personal&month=2026-12").text)
        self.assertEqual(a.post("/api/accounts",json={},headers={"X-CSRF-Token":"bad"}).status_code,403)
        self.assertEqual(a.post("/api/accounts",json={},headers={"Origin":"http://bad.test"}).status_code,403)
        self.assertEqual(a.delete(f"/api/movements/{private}").status_code,200)
        r=a.get("/api/summary?scope=personal&month=2026-12").json()
        self.assertEqual(r["expense"],1250)
        self.assertEqual(a.post("/api/logout").status_code,200)
        self.assertEqual(a.get("/api/accounts").status_code,401)
if __name__=="__main__":unittest.main()
