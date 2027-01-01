let returning=null;
async function loadAdmin(){
  if(location.hash!=='#admin'||!$('userForm'))return;
  const [u,r,a]=await Promise.all(['reports/users','returns','reports/audit'].map(x=>api('/api/'+x)));
  table('userRows',u.map(x=>`<tr><td>${esc(x.username)}</td><td>${x.role}</td><td>${x.active?'Active':'Disabled'}</td><td><button class="ghost" data-user="${x.id}" data-on="${!x.active}">${x.active?'Disable':'Enable'}</button></td></tr>`),4);
  table('returnRows',r.map(x=>`<tr><td>${esc(x.number)}</td><td>${day(x.created_at)}</td><td>Against ${esc(x.invoice_no)}</td><td>${esc(x.reason)}</td><td>${money(x.total)}</td><td><button class="ghost" data-note="${x.id}">Print</button></td></tr>`),6);
  $('returnRows').onclick=e=>{const n=r.find(x=>x.id==e.target.dataset.note);if(!n)return;const w=open('');if(!w)return alert('Allow pop-ups to print');
    w.document.write(`<title>${esc(n.number)}</title><body style="font:13px Arial"><h2>Credit Note</h2><pre>${esc(n.seller)}</pre><p>No: ${esc(n.number)}<br>Date: ${day(n.created_at)}<br>Original invoice: ${esc(n.invoice_no)}<br>Reason: ${esc(n.reason)}</p><pre>${esc(n.buyer)}</pre>${n.lines.map(l=>`<p>${esc(l.name)} (HSN ${esc(l.hsn)}) × ${l.quantity}: ${money(l.amount)}</p>`).join('')}<p>Taxable: ${money(n.taxable)}<br>CGST: ${money(n.cgst)}<br>SGST: ${money(n.sgst)}<br>IGST: ${money(n.igst)}<br><b>Total: ${money(n.total)}</b></p></body>`);w.document.close();w.print()};
  table('auditRows',a.map(x=>`<tr><td>${new Date(x.created_at).toLocaleString('en-IN')}</td><td>${esc(x.username)}</td><td>${esc(x.action)}</td><td>${x.status<400?'Done':'Refused'}</td></tr>`),4);
}
$('userForm').onsubmit=run(async e=>{await api('/api/users',{username:v('uName'),password:v('uPass'),role:v('uRole')});e.target.reset();await loadAdmin()});
$('userRows').onclick=e=>{const d=e.target.dataset;if(d.user)run(async()=>{await api(`/api/users/${d.user}/active`,{active:d.on==='true'});await loadAdmin()})()};
$('invoiceRows').addEventListener('click',e=>{const id=e.target.dataset.return;if(id)run(async()=>{
  const i=await api('/api/invoices/'+id);returning={id,request:Date.now()+'-'+Math.random().toString(36).slice(2)};
  $('returnTitle').textContent='Return against '+i.invoice_no;
  $('returnLines').innerHTML=i.items.map(x=>`<label>${esc(x.product_name)} (sold ${x.quantity})<input type="number" min="0" max="${x.quantity}" value="0" data-p="${x.product_id}"></label>`).join('');
  $('returnDialog').showModal();
})()});
$('returnClose').onclick=()=>$('returnDialog').close();
$('returnForm').onsubmit=run(async()=>{
  const items=[...document.querySelectorAll('#returnLines input')].filter(x=>Number(x.value)>0).map(x=>({product_id:x.dataset.p,quantity:x.value}));
  if(!items.length)throw Error('Enter a quantity to return');
  try{await api(`/api/invoices/${returning.id}/returns`,{items,reason:v('returnReason'),serials:serialList('returnSerials'),request_id:returning.request})}
  catch(x){$('returnDialog').close();throw x}
  $('returnDialog').close();$('returnForm').reset();await load();toast('Credit note created and stock restored');
});
addEventListener('hashchange',run(loadAdmin));run(loadAdmin)();
