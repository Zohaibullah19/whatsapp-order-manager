const $=s=>document.querySelector(s);
const rs=n=>'Rs. '+Math.round(n).toLocaleString('en-PK');
const STATUS={new:'New',confirmed:'Confirmed',dispatched:'Dispatched',delivered:'Delivered',cancelled:'Cancelled'};
let orders=[],stats=null,urdu=false;
const I18N={
 newOrder:['New Order','نیا آرڈر'],addOrder:['Add new order','نیا آرڈر شامل کریں'],
 heroTitle:['Online-shop orders, without the notebook chaos.','آن لائن دکان کے آرڈر، بغیر رجسٹر کی الجھن کے۔'],
 heroSub:['Add an order, move it from New → Confirmed → Dispatched → Delivered, print the invoice, and message the customer on WhatsApp in one tap.',
          'آرڈر شامل کریں، اسٹیٹس بدلیں، انوائس بنائیں اور ایک ٹیپ میں گاہک کو WhatsApp پیغام بھیجیں۔'],
 statusChart:['Orders by status','اسٹیٹس کے مطابق آرڈر'],cityChart:['Orders by city','شہر کے مطابق آرڈر'],
 topProducts:['Top products (revenue)','بہترین پروڈکٹس (آمدنی)'],orders:['Orders','آرڈرز']};
function toast(msg){const t=$('#toast');t.textContent=msg;t.classList.remove('hidden');
 setTimeout(()=>t.classList.add('hidden'),3200);}
function bars(el,rows,clsFn){
 const max=Math.max(1,...rows.map(r=>r.value));
 el.innerHTML=rows.map(r=>`<div class="bar-row"><span>${r.label}</span>
  <div class="bar-track"><div class="bar-fill ${clsFn?clsFn(r):''}" style="width:${Math.max(3,r.value/max*100)}%"></div></div>
  <span class="bar-val">${r.display}</span></div>`).join('')||'<p class="muted">No data yet</p>';}
function renderStats(){
 const s=stats;
 $('#stats').innerHTML=[
  ['Total orders',s.total_orders,s.active_orders+' active'],
  ['Revenue',rs(s.revenue),'excl. cancelled'],
  ['Paid',rs(s.paid_amount),'payment received'],
  ['Payment pending',rs(s.pending_amount),'still to collect'],
  ['Avg. order value',rs(s.avg_order_value),s.delivered+' delivered'],
 ].map(([l,v,sub])=>`<div class="stat"><div class="label">${l}</div><div class="value">${v}</div><div class="sub">${sub}</div></div>`).join('');
 bars($('#status-chart'),Object.keys(STATUS).map(k=>({label:STATUS[k],key:k,value:s.by_status[k],display:s.by_status[k]})),r=>r.key);
 bars($('#city-chart'),s.by_city.map(([c,n])=>({label:c,value:n,display:n})));
 bars($('#product-chart'),s.top_products.map(([p,v])=>({label:p.length>22?p.slice(0,21)+'…':p,value:v,display:rs(v)})));
}
function renderOrders(){
 $('#order-count').textContent=`(${orders.length})`;
 $('#orders-body').innerHTML=orders.map(o=>`<tr data-id="${o.id}">
  <td><div class="order-no">${o.order_no}</div><div class="small">${o.created_at.slice(0,10)} · est. ${o.delivery_estimate}</div></td>
  <td><strong>${o.customer_name}</strong><div class="small">${o.area?o.area+', ':''}${o.city} · +${o.phone}</div></td>
  <td>${o.product}<div class="small">x${o.quantity} · ${rs(o.price)} + delivery ${rs(o.delivery_charge)}</div></td>
  <td><strong>${rs(o.total)}</strong></td>
  <td><button class="badge ${o.payment_status}" data-pay="${o.id}" title="Click to toggle payment" style="border:0;cursor:pointer">${o.payment_status==='paid'?'Paid':'Pending'}</button></td>
  <td><select class="status-select" data-status="${o.id}">${Object.keys(STATUS).map(k=>
    `<option value="${k}" ${k===o.status?'selected':''}>${STATUS[k]}</option>`).join('')}</select></td>
  <td><div class="actions">
    <button class="action-btn wa" data-wa="${o.id}">WhatsApp</button>
    <a class="action-btn" href="/invoice/${o.id}.pdf" target="_blank" rel="noopener">Invoice PDF</a>
  </div></td></tr>`).join('')||'<tr><td colspan="7" class="muted">No orders match.</td></tr>';
 document.querySelectorAll('[data-status]').forEach(sel=>sel.onchange=async()=>{
   const r=await fetch('/api/orders/'+sel.dataset.status,{method:'PATCH',
     headers:{'Content-Type':'application/json'},body:JSON.stringify({status:sel.value})});
   const d=await r.json();stats=d.stats;
   const i=orders.findIndex(o=>o.id==sel.dataset.status);orders[i]=d.order;
   renderStats();renderOrders();
   toast(`${d.order.order_no} → ${STATUS[sel.value]}. WhatsApp message updated.`);});
 document.querySelectorAll('[data-pay]').forEach(b=>b.onclick=async()=>{
   const o=orders.find(x=>x.id==b.dataset.pay);
   const next=o.payment_status==='paid'?'pending':'paid';
   const r=await fetch('/api/orders/'+o.id,{method:'PATCH',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({payment_status:next})});
   const d=await r.json();stats=d.stats;orders[orders.indexOf(o)]=d.order;
   renderStats();renderOrders();toast(`${o.order_no} payment → ${next}`);});
 document.querySelectorAll('[data-wa]').forEach(b=>b.onclick=()=>{
   const o=orders.find(x=>x.id==b.dataset.wa);
   $('#wa-to').textContent=`To ${o.customer_name} · +${o.whatsapp} · ${o.order_no} (${STATUS[o.status]})`;
   $('#wa-message').textContent=o.whatsapp_message;
   $('#wa-open').href=o.whatsapp_link;
   $('#wa-modal').classList.remove('hidden');});
}
async function load(){
 const q=encodeURIComponent($('#search').value),st=$('#status-filter').value;
 const d=await (await fetch(`/api/orders?q=${q}&status=${st}`)).json();
 orders=d.orders;stats=d.stats;renderStats();renderOrders();}
$('#search').oninput=()=>load();
$('#status-filter').onchange=()=>load();
$('#reset-btn').onclick=async()=>{const d=await (await fetch('/api/reset',{method:'POST'})).json();
 orders=d.orders;stats=d.stats;renderStats();renderOrders();toast('Sample data reset');};
$('#new-order-btn').onclick=()=>{$('#order-modal').classList.remove('hidden');
 $('#order-form').customer_name.focus();};
document.querySelectorAll('[data-close]').forEach(b=>b.onclick=()=>{
 b.closest('.modal').classList.add('hidden');});
document.querySelectorAll('.modal').forEach(m=>m.addEventListener('click',e=>{
 if(e.target===m)m.classList.add('hidden');}));
function formTotal(){const f=$('#order-form');
 const t=(+f.quantity.value||0)*(+f.price.value||0)+(+f.delivery_charge.value||0);
 $('#form-total').textContent=rs(t);}
$('#order-form').addEventListener('input',formTotal);
$('#order-form').onsubmit=async e=>{e.preventDefault();
 const f=e.target,data=Object.fromEntries(new FormData(f).entries());
 const r=await fetch('/api/orders',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify(data)});
 const d=await r.json();
 if(!r.ok){$('#form-error').textContent=d.error;return;}
 $('#form-error').textContent='';f.reset();f.quantity.value=1;f.delivery_charge.value=250;formTotal();
 $('#order-modal').classList.add('hidden');
 $('#search').value='';$('#status-filter').value='';await load();
 toast(`Order ${d.order.order_no} added — ${rs(d.order.total)}`);};
$('#lang-btn').onclick=()=>{urdu=!urdu;
 document.querySelectorAll('[data-i18n]').forEach(el=>{
   el.textContent=I18N[el.dataset.i18n][urdu?1:0];});};
load();
