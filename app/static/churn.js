let churnChart=null;
async function loadChurn(){
  if(location.hash!=='#churn'||!$('churnCards'))return;
  const d=await api('/api/reports/churn'),m=d.months.at(-1);
  $('churnCards').innerHTML=[['Churn this month so far',m.churn===null?'No data':m.churn+'%'],['Customers not back yet',d.lost.length],['Buying customers this month',m.customers],['Past billing of those not back',money(d.lost.reduce((n,x)=>n+Number(x.spent),0))]].map(([a,b])=>`<div class="metric"><span>${a}</span><strong>${b}</strong></div>`).join('');
  churnChart?.destroy();
  churnChart=new Chart($('churnChart'),{type:'line',data:{labels:d.months.map(x=>new Date(x.month+'-01T00:00:00').toLocaleDateString('en-IN',{month:'short',year:'2-digit'})),datasets:[{data:d.months.map(x=>x.churn),borderColor:'#1d4ed8',backgroundColor:'#1d4ed8'}]},options:{maintainAspectRatio:false,plugins:{legend:{display:false}},scales:{y:{beginAtZero:true,max:100}}}});
  table('churnRows',d.lost.map(x=>`<tr><td>${esc(x.name)}</td><td>${esc(x.phone)}</td><td>${day(x.last)}</td><td>${x.bills}</td><td>${money(x.spent)}</td></tr>`),5);
}
addEventListener('hashchange',run(loadChurn));run(loadChurn)();
