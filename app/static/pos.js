const html=htm.bind(React.createElement);
function Pos(){
  const {useState,useEffect,useRef}=React;
  const [data,setData]=useState({products:[],branches:[],customers:[],stock:[],pics:{},bills:[],totals:{}});
  const [branch,setBranch]=useState(''),[customer,setCustomer]=useState(''),[cart,setCart]=useState({});
  const [q,setQ]=useState(''),[cat,setCat]=useState('All'),[paid,setPaid]=useState(''),[method,setMethod]=useState('cash');
  const [serials,setSerials]=useState(''),[busy,setBusy]=useState(false),[done,setDone]=useState(null);
  const search=useRef(),request=useRef(null),latest=useRef({});
  const bid=branch||data.branches[0]?.id,cid=customer||data.customers[0]?.id;
  async function reload(){
    try{
      const [products,branches,customers,pics,bills,totals]=await Promise.all(['catalogue','branches','customers','images','invoices','dashboard'].map(x=>api('/api/'+x)));
      const id=latest.current.bid||branches[0]?.id;
      setData({products,branches,customers,pics,bills:bills.slice(0,6),totals,stock:id?await api('/api/stock?branch_id='+id):[]});
    }catch(e){toast(e.message)}
  }
  const left=p=>data.stock.find(s=>s.sku===p.sku)?.quantity||0;
  const setQty=(id,n)=>{setDone(null);setCart(c=>{const next={...c};if(n>0)next[id]=n;else delete next[id];return next})};
  const add=p=>{if((cart[p.id]||0)>=left(p))return toast('No more stock of '+p.name);setQty(p.id,(cart[p.id]||0)+1)};
  function addCode(code){
    const t=code.trim().toLowerCase(),p=data.products.find(x=>x.sku.toLowerCase()===t)||data.products.find(x=>x.name.toLowerCase()===t);
    if(!p)return toast('No product with that SKU');
    add(p);setQ('');
  }
  const lines=Object.entries(cart).map(([id,n])=>({p:data.products.find(x=>x.id==id),n})).filter(x=>x.p);
  const intra=data.branches.find(x=>x.id==bid)?.state_code===data.customers.find(x=>x.id==cid)?.state_code;
  let sub=0,half=0,igst=0;
  for(const {p,n} of lines){const base=Math.round(p.price*100)*n;sub+=base;if(intra)half+=Math.round(base*p.gst_rate/200);else igst+=Math.round(base*p.gst_rate/100)}
  const total=(sub+2*half+igst)/100;
  async function create(){
    if(busy||!lines.length)return;
    setBusy(true);request.current??=Date.now()+'-'+Math.random().toString(36).slice(2);
    try{
      const d=await api('/api/invoices',{request_id:request.current,branch_id:bid,customer_id:cid,payment:paid||0,payment_method:method,
        items:lines.map(x=>({product_id:x.p.id,quantity:x.n})),serials:serials.split(/[\s,]+/).filter(Boolean)});
      request.current=null;setDone(d);setCart({});setPaid('');setSerials('');await load();
    }catch(e){if(!(e instanceof TypeError))request.current=null;toast(e.message)}
    setBusy(false);
  }
  latest.current={bid,reload,addCode,create};
  useEffect(()=>{
    const onData=()=>latest.current.reload();
    const onKey=e=>{if(location.hash&&location.hash!=='#billing')return;
      if(e.key==='F2'){e.preventDefault();search.current.focus()}
      if(e.key==='Enter'&&e.ctrlKey&&!e.repeat){e.preventDefault();latest.current.create()}};
    addEventListener('data',onData);addEventListener('keydown',onKey);
    window.posAdd=sku=>latest.current.addCode(sku);
    return ()=>{removeEventListener('data',onData);removeEventListener('keydown',onKey)};
  },[]);
  useEffect(()=>{reload()},[bid]);
  const cats=['All',...new Set(data.products.map(p=>p.category))];
  const shown=data.products.filter(p=>(cat==='All'||p.category===cat)&&[p.name,p.sku,p.brand,p.model_no].join(' ').toLowerCase().includes(q.toLowerCase()));
  const options=list=>list.map(x=>html`<option key=${x.id} value=${x.id}>${x.name}</option>`);
  const run1=fn=>()=>fn().catch(e=>toast(e.message));
  const low=data.products.filter(p=>left(p)<=5).length;
  const stats=[['Total sales',money(data.totals.sales_total),'₹','blue'],['Collected',money(data.totals.collected),'✓','green'],['Outstanding',money(data.totals.outstanding),'⏳','amber'],['Low or out of stock',low+' item'+(low===1?'':'s'),'!','red']];
  return html`<div>
  <div className="stats">${stats.map(([a,b,i,c])=>html`<div key=${a} className="stat"><i className=${c} aria-hidden="true">${i}</i><div><span>${a}</span><strong>${b}</strong></div></div>`)}</div>
  <div className="pos"><div className="left">
    <div className="card grow">
      <input ref=${search} className="scan" value=${q} placeholder="Scan or search name, SKU, brand, model (F2)" aria-label="Scan or search"
        onChange=${e=>setQ(e.target.value)} onKeyDown=${e=>{if(e.key==='Enter'&&!e.ctrlKey){e.preventDefault();shown.length===1?(add(shown[0]),setQ('')):addCode(q)}}}/>
      <div className="chips">${cats.map(c=>html`<button key=${c} className=${c===cat?'':'ghost'} onClick=${()=>setCat(c)}>${c}</button>`)}</div>
      <div className="tiles">${shown.map(p=>html`<button key=${p.id} className="tile" disabled=${!left(p)} onClick=${()=>add(p)}>
        ${data.pics[p.id]?html`<img src=${data.pics[p.id]} alt=""/>`:html`<span className="noimg">${p.name.slice(0,2)}</span>`}
        <b>${p.name}</b><span>${money(p.price)}</span><small>${left(p)?left(p)+' in stock':'Out of stock'}</small>
        ${cart[p.id]?html`<em>${cart[p.id]}</em>`:null}</button>`)}</div>
      ${shown.length?null:html`<p>No products found</p>`}
    </div>
    <div className="card"><div className="head"><h2>Recent bills</h2><a href="#invoices">View all</a></div>
      ${data.bills.length?html`<div className="scroll"><table><tbody>${data.bills.map(b=>html`<tr key=${b.id}><td>${b.invoice_no}</td><td>${b.customer}</td><td>${money(b.total)}</td>
        <td><span className=${'pill '+(Number(b.balance)>0?'due':'ok')}>${Number(b.balance)>0?'Due '+money(b.balance):'Settled'}</span></td>
        <td><button className="ghost" onClick=${run1(()=>printBill(b.id,true))}>Receipt</button></td></tr>`)}</tbody></table></div>`:html`<p>No bills yet. Your latest bills will appear here.</p>`}
    </div></div>
    <div className="card summary">
      <label>Branch<select value=${bid||''} onChange=${e=>{setBranch(e.target.value);setCart({})}}>${options(data.branches)}</select></label>
      <label>Customer<select value=${cid||''} onChange=${e=>setCustomer(e.target.value)}>${options(data.customers)}</select></label>
      ${lines.map(({p,n})=>html`<div key=${p.id} className="cartline"><span>${p.name}</span>
        <button className="ghost" aria-label="One less" onClick=${()=>setQty(p.id,n-1)}>−</button><b>${n}</b>
        <button className="ghost" aria-label="One more" onClick=${()=>add(p)}>+</button>
        <button className="ghost" aria-label="Remove" onClick=${()=>setQty(p.id,0)}>✕</button></div>`)}
      ${lines.length?html`<label>Serial numbers (tracked items)<textarea rows="2" value=${serials} onChange=${e=>setSerials(e.target.value)}/></label>`:html`<div className="empty"><b>Cart is empty</b>Tap a product or scan a barcode to start.</div>`}
      <dl>${[['Taxable',sub],...(intra?[['CGST',half],['SGST/UTGST',half]]:[['IGST',igst]])].map(([a,n])=>html`<div key=${a}><dt>${a}</dt><dd>${money(n/100)}</dd></div>`)}<div><dt>Total</dt><dd>${money(total)}</dd></div></dl>
      <label>Amount received (₹)<input type="number" min="0" step="0.01" value=${paid} onChange=${e=>setPaid(e.target.value)}/></label>
      <button className="ghost" onClick=${()=>setPaid(total.toFixed(2))}>Received full amount</button>
      <div className="chips">${['cash','upi','card','bank'].map(m=>html`<button key=${m} className=${m===method?'':'ghost'} aria-pressed=${m===method} onClick=${()=>setMethod(m)}>${m.toUpperCase()}</button>`)}</div>
      <button disabled=${busy||!lines.length} onClick=${create}>${busy?'Saving…':'Create invoice (Ctrl+Enter)'}</button>
      ${done?html`<div role="status"><b>Created ${done.invoice_no}</b><p>Total ${money(done.total)}, due ${money(done.balance)}</p>
        <button className="ghost" onClick=${run1(()=>printBill(done.id))}>Print A4</button> <button className="ghost" onClick=${run1(()=>printBill(done.id,true))}>Receipt</button></div>`:null}
    </div></div></div>`;
}
ReactDOM.createRoot($('pos')).render(html`<${Pos}/>`);
