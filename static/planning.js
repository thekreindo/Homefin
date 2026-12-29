const frequencies={weekly:"Semanal",fortnightly:"Cada 14 días",monthly:"Mensual",bimonthly:"Bimestral",quarterly:"Trimestral",yearly:"Anual"};
const states={scheduled:"Programado",due:"Próximo",overdue:"Vencido",paid:"Pagado",skipped:"Omitido",paused:"Pausado"};
let planCache=null;
function planningCard(d){
    const p=d.planning, committed=p.pending+p.overdue_previous;
    return card("span12",head("Compromisos recurrentes",go("calendario","Ver calendario"))+
        '<div class="planning-metrics"><div><small>Pendientes del mes</small><strong>'+mx(p.pending)+'</strong></div><div><small>Vencidos de meses anteriores</small><strong>'+mx(p.overdue_previous)+'</strong></div><div><small>Saldo actual menos estos compromisos</small><strong>'+mx(d.liquid-committed)+'</strong></div></div>'+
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
    return header+metrics+(view==="recurrentes"?card("span12 plan-section",head("Reglas recurrentes",go("calendario","Calendario"))+(rules||'<p class="empty-card">Agrega una renta, servicio o suscripción para comenzar.</p>')+'<p class="definition">Usa Acciones para modificar una regla; los pagos confirmados conservan su historial.</p>'):card("span12 plan-section",head("Vencimientos",go("recurrentes","Administrar reglas"))+calendarGrid(data.items)+'<p class="definition">El calendario usa la fecha de vencimiento; el movimiento usa la fecha real de pago. Próximo significa dentro del aviso configurado.</p>'))+
        card("span12 plan-section",head("Detalle del mes")+itemRows(data.items))+
        (data.overdue.length?card("span12 plan-section",head("Vencimientos pendientes de meses anteriores")+itemRows(data.overdue)):"");
}
function bindPlanning(){
    el("newRecurring").onclick=newRecurring;
    el("screen").querySelectorAll("[data-confirm-rule]").forEach(b=>b.onclick=()=>confirmRecurring(Number(b.dataset.confirmRule),b.dataset.due));
    el("screen").querySelectorAll("[data-rule-actions]").forEach(b=>b.onchange=()=>{let action=b.value;b.value="";if(action)ruleAction(Number(b.dataset.ruleActions),action)});
    el("screen").querySelectorAll("[data-occurrence]").forEach(b=>b.onclick=()=>occurrenceAction(Number(b.dataset.rule),b.dataset.due,b.dataset.occurrence));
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
            select("account_id","Cuenta de origen",accountOpts(),r.account_id)+select("target_id","Cuenta destino",accountOpts(),r.target_id??"")+
            select("scope","Ámbito",r.linked?[[r.scope,scopeLabel[r.scope]]]:Object.entries(scopeLabel),r.scope)+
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
        '<p class="definition">Se conservan ámbito, saldo inicial, fecha inicial y movimientos. Los cambios solo afectan los datos descriptivos de esta cuenta.</p></form>',
        async()=>{await api("/api/accounts/"+id,{method:"PUT",body:formObj("editAccountForm")});await render()});
}
