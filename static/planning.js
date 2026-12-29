const frequencies={weekly:"Semanal",fortnightly:"Cada 14 días",monthly:"Mensual",bimonthly:"Bimestral",quarterly:"Trimestral",yearly:"Anual"};
const states={scheduled:"Programado",due:"Próximo",overdue:"Vencido",paid:"Pagado"};
let planCache=null;
function planningCard(d){
    const p=d.planning, committed=p.pending+p.overdue_previous;
    return card("span12",head("Compromisos recurrentes",go("calendario","Ver calendario"))+
        '<div class="planning-metrics"><div><small>Pendientes del mes</small><strong>'+mx(p.pending)+'</strong></div><div><small>Vencidos de meses anteriores</small><strong>'+mx(p.overdue_previous)+'</strong></div><div><small>Saldo actual menos estos compromisos</small><strong>'+mx(d.liquid-committed)+'</strong></div></div>'+
        '<p class="definition">'+p.count+' vencimientos pendientes · '+p.reminders+' próximos o vencidos. Comparación orientativa, no dinero libre: puede incluir gastos pagados desde otra cuenta y no contempla otras obligaciones. Los pendientes no modifican saldos.</p>');
}
function paymentButton(item){return item.status==="paid"?'':'<button class="primary" data-confirm-rule="'+item.id+'" data-due="'+item.due_date+'">Confirmar pago</button>'}
function stateTag(item){return '<span class="status-tag '+item.status+'">'+states[item.status]+'</span>'}
function itemRows(items){
    if(!items.length)return '<p class="empty-card">No hay vencimientos en este periodo.</p>';
    return '<div class="tablewrap"><table class="plan-table"><thead><tr><th>Vencimiento</th><th>Compromiso</th><th>Estado</th><th>Importe previsto</th><th>Pago real</th><th>Acción</th></tr></thead><tbody>'+
    items.map(i=>'<tr><td>'+esc(i.due_date)+'</td><td><strong>'+esc(i.name)+'</strong><small>'+esc(i.category)+' · '+esc(i.account_name)+'</small></td><td>'+stateTag(i)+'</td><td>'+mx(i.amount)+(i.variable?' <small>estimado</small>':'')+'</td><td>'+(i.status==="paid"?mx(i.paid_amount)+'<small>'+esc(i.paid_date)+' · '+esc(i.paid_account)+'</small>':'—')+'</td><td>'+paymentButton(i)+'</td></tr>').join('')+'</tbody></table></div>';
}
function calendarGrid(items){
    let d=new Date(month+"-01T12:00:00"),start=(d.getDay()+6)%7,total=new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
    let cells=Array(start).fill('<div class="calendar-cell blank" aria-hidden="true"></div>');
    for(let i=1;i<=total;i++){
        let day=month+"-"+String(i).padStart(2,"0"),events=items.filter(x=>x.due_date===day);
        cells.push('<div class="calendar-cell '+(day===today()?'current-day':'')+'"><span class="day-number">'+i+'</span>'+
            events.map(x=>'<div class="calendar-event '+x.status+'"><strong>'+esc(x.name)+'</strong><small>'+mx(x.status==="paid"?x.paid_amount:x.amount)+' · '+states[x.status]+'</small></div>').join('')+'</div>');
    }
    while(cells.length%7)cells.push('<div class="calendar-cell blank" aria-hidden="true"></div>');
    return '<div class="calendar-scroll"><div class="calendar-grid">'+["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"].map(x=>'<div class="calendar-weekday">'+x+'</div>').join('')+cells.join('')+'</div></div>';
}
function planningView(data,view){
    planCache=data;
    const pending=data.items.filter(i=>i.status!=="paid"),paid=data.items.filter(i=>i.status==="paid");
    const sum=(list,key)=>list.reduce((acc,x)=>acc+x[key],0);
    let header='<div class="dashboardbar"><span class="muted">'+scopeLabel[scope]+' · '+data.items.length+' vencimientos del mes</span>'+button("+ Nuevo recurrente","newRecurring",true)+'</div>';
    let metrics='<div class="grid">'+card("span4 metric",'<small>Pendiente del mes</small><strong>'+mx(sum(pending,"amount"))+'</strong><small>'+pending.length+' vencimientos</small>')+
        card("span4 metric",'<small>Pagado del mes (por vencimiento)</small><strong>'+mx(sum(paid,"paid_amount"))+'</strong><small>'+paid.length+' confirmados</small>')+
        card("span4 metric",'<small>Vencido de meses anteriores</small><strong>'+mx(sum(data.overdue,"amount"))+'</strong><small>'+data.overdue.length+' pendientes anteriores</small>')+'</div>';
    let rules=data.rules.map(r=>'<div class="listrow recurring-rule"><div class="grow"><strong>'+esc(r.name)+'</strong><small>'+frequencies[r.frequency]+' · '+esc(r.category)+' · '+esc(r.account_name)+'</small><small>Desde '+esc(r.start_date)+(r.end_date?' · Hasta '+esc(r.end_date):' · Sin fecha final')+' · Aviso '+r.reminder_days+' días antes</small></div><div><strong class="amount">'+mx(r.amount)+'</strong><small>'+ (r.variable?'Estimado':'Fijo')+'</small></div>'+
        (r.created_by===currentUser.id&&(!r.end_date||r.end_date>=today())?'<button data-stop-rule="'+r.id+'">Finalizar</button>':'')+'</div>').join('');
    return header+metrics+(view==="recurrentes"?card("span12 plan-section",head("Reglas recurrentes",go("calendario","Calendario"))+(rules||'<p class="empty-card">Agrega una renta, servicio o suscripción para comenzar.</p>')+'<p class="definition">Para cambiar un importe o frecuencia hacia adelante, finaliza la regla y crea una nueva desde la fecha elegida.</p>'):card("span12 plan-section",head("Vencimientos",go("recurrentes","Administrar reglas"))+calendarGrid(data.items)+'<p class="definition">El calendario usa la fecha de vencimiento; el movimiento usa la fecha real de pago. Próximo significa dentro del aviso configurado.</p>'))+
        card("span12 plan-section",head("Detalle del mes")+itemRows(data.items))+
        (data.overdue.length?card("span12 plan-section",head("Vencimientos pendientes de meses anteriores")+itemRows(data.overdue)):"");
}
function bindPlanning(){
    el("newRecurring").onclick=newRecurring;
    el("screen").querySelectorAll("[data-confirm-rule]").forEach(b=>b.onclick=()=>confirmRecurring(Number(b.dataset.confirmRule),b.dataset.due));
    el("screen").querySelectorAll("[data-stop-rule]").forEach(b=>b.onclick=()=>stopRecurring(Number(b.dataset.stopRule)));
}
function newRecurring(){
    if(!accountCache.length){modal("<h2>Primero crea una cuenta</h2><p>Agrega una cuenta desde Cuentas.</p>");return}
    modal('<h2>Nuevo gasto recurrente</h2><form id="recurringForm">'+field("name","Nombre","text","","required maxlength=80")+
        '<div class="formgrid">'+field("amount","Importe previsto (MXN)","number","","required min=0.01 step=0.01")+select("variable","Tipo de importe",[["false","Fijo"],["true","Variable / estimado"]])+
        select("frequency","Frecuencia",Object.entries(frequencies),"monthly")+field("start_date","Primer vencimiento","date",today(),"required min=2000-01-01 max=2100-12-31")+
        field("end_date","Último día de vigencia (opcional)","date","","min=2000-01-01 max=2100-12-31")+field("reminder_days","Aviso previo (días)","number","3","required min=0 max=30 step=1")+
        select("scope","Ámbito",Object.entries(scopeLabel),scope)+select("account_id","Cuenta habitual",accountOpts())+'</div>'+
        field("category","Categoría","text","Servicios","required maxlength=70")+'<p class="definition">Días 29–31 se ajustan al último día del mes cuando sea necesario. El aviso aparece dentro de Hogar Local. No se generan cargos automáticamente.</p></form>',
        async()=>{let f=formObj("recurringForm");f.variable=f.variable==="true";await api("/api/recurring",{method:"POST",body:f});scope=f.scope;month=f.start_date.slice(0,7);await render()});
}
function stopRecurring(id){
    const r=planCache.rules.find(x=>x.id===id);
    modal('<h2>Finalizar '+esc(r.name)+'</h2><p>Se cancelarán los vencimientos a partir del día elegido. Se conservan los anteriores y los movimientos registrados.</p><form id="stopForm">'+field("from_date","Dejar de programar desde","date",today(),"required min="+today())+'</form>',async()=>{await api("/api/recurring/"+id+"/stop",{method:"POST",body:formObj("stopForm")});await render()});
}
function confirmRecurring(id,due){
    const r=[...planCache.items,...planCache.overdue].find(x=>x.id===id&&x.due_date===due);
    if(!r)return;
    const available=accountCache.filter(a=>r.scope==="shared"||a.scope==="personal");
    if(!available.length){modal("<h2>Cuenta necesaria</h2><p>Agrega una cuenta autorizada para realizar el pago.</p>");return}
    modal('<h2>Confirmar '+esc(r.name)+'</h2><p class="muted">Vencimiento '+esc(due)+' · Previsto '+mx(r.amount)+'</p><form id="confirmForm">'+
        select("account_id","Cuenta que pagó",available.map(a=>[a.id,scopeLabel[a.scope]+" · "+a.name]),r.account_id??available[0].id)+
        field("payment_date","Fecha real de pago","date",due<today()?due:today(),"required max="+today())+
        field("amount","Importe real (MXN)","number",r.amount/100,"required min=0.01 step=0.01")+
        select("payment_mode","Cómo registrar el pago",[["new","Crear un movimiento nuevo"],["link","Vincular un gasto ya registrado"]])+
        '<div id="candidateArea" class="hidden"><div id="candidateList"></div><p class="definition">Elige el gasto importado o registrado en la cuenta, fecha y ámbito seleccionados. No se creará otro movimiento.</p></div>'+
        '<div id="newPayment">'+field("description","Descripción","text",r.name,"maxlength=200")+'<label class="checkrow"><input id="allowRepeat" type="checkbox"> Es un gasto distinto aunque coincida con otro movimiento</label></div></form>',
        async()=>{let f=formObj("confirmForm"),mode=f.payment_mode;f.due_date=due;f.allow_duplicates=el("allowRepeat").checked;if(mode==="link"){if(!f.transaction_id)throw Error("Selecciona un gasto existente.");}else delete f.transaction_id;await api("/api/recurring/"+id+"/confirm",{method:"POST",body:f});await render()});
    let serial=0;
    async function refreshCandidates(){
        let ticket=++serial,link=el("payment_mode").value==="link";
        el("candidateArea").classList.toggle("hidden",!link);el("newPayment").classList.toggle("hidden",link);
        if(!link)return;
        const list=el("candidateList");list.textContent="Buscando gastos…";
        try{
            let q=new URLSearchParams({due_date:due,account_id:el("account_id").value,payment_date:el("payment_date").value});
            let rows=(await api("/api/recurring/"+id+"/candidates?"+q)).filter(x=>!x.linked);
            if(ticket!==serial||!el("confirmForm")||!el("modal").open)return;
            list.innerHTML=select("transaction_id","Movimiento existente",[["","Seleccionar…"],...rows.map(x=>[x.id,x.description+" · "+mx(x.amount)])]);
            el("transaction_id").onchange=()=>{let x=rows.find(r=>String(r.id)===el("transaction_id").value);if(x)el("amount").value=x.amount/100;};
            if(!rows.length)list.innerHTML='<p class="notice">No hay gastos sin vincular en esa fecha y cuenta.</p>';
        }catch(e){if(ticket===serial&&el("confirmForm"))list.textContent=e.message;}
    }
    ["payment_mode","account_id","payment_date"].forEach(x=>el(x).onchange=refreshCandidates);
}
