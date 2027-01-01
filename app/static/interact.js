const toasts=document.body.appendChild(Object.assign(document.createElement('div'),{id:'toasts'}));toasts.setAttribute('role','status');
function toast(msg){const t=toasts.appendChild(Object.assign(document.createElement('div'),{textContent:msg}));t.onclick=()=>t.remove();setTimeout(()=>t.remove(),6000)}
window.alert=toast;loadImages();
const sortValue=s=>{const d=s.match(/^(\d+)\/(\d+)\/(\d{4})$/);if(d)return +d[3]*10000+ +d[2]*100+ +d[1];const n=s.replace(/[₹,%]/g,'');return n.trim()!==''&&!isNaN(n)?Number(n):s.toLowerCase()};
for(const id of ['invoiceRows','docRows','stockRows','serialRows','churnRows']){
  const body=$(id);if(!body)continue;
  const table=body.parentElement,box=table.parentElement;
  const search=Object.assign(document.createElement('input'),{type:'search',placeholder:'Search this table',className:'search'});
  search.setAttribute('aria-label','Search this table');box.before(search);
  let col=null,dir=1;
  const watch=new MutationObserver(()=>apply());
  function apply(){
    watch.disconnect();
    const rows=[...body.rows],q=search.value.toLowerCase();
    if(col!==null&&rows[0]?.cells.length>1)rows.sort((a,b)=>{const x=sortValue(a.cells[col].textContent),y=sortValue(b.cells[col].textContent);return dir*(x>y?1:x<y?-1:0)}).forEach(r=>body.append(r));
    rows.forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(q));
    watch.observe(body,{childList:true});
  }
  search.oninput=apply;
  [...table.tHead.rows[0].cells].forEach((th,i)=>{
    if(th.textContent==='Actions')return;
    th.tabIndex=0;th.className='sortable';th.title='Sort by '+th.textContent;
    th.onclick=()=>{dir=col===i?-dir:1;col=i;[...th.parentElement.cells].forEach(c=>c.removeAttribute('aria-sort'));th.setAttribute('aria-sort',dir>0?'ascending':'descending');apply()};
    th.onkeydown=e=>{if(e.key==='Enter')th.click()};
  });
  apply();
}
