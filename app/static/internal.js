let docs=[],docId=null;
function docLine(){
  if(!products.length)return alert('Add a product first');
  const d=document.createElement('div');d.className='line doc';
  d.innerHTML=`<select class="p">${products.map(p=>`<option value="${p.id}">${esc(p.name)}</option>`).join('')}</select><input class="q" type="number" min="1" value="1" required aria-label="Quantity"><input class="val" type="number" min="0.01" step="0.01" required aria-label="Unit value"><button type="button" class="ghost">✕</button>`;
  const s=d.querySelector('.p'),set=()=>d.querySelector('.val').value=products.find(p=>p.id==s.value).price;
  s.onchange=set;set();d.querySelector('button').onclick=()=>d.remove();$('docLines').append(d);
}
function kindFields(){document.querySelectorAll('[data-for]').forEach(x=>x.hidden=!x.dataset.for.includes(v('kind')))}
async function loadDocs(){
  if(location.hash!=='#internal'||!$('docForm'))return;
  [branches,products,docs]=await Promise.all(['branches','products','docs'].map(x=>api('/api/'+x)));
  fill('docBranch',branches,b=>b.name);fill('toBranch',branches,b=>b.name);
  table('docRows',docs.map(d=>`<tr><td>${esc(d.number)}</td><td>${day(d.created_at)}</td><td>${esc(d.title)}</td><td>${esc(d.from_text.split('\n')[0])}</td><td>${esc(d.to_text.split('\n')[0])}</td><td>${esc(d.reference)}</td><td>${d.lines.length}</td><td>${qtyOf(d.lines)}</td><td>${money(d.taxable)}</td><td>${money(gst(d))}</td><td>${money(d.total)}</td><td><button class="ghost" data-id="${d.id}">Print</button></td></tr>`),12);
}
$('kind').onchange=kindFields;kindFields();$('docAdd').onclick=docLine;
addEventListener('hashchange',run(loadDocs));run(loadDocs)();
$('docForm').onsubmit=run(async()=>{
  const items=[...document.querySelectorAll('.doc')].map(x=>({product_id:x.querySelector('.p').value,quantity:x.querySelector('.q').value,value:x.querySelector('.val').value}));
  docId??=Date.now()+'-'+Math.random().toString(36).slice(2);
  try{await api('/api/docs',{request_id:docId,kind:v('kind'),branch_id:v('docBranch'),to_branch_id:v('kind')==='transfer'?v('toBranch'):null,party:v('party'),party_gstin:v('partyGstin').toUpperCase(),reference:v('ref'),items,serials:serialList('docSerials')})}
  catch(x){if(!(x instanceof TypeError))docId=null;throw x}
  docId=null;$('docLines').innerHTML='';$('docSerials').value='';$('party').value=$('partyGstin').value=$('ref').value='';await loadDocs();await load();
});
$('docRows').onclick=e=>{
  const d=docs.find(x=>x.id==e.target.dataset.id);if(!d)return;
  const w=open('');if(!w)return alert('Allow pop-ups to print');
  w.document.write(`<title>${esc(d.number)}</title><style>body{font:13px Arial}pre{font:inherit}table{width:100%;border-collapse:collapse}td,th{border:1px solid #999;padding:5px}</style><h2>${esc(d.title)}</h2><p>No: ${esc(d.number)}<br>Date: ${new Date(d.created_at).toLocaleDateString('en-IN')}<br>${esc(d.reference)}</p><pre>From:\n${esc(d.from_text)}\n\nTo:\n${esc(d.to_text)}</pre><table><tr><th>Item</th><th>HSN</th><th>Qty</th><th>Unit value</th><th>GST</th><th>Value</th></tr>${d.lines.map(l=>`<tr><td>${esc(l.name)}</td><td>${esc(l.hsn)}</td><td>${l.quantity}</td><td>${money(l.value)}</td><td>${Number(l.gst_rate)}%</td><td>${money(l.amount)}</td></tr>`).join('')}</table><p>Taxable: ${money(d.taxable)}<br>CGST: ${money(d.cgst)}<br>SGST: ${money(d.sgst)}<br>IGST: ${money(d.igst)}<br><b>Total: ${money(d.total)}</b></p><p style="margin-top:60px">Issued by ____________ &nbsp; Received by ____________</p>`);
  w.document.close();w.print();
};
