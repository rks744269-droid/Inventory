let stats=null,picked=null,charts={};
const PANELS=[['sales','Monthly sales (₹)'],['top','Most sold products (units)'],['churn','Customer churn (%)'],['customers','Buying customers'],['invoices','Invoices'],['units','Units sold'],['taxable','Taxable value (₹)'],['gst','GST (₹)'],['paid','Paid against each month’s bills (₹)'],['due','Still due from each month’s bills (₹)'],['internal','Internal documents value (₹)'],['stock','Current stock by product']];
const label=k=>new Date(k+'-01T00:00:00').toLocaleDateString('en-IN',{month:'short',year:'2-digit'});
function draw(id,type,labels,values,extra={}){
  charts[id]?.destroy();
  charts[id]=new Chart($('c-'+id),{type,data:{labels,datasets:[{data:values,backgroundColor:'#1d4ed8',borderColor:'#1d4ed8',tension:0}]},
    options:{maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true}},...extra}});
}
function pick(i){
  picked=i===null?null:stats.months[i].month;
  for(const [k,c] of Object.entries(charts)){
    if(k==='top'||k==='stock')continue;
    const col=stats.months.map(m=>!picked||m.month===picked?'#1d4ed8':'#b8c6ee');
    c.data.datasets[0].backgroundColor=col;c.data.datasets[0].pointBackgroundColor=col;c.update();
  }
  const n=i??stats.months.length-1,m=stats.months[n],prev=stats.months[n-1];
  const card=(t,k,f)=>{const a=Number(m[k]),b=Number(prev?.[k]||0),d=b?Math.round((a-b)/b*100):null;return `<div class="metric"><span>${t}, ${label(m.month)}</span><strong>${f(a)}</strong><span>${d===null?'No earlier figure':(d>=0?'Up ':'Down ')+Math.abs(d)+'% on previous month'}</span></div>`};
  $('kpi').innerHTML=card('Sales','sales',money)+card('Invoices','invoices',String)+card('Units sold','units',String)+card('Buying customers','customers',String);
  topProducts();
}
function topProducts(){
  const sum={};for(const m of stats.months)if(!picked||m.month===picked)for(const [n,q] of Object.entries(m.products))sum[n]=(sum[n]||0)+q;
  const top=Object.entries(sum).sort((a,b)=>b[1]-a[1]).slice(0,10);
  $('t-top').textContent=`Most sold products, ${picked?label(picked):'whole period'}${top.length?': '+top[0][0]+' leads':''}`;
  draw('top','bar',top.map(x=>x[0]),top.map(x=>x[1]),{indexAxis:'y'});
}
async function loadStats(){
  if(location.hash!=='#analytics'||!$('charts'))return;
  if(!$('charts').children.length)$('charts').innerHTML=PANELS.map(([k,t])=>`<div class="card"><h2 id="t-${k}">${t}</h2><div class="plot"><canvas id="c-${k}" role="img" aria-label="${t}"></canvas></div></div>`).join('');
  stats=await api('/api/reports/analytics?months='+v('range'));picked=null;
  const names=stats.months.map(m=>label(m.month));
  for(const [k] of PANELS){
    if(k==='top'||k==='stock')continue;
    draw(k,k==='churn'?'line':'bar',names,stats.months.map(m=>m[k]===null?null:Number(m[k])),
      {onClick:(e,hit)=>{if(hit.length)pick(hit[0].index)}});
  }
  $('t-sales').textContent='Monthly sales (₹). Click any month to focus on it';
  draw('stock','bar',stats.stock.map(x=>x.name),stats.stock.map(x=>x.quantity));
  pick(null);
}
$('range').onchange=run(loadStats);$('allMonths').onclick=()=>{if(stats)pick(null)};
addEventListener('hashchange',run(loadStats));run(loadStats)();
