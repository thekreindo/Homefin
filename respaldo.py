from pathlib import Path
import os,sqlite3
from datetime import datetime
root=Path(__file__).resolve().parent
data=Path(os.environ.get("HOGAR_DATA",root/"data"))
db=data/"hogar.sqlite3"
if not db.is_file():raise SystemExit("Aún no existe base de datos.")
dest=data/"respaldos"/("hogar-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".sqlite3")
dest.parent.mkdir(parents=True,exist_ok=True)
with sqlite3.connect(db) as a,sqlite3.connect(dest) as b:
    a.backup(b)
    if b.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise SystemExit("Copia no verificada.")
print("Respaldo verificado:",dest)
