const state={token:localStorage.getItem("autogestao_token")||"",products:[],suppliers:[],editingPurchaseId:null,receivingPurchaseId:null,receivingIdempotencyKey:null,registerId:null,posCart:[],posSaleIdempotencyKey:null,sales:[],payables:[],permissionUsers:[],permissionCatalog:[],selectedPermissionUserId:null,lastSale:null,csvImportContent:null,csvImportPreview:null};
const $=s=>document.querySelector(s);
const hasPermission=code=>Array.isArray(window.__autogestaoPermissions)&&window.__autogestaoPermissions.includes(code);
const notice=(msg,error=false)=>{const n=$("#notice");n.textContent=msg;n.className=error?"error":""};
async function api(path,options={}){const headers={"Content-Type":"application/json",...(options.headers||{})};if(state.token)headers.Authorization="Bearer "+state.token;const r=await fetch(path,{...options,headers});const data=r.status===204?null:await r.json().catch(()=>({}));if(!r.ok){const detail=data.detail;const message=typeof detail==="string"?detail:(detail&&typeof detail==="object"?(detail.message||JSON.stringify(detail)):"Falha na operação ("+r.status+")");const error=new Error(message);error.status=r.status;throw error}return data}
function offlineContext(){
 try{const value=JSON.parse(localStorage.getItem("autogestao_context")||"{}");return {branch_id:Number(value.branch_id),pos_id:Number(value.pos_id)};}catch{return {branch_id:0,pos_id:0};}
}
function isNetworkFailure(error){return !navigator.onLine||error instanceof TypeError;}
function isRetryableServerFailure(error){return [408,425,429].includes(error?.status)||Number(error?.status)>=500;}
async function renderOfflineSales(){
 const panel=$("#pos-offline-queue");
 if(!panel)return;
 const result=await window.AutogestaoOfflineStore.list();
 const items=result.items||[],corrupt=!result.ok;
 panel.classList.toggle("hidden",items.length===0&&!corrupt);
 $("#pos-offline-count").textContent=corrupt?"ERRO: fila de vendas ilegível ou armazenamento indisponível. Não troque de filial ou PDV.":items.length+" venda(s) aguardando sincronização";
 $("#pos-offline-list").innerHTML=corrupt?"<li>"+esc(result.error||"Os dados locais não foram alterados. Preserve este dispositivo e solicite análise antes de continuar.")+"</li>":items.map(item=>'<li>Venda de '+new Date(item.created_at).toLocaleString("pt-BR")+' · Caixa #'+esc(item.register_id)+' · '+money(item.total)+' · '+esc(item.status==="blocked"?(item.error||"Revisão necessária"):"Pendente")+'</li>').join("");
 $("#pos-offline-sync").disabled=corrupt||!navigator.onLine||items.length===0;
}
async function queueOfflineSale(body,total){
 const context=offlineContext();
 if(!context.branch_id||!context.pos_id)return false;
 const current=await window.AutogestaoOfflineStore.list();
 if(!current.ok)return false;
 if(current.items.some(item=>item.idempotency_key===body.idempotency_key))return true;
 const saved=await window.AutogestaoOfflineStore.add({
  idempotency_key:body.idempotency_key,register_id:body.register_id,
  branch_id:context.branch_id,pos_id:context.pos_id,payload:body,total,
  created_at:new Date().toISOString(),status:"pending",error:null
 });
 if(!saved)return false;
 await renderOfflineSales();
 return true;
}
async function syncOfflineSales(){
 const stored=await window.AutogestaoOfflineStore.list();
 if(!stored.ok){notice("O armazenamento local de vendas está indisponível. Sincronização bloqueada para preservar os dados.",true);await renderOfflineSales();return;}
 if(!navigator.onLine){notice("Sem conexão. As vendas continuam guardadas neste dispositivo.",true);return;}
 const currentContext=offlineContext(),items=stored.items;
 if(!items.length){await renderOfflineSales();return;}
 for(const item of items){
  if(item.status==="blocked")continue;
  if(item.branch_id!==currentContext.branch_id||item.pos_id!==currentContext.pos_id){
   item.status="blocked";item.error="Filial ou PDV diferente do registro original.";
   if(!await window.AutogestaoOfflineStore.update(item)){notice("Falha ao atualizar a fila local. Os registros foram preservados.",true);break;}
   continue;
  }
  if(item.register_id!==state.registerId||!state.registerId){
   item.status="blocked";item.error="O caixa original não está aberto neste dispositivo.";
   if(!await window.AutogestaoOfflineStore.update(item)){notice("Falha ao atualizar a fila local. Os registros foram preservados.",true);break;}
   continue;
  }
  item.status="syncing";item.error=null;
  if(!await window.AutogestaoOfflineStore.update(item)){notice("Falha ao atualizar a fila local. A sincronização foi interrompida.",true);break;}
  await renderOfflineSales();
  try{
   const sale=await api("/api/sales",{method:"POST",body:JSON.stringify(item.payload)});
   if(!await window.AutogestaoOfflineStore.remove(item.idempotency_key)){
    notice("Venda confirmada pelo servidor, mas não foi possível atualizar a fila local. A próxima tentativa usará a mesma chave de segurança.",true);
    break;
   }
   $("#pos-result").textContent="Venda #"+sale.id+" sincronizada. Total: "+money(sale.total)+".";
  }catch(error){
   if(isNetworkFailure(error)||isRetryableServerFailure(error)){
    item.status="pending";item.error=isNetworkFailure(error)?"Sem conexão. Nova tentativa necessária.":"Servidor temporariamente indisponível (HTTP "+error.status+"). Nova tentativa necessária.";
    if(!await window.AutogestaoOfflineStore.update(item)){notice("Falha temporária e falha ao atualizar a fila local. Preserve este dispositivo.",true);break;}
    notice("Falha temporária. A venda permanece pendente para nova tentativa.",true);
    break;
   }
   item.status="blocked";item.error=error.message||"Falha ao sincronizar.";
   if(!await window.AutogestaoOfflineStore.update(item)){notice("Falha ao registrar o bloqueio da venda. Preserve este dispositivo.",true);break;}
  }
  await renderOfflineSales();
 }
 await renderOfflineSales();
}
$("#pos-offline-sync")?.addEventListener("click",syncOfflineSales);
window.addEventListener("online",()=>{void renderOfflineSales();});
window.addEventListener("offline",()=>{void renderOfflineSales();});
void renderOfflineSales();

function showApp(on){$("#login-panel").classList.toggle("hidden",on);$("#app-panel").classList.toggle("hidden",!on);$("#logout").classList.toggle("hidden",!on)}
function formData(form){return Object.fromEntries(new FormData(form).entries())}
function fillSelect(id,items,label){$(id).innerHTML=items.map(x=>'<option value="'+x.id+'">'+label(x)+'</option>').join("")}
async function loadProducts(){state.products=await api("/api/products");$("#products-list").innerHTML=state.products.map(p=>'<tr><td>'+esc(p.sku)+'</td><td>'+esc(p.description)+'</td><td>'+esc(p.brand||"")+'</td><td>'+esc(p.unit)+'</td></tr>').join("");const opts=state.products;fillSelect("#stock-product",opts,p=>p.sku+" · "+p.description);populatePurchaseProductSelects();if(opts.length&&hasPermission("inventory.read")){await loadStockBalance(opts[0].id)}}
async function loadStockBalance(productId){const s=await api("/api/products/"+productId+"/stock");$("#stock-result").textContent=s.sku+" · "+s.description+" · Saldo: "+s.quantity+" "+s.unit}
async function loadSuppliers(){state.suppliers=await api("/api/suppliers");$("#suppliers-list").innerHTML=state.suppliers.map(s=>'<tr><td>'+esc(s.name)+'</td><td>'+esc(s.document||"")+'</td><td>'+esc(s.phone||"")+'</td></tr>').join("");fillSelect("#purchase-supplier",state.suppliers,s=>s.name);fillSelect("#payable-supplier",state.suppliers,s=>s.name)}
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function populatePurchaseProductSelects(){document.querySelectorAll(".purchase-product").forEach(select=>{const current=select.value;select.innerHTML=state.products.map(p=>'<option value="'+p.id+'">'+esc(p.sku+" · "+p.description)+'</option>').join("");if(state.products.some(p=>String(p.id)===current))select.value=current;});}
function addPurchaseItemRow(){const row=document.createElement("div");row.className="form-grid purchase-item-row";row.innerHTML='<label>Produto<select class="purchase-product" required></select></label><label>Quantidade<input class="purchase-quantity" type="number" min="0.001" step="0.001" required></label><label>Custo unitário<input class="purchase-unit-cost" type="number" min="0" step="0.0001" required></label><button type="button" class="secondary remove-purchase-item">Remover</button>';$("#purchase-items").appendChild(row);populatePurchaseProductSelects();}
$("#add-purchase-item").addEventListener("click",addPurchaseItemRow);
$("#purchase-items").addEventListener("click",e=>{if(e.target.closest(".remove-purchase-item")){const rows=document.querySelectorAll(".purchase-item-row");if(rows.length<=1){notice("A compra precisa ter pelo menos um produto.",true);return;}e.target.closest(".purchase-item-row").remove();}});
function purchaseMoney(value){return new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL"}).format(Number(value||0))}
function purchaseItemsSummary(items){const total=items.reduce((sum,item)=>sum+Number(item.quantity)*Number(item.unit_cost),0);const lines=items.map(item=>{const product=state.products.find(p=>p.id===item.product_id);const name=product?product.sku+" · "+product.description:"Produto #"+item.product_id;const received=Number(item.received_quantity||0);const remaining=Number(item.remaining_quantity??item.quantity);return "<li>"+esc(name)+" | Pedido: "+esc(item.quantity)+" | Recebido: "+received.toFixed(3)+" | Pendente: "+remaining.toFixed(3)+" | Custo: "+purchaseMoney(item.unit_cost)+"</li>"}).join("");return '<details class="purchase-details"><summary>'+items.length+' item(ns) · '+purchaseMoney(total)+'</summary><ul>'+lines+'</ul></details>'}
async function loadPurchases(){const purchases=await api("/api/purchases");$("#purchases-list").innerHTML=purchases.map(p=>{const supplier=state.suppliers.find(s=>s.id===p.supplier_id);const status=p.status==="OPEN"?"Em aberto":p.status==="PARTIALLY_RECEIVED"?"Parcialmente recebida":p.status==="RECEIVED"?"Recebida":p.status==="CANCELLED"?"Cancelada":"Em processamento";const canEdit=p.status==="OPEN"&&hasPermission("purchase.update");const canReceive=(p.status==="OPEN"||p.status==="PARTIALLY_RECEIVED")&&hasPermission("purchase.receive");const actions=(canEdit?'<button type="button" class="secondary" data-edit="'+p.id+'">Editar</button> <button type="button" class="secondary" data-cancel="'+p.id+'">Cancelar</button> ':"")+(canReceive?'<button type="button" data-receive="'+p.id+'">'+(p.status==="PARTIALLY_RECEIVED"?"Receber saldo":"Confirmar recebimento")+'</button>':"");const receipts=(p.receipts||[]).map(r=>'<li>Recebimento #'+r.id+' · '+esc(r.branch_name||"LEGACY_UNASSIGNED")+' · '+esc(new Date(r.received_at).toLocaleString("pt-BR"))+' · '+r.items.length+' linha(s)</li>').join("");return '<tr><td>'+esc(p.number)+'</td><td>'+esc(supplier?supplier.name:"Fornecedor não localizado")+'</td><td>'+purchaseItemsSummary(p.items)+(receipts?'<details class="purchase-details"><summary>'+p.receipts.length+' recebimento(s)</summary><ul>'+receipts+'</ul></details>':"")+'</td><td>'+esc(status)+'</td><td>'+actions+'</td></tr>';}).join("");}
function openPurchaseReceiptForm(p){state.receivingPurchaseId=p.id;state.receivingIdempotencyKey=(window.crypto&&crypto.randomUUID)?crypto.randomUUID():"recv-"+Date.now()+"-"+Math.random().toString(36).slice(2);$("#purchase-receive-title").textContent="Receber compra "+p.number;$("#purchase-receive-items").innerHTML=p.items.filter(item=>Number(item.remaining_quantity??item.quantity)>0).map(item=>{const product=state.products.find(x=>x.id===item.product_id);const remaining=Number(item.remaining_quantity??item.quantity);return '<div class="form-grid purchase-receive-row" data-purchase-item-id="'+item.id+'"><label>Produto · '+esc(product?product.sku+" · "+product.description:"Produto #"+item.product_id)+'<input class="purchase-receive-quantity" type="number" min="0" max="'+remaining.toFixed(3)+'" step="0.001" value="'+remaining.toFixed(3)+'" required></label><p class="hint">Pedido: '+esc(item.quantity)+' · Já recebido: '+esc(item.received_quantity||"0.000")+' · Pendente: '+remaining.toFixed(3)+'</p></div>';}).join("");$("#purchase-receive-notes").value="";$("#purchase-receive-panel").classList.remove("hidden");}
function closePurchaseReceiptForm(){$("#purchase-receive-panel").classList.add("hidden");state.receivingPurchaseId=null;state.receivingIdempotencyKey=null;}
$("#purchase-receive-cancel").addEventListener("click",closePurchaseReceiptForm);
$("#purchase-receive-form").addEventListener("submit",async e=>{e.preventDefault();if(!state.receivingPurchaseId)return;try{const items=[...document.querySelectorAll(".purchase-receive-row")].map(row=>({purchase_item_id:Number(row.dataset.purchaseItemId),quantity:row.querySelector(".purchase-receive-quantity").value})).filter(item=>Number(item.quantity)>0);if(!items.length)throw new Error("Informe ao menos uma quantidade para receber.");const notes=$("#purchase-receive-notes").value.trim();const p=await api("/api/purchases/"+state.receivingPurchaseId+"/receive",{method:"POST",body:JSON.stringify({items,notes:notes||null,idempotency_key:state.receivingIdempotencyKey})});$("#purchase-result").textContent=p.status==="RECEIVED"?"Compra "+p.number+" totalmente recebida.":"Recebimento parcial da compra "+p.number+" registrado. Saldo pendente atualizado.";closePurchaseReceiptForm();await loadPurchases();notice("Recebimento registrado na filial e no PDV ativos.");}catch(err){notice(err.message,true)}});
async function loadPermissionUsers(){
  const [users,catalog]=await Promise.all([
    api("/api/users"),
    api("/api/permissions/catalog")
  ]);
  state.permissionUsers=users;
  state.permissionCatalog=catalog.permissions||[];
  $("#user-permission-target").innerHTML=users.map(u=>'<option value="'+u.id+'">'+esc(u.username)+' · '+esc(u.role)+'</option>').join("");
  if(!users.length){
    state.selectedPermissionUserId=null;
    $("#user-permission-summary").textContent="Nenhum funcionário cadastrado.";
    $("#permission-grants-list").textContent="";
    $("#permission-effective-list").textContent="";
    return;
  }
  const selected=users.find(u=>String(u.id)===String(state.selectedPermissionUserId))||users[0];
  state.selectedPermissionUserId=selected.id;
  $("#user-permission-target").value=String(selected.id);
  await loadUserPermissions(selected.id);
}

async function loadUserPermissions(userId){
  const data=await api("/api/users/"+userId+"/permissions");
  state.selectedPermissionUserId=userId;
  $("#user-permission-summary").textContent="Funcionário: "+data.username+" | Perfil: "+data.role+" | Versão de permissões: "+data.permissions_version;
  const active=new Set(data.effective_permissions||[]);
  $("#permission-code").innerHTML=state.permissionCatalog
    .filter(code=>!active.has(code))
    .map(code=>'<option value="'+esc(code)+'">'+esc(code)+'</option>').join("");
  const ownerTarget=data.role==="owner";
  $("#permission-grant-form").classList.toggle("hidden",ownerTarget);
  $("#permission-grants-list").innerHTML=ownerTarget
    ? "O perfil OWNER já possui todas as permissões."
    : (data.grants||[]).map(grant=>'<div class="result"><strong>'+esc(grant.permission_code)+'</strong><p>'+esc(grant.reason||"")+'</p><small>Concedida em '+new Date(grant.granted_at).toLocaleString("pt-BR")+'</small> <button type="button" class="secondary" data-permission-revoke="'+esc(grant.permission_code)+'">Revogar</button></div>').join("")||"Nenhuma permissão adicional ativa.";
  $("#permission-effective-list").textContent=(data.effective_permissions||[]).join(" · ");
}

$("#user-permission-target").addEventListener("change",async()=>{
  try{await loadUserPermissions(Number($("#user-permission-target").value))}
  catch(error){notice(error.message,true)}
});

$("#permission-grant-form").addEventListener("submit",async event=>{
  event.preventDefault();
  try{
    const userId=Number($("#user-permission-target").value);
    const permissionCode=$("#permission-code").value;
    const reason=$("#permission-reason").value.trim();
    await api("/api/users/"+userId+"/permissions",{method:"POST",body:JSON.stringify({permission_code:permissionCode,reason})});
    $("#permission-reason").value="";
    await loadUserPermissions(userId);
    notice("Permissão concedida. As sessões anteriores do funcionário foram invalidadas.");
  }catch(error){notice(error.message,true)}
});

$("#permission-grants-list").addEventListener("click",async event=>{
  const button=event.target.closest("[data-permission-revoke]");
  if(!button)return;
  const userId=Number($("#user-permission-target").value);
  const permissionCode=button.dataset.permissionRevoke;
  const reason=$("#permission-reason").value.trim();
  if(reason.length<3){notice("Informe uma justificativa com pelo menos 3 caracteres para revogar.",true);return}
  try{
    await api("/api/users/"+userId+"/permissions/"+encodeURIComponent(permissionCode),{
      method:"DELETE",body:JSON.stringify({reason})
    });
    $("#permission-reason").value="";
    await loadUserPermissions(userId);
    notice("Permissão revogada. As sessões anteriores do funcionário foram invalidadas.");
  }catch(error){notice(error.message,true)}
});

async function refresh(){
  $("#csv-import-panel").classList.toggle("hidden",!hasPermission("product.import"));
 if(hasPermission("product.read"))await loadProducts();
 if(hasPermission("supplier.manage"))await loadSuppliers();
 if(hasPermission("inventory.read")&&!hasPermission("product.read")){const products=await api("/api/selection/products");fillSelect("#stock-product",products,p=>p.sku+" · "+p.description);if(products.length)await loadStockBalance(products[0].id)}
 if((hasPermission("purchase.create")||hasPermission("payable.create"))&&!hasPermission("supplier.manage")){const suppliers=await api("/api/selection/suppliers");if(hasPermission("purchase.create"))fillSelect("#purchase-supplier",suppliers,s=>s.name);if(hasPermission("payable.create"))fillSelect("#payable-supplier",suppliers,s=>s.name)}
 if(hasPermission("purchase.create")&&!hasPermission("product.read")){state.products=await api("/api/selection/products");populatePurchaseProductSelects()}
 if(hasPermission("purchase.read"))await loadPurchases();
 if(hasPermission("user.manage")&&window.__autogestaoRole==="owner")await loadPermissionUsers();
 updateDiversosAccess();renderPosOptions();if(hasPermission("cash.read.own_pos")||hasPermission("cash.close.own")||hasPermission("cash.close.others"))await refreshCashRegister();if(hasPermission("sale.create"))renderPosCart();showApp(true);
 if(window.matchMedia("(max-width: 720px)").matches){const posTab=document.querySelector('nav button[data-tab="pos"]');if(posTab)posTab.click();}
}
$("#login-form").addEventListener("submit",async e=>{e.preventDefault();try{const d=await api("/api/auth/login",{method:"POST",body:JSON.stringify(formData(e.target))});state.token=d.access_token;localStorage.setItem("autogestao_token",state.token);await refresh();notice("Acesso autorizado.")}catch(err){notice(err.message,true)}});
$("#logout").onclick=()=>{state.token="";localStorage.removeItem("autogestao_token");showApp(false)};
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("hidden",x.id!=="tab-"+b.dataset.tab));notice("");if(b.dataset.tab==="discounts")loadDiscountLimits();if(b.dataset.tab==="sales")loadSales();if(b.dataset.tab==="payables")loadPayables();if(b.dataset.tab==="diversos")loadManualSales()});
function salesDateTime(value){
 const parsed=new Date(value);
 return Number.isNaN(parsed.getTime())?String(value||""):new Intl.DateTimeFormat("pt-BR",{dateStyle:"short",timeStyle:"short"}).format(parsed);
}
function salePaymentSummary(payments){
 return payments.map(p=>esc(p.method==="DINHEIRO"?"Dinheiro":p.method==="PIX"?"PIX":"Cartão")+(p.machine?" · "+esc(p.machine):"")+" "+money(p.amount)).join("<br>");
}
async function loadSalesReport(filters={}){
 try{
  const query=new URLSearchParams();
  if(filters.date_from)query.set("date_from",filters.date_from);
  if(filters.date_to)query.set("date_to",filters.date_to);
  const report=await api("/api/reports/sales?"+query.toString());
  $("#sales-report-summary").textContent="Vendas: "+report.sales_count+" | Faturamento bruto: "+money(report.subtotal)+" | Descontos: "+money(report.discount_total)+" | Faturamento líquido: "+money(report.total)+" | Ticket médio: "+money(report.average_ticket);
  $("#sales-report-payments").innerHTML=report.payments.map(p=>'<tr><td>'+esc(p.method==="DINHEIRO"?"Dinheiro":p.method==="PIX"?"PIX":"Cartão")+'</td><td>'+esc(p.machine||"")+'</td><td>'+money(p.total)+'</td></tr>').join("")||'<tr><td colspan="3">Sem pagamentos no período.</td></tr>';
  $("#sales-report-operators").innerHTML=report.operators.map(o=>'<tr><td>'+esc(o.operator)+'</td><td>'+o.sales_count+'</td><td>'+money(o.discount_total)+'</td><td>'+money(o.total)+'</td></tr>').join("")||'<tr><td colspan="4">Sem vendas no período.</td></tr>';
 }catch(err){$("#sales-report-summary").textContent=err.message;notice(err.message,true)}
}
async function loadSales(filters={}){
 try{
  const query=new URLSearchParams();
  if(filters.date_from)query.set("date_from",filters.date_from);
  if(filters.date_to)query.set("date_to",filters.date_to);
  query.set("limit","200");
  state.sales=await api("/api/sales?"+query.toString());
  $("#sales-list").innerHTML=state.sales.map(s=>'<tr><td>#'+s.id+'</td><td>'+esc(salesDateTime(s.created_at))+'</td><td>'+esc(s.operator)+'</td><td>'+s.items.length+'</td><td>'+money(s.total)+'</td><td>'+salePaymentSummary(s.payments)+'</td><td><button type="button" class="secondary" data-print-sale="'+s.id+'">Imprimir</button></td></tr>').join("");
  $("#sales-result").textContent=state.sales.length+" venda(s) encontrada(s).";
  if(hasPermission("report.branch.read"))await loadSalesReport(filters);
 }catch(err){$("#sales-result").textContent=err.message;notice(err.message,true)}
}
function printSaleReceipt(sale){
 if(!sale){notice("Venda não localizada para impressão.",true);return;}
 const popup=window.open("","_blank","width=420,height=720");
 if(!popup){notice("O navegador bloqueou a janela de impressão. Autorize pop-ups para este sistema.",true);return;}
 const rows=sale.items.map(item=>'<tr><td>'+esc(item.sku)+" · "+esc(item.description)+'</td><td>'+esc(item.quantity)+'</td><td>'+money(item.line_total)+'</td></tr>').join("");
 const payments=sale.payments.map(p=>'<p>'+esc(p.method)+(p.machine?" · "+esc(p.machine):"")+': '+money(p.amount)+'</p>').join("");
 popup.document.write('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Comprovante não fiscal</title><style>body{font:14px Arial,sans-serif;margin:24px;color:#111}h1,h2,p{text-align:center}table{width:100%;border-collapse:collapse;margin:16px 0}th,td{border-bottom:1px solid #ccc;padding:7px;text-align:left}.total{font-size:18px;font-weight:bold;text-align:right}.warning{border:2px solid #111;padding:8px;font-weight:bold;text-align:center}@media print{button{display:none}}</style></head><body><h1>SERMAX AUTOGESTÃO</h1><p class="warning">COMPROVANTE NÃO FISCAL</p><h2>Venda #'+sale.id+'</h2><p>Data: '+esc(salesDateTime(sale.created_at))+'</p><p>Operador: '+esc(sale.operator)+'</p><table><thead><tr><th>Produto</th><th>Qtd.</th><th>Total</th></tr></thead><tbody>'+rows+'</tbody></table><p>Subtotal: '+money(sale.subtotal)+'</p><p>Descontos: '+money(sale.discount_total)+'</p><p class="total">Total: '+money(sale.total)+'</p><h3>Pagamentos</h3>'+payments+'<p class="warning">DOCUMENTO SEM VALOR FISCAL</p><button onclick="window.print()">Imprimir</button></body></html>');
 popup.document.close();popup.focus();
}
$("#sales-filter-form").addEventListener("submit",e=>{e.preventDefault();loadSales(formData(e.target));});
$("#sales-clear-filter").addEventListener("click",()=>{$("#sales-filter-form").reset();loadSales();});
$("#sales-list").addEventListener("click",e=>{const button=e.target.closest("[data-print-sale]");if(button)printSaleReceipt(state.sales.find(item=>item.id===Number(button.dataset.printSale)));});
async function loadDiscountLimits(){
 try{
  const users=await api("/api/users/discount-limits");
  $("#discount-users-list").innerHTML=users.map(u=>'<tr><td>'+esc(u.username)+'</td><td>'+esc(u.role)+'</td><td>'+esc(u.discount_limit_pct)+'</td><td>'+(u.active?"Ativo":"Inativo")+'</td></tr>').join("");
  fillSelect("#discount-user",users.filter(u=>u.active),u=>u.username+" · "+u.role+" · "+u.discount_limit_pct+"%");
  const selected=users.find(u=>String(u.id)===$("#discount-user").value)||users.find(u=>u.active);
  if(selected){$("#discount-user").value=String(selected.id);$("#discount-limit-value").value=selected.discount_limit_pct;}
  $("#discount-limit-result").textContent="Limites carregados.";
 }catch(err){$("#discount-limit-result").textContent=err.message;notice(err.message,true)}
}
$("#discount-user").addEventListener("change",async()=>{try{const users=await api("/api/users/discount-limits");const u=users.find(x=>String(x.id)===$("#discount-user").value);if(u)$("#discount-limit-value").value=u.discount_limit_pct;}catch(err){notice(err.message,true)}});
$("#discount-limit-form").addEventListener("submit",async e=>{
 e.preventDefault();
 try{const userId=$("#discount-user").value;const value=$("#discount-limit-value").value;const result=await api("/api/users/"+userId+"/discount-limit",{method:"PATCH",body:JSON.stringify({discount_limit_pct:value})});$("#discount-limit-result").textContent="Limite de "+result.username+" salvo em "+result.discount_limit_pct+"%.";await loadDiscountLimits();notice("Limite de desconto atualizado.");}
 catch(err){notice(err.message,true)}
});

$("#csv-import-preview").addEventListener("click",async()=>{
  const file=$("#csv-import-file").files[0];
  if(!file){notice("Selecione um arquivo CSV.",true);return;}
  if(file.size>2*1024*1024){notice("O arquivo excede o limite de 2 MB.",true);return;}
  try{
    const content=await file.text();
    const result=await api("/api/products/import-preview",{method:"POST",body:JSON.stringify({csv_content:content})});
    state.csvImportContent=content;state.csvImportPreview=result;
    $("#csv-import-summary").textContent=result.valid_rows+" linha(s) válida(s), "+result.error_count+" erro(s), "+result.total_rows+" linha(s) analisada(s).";
    $("#csv-import-errors").textContent=(result.errors||[]).join("\\n")||"Nenhum erro encontrado.";
    $("#csv-import-errors").classList.toggle("hidden",!result.error_count);
    $("#csv-import-table").innerHTML=(result.preview||[]).map(row=>"<tr><td>"+esc(row.row)+"</td><td>"+esc(row.sku)+"</td><td>"+esc(row.description)+"</td><td>"+esc(row.barcode||"")+"</td><td>"+money(row.sale_price)+"</td><td>"+esc(row.initial_stock)+"</td></tr>").join("");
    $("#csv-import-confirm").disabled=result.error_count>0||result.valid_rows===0;
    $("#csv-import-result").classList.remove("hidden");
    notice("Prévia concluída. Confira os dados antes de importar.");
  }catch(err){state.csvImportContent=null;state.csvImportPreview=null;notice(err.message,true)}
});
$("#csv-import-confirm").addEventListener("click",async()=>{
  if(!state.csvImportContent||!state.csvImportPreview||state.csvImportPreview.error_count>0){notice("Faça uma prévia sem erros antes de importar.",true);return;}
  const button=$("#csv-import-confirm");button.disabled=true;
  try{
    const result=await api("/api/products/import",{method:"POST",body:JSON.stringify({csv_content:state.csvImportContent})});
    $("#csv-import-summary").textContent=result.created_count+" produto(s) importado(s), "+result.initial_stock_movements+" saldo(s) inicial(is) registrado(s).";
    $("#csv-import-confirm").classList.add("hidden");
    state.csvImportContent=null;state.csvImportPreview=null;
    await loadProducts();
    notice("Importação concluída. Confira a lista de produtos e os saldos.");
  }catch(err){notice(err.message,true);button.disabled=false}
});
$("#csv-import-file").addEventListener("change",()=>{
  state.csvImportContent=null;state.csvImportPreview=null;
  $("#csv-import-result").classList.add("hidden");$("#csv-import-confirm").classList.remove("hidden");
  $("#csv-import-confirm").disabled=true;
});

$("#product-form").onsubmit=async e=>{e.preventDefault();try{await api("/api/products",{method:"POST",body:JSON.stringify(formData(e.target))});e.target.reset();await loadProducts();notice("Produto cadastrado.")}catch(err){notice(err.message,true)}};
$("#supplier-form").onsubmit=async e=>{e.preventDefault();try{await api("/api/suppliers",{method:"POST",body:JSON.stringify(formData(e.target))});e.target.reset();await loadSuppliers();notice("Fornecedor cadastrado.")}catch(err){notice(err.message,true)}};
$("#stock-form").onsubmit=async e=>{e.preventDefault();try{const d=formData(e.target),id=d.product_id;delete d.product_id;if(!d.unit_cost)d.unit_cost=null;await api("/api/products/"+id+"/inventory/movements",{method:"POST",body:JSON.stringify(d)});const s=await api("/api/products/"+id+"/stock");$("#stock-result").textContent=s.sku+" · "+s.description+" · Saldo: "+s.quantity+" "+s.unit;notice("Movimento registrado.")}catch(err){notice(err.message,true)}};
$("#stock-product").onchange=async e=>{if(!e.target.value)return;try{await loadStockBalance(e.target.value)}catch(err){notice(err.message,true)}};
$("#purchase-form").onsubmit=async e=>{e.preventDefault();try{const d=formData(e.target);const items=[...document.querySelectorAll(".purchase-item-row")].map(row=>({product_id:Number(row.querySelector(".purchase-product").value),quantity:row.querySelector(".purchase-quantity").value,unit_cost:row.querySelector(".purchase-unit-cost").value}));if(!items.length||items.some(item=>!item.product_id||!item.quantity||!item.unit_cost))throw new Error("Preencha todos os campos dos produtos.");const body={supplier_id:Number(d.supplier_id),number:d.number,notes:d.notes||null,items};const editing=state.editingPurchaseId;const p=await api(editing?"/api/purchases/"+editing:"/api/purchases",{method:editing?"PUT":"POST",body:JSON.stringify(body)});$("#purchase-result").textContent="Compra "+p.number+(editing?" atualizada":" salva")+" em aberto com "+p.items.length+" item(ns). O estoque ainda não foi alterado.";state.editingPurchaseId=null;e.target.reset();$("#purchase-form button[type=submit]").textContent="Salvar compra em aberto";$("#purchase-items").innerHTML="";
addPurchaseItemRow();await loadPurchases();notice("Compra salva. Confirme o recebimento quando a mercadoria chegar.")}catch(err){notice(err.message,true)}};
$("#purchases-list").addEventListener("click",async e=>{
 const edit=e.target.closest("button[data-edit]"),cancel=e.target.closest("button[data-cancel]"),receive=e.target.closest("button[data-receive]");
 if(edit){try{const p=await api("/api/purchases/"+edit.dataset.edit);if(p.status!=="OPEN")throw new Error("Somente compras em aberto podem ser alteradas.");state.editingPurchaseId=p.id;$("#purchase-supplier").value=String(p.supplier_id);$("#purchase-form [name=number]").value=p.number;$("#purchase-form [name=notes]").value=p.notes||"";$("#purchase-items").innerHTML="";for(const item of p.items){addPurchaseItemRow();const row=document.querySelector("#purchase-items .purchase-item-row:last-child");row.querySelector(".purchase-product").value=String(item.product_id);row.querySelector(".purchase-quantity").value=item.quantity;row.querySelector(".purchase-unit-cost").value=item.unit_cost;}$("#purchase-form button[type=submit]").textContent="Salvar alterações";$("#purchase-result").textContent="Editando compra "+p.number+". O estoque permanece inalterado.";document.querySelector('[data-tab="purchases"]').click();}catch(err){notice(err.message,true)}return;}
 if(cancel){if(!window.confirm("Cancelar esta compra? O registro será preservado e o estoque não será alterado."))return;cancel.disabled=true;try{const result=await api("/api/purchases/"+cancel.dataset.cancel,{method:"DELETE"});$("#purchase-result").textContent=result.message;await loadPurchases();notice("Compra cancelada e registrada no histórico.");}catch(err){notice(err.message,true);cancel.disabled=false}return;}
 if(!receive)return;receive.disabled=true;try{const p=await api("/api/purchases/"+receive.dataset.receive);openPurchaseReceiptForm(p);receive.disabled=false;}catch(err){notice(err.message,true);receive.disabled=false}
});
addPurchaseItemRow();
if(state.token){refresh().then(()=>notice("Sessão restaurada.")).catch(()=>{state.token="";localStorage.removeItem("autogestao_token");showApp(false)})}else showApp(false);

function money(value){return new Intl.NumberFormat("pt-BR",{style:"currency",currency:"BRL"}).format(Number(value||0))}
function posTotals(){let subtotal=0,discount=0;for(const item of state.posCart){subtotal+=item.quantity*item.unit_price;discount+=item.discount;}return {subtotal,discount,total:subtotal-discount};}
function renderPosCart(){
 const body=$("#pos-cart");
 body.innerHTML=state.posCart.map((item,index)=>'<tr><td>'+esc(item.sku+" · "+item.description)+'</td><td><input class="pos-cart-quantity" aria-label="Quantidade de '+esc(item.description)+'" data-pos-quantity="'+index+'" type="number" min="0.001" step="0.001" value="'+item.quantity.toFixed(3)+'"></td><td>'+money(item.unit_price)+'</td><td>'+money(item.discount)+'</td><td>'+money(item.quantity*item.unit_price-item.discount)+'</td><td><button type="button" class="secondary" data-pos-remove="'+index+'">Remover</button></td></tr>').join("");
 const t=posTotals();
 const count=state.posCart.reduce((sum,item)=>sum+Number(item.quantity),0);
 $("#pos-total").textContent="Total da venda: "+money(t.total);
 const countNode=$("#pos-cart-count");if(countNode)countNode.textContent=state.posCart.length+" produto(s) · "+count.toLocaleString("pt-BR")+" unidade(s)";
 const emptyNode=$("#pos-empty-cart");if(emptyNode)emptyNode.classList.toggle("hidden",state.posCart.length>0);
 const rows=[...document.querySelectorAll("#pos-payment-rows .pos-payment-row")];
 if(rows.length===1)rows[0].querySelector("[name=amount]").value=t.total.toFixed(2);
 updatePaymentTotal();
}
function renderPosOptions(){
 $("#pos-product-options").innerHTML=state.products.map(p=>'<option value="'+esc(p.sku)+'" label="'+esc(p.description+" | "+(p.barcode||"sem código"))+'"></option>').join("");
}
async function refreshCashRegister(){
 const canRead=hasPermission("cash.read.own_pos");
 const current=await api(canRead?"/api/cash-registers/current":"/api/cash-registers/closable");
 state.registerId=current.id||null;
 if(canRead){const opened=current.status==="OPEN";$("#cash-status").textContent=opened?"Caixa #"+current.id+" aberto por "+current.opened_by+" desde "+new Date(current.opened_at).toLocaleString("pt-BR"):"Caixa fechado.";const mobile=$("#pos-mobile-cash");if(mobile)mobile.textContent=opened?"CAIXA ABERTO":"CAIXA FECHADO";}
 const canOpen=hasPermission("cash.open");
 $("#cash-open").disabled=!canOpen||!!state.registerId;
 $("#cash-open-primary").classList.toggle("hidden",!!state.registerId||!canOpen);
 $("#cash-close").disabled=!state.registerId;
}
async function openCashRegister(){
 try{
  const opening_float=$("#cash-opening-float").value||"0.00";
  const r=await api("/api/cash-registers",{method:"POST",body:JSON.stringify({opening_float})});
  state.registerId=r.id;
  await refreshCashRegister();
  notice("Caixa aberto. Inicie o atendimento.");
 }catch(err){notice(err.message,true)}
}
$("#cash-open").addEventListener("click",openCashRegister);
$("#cash-open-primary").addEventListener("click",openCashRegister);
$("#cash-close").addEventListener("click",async()=>{
 if(!state.registerId)return;
 if(!window.confirm("Fechar o caixa agora?"))return;
 try{const reason=$("#cash-close-reason").value.trim();const r=await api("/api/cash-registers/"+state.registerId+"/close",{method:"POST",body:JSON.stringify(reason?{reason}:{})});state.registerId=null;$("#cash-close-reason").value="";await refreshCashRegister();$("#pos-result").textContent="Fechamento do caixa #"+r.id+" | Dinheiro em vendas: "+money(r.cash_sales)+" | PIX: "+money(r.pix_sales)+" | Cartões: "+money(r.card_sales)+" | Suprimentos: "+money(r.supplies)+" | Sangrias: "+money(r.withdrawals)+" | Dinheiro esperado no caixa: "+money(r.expected_cash)+(r.close_reason?" | Justificativa: "+r.close_reason:"");notice("Fechamento registrado.");}
 catch(err){notice(err.message,true)}
});
$("#pos-add-form").addEventListener("submit",e=>{
 e.preventDefault();
 const term=$("#pos-product-search").value.trim().toLowerCase();
 const exact=state.products.find(p=>p.sku.toLowerCase()===term||(p.barcode||"").toLowerCase()===term);
 const matches=exact?[exact]:state.products.filter(p=>p.description.toLowerCase().includes(term)||p.sku.toLowerCase().includes(term)||(p.barcode||"").toLowerCase().includes(term));
 const product=matches.length===1?matches[0]:null;
 if(!product){notice(matches.length>1?"Há vários produtos com esse nome. Digite o SKU ou leia o código de barras.":"Produto não localizado. Confira o nome, SKU ou código de barras.",true);return;}
 const d=formData(e.target),quantity=Number(d.quantity),discount=Number(d.discount||0),unit_price=Number(product.sale_price||0);
 if(!Number.isFinite(quantity)||quantity<=0||!Number.isFinite(discount)||discount<0){notice("Quantidade ou desconto inválido.",true);return;}
 const gross=quantity*unit_price;
 if(discount>gross){notice("Desconto maior que o valor do item.",true);return;}
 state.posSaleIdempotencyKey=null;state.posCart.push({product_id:product.id,sku:product.sku,description:product.description,quantity,unit_price,discount});
 $("#pos-product-search").value="";e.target.elements.quantity.value="1.000";e.target.elements.discount.value="0.00";
 renderPosCart();$("#pos-product-search").focus();notice("Produto adicionado ao carrinho.");
});
$("#pos-cart").addEventListener("change",e=>{const field=e.target.closest("[data-pos-quantity]");if(!field)return;const index=Number(field.dataset.posQuantity),quantity=Number(field.value);if(!Number.isFinite(quantity)||quantity<=0){notice("Informe uma quantidade maior que zero.",true);renderPosCart();return;}state.posSaleIdempotencyKey=null;state.posCart[index].quantity=quantity;renderPosCart();});
$("#pos-cart").addEventListener("click",e=>{
 const btn=e.target.closest("[data-pos-remove]");if(!btn)return;
 state.posSaleIdempotencyKey=null;state.posCart.splice(Number(btn.dataset.posRemove),1);renderPosCart();
});
$("#pos-clear-cart").addEventListener("click",()=>{if(!state.posCart.length)return;if(!window.confirm("Limpar todos os produtos desta venda?"))return;state.posSaleIdempotencyKey=null;state.posCart=[];renderPosCart();notice("Venda limpa.");});
$("#pos-start-payment").addEventListener("click",()=>{if(!state.registerId){notice("Abra o caixa antes de finalizar a venda.",true);return;}if(!state.posCart.length){notice("Adicione produtos ao carrinho.",true);return;}$("#pos-payment-stage").classList.add("payment-active");$("#pos-start-payment").classList.add("hidden");});
$("#pos-payment-back").addEventListener("click",()=>{$("#pos-payment-stage").classList.remove("payment-active");$("#pos-start-payment").classList.remove("hidden");});
document.querySelector(".pos-bottom-nav").addEventListener("click",event=>{const button=event.target.closest("[data-pos-nav]");if(!button)return;const action=button.dataset.posNav;if(action==="history"){document.querySelector('[data-tab="sales"]').click();return;}if(action==="menu"){document.body.classList.toggle("mobile-menu-open");return;}if(action==="client"){notice("Cadastro e seleção de clientes ainda não estão disponíveis no PDV.");return;}if(action==="receipt"){printSaleReceipt(state.lastSale);}});
$("#pos-payment-form").addEventListener("submit",async e=>{
 e.preventDefault();
 if(!state.registerId){notice("Abra o caixa antes de finalizar a venda.",true);return;}
 if(!state.posCart.length){notice("Adicione produtos ao carrinho.",true);return;}
 const total=posTotals().total;
 const payments=[...document.querySelectorAll("#pos-payment-rows .pos-payment-row")].map(row=>({
  method:row.querySelector("[name=method]").value,
  amount:Number(row.querySelector("[name=amount]").value||0).toFixed(2),
  machine:row.querySelector("[name=machine]").value.trim()||null
 }));
 const paidCents=payments.reduce((sum,p)=>sum+Math.round(Number(p.amount)*100),0);
 if(payments.some(p=>Number(p.amount)<=0)||paidCents!==Math.round(total*100)){notice("A soma das formas de pagamento deve ser igual ao total da venda.",true);return;}
 if(!state.posSaleIdempotencyKey)state.posSaleIdempotencyKey="pos-"+Date.now()+"-"+Math.random().toString(36).slice(2,12);
  const body={idempotency_key:state.posSaleIdempotencyKey,register_id:state.registerId,items:state.posCart.map(x=>({product_id:x.product_id,quantity:x.quantity.toFixed(3),discount:x.discount.toFixed(2)})),payments};
 try{
  let sale;
  try{sale=await api("/api/sales",{method:"POST",body:JSON.stringify(body)});}
  catch(err){
   if(!err.message.toLowerCase().includes("autorização"))throw err;
   const username=window.prompt("Desconto acima do limite. Usuário administrador ou proprietário:");
   if(!username)throw err;
   const password=window.prompt("Senha do responsável para autorizar o desconto:");
   if(!password)throw err;
   body.discount_authorizer_username=username;body.discount_authorizer_password=password;
   sale=await api("/api/sales",{method:"POST",body:JSON.stringify(body)});
  }
  state.lastSale=sale;state.posSaleIdempotencyKey=null;$("#pos-result").textContent="Venda #"+sale.id+" registrada. Total: "+money(sale.total)+". Operador: "+sale.operator+".";
  state.posCart=[];renderPosCart();$("#pos-payment-stage").classList.remove("payment-active");$("#pos-start-payment").classList.remove("hidden");e.target.reset();document.querySelectorAll("#pos-payment-rows .pos-payment-row").forEach((row,index)=>{if(index>0)row.remove();});updatePaymentTotal();await refreshCashRegister();await loadProducts();notice("Venda registrada e estoque atualizado.");
 }catch(err){
  if(isNetworkFailure(err)&&!body.discount_authorizer_username){
   const saved=await queueOfflineSale(body,total);
   if(saved){
    state.posCart=[];state.posSaleIdempotencyKey=null;renderPosCart();
    $("#pos-payment-stage").classList.remove("payment-active");$("#pos-start-payment").classList.remove("hidden");
    notice("Venda salva neste dispositivo. Aguardando sincronização.",true);
    return;
   }
   notice("Sem conexão e sem espaço para guardar a venda. Mantenha esta tela aberta e tente novamente.",true);
   return;
  }
  notice(err.message,true);
 }
});

function updatePaymentTotal(){
 const rows=[...document.querySelectorAll("#pos-payment-rows .pos-payment-row")];
 const paid=rows.reduce((sum,row)=>sum+Number(row.querySelector("[name=amount]").value||0),0);
 $("#pos-payment-total").textContent="Pagamentos informados: "+money(paid);
 rows.forEach(row=>row.querySelector(".remove-payment").disabled=rows.length===1);
}
function addPaymentRow(){
 const row=document.createElement("div");
 row.className="form-grid pos-payment-row";
 row.innerHTML='<label>Forma<select name="method"><option value="DINHEIRO">Dinheiro</option><option value="PIX">PIX</option><option value="CARTAO">Cartão</option></select></label><label>Valor do pagamento (R$)<input name="amount" type="number" min="0.01" step="0.01" required></label><label>Máquina de cartão<input name="machine" maxlength="80"></label><button type="button" class="secondary remove-payment">Remover</button>';
 $("#pos-payment-rows").appendChild(row);
 updatePaymentTotal();
}
$("#add-payment").addEventListener("click",addPaymentRow);
$("#pos-payment-rows").addEventListener("click",e=>{
 const remove=e.target.closest(".remove-payment");if(!remove)return;
 remove.closest(".pos-payment-row").remove();updatePaymentTotal();
});
$("#pos-payment-rows").addEventListener("input",updatePaymentTotal);
$("#pos-payment-rows").addEventListener("change",updatePaymentTotal);

$("#cash-movement-form").addEventListener("submit",async e=>{
 e.preventDefault();if(!state.registerId){notice("Abra o caixa antes de registrar sangria ou suprimento.",true);return;}
 try{const d=formData(e.target);await api("/api/cash-registers/"+state.registerId+"/movements",{method:"POST",body:JSON.stringify(d)});e.target.reset();notice("Movimento de caixa registrado.");}
 catch(err){notice(err.message,true)}
});


function localDateISO(){const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");}

function printPayables(){
 const rows=state.payables||[];
 const today=localDateISO();
 const body=rows.map(p=>{
  const overdue=p.status==="OPEN"&&p.due_date<today;
  const status=overdue?"Vencido":p.status==="OPEN"?"Em aberto":p.status==="PAID"?"Pago":"Cancelado";
  return "<tr><td>"+esc(p.due_date)+"</td><td>"+esc(p.supplier_name)+"</td><td>"+esc(p.description)+"</td><td>"+esc(p.document_number||"")+"</td><td>"+money(p.amount)+"</td><td>"+esc(status)+"</td><td>"+esc(p.payment_method||"")+"</td></tr>";
 }).join("");
 const popup=window.open("","_blank","width=1000,height=720");
 if(!popup){notice("O navegador bloqueou a janela de impressão. Autorize pop-ups para este sistema.",true);return;}
 popup.document.write('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Contas a pagar</title><style>body{font:12px Arial,sans-serif;margin:24px;color:#111}h1,p{text-align:center}table{width:100%;border-collapse:collapse;margin-top:20px}th,td{border:1px solid #bbb;padding:7px;text-align:left}th{background:#eee}.value{text-align:right}@media print{button{display:none}}</style></head><body><h1>SERMAX AUTOGESTÃO</h1><h2>Relatório de contas a pagar</h2><p>Emitido em '+esc(today)+'</p><table><thead><tr><th>Vencimento</th><th>Fornecedor</th><th>Descrição</th><th>Documento</th><th>Valor</th><th>Status</th><th>Pagamento</th></tr></thead><tbody>'+body+'</tbody></table><p>'+rows.length+' título(s) listado(s).</p><button onclick="window.print()">Imprimir</button></body></html>');
 popup.document.close();popup.focus();
}
$("#payable-print").addEventListener("click",printPayables);

async function loadPayables(filters={}){
 try{
  const query=new URLSearchParams();
  if(filters.status)query.set("status",filters.status);
  if(filters.due_from)query.set("due_from",filters.due_from);
  if(filters.due_to)query.set("due_to",filters.due_to);
  const rows=await api("/api/finance/payables?"+query.toString());
  state.payables=rows;
  const today=localDateISO();
  const totals=rows.reduce((sum,p)=>{
   const amount=Number(p.amount||0);
   if(p.status==="OPEN"){sum.open+=amount;if(p.due_date<today)sum.overdue+=amount;}
   if(p.status==="PAID")sum.paid+=amount;
   return sum;
  },{open:0,overdue:0,paid:0});
  $("#payable-summary").textContent="Em aberto: "+money(totals.open)+" | Vencido: "+money(totals.overdue)+" | Pago: "+money(totals.paid)+" | Valores do resultado filtrado.";
  $("#payables-list").innerHTML=rows.map(p=>{
   const overdue=p.status==="OPEN"&&p.due_date<today;
   const status=overdue?"Vencido":p.status==="OPEN"?"Em aberto":p.status==="PAID"?"Pago":"Cancelado";
   const actions=p.status==="OPEN"?((hasPermission("payable.pay")?'<button type="button" data-payable-pay="'+p.id+'">Pagar</button> ':"")+(hasPermission("payable.cancel")?'<button type="button" class="secondary" data-payable-cancel="'+p.id+'">Cancelar</button>':"")):"";return '<tr><td>'+esc(p.due_date)+'</td><td>'+esc(p.supplier_name)+'</td><td>'+esc(p.description)+'</td><td>'+esc(p.document_number||"")+'</td><td>'+money(p.amount)+'</td><td>'+esc(status)+'</td><td>'+esc(p.payment_method||"")+'</td><td>'+actions+'</td></tr>';
  }).join("")||'<tr><td colspan="8">Nenhum título encontrado.</td></tr>';
  $("#payable-result").textContent=rows.length+" título(s) encontrado(s).";
 }catch(err){$("#payable-result").textContent=err.message;notice(err.message,true)}
}
$("#payable-form").addEventListener("submit",async e=>{
 e.preventDefault();
 try{
  const d=formData(e.target);
  await api("/api/finance/payables",{method:"POST",body:JSON.stringify({supplier_id:Number(d.supplier_id),description:d.description,document_number:d.document_number||null,amount:d.amount,due_date:d.due_date,notes:d.notes||null})});
  e.target.reset();await loadPayables();notice("Título lançado em contas a pagar.");
 }catch(err){notice(err.message,true)}
});
$("#payable-filter-form").addEventListener("submit",e=>{e.preventDefault();loadPayables(formData(e.target));});
$("#payable-clear-filter").addEventListener("click",()=>{$("#payable-filter-form").reset();loadPayables();});
$("#payables-list").addEventListener("click",async e=>{
 const pay=e.target.closest("[data-payable-pay]"),cancel=e.target.closest("[data-payable-cancel]");
 if(pay){
  const method=window.prompt("Informe a forma de pagamento, por exemplo PIX, dinheiro ou cartão:");
  if(!method)return;
  pay.disabled=true;
  try{await api("/api/finance/payables/"+pay.dataset.payablePay+"/pay",{method:"POST",body:JSON.stringify({payment_method:method})});await loadPayables(formData($("#payable-filter-form")));notice("Pagamento registrado.");}
  catch(err){notice(err.message,true);pay.disabled=false}
 }
 if(cancel){
  if(!window.confirm("Cancelar este título? O histórico será preservado."))return;
  cancel.disabled=true;
  try{await api("/api/finance/payables/"+cancel.dataset.payableCancel+"/cancel",{method:"POST"});await loadPayables(formData($("#payable-filter-form")));notice("Título cancelado.");}
  catch(err){notice(err.message,true);cancel.disabled=false}
 }
});



let selectedManualSaleId = null;
let pendingManualSaleKey = null;
let pendingManualSaleAmount = null;
function canUseDiversos() {
  return hasPermission("manual_sale.enter") || hasPermission("manual_sale.form.create") || hasPermission("manual_sale.reconcile");
}
function updateDiversosAccess() {
  const button = document.querySelector('nav button[data-tab="diversos"]');
  if (button) button.classList.toggle("hidden", !canUseDiversos());
  const entry = $("#diversos-entry-form");
  if (entry) entry.classList.toggle("hidden", !hasPermission("manual_sale.enter"));
  const refreshButton = $("#diversos-refresh");
  if (refreshButton) refreshButton.classList.toggle("hidden", !hasPermission("manual_sale.form.create"));
  if (!hasPermission("manual_sale.reconcile")) $("#diversos-reconcile-panel").classList.add("hidden");
}
function addDiversosItemRow() {
  const row = document.createElement("div");
  row.className = "form-grid diversos-item-row";
  const options = state.products.map(p => '<option value="'+p.id+'">'+esc(p.sku+' · '+p.description)+' · '+money(p.sale_price)+'</option>').join("");
  row.innerHTML = '<label>Produto<select name="product_id" required>'+options+'</select></label><label>Quantidade<input name="quantity" type="number" min="0.001" step="0.001" value="1.000" required></label><button type="button" class="secondary diversos-remove-item">Remover</button>';
  $("#diversos-item-rows").appendChild(row);
  row.querySelectorAll("input,select").forEach(el => {
    el.addEventListener("input", updateDiversosTotal);
    el.addEventListener("change", updateDiversosTotal);
  });
  updateDiversosTotal();
}
function updateDiversosTotal() {
  let total = 0;
  document.querySelectorAll("#diversos-item-rows .diversos-item-row").forEach(row => {
    const id = Number(row.querySelector('[name="product_id"]').value);
    const quantity = Number(row.querySelector('[name="quantity"]').value || 0);
    const product = state.products.find(p => p.id === id);
    if (product && Number.isFinite(quantity) && quantity > 0) total += quantity * Number(product.sale_price || 0);
  });
  $("#diversos-reconcile-total").textContent = "Total identificado: " + money(total);
  const original = Number($("#diversos-original-amount").dataset.amount || 0);
  $("#diversos-owner-authorization").classList.toggle("hidden", Math.round(total*100) === Math.round(original*100));
}
async function loadManualSales() {
  updateDiversosAccess();
  if (!hasPermission("manual_sale.form.create")) {
    $("#diversos-pending-list").innerHTML = '<tr><td colspan="7">Seu perfil não tem permissão para consultar lançamentos pendentes.</td></tr>';
    return;
  }
  try {
    const rows = await api("/api/manual-sales?status=PENDING_IDENTIFICATION");
    $("#diversos-pending-list").innerHTML = rows.map(item =>
      '<tr><td>#'+item.id+'</td><td>'+salesDateTime(item.created_at)+'</td><td>'+esc(item.operator)+'</td><td>#'+item.register_id+'</td><td>'+money(item.amount)+'</td><td>Pendente</td><td>'+(hasPermission("manual_sale.reconcile")?'<button type="button" data-diversos-reconcile="'+item.id+'">Identificar</button>':"Sem autorização")+'</td></tr>'
    ).join("") || '<tr><td colspan="7">Nenhuma venda DIVERSOS pendente.</td></tr>';
  } catch (error) {
    $("#diversos-pending-list").innerHTML = '<tr><td colspan="7">'+esc(error.message)+'</td></tr>';
  }
}
$("#diversos-entry-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (!state.registerId) { $("#diversos-entry-result").textContent = "Abra o caixa antes de registrar DIVERSOS."; return; }
  const amount = Number(new FormData(event.target).get("amount"));
  if (!Number.isFinite(amount) || amount <= 0) { $("#diversos-entry-result").textContent = "Informe um valor válido."; return; }
  if (pendingManualSaleKey && pendingManualSaleAmount !== amount) {
    $("#diversos-entry-result").textContent = "Existe uma tentativa anterior sem confirmação. Repita o mesmo valor para evitar duplicidade.";
    return;
  }
  if (!pendingManualSaleKey) {
    pendingManualSaleKey = "diversos-" + (crypto.randomUUID ? crypto.randomUUID() : Date.now()+"-"+Math.random().toString(36).slice(2));
    pendingManualSaleAmount = amount;
  }
  const key = pendingManualSaleKey;
  const button = event.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const result = await api("/api/manual-sales", {method:"POST", body:JSON.stringify({idempotency_key:key,amount:amount.toFixed(2)})});
    pendingManualSaleKey = null;
    pendingManualSaleAmount = null;
    event.target.reset();
    $("#diversos-entry-result").textContent = "Lançamento #"+result.id+" registrado por "+money(result.amount)+". A identificação fica pendente.";
    if (hasPermission("manual_sale.form.create")) await loadManualSales();
  } catch (error) {
    $("#diversos-entry-result").textContent = error.message;
  } finally { button.disabled = false; }
});
$("#diversos-refresh").addEventListener("click", loadManualSales);
$("#diversos-add-item").addEventListener("click", addDiversosItemRow);
$("#diversos-item-rows").addEventListener("click", event => {
  const button = event.target.closest(".diversos-remove-item");
  if (!button) return;
  button.closest(".diversos-item-row").remove();
  updateDiversosTotal();
});
$("#diversos-pending-list").addEventListener("click", async event => {
  const button = event.target.closest("[data-diversos-reconcile]");
  if (!button || !hasPermission("manual_sale.reconcile")) return;
  try {
    const rows = await api("/api/manual-sales?status=PENDING_IDENTIFICATION");
    const record = rows.find(item => item.id === Number(button.dataset.diversosReconcile));
    if (!record) throw new Error("Lançamento não encontrado. Atualize a lista.");
    if (!state.products.length) await loadProducts();
    if (!state.products.length) throw new Error("Cadastre os produtos antes de identificar esta venda.");
    selectedManualSaleId = record.id;
    $("#diversos-reconcile-title").textContent = "Identificar venda #"+record.id+" · Operador: "+record.operator;
    $("#diversos-original-amount").dataset.amount = record.amount;
    $("#diversos-original-amount").textContent = "Valor original recebido: "+money(record.amount);
    $("#diversos-reconcile-form").reset();
    $("#diversos-item-rows").innerHTML = "";
    addDiversosItemRow();
    $("#diversos-owner-authorization").classList.add("hidden");
    $("#diversos-reconcile-panel").classList.remove("hidden");
    $("#diversos-reconcile-panel").scrollIntoView({behavior:"smooth",block:"start"});
  } catch (error) { notice(error.message,true); }
});
$("#diversos-reconcile-cancel").addEventListener("click", () => {
  selectedManualSaleId = null;
  $("#diversos-reconcile-panel").classList.add("hidden");
  $("#diversos-reconcile-form").reset();
});
$("#diversos-reconcile-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (!selectedManualSaleId) return;
  const rows = [...document.querySelectorAll("#diversos-item-rows .diversos-item-row")];
  if (!rows.length) { notice("Adicione ao menos um produto.",true); return; }
  const data = formData(event.target);
  const items = rows.map(row => ({
    product_id:Number(row.querySelector('[name="product_id"]').value),
    quantity:Number(row.querySelector('[name="quantity"]').value).toFixed(3)
  }));
  if (items.some(item => !item.product_id || Number(item.quantity) <= 0)) { notice("Confira produtos e quantidades.",true); return; }
  const payload = {items,reason:data.reason};
  if (data.owner_username) payload.owner_username = data.owner_username;
  if (data.owner_password) payload.owner_password = data.owner_password;
  const submit = event.target.querySelector('button[type="submit"]');
  submit.disabled = true;
  try {
    const result = await api("/api/manual-sales/"+selectedManualSaleId+"/reconcile", {method:"POST",body:JSON.stringify(payload)});
    $("#diversos-entry-result").textContent = "Venda #"+result.id+" identificada. Valor original preservado: "+money(result.amount)+". Estoque atualizado após confirmação.";
    selectedManualSaleId = null;
    $("#diversos-reconcile-panel").classList.add("hidden");
    event.target.reset();
    await loadManualSales();
    await loadProducts();
    notice("Identificação DIVERSOS concluída e registrada no histórico.");
  } catch (error) {
    if (error.status === 403 && error.message.toLowerCase().includes("diferença")) {
      $("#diversos-owner-authorization").classList.remove("hidden");
      notice("O total identificado difere do valor recebido. Informe a autorização do proprietário.",true);
    } else notice(error.message,true);
  } finally { submit.disabled = false; }
});
