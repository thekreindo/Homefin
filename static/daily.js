/* Daily workflow. Visual identity is Homefin, not a reproduction of a third-party UI. */
let dailyCache=null,debitDraft=null;
const dailyKind={income:"Ingreso previsto",bill:"Recurrente",card:"Tarjeta",installment:"Mensualidad estimada",recorded:"Registrado"};
const dailyLabel=d=>new Date(d+"T12:00:00").toLocaleDateString("es-MX",{weekday:"short",day:"numeric",month:"short"});
const dailyBtn=(label,action,id=0,primary=false)=>'<button class="'+(primary?"primary":"")+'" data-daily="'+action+'" data-id="'+id+'">'+esc(label)+'</button>';
function dailyEvent(e){return '<div class="day-event"><div class="event-mark '+(e.amount>0?"incoming":"outgoing")+'">'+(e.amount>0?"+":"−")+'</div><div class="grow"><strong>'+esc(e.name)+'</strong><small>'+esc(dailyLabel(e.date))+' · '+esc(dailyKind[e.kind])+'</small></div><strong class="event-amount '+(e.amount<0?"negative":"")+'">'+(e.amount>0?"+":"−")+mx(Math.abs(e.amount))+'</strong></div>'}
function dailyForecastPanel(d){
  let q=d.next_income?dailyLabel(d.next_income):"30 días";
  const future=d.daily.filter(x=>x.date<=d.horizon);
  let max=Math.max(1,d.cash,...future.map(x=>x.balance)),min=Math.min(0,d.cash,...future.map(x=>x.low)),range=Math.max(1,max-min);
  // Native CSS bars for a cash runway; date and value are available in text below/accessibility label.
  const graph='<div class="runway" role="img" aria-label="Saldo proyectado diario, desde '+mx(d.cash)+' hasta '+mx(future.at(-1)?.balance??d.cash)+'">'+future.map(x=>'<span class="runway-day '+(x.balance<0?"negative-bar":"")+'" style="height:'+Math.max(3,Math.min(100,100*(x.balance-min)/range))+'%" title="'+esc(x.date+' · '+mx(x.balance))+'"></span>').join("")+'</div>';
  return '<section class="card daily-hero"><div class="daily-eyebrow"><span>Disponible estimado</span><span class="daily-pill">'+(d.next_income?"Hasta "+esc(q):"Próximos 30 días")+'</span></div><div class="daily-amount">'+mx(d.available)+'</div><p class="daily-caption">'+(d.shortfall>0?"Faltante proyectado "+mx(d.shortfall):"Después de cubrir los compromisos conocidos")+'</p>'+graph+'<div class="runway-labels"><span>Hoy</span><span>'+esc(q)+'</span></div><div class="daily-hero-bottom"><div><small>Saldo líquido hoy</small><strong>'+mx(d.cash)+'</strong></div><div><small>Pagos antes del ingreso</small><strong>'+mx(d.pending_before)+'</strong></div></div></section>';
}
function dailyDashboard(d,summary){
    dailyCache=d;
    const upcoming=d.events.filter(x=>x.amount<0).slice(0,5);
    const incomes=d.incomes.filter(x=>!x.archived&&(!x.end_date||x.end_date>=d.today));
    return '<div class="daily-actions">'+dailyBtn("+ Gasto","expense",0,true)+dailyBtn("+ Ingreso","income")+dailyBtn("Transferir","transfer")+'</div>'+
    '<div class="daily-layout">'+dailyForecastPanel(d)+'<section class="card next-panel">'+head("Próximos pagos",go("calendario","Calendario"))+(upcoming.length?upcoming.map(dailyEvent).join(""):'<div class="empty-card">No hay pagos proyectados.</div>')+'</section></div>'+
    '<div class="daily-note">'+(d.accounts===0?'Crea una cuenta para empezar. ':!d.next_income?'Configura tu siguiente ingreso para calcular tu quincena. ':'Los cálculos distinguen dinero registrado y proyecciones. ')+'No incluye gastos futuros sin registrar, ahorro reservado ni presupuesto variable. '+dailyBtn("Ingresos programados","rules")+'</div>'+
    '<div class="grid"><section class="card span6"><div class="cardhead"><h3>Este mes</h3>'+go("movimientos","Ver movimientos")+'</div><div class="daily-two"><div><small>Ingresos registrados</small><strong>'+mx(summary.income)+'</strong></div><div><small>Gastos registrados</small><strong>'+mx(summary.expense)+'</strong></div></div>'+categories(summary.categories,summary.expense)+'</section>'+
      '<section class="card span6">'+head("Mis cuentas",go("cuentas","Administrar"))+(summary.accounts.length?summary.accounts.filter(a=>!a.archived).map(a=>'<div class="day-event"><div class="grow"><strong>'+esc(a.name)+'</strong><small>'+esc(kindLabel[a.kind])+'</small></div><strong>'+mx(a.kind==="credito"?Math.max(0,-a.balance):a.balance)+'</strong></div>').join(""):'<p class="empty-card">Agrega tus cuentas.</p>')+'<div class="daily-links">'+go("tarjetas","Tarjetas y deuda")+go("pareja","Plan en pareja")+'</div></section>'+
      '<section class="card span12">'+head("Últimos movimientos",go("movimientos","Ver todos"))+(summary.recent.length?summary.recent.map(r=>'<div class="day-event"><div class="event-mark '+(r.kind==="income"?"incoming":"outgoing")+'">'+(r.kind==="transfer"?"↔":r.kind==="income"?"+":"−")+'</div><div class="grow"><strong>'+esc(r.description||r.category)+'</strong><small>'+esc(r.date)+' · '+esc(r.account)+' · '+esc(r.category)+'</small></div><strong>'+mx(r.amount)+'</strong>'+(r.created_by===currentUser.id?'<button data-edit-movement="'+r.id+'">Editar</button>':"")+'</div>').join(""):'<p class="empty-card">Aún no hay movimientos en este periodo.</p>')+'</section></div>';
}
function dailyCalendar(d){
    dailyCache=d;
    const selected=d.daily.filter(x=>x.date.startsWith(month));
    return '<section class="card daily-calendar-summary">'+head("Saldo proyectado por día",dailyBtn("Ingresos programados","rules"))+
    (selected.length?'<div class="daily-calendar-cards">'+selected.map(x=>'<div class="daily-calendar-item '+(x.low<0?"cash-risk":"")+'"><div><small>'+esc(dailyLabel(x.date))+'</small><strong>'+mx(x.balance)+'</strong></div>'+(x.events.length?x.events.map(e=>'<small class="'+(e.amount<0?"negative":"")+'">'+esc(e.name)+' · '+(e.amount>0?"+":"−")+mx(Math.abs(e.amount))+'</small>').join(""):'<small>Sin movimientos previstos</small>')+'</div>').join("")+'</div>':'<p class="empty-card">Solo se proyecta desde hoy y hasta los próximos 62 días. Los pagos del mes histórico se consultan abajo.</p>')+
    '<p class="definition">Saldo agregado de cuentas líquidas del ámbito; no incluye presupuesto variable, compras futuras no registradas ni apartados. Las fechas de tarjeta y los ingresos son previsiones hasta confirmar el movimiento real.</p></section>';
}
function bindDaily(){el("screen").querySelectorAll("[data-daily]").forEach(b=>b.onclick=()=>dailyAction(b.dataset.daily,Number(b.dataset.id)))}
function dailyAction(action,id){
  if(["expense","income","transfer"].includes(action)){newMovement(action);return}
  if(action==="rules"){incomeList();return}
}
async function incomeList(){
    try{
        const list=await api("/api/daily/incomes?scope="+scope);
        const freq={weekly:"Semanal",fortnightly:"Cada 14 días",semimonthly:"15 y fin de mes",monthly:"Mensual"};
        modal('<h2>Ingresos programados</h2><p class="definition">Configura la fecha y el importe de tu nómina u otro ingreso esperado. No se crean depósitos ni se modifican saldos automáticamente.</p>'+
            list.map(r=>'<div class="day-event"><div class="grow"><strong>'+esc(r.name)+'</strong><small>'+esc(freq[r.frequency])+' · '+esc(r.account_name)+' · '+mx(r.amount)+(r.end_date?' · hasta '+esc(r.end_date):"")+'</small></div>'+(r.created_by===currentUser.id?'<button data-edit-income="'+r.id+'">Editar</button><button data-delete-income="'+r.id+'">Quitar</button>':"")+'</div>').join("")+'<button id="newIncome" class="primary">+ Programar ingreso</button>');
        el("newIncome").onclick=()=>incomeEdit(null);
        el("modalContent").querySelectorAll("[data-edit-income]").forEach(b=>b.onclick=()=>incomeEdit(list.find(r=>r.id===Number(b.dataset.editIncome))));
        el("modalContent").querySelectorAll("[data-delete-income]").forEach(b=>b.onclick=()=>{const r=list.find(x=>x.id===Number(b.dataset.deleteIncome));el("modal").close();modal('<h2>Quitar '+esc(r.name)+'</h2><p>No elimina tus ingresos reales, solo las previsiones.</p>',async()=>{await api("/api/daily/incomes/"+r.id,{method:"DELETE"});await render()})});
    }catch(e){showError(e.message)}
}
function incomeEdit(r){
    const opts=accountCache.filter(a=>a.scope===scope&&!a.archived&&a.kind!=="credito").map(a=>[a.id,a.name]);
    if(!opts.length){showError("Crea una cuenta líquida del ámbito primero.");return}
    el("modal").close();
    modal('<h2>'+(r?"Editar":"Programar")+' ingreso</h2><form id="incomeRuleForm">'+field("name","Concepto","text",r?.name||"Nómina","required maxlength=70")+select("account_id","Cuenta que recibe",opts,r?.account_id)+field("amount","Importe por depósito (MXN)","number",r?cm(r.amount):"","required min=.01 step=.01")+select("frequency","Frecuencia",[["semimonthly","Día 15 y último día del mes"],["fortnightly","Cada 14 días"],["weekly","Semanal"],["monthly","Mensual"]],r?.frequency||"semimonthly")+field("start_date","Fecha inicial","date",r?.start_date||today(),"required")+field("end_date","Fecha final opcional","date",r?.end_date||"")+'</form><p class="definition">El ingreso de hoy y los vencidos no se proyectan como dinero nuevo: regístralos cuando lleguen.</p>',async()=>{await api("/api/daily/incomes"+(r?"/"+r.id:""),{method:r?"PUT":"POST",body:formObj("incomeRuleForm")});await render()});
}
function debitHub(){
    return '<section class="card import-intro"><div class="cardhead"><h3>Importar estados de cuenta</h3></div><div class="import-choices"><button id="debitPdfAction"><strong>BBVA · Débito</strong><small>PDF, conciliación y revisión de cargos</small></button><button data-go="tarjetas"><strong>Tarjetas de crédito</strong><small>PDF, corte, mensualidades y pagos</small></button></div><p class="definition">Tus archivos se leen localmente. Los cargos sin identificar, transferencias, retiros y abonos de tarjeta requieren revisión.</p></section>';
}
async function fileBase64(f){if(!f||f.size>10000000)throw Error("Selecciona un PDF de hasta 10 MB.");const bytes=new Uint8Array(await f.arrayBuffer());let binary="";for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));return btoa(binary)}
function debitPdfStart(){
    const opts=accountCache.filter(a=>a.kind==="debito"&&!a.archived).map(a=>[a.id,scopeLabel[a.scope]+" · "+a.name]);
    if(!opts.length){modal('<h2>Primero crea una cuenta de débito</h2><p>Tu saldo inicial debe corresponder al saldo anterior al primer estado que importarás.</p>');return}
    modal('<h2>Importar PDF de BBVA débito</h2><form id="debitStartForm">'+select("account_id","Cuenta",opts)+'<div class="field"><label>Estado de cuenta PDF</label><input id="debitFile" type="file" accept=".pdf,application/pdf"></div></form><p class="definition">Se reconocerán los cargos y abonos y se comprobarán contra los totales del banco. La vista de revisión no modifica los saldos.</p><button class="primary" id="readDebitPdf">Leer y conciliar</button>');
    el("readDebitPdf").onclick=async()=>{try{
        el("readDebitPdf").disabled=true;const payload={account_id:formObj("debitStartForm").account_id,pdf:await fileBase64(el("debitFile").files[0])};
        const parsed=await api("/api/daily/debit/preview",{method:"POST",body:payload});debitDraft={payload,parsed};el("modal").close();debitReview();
    }catch(e){showError(e.message);if(el("readDebitPdf"))el("readDebitPdf").disabled=false}};
}
function debitReview(){
    let {payload,parsed}=debitDraft;
    const aid=Number(payload.account_id),a=accountCache.find(x=>x.id===aid),other=accountCache.filter(x=>x.id!==aid&&!x.archived);
    const available=parsed.rows.filter(r=>!r.imported&&r.covered);
    const rows=parsed.rows.map(r=>{
        const choices=[["skip","Dejar pendiente"],[r.direction,r.direction==="expense"?"Gasto":"Ingreso"],["transfer","Transferencia / pago tarjeta"],...(r.matches.length?[["link","Vincular existente"]]:[])];
        let initial=r.matches.length?"skip":r.suggestion===r.direction?r.direction:"skip";
        if(r.imported||!r.covered)return '<div class="debit-row"><div><strong>'+esc(r.description)+'</strong><small>'+esc(r.date)+' · '+mx(r.amount)+'</small></div><span>'+ (r.imported?"Ya importado":"Fuera de cobertura")+'</span></div>';
        return '<div class="debit-row" data-debit-index="'+r.index+'"><div><strong>'+esc(r.description)+'</strong><small>'+esc(r.date)+' · '+(r.direction==="income"?"+":"−")+mx(r.amount)+' · Pág. '+r.page+'</small></div><div>'+select("mode"+r.index,"Clasificación",choices,initial)+select("category"+r.index,"Categoría",["Otros","Sueldo","Alimentación","Vivienda","Servicios","Transporte","Salud","Entretenimiento","Suscripciones","Educación","Reembolso"].map(x=>[x,x]),r.category)+
          (a.scope==="personal"?select("scope"+r.index,"Ámbito",Object.entries(scopeLabel),"personal"):"")+
          '<div class="debit-transfer">'+select("other"+r.index,"Otra cuenta",[['',"Selecciona"],...other.map(x=>[x.id,x.name])])+'</div>'+
          (r.matches.length?'<div class="debit-link">'+select("link"+r.index,"Movimiento existente",[['',"Selecciona"],...r.matches.map(x=>[x.id,x.date+" · "+(x.description||x.category)+" · "+mx(x.amount)])])+'</div><label class="checkrow"><input type="checkbox" id="duplicate'+r.index+'">Confirmo que es otro movimiento distinto</label>':"")+'</div></div>';
    }).join("");
    modal('<h2>Revisar '+esc(parsed.account)+'</h2><p>'+esc(parsed.start_date)+' — '+esc(parsed.cut_date)+' · '+parsed.rows.length+' filas</p><div class="debit-summary"><div><small>Saldo anterior</small><strong>'+mx(parsed.opening)+'</strong></div><div><small>Cargos</small><strong>'+mx(parsed.extracted_debits)+'</strong></div><div><small>Abonos</small><strong>'+mx(parsed.extracted_credits)+'</strong></div><div><small>Saldo final</small><strong>'+mx(parsed.closing)+'</strong></div></div><p class="'+(parsed.reconciled?"tag":"notice")+'">'+(parsed.reconciled?"Totales conciliados con el PDF":"El PDF no reconcilia: no se puede guardar")+'</p><p class="definition">Revisa las filas propuestas y deja pendientes las que no reconozcas. Vincular no duplica movimientos. Un pago de tarjeta se registra como transferencia a la tarjeta.</p><div class="debit-review">'+rows+'</div>',parsed.reconciled?async()=>{
        const choices=available.map(r=>({index:r.index,mode:el("mode"+r.index).value,category:el("category"+r.index).value,scope:el("scope"+r.index)?.value||a.scope,other_account:el("other"+r.index)?.value,transaction_id:Number(el("link"+r.index)?.value||0),allow_duplicate:!!el("duplicate"+r.index)?.checked})).filter(x=>x.mode!=="skip");
        if(!choices.length)throw Error("Selecciona al menos un movimiento verificado.");const r=await api("/api/daily/debit/commit",{method:"POST",body:{...payload,choices}});debitDraft=null;await render();el("error").textContent="Importados: "+r.imported+" · Vinculados: "+r.linked+" · Pendientes: "+r.remaining+". Puedes volver a subir el PDF para continuar.";
    }:null);
    for(const r of available){const mode=el("mode"+r.index);const set=()=>{const wrapper=mode.closest("[data-debit-index]");wrapper.querySelector(".debit-transfer")?.classList.toggle("hidden",mode.value!=="transfer");wrapper.querySelector(".debit-link")?.classList.toggle("hidden",mode.value!=="link")};mode.onchange=set;set()}
}
