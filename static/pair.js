/* Household planning. Values in integer MXN cents; only the API writes the ledger. */
let pairCache=null;
const pairMoney=n=>n===null||n===undefined?"Sin calcular":mx(n);
function pairButton(label,action,attrs="",primary=false){return '<button class="'+(primary?"primary":"")+'" data-pair-action="'+action+'" '+attrs+'>'+esc(label)+'</button>'}
function pairValue(label,value,cls=""){return '<div class="pair-value '+cls+'"><small>'+esc(label)+'</small><strong>'+pairMoney(value)+'</strong></div>'}
function pairLine(label,value){return '<div class="pair-line"><span>'+esc(label)+'</span><strong>'+pairMoney(value)+'</strong></div>'}
function pairTable(headers,rows){return '<div class="tablewrap"><table class="plan-table"><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(cell=>'<td>'+cell+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>'}
function pairMonthLabel(m){return new Date(m+"-01T12:00:00").toLocaleDateString("es-MX",{month:"long",year:"numeric"})}
function pairItemActions(item){return '<div class="plan-actions">'+pairButton("Editar","edit",'data-item="'+item.id+'"')+pairButton("Quitar","delete",'data-item="'+item.id+'"')+'</div>'}
function pairUser(u){
    const ratio=u.ratio===null?"Sin proporción":(u.ratio*100).toFixed(1)+"%";
    const p=u.planned_target,progress=p>0?Math.max(0,Math.min(100,u.contribution/p*100)):0;
    const mark=u.pending===null?"":!p?"Sin objetivo planificado":u.pending>0?"Falta "+mx(u.pending):u.excess>0?"Excedente "+mx(u.excess):"Objetivo cubierto";
    return '<div class="pair-person">'+
        '<div class="pair-person-heading"><h3>'+esc(u.name)+'</h3><span class="tag">'+ratio+'</span></div>'+
        '<small>Sueldo neto usado en el plan · '+mx(u.salary)+'</small>'+
        '<div class="pair-numbers">'+pairValue("Aportación requerida",p)+pairValue("Financiación neta real",u.contribution)+'</div>'+
        '<div class="progress"><i style="width:'+progress+'%"></i></div><p class="pair-progress-label">'+esc(mark)+'</p>'+
        '<div class="pair-detail">'+pairLine("Transferencias al fondo",u.transfers)+pairLine("Gastos comunes pagados directamente",u.direct)+pairLine("Reembolsos recibidos",u.refunds)+pairLine("Restante del sueldo antes de gastos personales",u.remaining_salary)+'</div></div>';
}
function pairView(d){
    pairCache=d;const p=d.plan,us=d.users;
    const missing=Math.max(0,p.funding-d.total),progress=p.funding>0?Math.max(0,Math.min(100,d.total/p.funding*100)):0;
    const monthChanged=us.some(u=>u.salary!==u.current_salary);
    const policyText=d.policy_fixed?"Proporciones guardadas para este mes"+(monthChanged?" · Los sueldos actuales son distintos.":""):"Proporciones con los sueldos actuales. Fíjalas para conservar la referencia mensual.";
    const hero=card("span8 hero",'<small>Objetivo de financiación · '+esc(pairMonthLabel(d.month))+'</small><h2>'+mx(p.funding)+'</h2>'+
        '<div class="pair-hero-progress"><div class="progress"><i style="width:'+progress+'%"></i></div><small>'+ (p.funding>0?Math.round(d.total/p.funding*100)+"% financiado":"Sin objetivo todavía")+'</small></div>'+
        '<div class="hero-foot"><div><small>Aportado entre ambos</small><strong>'+mx(d.total)+'</strong></div><div><small>Faltante del hogar</small><strong>'+mx(missing)+'</strong></div></div>');
    const activity=card("span12",head("Actividad real del hogar",go("movimientos","Ver movimientos del hogar","shared"))+
        '<div class="planning-metrics">'+pairValue("Gasto común neto del mes",p.actual_expense)+pairValue("Gastos recurrentes registrados",p.recurring_spent)+pairValue("Gasto variable neto",p.variable_spent)+'</div>'+
        (!p.recurring.length&&!p.items.length&&!p.actual_expense&&!d.total?'<p class="notice">No hay actividad neta ni un plan para este mes. Revisa la fecha y clasifica los gastos comunes como Hogar, aunque los pagues desde una cuenta personal.</p>':"")+
        '<div class="plan-actions">'+go("movimientos","Revisar mis movimientos personales","personal")+go("recurrentes","Configurar recurrentes del hogar","shared")+go("cuentas","Ver cuentas del hogar","shared")+'</div><p class="definition">Los movimientos personales no se muestran a tu pareja. Puedes editar el ámbito de tus compras existentes sin registrarlas otra vez. Solo se cuentan gastos reales del mes seleccionado.</p>');
    const breakdown=card("span4 pair-breakdown",head("Necesidades del mes")+
        pairLine("Gastos recurrentes",p.recurring_total)+pairLine("Presupuestos variables",p.budget_total)+pairLine("Ahorro planificado",p.saving_total)+
        '<div class="pair-subtotal">'+pairLine("Total previsto",p.gross)+'</div>'+
        pairLine("Cubierto por pagos anticipados",-p.prepaid)+pairLine("Fondos previos a utilizar",-p.prior_applied)+
        (p.prior_funds>p.prior_applied?'<p class="definition">Fondos acordados no aplicados: '+mx(p.prior_funds-p.prior_applied)+'</p>':'')+
        '<div class="pair-subtotal">'+pairLine("Por financiar",p.funding)+'</div>'+pairButton("Editar fondos previos","funds"));
    const persons=card("span12",head("Aportaciones por integrante",pairButton(d.policy_fixed?"Actualizar proporciones":"Fijar proporciones","salaries"))+
        '<p class="definition">'+esc(policyText)+'</p><div class="balanced">'+us.map(u=>'<span style="width:'+(u.ratio===null?50:u.ratio*100)+'%">'+(u.ratio===null?"—":(u.ratio*100).toFixed(1)+"%")+'</span>').join("")+'</div><div class="twocol pair-people">'+us.map(pairUser).join("")+'</div>'+
        '<p class="definition">Transferencias al fondo y gastos comunes directos, menos reembolsos. Las compras comunes en tarjeta personal cuentan como financiación asumida por el titular, aunque aún no se hayan liquidado; un gasto desde la cuenta común no vuelve a contarse como aportación. El restante del sueldo no es dinero libre garantizado.</p>');
    const halves=card("span12",head("Plan por quincena")+
        pairTable(["Periodo","Objetivo hogar",...us.map(u=>u.name+" · objetivo / aportado"),"Falta hogar"],[0,1].map(i=>{
            const a=us.reduce((n,u)=>n+u.halves[i].contribution,0);
            return [i===0?"1–15":"16–fin de mes",mx(p.halves[i]),...us.map(u=>pairMoney(u.halves[i].target)+' / '+mx(u.halves[i].contribution)+'<small>'+(u.halves[i].pending===null?"Sin calcular":"Pendiente: "+mx(u.halves[i].pending))+'</small>'),mx(Math.max(0,p.halves[i]-a))];
        }))+'<p class="definition">Los recurrentes se asignan a su fecha de vencimiento; presupuestos y ahorro se dividen en dos. Los fondos previos se aplican primero a la primera quincena. Las aportaciones se asignan por fecha real.</p>');
    const rec=card("span12",head("Recurrentes del hogar",go("recurrentes","Administrar","shared"))+
        (p.recurring.length?pairTable(["Vencimiento","Compromiso","Previsto","Estado","Pago real"],p.recurring.map(x=>[esc(x.effective_date),esc(x.name)+(x.variable?' <small>Estimado</small>':''),mx(x.amount),x.prepaid?"Anticipado en otro mes":esc(states[x.status]||x.status),x.paid_amount!==null?mx(x.paid_amount)+'<small>'+esc(x.paid_date)+'</small>':"—"])):'<p class="empty-card">No hay vencimientos compartidos para este mes. Crea tus gastos recurrentes en el ámbito Hogar.</p>')+
        '<div class="pair-subtotal">'+pairLine("Importe previsto de vencimientos",p.recurring_total)+pairLine("Pagado de estos vencimientos",p.recurring_paid_due)+'</div>'+
        (p.overdue_previous?'<p class="notice">Atrasos de meses anteriores: '+mx(p.overdue_previous)+'. Se muestran aparte y no forman parte del objetivo del mes; consúltalos en Calendario.</p>':'')+
        '<p class="definition">Importe previsto por vencimiento, incluso si ya se pagó. Los anticipados en meses anteriores se descuentan del objetivo de financiación. Los pausados, omitidos y archivados sin pago se excluyen.</p>');
    const budget=card("span12",head("Presupuestos variables",pairButton("+ Presupuesto","budget","",true))+
        (p.budgets.length?pairTable(["Categoría","Presupuesto","Gasto real no recurrente","Restante","Acciones"],p.budgets.map(x=>[esc(x.name),mx(x.amount),mx(x.spent),'<span class="'+(x.remaining<0?"negative":"")+'">'+mx(x.remaining)+'</span>',pairItemActions(x)])):'<p class="empty-card">Agrega una categoría, por ejemplo supermercado, transporte o salidas.</p>')+
        (p.unbudgeted.length?'<h4>Gastos variables sin presupuesto</h4>'+pairTable(["Categoría","Gasto real",""],p.unbudgeted.map(x=>[esc(x.category),mx(x.amount),pairButton("Presupuestar","budget",'data-category="'+esc(x.category)+'"')])):"")+
        '<div class="pair-subtotal">'+pairLine("Presupuestado",p.budget_total)+pairLine("Gasto variable real (fecha de pago)",p.variable_spent)+'</div><p class="definition">Los gastos vinculados a recurrentes quedan fuera del consumo de estos presupuestos. Vincula las facturas al vencimiento para evitar clasificaciones duplicadas. Los gastos no presupuestados y excedentes son avisos, no incrementan el objetivo automáticamente.</p>');
    const savings=card("span12",head("Metas de ahorro compartido del mes",pairButton("+ Meta","saving","",true))+
        (p.savings.length?pairTable(["Meta","Reserva del mes",...us.map(u=>u.name),"Acciones"],p.savings.map(x=>[esc(x.name),mx(x.amount),...x.shares.map(pairMoney),pairItemActions(x)])):'<p class="empty-card">Agrega una meta para provisiones, viajes o fondo de emergencia.</p>')+
        '<div class="pair-subtotal">'+pairLine("Reserva planificada total",p.saving_total)+'</div><p class="definition">Son objetivos mensuales de reserva, no dinero ya ahorrado ni cuentas separadas. Registrar transferencias reales al hogar actualiza la financiación, pero no asigna automáticamente dinero a una meta.</p>');
    const compensation=card("span12",head("Equilibrio de aportaciones reales")+
        pairTable(["Integrante","Aportado","Parte proporcional de lo aportado","Diferencia"],us.map(u=>[esc(u.name),mx(u.contribution),pairMoney(u.target),pairMoney(u.balance)]))+
        '<p class="definition">Una diferencia positiva indica una aportación superior a su proporción real, independiente del objetivo mensual. Una negativa indica una contribución menor. Es una referencia para ajustar próximas aportaciones, no una deuda ni una liquidación automática. Si la financiación neta total es negativa, no se calcula la compensación.</p>');
    const creditReference=d.credit?.cards?.length?card("span12",head("Reparto orientativo del pago de tarjetas comunes")+
        pairTable(["Integrante","Parte del pago pendiente de tarjetas del mes"],us.map(u=>[esc(u.name),pairMoney(u.ratio===null?null:u.id===us[0].id?Math.round(d.credit.pending*u.ratio):d.credit.pending-Math.round(d.credit.pending*us[0].ratio))]))+
        '<p class="definition">Referencia de liquidez sobre los estados de cuenta vigentes, separada del objetivo mensual de consumo. No añade otra vez compras ya incluidas en presupuestos o recurrentes; acuerden qué parte cubrir con el fondo común existente.</p>'):"";
    const history=card("span12",head("Historial de financiación · 6 meses")+
        pairTable(["Mes",...us.map(u=>u.name),"Total"],[...d.history].reverse().map(h=>[pairButton(pairMonthLabel(h.month),"month",'data-month="'+h.month+'"'),...h.contributions.map(mx),mx(h.total)]))+
        '<p class="definition">Consulta un mes para ver su propio plan y aportaciones. Los totales se recalculan a partir de movimientos vigentes y correcciones.</p>');
    return '<div class="dashboardbar"><span class="muted">Plan compartido · MXN</span>'+(!p.items.length&&d.month>"2000-01"?pairButton("Copiar presupuestos y metas del mes anterior","copy"):"")+'</div>'+
        '<div class="grid">'+activity+hero+breakdown+persons+halves+rec+budget+savings+creditOverviewBox(d.credit)+creditReference+compensation+history+'</div>';
}

function bindPair(){
    el("screen").querySelectorAll("[data-pair-action]").forEach(b=>b.onclick=()=>pairAction(b.dataset));
}
function pairAction(data){
    if(!pairCache)return;
    const d=pairCache,p=d.plan,m=d.month,action=data.pairAction;
    if(action==="month"){month=data.month;render();return}
    if(action==="budget"||action==="saving"||action==="edit"){
        const item=action==="edit"?p.items.find(x=>x.id===Number(data.item)):null;
        if(action==="edit"&&!item)return;
        const kind=item?item.kind:action, isSaving=kind==="saving";
        modal('<h2>'+(item?"Editar": "Nuevo")+' '+(isSaving?"objetivo de ahorro":"presupuesto")+'</h2><p class="muted">'+esc(pairMonthLabel(m))+'</p><form id="pairItemForm">'+
            field("name",isSaving?"Nombre de la meta":"Categoría de gastos no recurrentes","text",item?item.name:(data.category||""),"required maxlength=70")+
            field("amount","Importe mensual (MXN)","number",item?(item.amount/100).toFixed(2):"","required min=0.01 step=0.01")+
            '<p class="definition">'+(isSaving?"Reserva mensual que desean financiar. No crea un movimiento ni separa dinero automáticamente.":"Usa la misma categoría que registras en Movimientos. No incluyas facturas recurrentes ya programadas.")+'</p></form>',
            async()=>{let f=formObj("pairItemForm");f.kind=kind;f.month=m;await api("/api/pair/items"+(item?"/"+item.id:""),{method:item?"PUT":"POST",body:f});await render()});
    }else if(action==="delete"){
        const item=p.items.find(x=>x.id===Number(data.item));if(!item)return;
        modal('<h2>Quitar '+esc(item.name)+'</h2><p>Se quitará del objetivo de este mes. No se borrarán ni modificarán los movimientos reales.</p>',async()=>{await api("/api/pair/items/"+item.id+"?month="+m,{method:"DELETE"});await render()});
    }else if(action==="funds"){
        modal('<h2>Fondos previos acordados</h2><p class="muted">'+esc(pairMonthLabel(m))+'</p><form id="priorForm">'+field("prior_funds","Saldo de meses anteriores que utilizarán (MXN)","number",(p.prior_funds/100).toFixed(2),"required min=0 step=0.01")+
            '<p class="definition">Indica únicamente dinero que ya tenían reservado antes de este mes y que desean usar para sus gastos o ahorros previstos. No introduzcas las aportaciones de este mes: ya se contabilizan en la financiación real. El importe reduce el objetivo, no mueve dinero. Se aplicará como máximo lo que falte por financiar antes de las aportaciones.</p></form>',
            async()=>{let f=formObj("priorForm");await api("/api/pair/policy",{method:"PUT",body:{month:m,action:"prior_funds",prior_funds:f.prior_funds}});await render()});
    }else if(action==="salaries"){
        modal('<h2>'+(d.policy_fixed?"Actualizar":"Fijar")+' proporciones del mes</h2><p>Se usarán los sueldos netos actuales de ambos para este mes:</p>'+usCurrent(d.users)+'<p class="definition">La proporción se guarda y no cambiará automáticamente si alguien modifica su sueldo en Ajustes. Puedes actualizarla explícitamente. Esta acción no altera movimientos reales.</p>',
            async()=>{await api("/api/pair/policy",{method:"PUT",body:{month:m,action:"salaries"}});await render()});
    }else if(action==="copy"){
        modal('<h2>Copiar presupuestos y metas</h2><p>Se copiarán los importes del mes anterior a '+esc(pairMonthLabel(m))+', sin copiar movimientos, fondos previos ni sueldos históricos. Los recurrentes se calculan automáticamente.</p>',async()=>{await api("/api/pair/copy",{method:"POST",body:{month:m}});await render()});
    }
}
function usCurrent(us){return '<ul>'+us.map(u=>'<li>'+esc(u.name)+' · '+mx(u.current_salary)+'</li>').join("")+'</ul>'}
