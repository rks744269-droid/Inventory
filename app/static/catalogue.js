let catalogue=[];
function folders(list,key){
  const m=new Map();
  for(const x of list){const k=x[key].toLowerCase();if(!m.has(k))m.set(k,{name:x[key],items:[]});m.get(k).items.push(x)}
  return [...m.values()].sort((a,b)=>a.name.localeCompare(b.name));
}
function drawTree(){
  const q=v('catSearch').trim().toLowerCase();
  const list=catalogue.filter(x=>[x.category,x.brand,x.name,x.model_no,x.sku].join(' ').toLowerCase().includes(q));
  const folder=(f,inside)=>`<details${q?' open':''}><summary>📁 ${esc(f.name)} <small>${f.items.length} model${f.items.length===1?'':'s'}</small></summary>${inside}</details>`;
  $('tree').innerHTML=folders(list,'category').map(c=>folder(c,folders(c.items,'brand').map(b=>folder(b,
    `<div class="scroll"><table><tr><th>Model name</th><th>Model no.</th><th>SKU</th><th>Price</th><th>In stock</th><th>File</th><th></th></tr>${b.items.map(p=>`<tr><td>${esc(p.name)}</td><td>${esc(p.model_no)}</td><td>${esc(p.sku)}</td><td>${money(p.price)}</td><td>${p.quantity}</td><td>${fileLink(p.id)}</td><td><button class="ghost" data-bill="${esc(p.sku)}">Add to bill</button></td></tr>`).join('')}</table></div>`)).join(''))).join('')||'<p>No products found</p>';
}
async function loadCatalogue(){
  if(location.hash!=='#catalogue')return;
  [catalogue,files]=await Promise.all([api('/api/catalogue'),api('/api/files')]);
  if($('infoProduct'))fill('infoProduct',catalogue,x=>x.name);
  const options=k=>folders(catalogue,k).map(f=>`<option value="${esc(f.name)}">`).join('');
  $('cats').innerHTML=options('category');$('brands').innerHTML=options('brand');
  drawTree();
}
$('catSearch').oninput=drawTree;
$('tree').onclick=e=>{const sku=e.target.dataset.bill;if(!sku)return;run(async()=>{
  if(!products.some(p=>p.sku===sku))await load();
  location.hash='billing';posAdd(sku);
})()};
if($('infoForm'))$('infoForm').onsubmit=run(async()=>{
  await api(`/api/products/${v('infoProduct')}/info`,{category:v('category'),brand:v('brand'),model_no:v('modelNo')});
  $('modelNo').value='';await loadCatalogue();toast('Saved in folder');
});
async function loadSerials(){
  if(location.hash!=='#serials')return;
  const [list,b,p]=await Promise.all(['serials','branches','products'].map(x=>api('/api/'+x)));
  if($('serialForm')){fill('sBranch',b,x=>x.name);fill('sProduct',p,x=>x.name)}
  table('serialRows',list.map(s=>`<tr><td>${esc(s.number)}</td><td>${esc(s.outdoor)}</td><td>${esc(s.product)}</td><td>${esc(s.branch)}</td><td>${s.status==='stock'?'In stock':s.status}</td><td>${s.until||''}</td><td>${esc(s.history)}</td></tr>`),7);
}
if($('serialForm'))$('serialForm').onsubmit=run(async()=>{
  await api('/api/serials',{branch_id:v('sBranch'),product_id:v('sProduct'),number:v('sNumber'),outdoor:v('sOutdoor'),warranty_months:v('sWarranty')});
  $('sNumber').value=$('sOutdoor').value='';$('sNumber').focus();await loadSerials();toast('Unit registered');
});
addEventListener('hashchange',run(loadSerials));run(loadSerials)();
addEventListener('hashchange',run(loadCatalogue));run(loadCatalogue)();
