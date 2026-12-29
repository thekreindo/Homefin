const frequencies={weekly:"Semanal",fortnightly:"Cada 14 días",monthly:"Mensual",bimonthly:"Bimestral",quarterly:"Trimestral",yearly:"Anual"};
const states={scheduled:"Programado",due:"Próximo",overdue:"Vencido",paid:"Pagado",skipped:"Omitido",paused:"Pausado"};
let planCache=null;
function planningCard(d){
    const p=d.planning, committed=p.pending+p.overdue_previous;
    return card("span12",head("Compromisos recurrentes",go("calendario","Ver calendario"))+
        '<div class="planning-metrics"><div><small>Pendientes del mes</small><strong>'+mx(p.pending)+'</strong></div><div><small>Vencidos de meses anteriores</small><strong>'+mx(p.overdue_previous)+'</strong></div><div><small>Saldo activo menos estos compromisos</small><strong>'+mx((d.active_liquid??d.liquid)-committed)+'</strong></div></div>'+
        '<p class="definition">'+p.count+' vencimientos pendientes · '+p.reminders+' próximos o vencidos. Comparación orientativa, no dinero libre: puede incluir gastos pagados desde otra cuenta y no contempla otras obligaciones. Los pendientes no modifican saldos.</p>');
}
function paymentButton(item){
    if(item.status==="paid")return item.paid_by===currentUser.id?'<button data-edit-movement="'+item.transaction_id+'">Editar pago</button>':'—';
    let pending=["scheduled","due","overdue"].includes(item.status);
    let identity=' data-rule="'+item.id+'" data-due="'+item.due_date+'"';
    return '<div class="plan-actions">'+(pending?'<button class="primary" data-confirm-rule="'+item.id+'" data-due="'+item.due_date+'">Confirmar pago</button>':'')+
        (item.created_by===currentUser.id?(pending?'<button data-occurrence="edit"'+identity+'>Editar</button><button data-occurrence="skip"'+identity+'>Omitir</button>':'')+(item.overridden?'<button data-occurrence="reset"'+identity+'>Restablecer</button>':''):'')+'</div>';
}
function stateTag(item){return '<span class="status-tag '+item.status+'">'+states[item.status]+'</span>'}
function itemRows(items){
    if(!items.length)return '<p class="empty-card">No hay vencimientos en este periodo.</p>';
    return '<div class="tablewrap"><table class="plan-table"><thead><tr><th>Vencimiento</th><th>Compromiso</th><th>Estado</th><th>Importe previsto</th><th>Pago real</th><th>Acción</th></tr></thead><tbody>'+
    items.map(i=>'<tr><td>'+esc(i.effective_date||i.due_date)+'</td><td><strong>'+esc(i.name)+'</strong><small>'+esc(i.category)+' · '+esc(i.account_name)+'</small></td><td>'+stateTag(i)+'</td><td>'+mx(i.amount)+(i.variable?' <small>estimado</small>':'')+'</td><td>'+(i.status==="paid"?mx(i.paid_amount)+'<small>'+esc(i.paid_date)+' · '+esc(i.paid_account)+'</small>':'—')+'</td><td>'+paymentButton(i)+'</td></tr>').join('')+'</tbody></table></div>';
}
function calendarGrid(items){
    let d=new Date(month+"-01T12:00:00"),start=(d.getDay()+6)%7,total=new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
    let cells=Array(start).fill('<div class="calendar-cell blank" aria-hidden="true"></div>');
    for(let i=1;i<=total;i++){
        let day=month+"-"+String(i).padStart(2,"0"),events=items.filter(x=>(x.effective_date||x.due_date)===day);
        cells.push('<div class="calendar-cell '+(day===today()?'current-day':'')+'"><span class="day-number">'+i+'</span>'+
            events.map(x=>'<div class="calendar-event '+x.status+'"><strong>'+esc(x.name)+'</strong><small>'+mx(x.status==="paid"?x.paid_amount:x.amount)+' · '+states[x.status]+'</small></div>').join('')+'</div>');
    }
    while(cells.length%7)cells.push('<div class="calendar-cell blank" aria-hidden="true"></div>');
    return '<div class="calendar-scroll"><div class="calendar-grid">'+["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"].map(x=>'<div class="calendar-weekday">'+x+'</div>').join('')+cells.join('')+'</div></div>';
}
function planningView(data,view){
    planCache=data;
    const pending=data.items.filter(i=>["scheduled","due","overdue"].includes(i.status)),paid=data.items.filter(i=>i.status==="paid");
    const sum=(list,key)=>list.reduce((acc,x)=>acc+x[key],0);
    let header='<div class="dashboardbar"><span class="muted">'+scopeLabel[scope]+' · '+data.items.length+' vencimientos del mes</span>'+button("+ Nuevo recurrente","newRecurring",true)+'</div>';
    let metrics='<div class="grid">'+card("span4 metric",'<small>Pendiente del mes</small><strong>'+mx(sum(pending,"amount"))+'</strong><small>'+pending.length+' vencimientos</small>')+
        card("span4 metric",'<small>Pagado del mes (por vencimiento)</small><strong>'+mx(sum(paid,"paid_amount"))+'</strong><small>'+paid.length+' confirmados</small>')+
        card("span4 metric",'<small>Vencido de meses anteriores</small><strong>'+mx(sum(data.overdue,"amount"))+'</strong><small>'+data.overdue.length+' pendientes anteriores</small>')+'</div>';
    let rules=data.rules.map(r=>'<div class="listrow recurring-rule"><div class="grow"><strong>'+esc(r.name)+'</strong><small>'+frequencies[r.frequency]+' · '+esc(r.category)+' · '+esc(r.account_name)+'</small><small>Desde '+esc(r.start_date)+(r.end_date?' · Hasta '+esc(r.end_date):' · Sin fecha final')+' · Aviso '+r.reminder_days+' días antes</small>'+
        (r.archived?'<span class="status-tag skipped">Archivado</span>':r.paused?'<span class="status-tag paused">Pausado</span>':'')+'</div><div><strong class="amount">'+mx(r.amount)+'</strong><small>'+ (r.variable?'Estimado':'Fijo')+'</small></div>'+
        '<select class="rule-actions" aria-label="Acciones para '+esc(r.name)+'" data-rule-actions="'+r.id+'"><option value="">Acciones…</option><option value="history">Historial de pagos</option>'+
        (r.created_by===currentUser.id?'<option value="duplicate">Duplicar</option>'+(r.archived?'<option value="restore">Restaurar</option>':'<option value="edit">Editar regla</option><option value="'+(r.paused?'resume':'pause')+'">'+(r.paused?'Reactivar':'Pausar')+'</option><option value="stop">Finalizar</option><option value="archive">Eliminar / archivar</option>'):'')+'</select></div>').join('');
    return header+metrics+(view==="recurrentes"?card("span12 plan-section",head("Reglas recurrentes",go("calendario","Calendario"))+(rules||'<p class="empty-card">Agrega una renta, servicio o suscripción para comenzar.</p>')+'<p class="definition">Usa Acciones para modificar una regla; los pagos confirmados conservan su historial.</p>'):card("span12 plan-section",head("Vencimientos",go("recurrentes","Administrar reglas"))+calendarGrid(data.items.concat((data.credit?.due||[]).map(s=>({effective_date:s.due_date,name:s.name+" · pago tarjeta",amount:s.pending,paid_amount:s.paid,status:s.status==="superseded"?"skipped":s.status==="paid_late"?"paid":s.status})) ,(data.credit?.cutoffs||[]).map(s=>({effective_date:s.date,name:s.name+" · corte",amount:0,status:"scheduled"})),(data.credit?.estimates||[]).filter(s=>!s.covered_by_statement).map(s=>({effective_date:s.date,name:s.card_name+" · "+s.name+" (estimado)",amount:s.amount,status:"scheduled"}))))+'<p class="definition">El calendario usa la fecha de vencimiento; el movimiento usa la fecha real de pago. Próximo significa dentro del aviso configurado.</p>'))+
        card("span12 plan-section",head("Detalle del mes")+itemRows(data.items))+creditOverviewBox(data.credit)+
        (data.overdue.length?card("span12 plan-section",head("Vencimientos pendientes de meses anteriores")+itemRows(data.overdue)):"");
}
function bindPlanning(){
    el("newRecurring").onclick=newRecurring;
    el("screen").querySelectorAll("[data-confirm-rule]").forEach(b=>b.onclick=()=>confirmRecurring(Number(b.dataset.confirmRule),b.dataset.due));
    el("screen").querySelectorAll("[data-rule-actions]").forEach(b=>b.onchange=()=>{let action=b.value;b.value="";if(action)ruleAction(Number(b.dataset.ruleActions),action)});
    el("screen").querySelectorAll("[data-occurrence]").forEach(b=>b.onclick=()=>occurrenceAction(Number(b.dataset.rule),b.dataset.due,b.dataset.occurrence));
}
function newRecurring(){
    if(!accountOpts().length){modal("<h2>Primero crea o restaura una cuenta</h2><p>Agrega una cuenta desde Cuentas.</p>");return}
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
    const available=accountCache.filter(a=>!a.archived&&(r.scope==="shared"||a.scope==="personal"));
    if(!available.length){modal("<h2>Cuenta necesaria</h2><p>Agrega una cuenta autorizada para realizar el pago.</p>");return}
    modal('<h2>Confirmar '+esc(r.name)+'</h2><p class="muted">Vencimiento '+esc(r.effective_date||due)+' · Previsto '+mx(r.amount)+'</p><form id="confirmForm">'+
        select("account_id","Cuenta que pagó",available.map(a=>[a.id,scopeLabel[a.scope]+" · "+a.name]),r.account_id??available[0].id)+
        field("payment_date","Fecha real de pago","date",(r.effective_date||due)<today()?(r.effective_date||due):today(),"required max="+today())+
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

function planRule(id){return planCache.rules.find(x=>x.id===id)}
function planItem(id,due){return [...planCache.items,...planCache.overdue].find(x=>x.id===id&&x.due_date===due)}
function ruleForm(r,duplicate=false){
    let start=duplicate?today():r.start_date;
    modal('<h2>'+ (duplicate?'Duplicar ':'Editar ')+esc(r.name)+'</h2><form id="ruleEditForm">'+
        (!duplicate?select("mode","Aplicar cambios",[["all","Todos los vencimientos no pagados"],["future","Desde una fecha (nueva versión de la regla)"]],"all")+'<div id="cutField" class="hidden">'+field("from_date","Dejar de usar la regla anterior desde","date",today(),"min="+today()+" max=2100-12-31")+'</div>':'')+
        field("name","Nombre","text",duplicate?r.name+" (copia)":r.name,"required maxlength=80")+
        '<div class="formgrid">'+field("amount","Importe previsto (MXN)","number",r.amount/100,"required min=0.01 step=0.01")+
        select("variable","Tipo de importe",[["false","Fijo"],["true","Variable / estimado"]],String(!!r.variable))+
        select("frequency","Frecuencia",Object.entries(frequencies),r.frequency)+field("start_date","Primer vencimiento","date",start,"required min=2000-01-01 max=2100-12-31")+
        field("end_date","Último día de vigencia (opcional)","date",duplicate?"":r.end_date||"","min=2000-01-01 max=2100-12-31")+
        field("reminder_days","Aviso previo (días)","number",r.reminder_days,"required min=0 max=30 step=1")+
        select("scope","Ámbito",Object.entries(scopeLabel),r.scope)+select("account_id","Cuenta habitual",accountOpts(),r.account_id??"")+'</div>'+
        field("category","Categoría","text",r.category,"required maxlength=70")+
        '<p class="definition">Los pagos históricos y los vencimientos personalizados se conservan. Si cambias la frecuencia, fecha o ámbito de una regla con historial, usa «Desde una fecha» y selecciona el primer nuevo vencimiento.</p></form>',
        async()=>{let f=formObj("ruleEditForm");f.variable=f.variable==="true";await api(duplicate?"/api/recurring":"/api/recurring/"+r.id,{method:duplicate?"POST":"PUT",body:f});scope=f.scope;month=(f.mode==="future"||duplicate?f.start_date:month).slice(0,7);await render()});
    if(!duplicate){
        el("mode").onchange=()=>{let future=el("mode").value==="future";el("cutField").classList.toggle("hidden",!future);if(future&&el("start_date").value<el("from_date").value)el("start_date").value=el("from_date").value;};
    }
}
async function ruleAction(id,action){
    const r=planRule(id);if(!r)return;
    if(action==="edit"||action==="duplicate"){ruleForm(r,action==="duplicate");return}
    if(action==="stop"){stopRecurring(id);return}
    if(action==="history"){
        try{
            let rows=await api("/api/recurring/"+id+"/history");
            modal('<h2>Historial · '+esc(r.name)+'</h2>'+(rows.length?'<div class="tablewrap"><table><thead><tr><th>Vencimiento / pago</th><th>Cuenta</th><th>Importe</th><th>Estado</th></tr></thead><tbody>'+
                rows.map(x=>'<tr><td>'+esc(x.effective_date)+'<small class="history-small">Pago: '+esc(x.date)+'</small></td><td>'+esc(x.account)+'</td><td>'+mx(x.amount)+'</td><td>'+(x.voided?'Anulado':'Pagado')+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">Todavía no hay pagos confirmados.</p>'));
        }catch(e){showError(e.message)}
        return;
    }
    const info={pause:["Pausar","Los vencimientos desde hoy quedan pausados hasta que reactives la regla. Los pagos y atrasos anteriores se conservan."],resume:["Reactivar","La programación continúa desde hoy; los vencimientos del intervalo pausado no se convierten en atrasos."],archive:["Archivar","Se ocultan todos los vencimientos sin pagar; los pagos y el historial no se eliminan."],restore:["Restaurar","Volverán a aparecer los vencimientos sin pagar, incluidos los atrasados."]}[action];
    if(!info)return;
    modal('<h2>'+info[0]+' '+esc(r.name)+'</h2><p>'+info[1]+'</p>',async()=>{await api("/api/recurring/"+id+"/state",{method:"POST",body:{action}});await render()});
}
function occurrenceAction(id,due,action){
    const r=planItem(id,due);if(!r)return;
    if(action==="edit"){
        modal('<h2>Editar este vencimiento</h2><p class="muted">Solo afecta el vencimiento elegido, no los demás.</p><form id="occurrenceForm">'+
            field("name","Nombre","text",r.name,"required maxlength=80")+field("effective_date","Fecha de vencimiento","date",r.effective_date||due,"required min=2000-01-01 max=2100-12-31")+
            field("amount","Importe previsto (MXN)","number",r.amount/100,"required min=0.01 step=0.01")+field("category","Categoría","text",r.category,"required maxlength=70")+
            select("account_id","Cuenta habitual",accountOpts(),r.account_id??"")+'</form>',
            async()=>{let f=formObj("occurrenceForm");f.due_date=due;await api("/api/recurring/"+id+"/occurrence",{method:"PUT",body:f});month=f.effective_date.slice(0,7);await render()});
        return;
    }
    modal('<h2>'+(action==="skip"?"Omitir vencimiento":"Restablecer vencimiento")+'</h2><p>'+(action==="skip"?"Este vencimiento no contará como pendiente ni generará un cargo.":"Se quitará la excepción y volverán a aplicarse los datos de la regla original.")+'</p>',async()=>{await api("/api/recurring/"+id+"/occurrence/action",{method:"POST",body:{due_date:due,action}});await render()});
}
async function editMovement(id){
    try{
        const r=await api("/api/movements/"+id);
        modal('<h2>'+(r.linked?"Editar pago confirmado":"Editar movimiento")+'</h2><form id="editMovementForm">'+
            (r.linked?'<p class="notice">Se conserva el vínculo al vencimiento y se corrige el movimiento existente, sin crear otro cargo.</p>':'')+
            select("kind","Tipo",r.linked?[["expense","Gasto"]]:[["expense","Gasto"],["income","Ingreso"],["transfer","Transferencia"]],r.kind)+
            select("account_id","Cuenta de origen",accountOpts(r.account_id),r.account_id)+select("target_id","Cuenta destino",accountOpts(r.target_id),r.target_id??"")+
            select("scope","Ámbito",r.linked?[[r.scope,scopeLabel[r.scope]]]:Object.entries(scopeLabel),r.scope)+
            (!r.linked?'<p class="definition">Hogar comparte este movimiento con tu pareja; Personal conserva su privacidad. No modifica el saldo.</p>':'')+
            field("date","Fecha real","date",r.date,"required"+(r.linked?" max="+today():""))+field("amount","Importe (MXN)","number",r.amount/100,"required min=0.01 step=0.01")+
            field("category","Categoría","text",r.category,"required maxlength=70")+field("description","Descripción","text",r.description,"maxlength=200")+
            '<label class="checkrow"><input id="editDuplicate" type="checkbox"> Confirmar si realmente es distinto de otro movimiento coincidente</label></form>',
            async()=>{let f=formObj("editMovementForm");if(f.kind!=="transfer")delete f.target_id;f.allow_duplicates=el("editDuplicate").checked;await api("/api/movements/"+id,{method:"PUT",body:f});if(page==="movimientos"||page==="inicio"){month=f.date.slice(0,7);scope=f.scope;}await render()});
        function updateTarget(){el("target_id").parentElement.classList.toggle("hidden",el("kind").value!=="transfer")}
        el("kind").onchange=updateTarget;updateTarget();
    }catch(e){showError(e.message)}
}
function editAccount(id){
    const a=accountCache.find(x=>x.id===id);if(!a)return;
    modal('<h2>Editar cuenta</h2><form id="editAccountForm">'+field("name","Nombre","text",a.name,"required maxlength=70")+
        select("kind","Tipo",[["efectivo","Efectivo"],["debito","Débito"],["cartera","Cartera digital"],["ahorro","Ahorro"]],a.kind)+
        '<div class="notice">Saldo inicial guardado: <strong>'+mx(a.opening)+'</strong> · Fecha: '+esc(a.opening_date)+'</div>'+
        field("opening","Saldo inicial correcto (MXN)","number",(a.opening/100).toFixed(2),"required step=0.01")+
        '<div id="openingReason" class="hidden">'+field("reason","Motivo de la corrección","text","","maxlength=200")+'</div>'+
        '<div class="balance-preview" id="openingPreview" aria-live="polite"></div>'+
        '<p class="definition">Corrige el importe que realmente tenías en la fecha inicial. El saldo actual cambia por la diferencia, sin crear un ingreso ni un gasto. Si ya conciliaste la cuenta, vuelve a comprobar el saldo real. No se modifican fechas, ámbito ni movimientos.</p></form>',
        async()=>{let f=formObj("editAccountForm");f.expected_opening=(a.opening/100).toFixed(2);await api("/api/accounts/"+id,{method:"PUT",body:f});await render()});
    function show(){
        const n=Number(el("opening").value),valid=el("opening").value!==""&&Number.isFinite(n),delta=Math.round(n*100)-a.opening;
        el("openingReason").classList.toggle("hidden",!valid||!delta);el("reason").required=valid&&!!delta;
        el("openingPreview").innerHTML=valid?'<div><small>Corrección</small><strong>'+mx(delta)+'</strong></div><div><small>Saldo actual estimado</small><strong>'+mx(a.balance+delta)+'</strong></div>':'Introduce un saldo válido.';
    }
    el("opening").oninput=show;show();
}
function reconcileAccount(id){
    const a=accountCache.find(x=>x.id===id);if(!a||a.archived)return;
    modal('<h2>Conciliar · '+esc(a.name)+'</h2><form id="reconcileForm"><div class="notice">Saldo registrado: <strong>'+mx(a.balance)+'</strong></div>'+
        field("target_balance","Saldo real de hoy (MXN)","number",(a.balance/100).toFixed(2),"required step=0.01")+
        field("reason","Motivo de la diferencia","text","","required maxlength=200")+
        '<div class="balance-preview" id="reconcilePreview" aria-live="polite"></div>'+
        '<p class="definition">Comprueba el saldo real con tu banco. Se registrará solo la diferencia como ajuste de saldo de hoy, sin sumar ingresos, gastos ni aportaciones. Importa primero cualquier movimiento faltante para evitar contabilizarlo dos veces. '+(a.scope==="shared"?"Tu pareja también podrá consultar el motivo del ajuste.":"")+'</p></form>',
        async()=>{let f=formObj("reconcileForm");f.expected_balance=(a.balance/100).toFixed(2);await api("/api/accounts/"+id+"/reconcile",{method:"POST",body:f});await render()});
    function show(){
        const n=Number(el("target_balance").value),valid=el("target_balance").value!==""&&Number.isFinite(n);
        el("reconcilePreview").innerHTML=valid?'<div><small>Ajuste a registrar</small><strong>'+mx(Math.round(n*100)-a.balance)+'</strong></div><div><small>Nuevo saldo</small><strong>'+mx(Math.round(n*100))+'</strong></div>':'Introduce un saldo válido.';
    }
    el("target_balance").oninput=show;show();
}
async function accountAction(id,action){
    const a=accountCache.find(x=>x.id===id);if(!a)return;
    if(action==="history"){
        try{
            const [rows,opening]=await Promise.all([api("/api/accounts/"+id+"/adjustments"),api("/api/accounts/"+id+"/opening-history")]);
            modal('<h2>Ajustes · '+esc(a.name)+'</h2><p class="definition">Correcciones de saldo inicial y conciliaciones registradas. Los valores corresponden al momento de cada ajuste.</p><h3>Conciliaciones</h3>'+
                (rows.length?'<div class="tablewrap"><table><thead><tr><th>Fecha / motivo</th><th>Antes</th><th>Ajuste</th><th>Resultado</th></tr></thead><tbody>'+rows.map(x=>'<tr><td>'+esc(x.date)+'<small class="history-small">'+esc(x.reason)+'</small></td><td>'+mx(x.prior_balance)+'</td><td>'+mx(x.delta)+'</td><td>'+mx(x.target_balance)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">Todavía no hay conciliaciones.</p>')+'<h3 class="archived-heading">Correcciones del saldo inicial</h3>'+(opening.length?'<div class="tablewrap"><table><thead><tr><th>Fecha / motivo</th><th>Antes</th><th>Después</th><th>Diferencia</th></tr></thead><tbody>'+opening.map(x=>'<tr><td>'+esc(x.date)+'<small class="history-small">'+esc(x.reason)+'</small></td><td>'+mx(x.before)+'</td><td>'+mx(x.after)+'</td><td>'+mx(x.difference)+'</td></tr>').join('')+'</tbody></table></div>':'<p class="muted">No hay correcciones de saldo inicial.</p>'));
        }catch(e){showError(e.message)}return;
    }
    if(action==="reassign"){
        try{
            const refs=await api("/api/accounts/"+id+"/commitments");
            const targets=accountCache.filter(x=>!x.archived&&x.id!==id&&(!refs.some(r=>r.scope==="personal")||x.scope==="personal"));
            const list='<ul>'+refs.map(x=>'<li>'+esc(x.name)+(x.can_reassign?'':' · debe reasignarlo tu pareja')+'</li>').join("")+'</ul>';
            if(!refs.length||refs.some(x=>!x.can_reassign)||!targets.length){
                modal('<h2>Reasignar recurrentes</h2>'+list+'<p class="notice">'+(!refs.length?'No hay reglas asociadas.':refs.some(x=>!x.can_reassign)?'Tu pareja debe reasignar o archivar sus propias reglas primero. Puedes editar tus reglas individualmente en Recurrentes.':'Crea o restaura una cuenta de destino compatible.')+'</p>');return;
            }
            modal('<h2>Reasignar recurrentes de '+esc(a.name)+'</h2>'+list+'<form id="reassignForm">'+select("target_id","Nueva cuenta habitual",targets.map(x=>[x.id,scopeLabel[x.scope]+" · "+x.name]))+'</form><p class="definition">Se cambia la cuenta habitual de las reglas y excepciones asociadas. Los movimientos y los pagos históricos conservan sus cuentas originales. No se transfiere dinero.</p>',async()=>{await api("/api/accounts/"+id+"/reassign",{method:"POST",body:formObj("reassignForm")});await render()});
        }catch(e){showError(e.message)}return;
    }
    if(action==="archive"&&a.recurring_refs){modal('<h2>Primero reasigna sus recurrentes</h2><p>Hay '+a.recurring_refs+' reglas asociadas a esta cuenta. Usa Más acciones → Reasignar recurrentes o archiva las reglas que ya no necesites.</p>');return}
    const copy={archive:["Archivar","La cuenta dejará de estar disponible para nuevos movimientos. Su historial y saldo de "+mx(a.balance)+" seguirán visibles e incluidos en el total."],restore:["Restaurar","La cuenta volverá a estar disponible para registrar movimientos."],delete:["Eliminar definitivamente","Se eliminará la cuenta sin historial y su saldo de "+mx(a.balance)+" dejará de formar parte del total. Esta acción no se puede deshacer."]}[action];
    if(!copy)return;
    modal('<h2>'+copy[0]+' · '+esc(a.name)+'</h2><p>'+esc(copy[1])+'</p>',async()=>{await api("/api/accounts/"+id+(action==="delete"?"":"/state"),action==="delete"?{method:"DELETE"}:{method:"POST",body:{action}});await render()});
}
