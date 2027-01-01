const $=id=>document.getElementById(id);
let files={},products=[],branches=[],customers=[],requestId=null;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
const money=n=>'₹'+Number(n||0).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
async function api(path,body){
  const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  if(r.status===401)location.replace('/login');
  const d=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(Array.isArray(d.detail)?d.detail.map(e=>`${e.loc.at(-1)}: ${e.msg}`).join('\n'):d.detail||'Request failed');
  return d;
}
const run=fn=>async e=>{e?.preventDefault();const b=e?.submitter;if(b)b.disabled=true;try{await fn(e)}catch(x){alert(x.message)}finally{if(b)b.disabled=false}};
function fill(id,items,label){const s=$(id),old=s.value;s.innerHTML=items.map(x=>`<option value="${x.id}">${esc(label(x))}</option>`).join('');if(items.some(x=>String(x.id)===old))s.value=old}
const day=s=>new Date(s).toLocaleDateString('en-IN');
const qtyOf=a=>a.reduce((n,x)=>n+x.quantity,0);
const gst=x=>Number(x.cgst)+Number(x.sgst)+Number(x.igst);
const fileLink=(id,label)=>files[id]?`<a href="/api/products/${id}/file">${esc(label||files[id])}</a>`:'';
const serialList=id=>v(id).split(/[\s,]+/).filter(Boolean);
const table=(id,rows,cols)=>$(id).innerHTML=rows.join('')||`<tr><td colspan="${cols}">Nothing yet</td></tr>`;
async function stock(){
  const id=$('stockBranch').value,rows=id?await api('/api/stock?branch_id='+id):[];
  table('stockRows',rows.map(x=>{const p=products.find(p=>p.sku===x.sku)||{},low=x.quantity<=5;
    return `<tr${low?' class="low"':''}><td>${esc(x.sku)}</td><td>${esc(x.name)}</td><td>${esc(p.hsn)}</td><td>${money(p.price)}</td><td>${Number(p.gst_rate)}%</td><td>${x.quantity}</td><td>${money(p.price*x.quantity)}</td><td>${x.quantity===0?'Out of stock':low?'Low stock':'In stock'}</td><td>${fileLink(p.id)} <label class="attach admin-only">${files[p.id]?'Replace':'Attach'}<input type="file" data-file="${p.id}" accept=".pdf,.jpg,.jpeg,.png,.xlsx,.docx,.csv" hidden></label></td></tr>`}),9);
}
async function load(){
  const [b,p,c,d,inv]=await Promise.all(['branches','products','customers','dashboard','invoices'].map(x=>api('/api/'+x)));
  files=await api('/api/files');products=p;branches=b;customers=c;fill('stockBranch',b,x=>x.name);fill('stockProduct',p,x=>x.name);fill('imageProduct',p,x=>x.name);
  $('metrics').innerHTML=[['Invoices',d.invoice_count],['Sales',money(d.sales_total)],['Collected',money(d.collected)],['Outstanding',money(d.outstanding)]].map(([a,v])=>`<div class="metric"><span>${a}</span><strong>${v}</strong></div>`).join('');
  table('invoiceRows',inv.map(i=>`<tr><td>${esc(i.invoice_no)}</td><td>${day(i.created_at)}</td><td>${esc(i.customer)}</td><td>${esc(i.branch)}</td><td>${i.items.length}</td><td>${qtyOf(i.items)}</td><td>${money(i.subtotal)}</td><td>${money(gst(i))}</td><td>${money(i.total)}</td><td>${money(i.paid)}</td><td>${money(i.balance)}</td><td>${Number(i.balance)<0?'Refund due':Number(i.balance)===0?(Number(i.credited)?'Returned/settled':'Paid'):Number(i.paid)>0?'Part paid':'Unpaid'}</td><td>${i.items.map(x=>fileLink(x.product_id,x.product_name)).filter(Boolean).join(', ')||'None'}</td><td><button class="secondary" data-print="${i.id}">Print A4</button> <button class="ghost admin-only" data-return="${i.id}">Return</button> <button class="ghost" data-receipt="${i.id}">Receipt</button> ${Number(i.balance)>0?`<button data-pay="${i.id}">Pay</button>`:''}</td></tr>`),14);
  dispatchEvent(new Event('data'));
  await stock();
}
async function printBill(id,thermal){
  const i=await api('/api/invoices/'+id),w=open('');
  if(!w)throw Error('Allow pop-ups to print');
  const rows=i.items.map(x=>`<tr><td>${!thermal&&images[x.product_id]?`<img src="${images[x.product_id]}" height="40"> `:''}${esc(x.product_name)}</td><td>${esc(x.hsn)}</td><td>${x.quantity}</td><td>${money(x.unit_price)}</td><td>${Number(x.gst_rate)}%</td><td>${money(x.line_total)}</td></tr>`).join('');
  w.document.write(`<title>${esc(i.invoice_no)}</title><style>body{font:13px Arial;white-space:normal}pre{font:inherit}table{width:100%;border-collapse:collapse}td,th{border:1px solid #999;padding:5px}</style>${thermal?'<style>@page{size:80mm auto;margin:3mm}body{width:72mm;margin:0;font-size:10px}td,th{border:0;border-bottom:1px dashed #000;padding:2px}</style>':''}<h2>Tax Invoice</h2><pre>${esc(i.seller)}</pre><p>No: ${esc(i.invoice_no)}<br>Date: ${new Date(i.created_at).toLocaleDateString('en-IN')}<br>Place of supply (state code): ${esc(i.place_of_supply)}<br>Reverse charge: No</p><pre>Bill to:\n${esc(i.buyer)}</pre><table><tr><th>Item</th><th>HSN</th><th>Qty</th><th>Rate</th><th>GST</th><th>Amount</th></tr>${rows}</table>${i.serials.length?`<p>Serial numbers: ${i.serials.map(esc).join(', ')}</p>`:''}<p>Taxable: ${money(i.subtotal)}<br>CGST: ${money(i.cgst)}<br>SGST/UTGST: ${money(i.sgst)}<br>IGST: ${money(i.igst)}<br><b>Total: ${money(i.total)}</b><br>Paid: ${money(i.paid)} · Due: ${money(i.balance)}</p><p style="margin-top:60px">Authorised signatory</p>`);
  w.document.close();w.print();
}
$('invoiceRows').onclick=e=>run(async()=>{const {print,receipt,pay}=e.target.dataset;if(print)await printBill(print);if(receipt)await printBill(receipt,true);if(pay){const amount=prompt('Amount received (₹)');if(!amount)return;const method=prompt('cash, upi, card or bank','cash');if(!method)return;await api(`/api/invoices/${pay}/payments`,{amount,method});await load()}})();
const form=(id,path,body)=>$(id).onsubmit=run(async e=>{await api(path,body());e.target.reset();await load()});
const v=id=>$(id).value;
form('branchForm','/api/branches',()=>({name:v('branchName'),state_code:v('branchState'),gstin:v('branchGstin').toUpperCase(),address:v('branchAddress')}));
form('productForm','/api/products',()=>({sku:v('sku'),name:v('productName'),hsn:v('hsn'),price:v('price'),gst_rate:v('gst')}));
form('customerForm','/api/customers',()=>({name:v('custName'),phone:v('custPhone'),gstin:v('custGstin').toUpperCase(),state_code:v('custState'),address:v('custAddress')}));
form('stockForm','/api/stock/set',()=>({branch_id:v('stockBranch'),product_id:v('stockProduct'),quantity:v('stockQty')}));
const view=()=>{const h=['billing','churn','serials','catalogue','analytics','internal','invoices','stock','setup','admin'].includes(location.hash.slice(1))?location.hash.slice(1):'billing';document.querySelectorAll('section').forEach(x=>x.hidden=x.id!==h);document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('on',a.hash==='#'+h))};
onhashchange=view;view();
$('stockRows').onchange=run(async e=>{
  const id=e.target.dataset.file,f=e.target.files?.[0];if(!id||!f)return;
  if(f.size>2000000)throw Error('File must be under 2 MB');
  const data=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=no;r.readAsDataURL(f)});
  await api(`/api/products/${id}/file`,{name:f.name,data});await load();toast('File saved');
});
api('/api/me').then(({role})=>{document.body.classList.toggle('cashier',role==='cashier');if(role==='cashier')for(const s of ['nav a[href="#churn"]','#churn','nav a[href="#admin"]','#admin','nav a[href="#analytics"]','#analytics','nav a[href="#internal"]','#internal','#report','#stockForm','#imageForm','#infoForm','#serialForm','#branchForm','#productForm'])document.querySelector(s).remove()});$('stockBranch').onchange=run(stock);$('refresh').onclick=run(load);run(load)();
$('logout').onclick=run(async()=>{await api('/api/logout',{});location.replace('/login')});
