import os, sys, tempfile, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.update(APP_USER='a',APP_PASSWORD='b',DATABASE_URL='sqlite:///'+tempfile.mkdtemp()+'/test.db')
from fastapi.testclient import TestClient
from app.main import app
c=TestClient(app); assert c.get('/api/products').status_code==401; c.auth=('a','b')
def post(u,j,code=200):
    r=c.post('/api/'+u,json=j); assert r.status_code==code,(u,r.text); return r.json()
post('branches',dict(name='B',state_code='09',gstin='09ABCDE1234F1Z5',address='Main road'))
post('products',dict(sku='A',name='x',hsn='1234',price='100',gst_rate='18'))
for s in ('09','27'): post('customers',dict(name='C'+s,state_code=s))
post('stock/set',dict(branch_id=1,product_id=1,quantity=5))
line=dict(product_id=1,quantity=4)
bill=dict(branch_id=1,customer_id=1,request_id='request-1',items=[line,line])
post('invoices',bill,409); bill['items']=[line]
i=post('invoices',bill); assert post('invoices',bill)['id']==i['id']
j=post('invoices',{**bill,'request_id':'request-2','customer_id':2,'items':[dict(product_id=1,quantity=1)]})
os.environ.update(CASHIER_USER='k',CASHIER_PASSWORD='p')
k=('k','p')
assert c.post('/api/products',json={},auth=k).status_code==403
assert c.get('/api/reports/sales.csv',auth=k).status_code==403
assert c.get('/api/me',auth=k).json()['role']=='cashier'
r=c.get('/api/reports/sales.csv?start=2020-01-01&end=2099-01-01'); assert r.status_code==200 and i['invoice_no'] in r.text
print(i['invoice_no'],i['cgst'],i['sgst'],i['total'],j['invoice_no'],j['igst'],c.get('/api/stock?branch_id=1').json())
post('invoices/1/payments',dict(amount='472')); post('invoices/1/payments',dict(amount='0.01'),400)
post('branches',dict(name='Store',state_code='09',gstin='09ABCDE1234F1Z5',address='Second road'))
def doc(n,code=200,**kw): return post('docs',dict(request_id=f'doc-000{n}',branch_id=1,items=[dict(product_id=1,quantity=3,value='80')],**kw),code)
g=doc(1,kind='purchase',party='Sup',party_gstin='27ABCDE1234F1Z5',reference='S1'); assert g['igst']
doc(2,409,kind='purchase',party='Sup',party_gstin='27ABCDE1234F1Z5',reference='S1')
t=doc(3,kind='transfer',to_branch_id=2); assert t['title']=='Delivery Challan' and float(t['total'])==240
doc(4,409,kind='issue',party='IT')
assert c.get('/api/stock?branch_id=2').json()[0]['quantity']==3
assert t['number'] in c.get('/api/reports/internal.csv').text
assert c.get('/api/docs',auth=k).status_code==403
a=c.get('/api/reports/analytics').json()['months'][-1]; assert a['invoices']==2 and a['units']==5, a
assert c.get('/api/reports/analytics',auth=k).status_code==403
def ret(n,q,code=200): return post('invoices/1/returns',dict(items=[dict(product_id=1,quantity=q)],reason='damaged',request_id=f'return-{n}'),code)
assert float(ret(1,1)['total'])==118; ret(2,4,409); ret(3,3)
assert float(c.get('/api/invoices/1').json()['balance'])==-472
post('users',dict(username='ravi',password='long-password-1',role='cashier'))
u=('ravi','long-password-1'); assert c.get('/api/me',auth=u).json()['role']=='cashier'
assert c.get('/api/reports/audit',auth=u).status_code==403
post('users/1/active',dict(active=False)); assert c.get('/api/me',auth=u).status_code==401
assert c.get('/api/reports/audit').json() and c.get('/api/dashboard').status_code==200 and c.get('/api/reports/analytics').status_code==200
post('products/1/file',dict(name='warranty.pdf',data='aGVsbG8='))
assert c.get('/api/products/1/file').content==b'hello'
post('products/1/file',dict(name='bad.html',data='aGVsbG8='),422)
assert c.post('/api/products/1/file',json={},auth=k).status_code==403
post('products/1/info',dict(category='AC',brand='Brand A',model_no='M-100'))
assert c.get('/api/catalogue').json()[0]['model_no']=='M-100'
post('products',dict(sku='AC',name='ac',hsn='8415',price='100',gst_rate='18'))
post('stock/set',dict(branch_id=1,product_id=2,quantity=1))
unit=dict(branch_id=1,product_id=2,number='sn-001',warranty_months=12)
post('serials',unit); post('serials',{**unit,'number':'sn-002'},409)
sale=dict(branch_id=1,customer_id=1,request_id='serial-sale',items=[dict(product_id=2,quantity=1)])
post('invoices',sale,409); sid=post('invoices',{**sale,'serials':['SN-001']}); assert sid['serials']==['SN-001']
back=dict(items=[dict(product_id=2,quantity=1)],reason='faulty',request_id='serial-back')
post(f"invoices/{sid['id']}/returns",back,409); post(f"invoices/{sid['id']}/returns",{**back,'serials':['SN-001']})
assert c.get('/api/serials').json()[0]['status']=='stock'
web=TestClient(app)
assert web.get('/',follow_redirects=False).headers['location']=='/login'
assert web.post('/api/login',json=dict(username='a',password='no')).status_code==401
assert web.post('/api/login',json=dict(username='a',password='b')).status_code==200
assert web.get('/api/me').json()['role']=='admin'
web.post('/api/logout'); assert web.get('/api/me').status_code==401
assert c.get('/api/reports/churn').json()['lost']==[] and c.get('/api/reports/churn',auth=k).status_code==403
print('ALL PASS')
