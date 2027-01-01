import os, secrets, base64, csv, io, hashlib, hmac, time
from urllib.parse import quote
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import create_engine, String, Numeric, ForeignKey, UniqueConstraint, JSON, Text, select, update, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session, relationship

load_dotenv()
BASE = Path(__file__).resolve().parent
URL = os.getenv('DATABASE_URL')
if not URL:
    if os.getenv('VERCEL'): raise RuntimeError('Set DATABASE_URL to a PostgreSQL database')
    (BASE.parent/'data').mkdir(exist_ok=True)
    URL = f"sqlite:///{BASE.parent/'data'/'enterpriseflow_v2.db'}"
for prefix in ('postgres://', 'postgresql://'):
    if URL.startswith(prefix): URL = URL.replace(prefix, 'postgresql+psycopg://', 1)
if os.getenv('VERCEL') and not os.getenv('SECRET_KEY'): raise RuntimeError('Set SECRET_KEY')
if URL.startswith('sqlite'): engine=create_engine(URL, connect_args={'check_same_thread':False})
elif os.getenv('VERCEL'):
    # Serverless: the database provider's pooler holds the connections
    engine=create_engine(URL, poolclass=NullPool, connect_args={'prepare_threshold':None})
else: engine=create_engine(URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
IST = timezone(timedelta(hours=5, minutes=30))
def now(): return datetime.now(IST).replace(tzinfo=None)
def money(x): return Decimal(str(x)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

class Base(DeclarativeBase): pass
def make_tables():
    with engine.begin() as con:
        # stop two cold starts creating the same table at once
        if engine.dialect.name=='postgresql': con.exec_driver_sql('SELECT pg_advisory_xact_lock(727001)')
        Base.metadata.create_all(con)
def pk(): return mapped_column(primary_key=True)
def text(n=180, **kw): return mapped_column(String(n), **kw)
def amount(**kw): return mapped_column(Numeric(12,2), **kw)
def fk(t): return mapped_column(ForeignKey(t), index=True)
class Branch(Base):
    __tablename__='branches'
    id: Mapped[int]=pk(); name: Mapped[str]=text(120, unique=True); state_code: Mapped[str]=text(2)
    gstin: Mapped[str]=text(15); address: Mapped[str]=text(300)
class Product(Base):
    __tablename__='products'
    id: Mapped[int]=pk(); sku: Mapped[str]=text(60, unique=True); name: Mapped[str]=text(); hsn: Mapped[str]=text(8)
    price: Mapped[Decimal]=amount(); gst_rate: Mapped[Decimal]=amount()
class Stock(Base):
    __tablename__='stock'; __table_args__=(UniqueConstraint('branch_id','product_id'),)
    id: Mapped[int]=pk(); branch_id: Mapped[int]=fk('branches.id'); product_id: Mapped[int]=fk('products.id'); quantity: Mapped[int]
class Customer(Base):
    __tablename__='customers'
    id: Mapped[int]=pk(); name: Mapped[str]=text(); phone: Mapped[str]=text(20); gstin: Mapped[str]=text(15)
    state_code: Mapped[str]=text(2); address: Mapped[str]=text(300)
class Counter(Base):
    __tablename__='counters'
    key: Mapped[str]=text(20, primary_key=True); value: Mapped[int]
class Invoice(Base):
    __tablename__='invoices'
    id: Mapped[int]=pk(); invoice_no: Mapped[str]=text(16, unique=True); request_id: Mapped[str]=text(60, unique=True)
    branch_id: Mapped[int]=fk('branches.id'); customer_id: Mapped[int]=fk('customers.id')
    subtotal: Mapped[Decimal]=amount(); cgst: Mapped[Decimal]=amount(); sgst: Mapped[Decimal]=amount(); igst: Mapped[Decimal]=amount()
    total: Mapped[Decimal]=amount(); paid: Mapped[Decimal]=amount(); created_at: Mapped[datetime]
    seller: Mapped[str]=text(600); buyer: Mapped[str]=text(600); place_of_supply: Mapped[str]=text(2)
    items: Mapped[list['Item']]=relationship()
class Item(Base):
    __tablename__='invoice_items'
    id: Mapped[int]=pk(); invoice_id: Mapped[int]=fk('invoices.id'); product_id: Mapped[int]=fk('products.id')
    product_name: Mapped[str]=text(); hsn: Mapped[str]=text(8); quantity: Mapped[int]
    unit_price: Mapped[Decimal]=amount(); gst_rate: Mapped[Decimal]=amount(); line_total: Mapped[Decimal]=amount()
class Payment(Base):
    __tablename__='payments'
    id: Mapped[int]=pk(); invoice_id: Mapped[int]=fk('invoices.id'); amount: Mapped[Decimal]=amount()
    method: Mapped[str]=text(10); reference: Mapped[str]=text(100); created_at: Mapped[datetime]=mapped_column(default=now)
class Movement(Base):
    __tablename__='stock_movements'
    id: Mapped[int]=pk(); branch_id: Mapped[int]=fk('branches.id'); product_id: Mapped[int]=fk('products.id')
    change_qty: Mapped[int]; reason: Mapped[str]=text(80); created_at: Mapped[datetime]=mapped_column(default=now)
make_tables()

GSTIN=r'\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]'
class In(BaseModel): model_config=ConfigDict(str_strip_whitespace=True)
class Party(In):
    name:str=Field(min_length=1,max_length=120); state_code:str=Field(pattern=r'^\d{2}$'); address:str=Field(default='',max_length=300)
    @model_validator(mode='after')
    def state_matches(self):
        if self.gstin and self.gstin[:2]!=self.state_code: raise ValueError('GSTIN does not match state code')
        return self
class BranchIn(Party): gstin:str=Field(pattern=f'^{GSTIN}$'); address:str=Field(min_length=5,max_length=300)
class CustomerIn(Party): gstin:str=Field(default='',pattern=f'^({GSTIN})?$'); phone:str=Field(default='',max_length=20)
class ProductIn(In):
    sku:str=Field(min_length=1,max_length=60); name:str=Field(min_length=1,max_length=180); hsn:str=Field(pattern=r'^\d{4,8}$')
    price:Decimal=Field(ge=Decimal('0.01'),max_digits=10,decimal_places=2); gst_rate:Decimal=Field(ge=0,le=100,decimal_places=2)
class StockIn(In): branch_id:int; product_id:int; quantity:int=Field(ge=0,le=1000000)
class LineIn(In): product_id:int; quantity:int=Field(gt=0,le=100000)
Method=Literal['cash','upi','card','bank']
class InvoiceIn(In):
    branch_id:int; customer_id:int; items:list[LineIn]=Field(min_length=1,max_length=200); request_id:str=Field(min_length=8,max_length=60)
    payment:Decimal=Field(default=0,ge=0,decimal_places=2); payment_method:Method='cash'; serials:list[str]=Field(default=[],max_length=500)
class PaymentIn(In): amount:Decimal=Field(ge=Decimal('0.01'),decimal_places=2); method:Method='cash'; reference:str=Field(default='',max_length=100)

app=FastAPI(title='Inventory IQ Billing', version='1.1.0')
def env_role(name):
    for role,u,p in (('admin','APP_USER','APP_PASSWORD'),('cashier','CASHIER_USER','CASHIER_PASSWORD')):
        if name and name==os.getenv(u) and os.getenv(p): return role
_keys={}
def sign(value):
    secret=os.getenv('SECRET_KEY') or os.getenv('APP_PASSWORD','')
    if secret not in _keys: _keys[secret]=hashlib.scrypt(secret.encode(),salt=b'ef-session',n=2**14,r=8,p=1)
    return hmac.new(_keys[secret],value.encode(),'sha256').hexdigest()
def session_user(cookie):
    try: name,expires,signature=cookie.split('|')
    except ValueError: return None,None
    if not secrets.compare_digest(signature.encode(),sign(f'{name}|{expires}').encode()) or int(expires)<time.time(): return None,None
    if env_role(name): return env_role(name),name
    with SessionLocal() as db:
        u=db.scalar(select(User).where(User.username==name,User.active))
        return (u.role,u.username) if u else (None,None)
def basic_user(header):
    try: name,password=base64.b64decode(header.removeprefix('Basic ')).decode().split(':',1)
    except ValueError: return None,None
    if env_role(name):
        expected=os.getenv('APP_PASSWORD' if name==os.getenv('APP_USER') else 'CASHIER_PASSWORD')
        return (env_role(name),name) if secrets.compare_digest(password.encode(),expected.encode()) else (None,None)
    return check_user(header)
def blocked(ip):
    FAILS[ip]=[t for t in FAILS.get(ip,[]) if time.time()-t<300]
    return len(FAILS[ip])>=10
def client_ip(request): return request.client.host if request.client else '?'
def record(name,action,status):
    with SessionLocal() as db:
        db.add(Audit(username=name[:40],action=action[:200],status=status)); db.commit()
@app.middleware('http')
async def guard(request:Request, call_next):
    path=request.url.path
    if path in ('/health','/login','/api/login','/api/logout','/static/inventory-iq-logo-white.png'): return await call_next(request)
    if not os.getenv('APP_USER') or not os.getenv('APP_PASSWORD'): return JSONResponse({'detail':'Set APP_USER and APP_PASSWORD'},503)
    role,name=await run_in_threadpool(session_user,request.cookies.get('ef_session',''))
    header=request.headers.get('authorization','')
    if not role and header:
        ip=client_ip(request)
        if blocked(ip): return JSONResponse({'detail':'Too many failed logins. Wait 5 minutes.'},429)
        role,name=await run_in_threadpool(basic_user,header)
        if not role: FAILS[ip].append(time.time())
    if not role:
        return RedirectResponse('/login',303) if path in ('/','/dashboard') else JSONResponse({'detail':'Please log in'},401)
    if request.method=='POST' and not request.headers.get('content-type','').startswith('application/json'):
        return JSONResponse({'detail':'JSON required'},415)
    till=path in ('/api/invoices','/api/customers') or (path.startswith('/api/invoices/') and path.endswith('/payments'))
    if role=='cashier' and (path.startswith(('/api/reports','/api/docs')) or (request.method!='GET' and not till)):
        response=JSONResponse({'detail':'Admin login required'},403)
    else:
        request.state.role=role; request.state.user=name
        response=await call_next(request)
    if request.method=='POST': record(name,path,response.status_code)
    return response
app.mount('/static', StaticFiles(directory=BASE/'static'), name='static')
def get_db():
    with SessionLocal() as db: yield db
def row(o): return {c.name:getattr(o,c.name) for c in o.__table__.columns}
def save(db,obj,dup):
    db.add(obj)
    try: db.commit()
    except IntegrityError: db.rollback(); raise HTTPException(409,dup)
    return row(obj)
@app.get('/')
def home(): return FileResponse(BASE/'static'/'index.html')
@app.get('/dashboard')
def dashboard_page(): return FileResponse(BASE/'static'/'index.html')
@app.get('/health')
def health(db:Session=Depends(get_db)): db.execute(select(1)); return {'status':'ok'}
@app.post('/api/branches')
def add_branch(d:BranchIn, db:Session=Depends(get_db)): return save(db,Branch(**d.model_dump()),'Branch already exists')
@app.get('/api/branches')
def branches(db:Session=Depends(get_db)): return [row(x) for x in db.scalars(select(Branch).order_by(Branch.id))]
@app.post('/api/products')
def add_product(d:ProductIn, db:Session=Depends(get_db)): return save(db,Product(**d.model_dump()),'SKU already exists')
@app.get('/api/products')
def products(db:Session=Depends(get_db)): return [row(x) for x in db.scalars(select(Product).order_by(Product.name))]
@app.post('/api/customers')
def add_customer(d:CustomerIn, db:Session=Depends(get_db)): return save(db,Customer(**d.model_dump()),'Could not save')
@app.get('/api/customers')
def customers(db:Session=Depends(get_db)): return [row(x) for x in db.scalars(select(Customer).order_by(Customer.name))]
@app.post('/api/stock/set')
def set_stock(d:StockIn, db:Session=Depends(get_db)):
    if not db.get(Branch,d.branch_id) or not db.get(Product,d.product_id): raise HTTPException(404,'Branch or product not found')
    s=db.scalar(select(Stock).where(Stock.branch_id==d.branch_id,Stock.product_id==d.product_id).with_for_update())
    old=s.quantity if s else 0
    if s: s.quantity=d.quantity
    else: s=Stock(**d.model_dump())
    db.add(Movement(branch_id=d.branch_id,product_id=d.product_id,change_qty=d.quantity-old,reason='stock adjustment'))
    return save(db,s,'Stock changed, try again')
@app.get('/api/stock')
def stock(branch_id:int, db:Session=Depends(get_db)):
    q=select(Stock,Product).join(Product,Product.id==Stock.product_id).where(Stock.branch_id==branch_id)
    return [{'sku':p.sku,'name':p.name,'quantity':s.quantity} for s,p in db.execute(q)]

def out(db,i):
    return {**row(i),'branch':db.get(Branch,i.branch_id).name,'customer':db.get(Customer,i.customer_id).name,
            'credited':credited(db,i.id),'balance':i.total-i.paid-credited(db,i.id),'serials':sold_serials(db,i.invoice_no),'items':[row(x) for x in i.items]}
def next_number(db,branch_id,when,prefix='B'):
    year=when.year if when.month>=4 else when.year-1
    fy=f'{year%100:02d}{(year+1)%100:02d}'; key=f'{branch_id}-{fy}' if prefix=='B' else f'{prefix}{branch_id}-{fy}'
    if db.execute(update(Counter).where(Counter.key==key).values(value=Counter.value+1)).rowcount==0:
        db.add(Counter(key=key,value=1)); db.flush()
    n=db.scalar(select(Counter.value).where(Counter.key==key))
    number=f'{prefix}{branch_id:03d}/{fy}/{n:06d}'
    if len(number)>16: raise HTTPException(409,'Invoice number series is full')
    return number
@app.post('/api/invoices')
def create_invoice(d:InvoiceIn, db:Session=Depends(get_db)):
    old=db.scalar(select(Invoice).where(Invoice.request_id==d.request_id))
    if old: return out(db,old)
    b=db.get(Branch,d.branch_id); c=db.get(Customer,d.customer_id)
    if not b or not c: raise HTTPException(404,'Branch or customer not found')
    wanted={}
    for l in d.items: wanted[l.product_id]=wanted.get(l.product_id,0)+l.quantity
    intra=b.state_code==c.state_code
    sub=cg=sg=ig=Decimal('0'); items=[]; when=now()
    try:
        number=next_number(db,b.id,when)
        for pid,qty in sorted(wanted.items()):
            p=db.get(Product,pid)
            if not p: raise HTTPException(404,'Product not found')
            done=db.execute(update(Stock).where(Stock.branch_id==b.id,Stock.product_id==pid,Stock.quantity>=qty).values(quantity=Stock.quantity-qty))
            if done.rowcount!=1: raise HTTPException(409,f'Insufficient stock for {p.name}')
            base=money(p.price*qty)
            half=money(base*p.gst_rate/200) if intra else Decimal('0')
            full=Decimal('0') if intra else money(base*p.gst_rate/100)
            sub+=base; cg+=half; sg+=half; ig+=full
            items.append(Item(product_id=pid,product_name=p.name,hsn=p.hsn,quantity=qty,unit_price=p.price,gst_rate=p.gst_rate,line_total=base+2*half+full))
            db.add(Movement(branch_id=b.id,product_id=pid,change_qty=-qty,reason=f'invoice {number}'))
        use_serials(db,d.serials,wanted,[Serial.branch_id==b.id,Serial.status=='stock'],{'status':'sold','sold_at':when},'sold',number)
        total=sub+cg+sg+ig
        if d.payment>total: raise HTTPException(400,'Payment cannot exceed invoice total')
        inv=Invoice(invoice_no=number,request_id=d.request_id,branch_id=b.id,customer_id=c.id,subtotal=sub,cgst=cg,sgst=sg,igst=ig,total=total,
            paid=d.payment,created_at=when,items=items,place_of_supply=c.state_code,
            seller='\n'.join([b.name,b.address,'GSTIN: '+b.gstin]),buyer='\n'.join([c.name,c.address,'GSTIN: '+(c.gstin or 'Unregistered')]))
        db.add(inv); db.flush()
        if d.payment>0: db.add(Payment(invoice_id=inv.id,amount=d.payment,method=d.payment_method,reference=''))
        db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'Another bill was saved at the same moment. Press Create again.')
    return out(db,inv)
@app.get('/api/invoices')
def invoices(db:Session=Depends(get_db)): return [out(db,i) for i in db.scalars(select(Invoice).order_by(Invoice.id.desc()).limit(200))]
@app.get('/api/invoices/{iid}')
def invoice(iid:int, db:Session=Depends(get_db)):
    i=db.get(Invoice,iid)
    if not i: raise HTTPException(404,'Invoice not found')
    return out(db,i)
@app.post('/api/invoices/{iid}/payments')
def pay(iid:int, d:PaymentIn, db:Session=Depends(get_db)):
    new=func.round(Invoice.paid+d.amount,2)
    if db.execute(update(Invoice).where(Invoice.id==iid,new<=Invoice.total-select(func.coalesce(func.sum(CreditNote.total),0)).where(CreditNote.invoice_id==iid).scalar_subquery()).values(paid=new)).rowcount!=1:
        raise HTTPException(400,'Invoice not found or payment exceeds balance')
    db.add(Payment(invoice_id=iid,**d.model_dump())); db.commit()
    return out(db,db.get(Invoice,iid))
@app.get('/api/dashboard')
def dashboard(db:Session=Depends(get_db)):
    back=dict(db.execute(select(CreditNote.invoice_id,func.sum(CreditNote.total)).group_by(CreditNote.invoice_id)).all())
    n=0; sales=paid=due=Decimal('0')
    for iid,total,got in db.execute(select(Invoice.id,Invoice.total,Invoice.paid)):
        net=total-money(back.get(iid,0)); n+=1; sales+=net; paid+=got; due+=max(net-got,Decimal('0'))
    return {'invoice_count':n,'sales_total':money(sales),'collected':money(paid),'outstanding':money(due)}
@app.get('/api/me')
def me(request:Request): return {'role':request.state.role,'name':request.state.user}
def safe(x):
    s=str(x); return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
@app.get('/api/reports/sales.csv')
def sales(start:date, end:date, db:Session=Depends(get_db)):
    q=select(Invoice).where(Invoice.created_at>=datetime.combine(start,datetime.min.time()),Invoice.created_at<datetime.combine(end+timedelta(days=1),datetime.min.time())).order_by(Invoice.id)
    f=io.StringIO(); w=csv.writer(f)
    w.writerow(['Invoice','Date','Customer','Customer GSTIN','Place of supply','Taxable','CGST','SGST','IGST','Total','Paid','Due'])
    for i in db.scalars(q):
        buyer=i.buyer.split('\n')
        w.writerow([safe(x) for x in (i.invoice_no,i.created_at.date(),buyer[0],buyer[-1].removeprefix('GSTIN: '),i.place_of_supply,i.subtotal,i.cgst,i.sgst,i.igst,i.total,i.paid,i.total-i.paid)])
    return Response('\ufeff'+f.getvalue(),media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="sales_{start}_{end}.csv"'})

class Doc(Base):
    __tablename__='internal_docs'
    id: Mapped[int]=pk(); number: Mapped[str]=text(16,unique=True); request_id: Mapped[str]=text(60,unique=True)
    kind: Mapped[str]=text(10); title: Mapped[str]=text(30); branch_id: Mapped[int]=fk('branches.id')
    from_text: Mapped[str]=text(600); to_text: Mapped[str]=text(600); reference: Mapped[str]=text(100)
    lines: Mapped[list]=mapped_column(JSON)
    taxable: Mapped[Decimal]=amount(); cgst: Mapped[Decimal]=amount(); sgst: Mapped[Decimal]=amount(); igst: Mapped[Decimal]=amount(); total: Mapped[Decimal]=amount()
    created_at: Mapped[datetime]
make_tables()
class DocLine(LineIn): value:Decimal=Field(ge=Decimal('0.01'),max_digits=10,decimal_places=2)
class DocIn(In):
    kind:Literal['transfer','purchase','issue']; branch_id:int; to_branch_id:int|None=None
    party:str=Field(default='',max_length=180); party_gstin:str=Field(default='',pattern=f'^({GSTIN})?$'); reference:str=Field(default='',max_length=100)
    items:list[DocLine]=Field(min_length=1,max_length=200); request_id:str=Field(min_length=8,max_length=60); serials:list[str]=Field(default=[],max_length=500)
def move(db,branch_id,p,change,reason):
    q=update(Stock).where(Stock.branch_id==branch_id,Stock.product_id==p.id,Stock.quantity+change>=0).values(quantity=Stock.quantity+change)
    if db.execute(q).rowcount!=1:
        if change<0: raise HTTPException(409,f'Insufficient stock for {p.name}')
        db.add(Stock(branch_id=branch_id,product_id=p.id,quantity=change)); db.flush()
    db.add(Movement(branch_id=branch_id,product_id=p.id,change_qty=change,reason=reason))
def site(b): return '\n'.join([b.name,b.address,'GSTIN: '+b.gstin])
@app.post('/api/docs')
def create_doc(d:DocIn, db:Session=Depends(get_db)):
    old=db.scalar(select(Doc).where(Doc.request_id==d.request_id))
    if old: return row(old)
    b=db.get(Branch,d.branch_id); to=db.get(Branch,d.to_branch_id) if d.to_branch_id else None
    if not b: raise HTTPException(404,'Branch not found')
    taxed=False; intra=True; ref=d.reference
    if d.kind=='transfer':
        if not to or to.id==b.id: raise HTTPException(400,'Choose a different destination branch')
        taxed=to.gstin!=b.gstin; intra=to.state_code==b.state_code
        prefix,title=('T','Tax Invoice') if taxed else ('C','Delivery Challan')
        source,target=site(b),site(to)
    elif d.kind=='purchase':
        if not d.party or not ref: raise HTTPException(400,'Enter supplier name and bill number')
        taxed=bool(d.party_gstin); intra=d.party_gstin[:2]==b.state_code
        prefix,title,source,target='G','Goods Received Note',d.party+'\nGSTIN: '+(d.party_gstin or 'Unregistered'),site(b)
        if db.scalar(select(Doc).where(Doc.kind=='purchase',Doc.reference==ref,Doc.from_text==source)): raise HTTPException(409,'This supplier bill is already recorded')
    else:
        if not d.party: raise HTTPException(400,'Enter the department')
        prefix,title,source,target='I','Internal Issue Voucher',site(b),d.party
    when=now(); lines=[]; sub=cg=sg=ig=Decimal('0')
    try:
        number=next_number(db,b.id,when,prefix)
        for l in sorted(d.items,key=lambda x:x.product_id):
            p=db.get(Product,l.product_id)
            if not p: raise HTTPException(404,'Product not found')
            if d.kind!='purchase': move(db,b.id,p,-l.quantity,number)
            if d.kind=='purchase': move(db,b.id,p,l.quantity,number)
            if d.kind=='transfer': move(db,to.id,p,l.quantity,number)
            base=money(l.value*l.quantity); rate=p.gst_rate if taxed else Decimal('0')
            half=money(base*rate/200) if intra else Decimal('0'); full=Decimal('0') if intra else money(base*rate/100)
            sub+=base; cg+=half; sg+=half; ig+=full
            lines.append(dict(name=p.name,hsn=p.hsn,quantity=l.quantity,value=str(l.value),gst_rate=str(rate),amount=str(base)))
        if d.kind!='purchase':
            wanted={}
            for l in d.items: wanted[l.product_id]=wanted.get(l.product_id,0)+l.quantity
            use_serials(db,d.serials,wanted,[Serial.branch_id==b.id,Serial.status=='stock'],{'branch_id':to.id} if d.kind=='transfer' else {'status':'issued'},d.kind,number)
        doc=Doc(number=number,request_id=d.request_id,kind=d.kind,title=title,branch_id=b.id,from_text=source,to_text=target,reference=ref,lines=lines,
            taxable=sub,cgst=cg,sgst=sg,igst=ig,total=sub+cg+sg+ig,created_at=when)
        db.add(doc); db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(409,'Saved at the same moment as another document. Try again.')
    return row(doc)
@app.get('/api/docs')
def docs(db:Session=Depends(get_db)): return [row(x) for x in db.scalars(select(Doc).order_by(Doc.id.desc()).limit(200))]
@app.get('/api/reports/internal.csv')
def internal_csv(db:Session=Depends(get_db)):
    f=io.StringIO(); w=csv.writer(f); keys=['number','title','created_at','from_text','to_text','reference','taxable','cgst','sgst','igst','total']
    w.writerow(keys)
    for x in db.scalars(select(Doc).order_by(Doc.id)): w.writerow([safe(getattr(x,k)) for k in keys])
    return Response('\ufeff'+f.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="internal.csv"'})

@app.get('/api/reports/analytics')
def analytics(months:int=12, db:Session=Depends(get_db)):
    months=max(1,min(months,24)); t=now(); last=t.year*12+t.month-1
    keys=[f'{m//12}-{m%12+1:02d}' for m in range(last-months,last+1)]
    data={k:dict(month=k,sales=0,invoices=0,units=0,taxable=0,gst=0,paid=0,due=0,internal=0,buyers=set(),products={}) for k in keys}
    since=datetime((last-months)//12,(last-months)%12+1,1)
    for i in db.scalars(select(Invoice).where(Invoice.created_at>=since)):
        m=data.get(f'{i.created_at:%Y-%m}')
        if not m: continue
        m['invoices']+=1; m['sales']+=i.total; m['taxable']+=i.subtotal; m['gst']+=i.cgst+i.sgst+i.igst; m['paid']+=i.paid; m['due']+=i.total-i.paid
        m['buyers'].add(i.customer_id)
        for x in i.items:
            m['units']+=x.quantity; m['products'][x.product_name]=m['products'].get(x.product_name,0)+x.quantity
    for d in db.scalars(select(Doc).where(Doc.created_at>=since)):
        m=data.get(f'{d.created_at:%Y-%m}')
        if m: m['internal']+=d.total
    for r in db.scalars(select(CreditNote).where(CreditNote.created_at>=since)):
        m=data.get(f'{r.created_at:%Y-%m}')
        if not m: continue
        m['sales']-=r.total; m['taxable']-=r.taxable; m['gst']-=r.cgst+r.sgst+r.igst
        for x in r.lines:
            m['units']-=x['quantity']; m['products'][x['name']]=m['products'].get(x['name'],0)-x['quantity']
    for iid,when,value in db.execute(select(Invoice.id,Invoice.created_at,CreditNote.total).join(CreditNote,CreditNote.invoice_id==Invoice.id)):
        m=data.get(f'{when:%Y-%m}')
        if m: m['due']-=value
    previous=set(); out=[]
    for k in keys:
        m=data[k]; buyers=m.pop('buyers')
        m['churn']=round(100*len(previous-buyers)/len(previous),1) if previous else None
        m['lost']=len(previous-buyers); m['customers']=len(buyers); previous=buyers; out.append(m)
    q=select(Product.name,func.coalesce(func.sum(Stock.quantity),0)).outerjoin(Stock,Stock.product_id==Product.id).group_by(Product.id,Product.name)
    return {'months':out[1:],'stock':[{'name':n,'quantity':x} for n,x in db.execute(q)]}

class ProductImage(Base):
    __tablename__='product_images'
    product_id: Mapped[int]=mapped_column(ForeignKey('products.id'), primary_key=True); data: Mapped[str]=mapped_column(Text)
make_tables()
class ImageIn(In): data:str=Field(max_length=200000,pattern=r'^data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}$')
@app.post('/api/products/{pid}/image')
def set_image(pid:int, d:ImageIn, db:Session=Depends(get_db)):
    if not db.get(Product,pid): raise HTTPException(404,'Product not found')
    db.merge(ProductImage(product_id=pid,data=d.data)); db.commit()
    return {'ok':True}
@app.get('/api/images')
def get_images(db:Session=Depends(get_db)): return {x.product_id:x.data for x in db.scalars(select(ProductImage))}

FAILS={}
class User(Base):
    __tablename__='users'
    id: Mapped[int]=pk(); username: Mapped[str]=text(40,unique=True); salt: Mapped[str]=text(32); password_hash: Mapped[str]=text(128)
    role: Mapped[str]=text(10); active: Mapped[bool]
class Audit(Base):
    __tablename__='audit_log'
    id: Mapped[int]=pk(); username: Mapped[str]=text(40); action: Mapped[str]=text(200); status: Mapped[int]; created_at: Mapped[datetime]=mapped_column(default=now)
class CreditNote(Base):
    __tablename__='credit_notes'
    id: Mapped[int]=pk(); number: Mapped[str]=text(16,unique=True); request_id: Mapped[str]=text(60,unique=True); invoice_id: Mapped[int]=fk('invoices.id')
    reason: Mapped[str]=text(200); lines: Mapped[list]=mapped_column(JSON)
    taxable: Mapped[Decimal]=amount(); cgst: Mapped[Decimal]=amount(); sgst: Mapped[Decimal]=amount(); igst: Mapped[Decimal]=amount(); total: Mapped[Decimal]=amount()
    created_at: Mapped[datetime]
make_tables()
def hashed(password,salt): return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()
def check_user(header):
    try: name,password=base64.b64decode(header.removeprefix('Basic ')).decode().split(':',1)
    except ValueError: return None,None
    with SessionLocal() as db:
        u=db.scalar(select(User).where(User.username==name,User.active))
        if u and secrets.compare_digest(hashed(password,u.salt),u.password_hash): return u.role,u.username
    return None,None
class UserIn(BaseModel):
    username:str=Field(pattern=r'^[A-Za-z0-9_.-]{3,40}$'); password:str=Field(min_length=10,max_length=100); role:Literal['admin','cashier']
class ActiveIn(BaseModel): active:bool
@app.post('/api/users')
def add_user(d:UserIn, db:Session=Depends(get_db)):
    if d.username in (os.getenv('APP_USER'),os.getenv('CASHIER_USER')): raise HTTPException(409,'Username is reserved')
    salt=secrets.token_hex(16)
    save(db,User(username=d.username,salt=salt,password_hash=hashed(d.password,salt),role=d.role,active=True),'Username already exists')
    return {'ok':True}
@app.post('/api/users/{uid}/active')
def set_active(uid:int, d:ActiveIn, db:Session=Depends(get_db)):
    u=db.get(User,uid)
    if not u: raise HTTPException(404,'User not found')
    u.active=d.active; db.commit(); return {'ok':True}
@app.get('/api/reports/users')
def users(db:Session=Depends(get_db)): return [dict(id=u.id,username=u.username,role=u.role,active=u.active) for u in db.scalars(select(User).order_by(User.id))]
@app.get('/api/reports/audit')
def audit(db:Session=Depends(get_db)): return [row(x) for x in db.scalars(select(Audit).order_by(Audit.id.desc()).limit(200))]
def credited(db,iid): return money(db.scalar(select(func.coalesce(func.sum(CreditNote.total),0)).where(CreditNote.invoice_id==iid)))
class ReturnIn(In):
    items:list[LineIn]=Field(min_length=1,max_length=200); reason:str=Field(min_length=3,max_length=200); request_id:str=Field(min_length=8,max_length=60); serials:list[str]=Field(default=[],max_length=500)
@app.post('/api/invoices/{iid}/returns')
def add_return(iid:int, d:ReturnIn, db:Session=Depends(get_db)):
    old=db.scalar(select(CreditNote).where(CreditNote.request_id==d.request_id))
    if old: return row(old)
    # no-op write locks the invoice so two returns cannot both pass the quantity check
    if db.execute(update(Invoice).where(Invoice.id==iid).values(paid=Invoice.paid)).rowcount!=1: raise HTTPException(404,'Invoice not found')
    inv=db.get(Invoice,iid); done={}
    for r in db.scalars(select(CreditNote).where(CreditNote.invoice_id==iid)):
        for x in r.lines: done[x['product_id']]=done.get(x['product_id'],0)+x['quantity']
    sold={x.product_id:x for x in inv.items}; wanted={}
    for l in d.items: wanted[l.product_id]=wanted.get(l.product_id,0)+l.quantity
    intra=inv.igst==0; when=now(); lines=[]; sub=cg=sg=ig=Decimal('0')
    number=next_number(db,inv.branch_id,when,'R')
    for pid,q in wanted.items():
        x=sold.get(pid); before=done.get(pid,0)
        if not x or before+q>x.quantity: raise HTTPException(409,'Return is more than the quantity still with the customer')
        def part(n,div): return money(money(x.unit_price*n)*x.gst_rate/div)
        base=money(x.unit_price*q); half=part(before+q,200)-part(before,200) if intra else Decimal('0'); full=Decimal('0') if intra else part(before+q,100)-part(before,100)
        sub+=base; cg+=half; sg+=half; ig+=full
        move(db,inv.branch_id,db.get(Product,pid),q,number)
        lines.append(dict(product_id=pid,name=x.product_name,hsn=x.hsn,quantity=q,amount=str(base+2*half+full)))
    use_serials(db,d.serials,wanted,[Serial.number.in_(sold_serials(db,inv.invoice_no)),Serial.status=='sold'],{'status':'stock','sold_at':None},'returned',number)
    note=CreditNote(number=number,request_id=d.request_id,invoice_id=iid,reason=d.reason,lines=lines,taxable=sub,cgst=cg,sgst=sg,igst=ig,total=sub+cg+sg+ig,created_at=when)
    return save(db,note,'Saved at the same moment as another document. Try again.')
@app.get('/api/returns')
def returns(db:Session=Depends(get_db)):
    q=select(CreditNote,Invoice).join(Invoice,Invoice.id==CreditNote.invoice_id).order_by(CreditNote.id.desc()).limit(200)
    return [{**row(r),'invoice_no':i.invoice_no,'seller':i.seller,'buyer':i.buyer} for r,i in db.execute(q)]

class ProductFile(Base):
    __tablename__='product_files'
    product_id: Mapped[int]=mapped_column(ForeignKey('products.id'), primary_key=True); name: Mapped[str]=text(120); data: Mapped[str]=mapped_column(Text)
make_tables()
class FileIn(In): name:str=Field(min_length=1,max_length=120,pattern=r'(?i)\.(pdf|jpe?g|png|xlsx|docx|csv)$'); data:str=Field(max_length=2800000)
@app.post('/api/products/{pid}/file')
def set_file(pid:int, d:FileIn, db:Session=Depends(get_db)):
    if not db.get(Product,pid): raise HTTPException(404,'Product not found')
    try: base64.b64decode(d.data,validate=True)
    except ValueError: raise HTTPException(422,'Invalid file')
    db.merge(ProductFile(product_id=pid,name=d.name,data=d.data)); db.commit()
    return {'ok':True}
@app.get('/api/files')
def file_names(db:Session=Depends(get_db)): return dict(db.execute(select(ProductFile.product_id,ProductFile.name)).all())
@app.get('/api/products/{pid}/file')
def get_file(pid:int, db:Session=Depends(get_db)):
    f=db.get(ProductFile,pid)
    if not f: raise HTTPException(404,'No file')
    return Response(base64.b64decode(f.data),media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(f.name),'X-Content-Type-Options':'nosniff'})

class ProductInfo(Base):
    __tablename__='product_info'
    product_id: Mapped[int]=mapped_column(ForeignKey('products.id'), primary_key=True); category: Mapped[str]=text(60); brand: Mapped[str]=text(60); model_no: Mapped[str]=text(60)
make_tables()
class InfoIn(In): category:str=Field(min_length=1,max_length=60); brand:str=Field(min_length=1,max_length=60); model_no:str=Field(min_length=1,max_length=60)
@app.post('/api/products/{pid}/info')
def set_info(pid:int, d:InfoIn, db:Session=Depends(get_db)):
    if not db.get(Product,pid): raise HTTPException(404,'Product not found')
    db.merge(ProductInfo(product_id=pid,**d.model_dump())); db.commit()
    return {'ok':True}
@app.get('/api/catalogue')
def catalogue(db:Session=Depends(get_db)):
    qty=dict(db.execute(select(Stock.product_id,func.sum(Stock.quantity)).group_by(Stock.product_id)).all())
    q=select(Product,ProductInfo).outerjoin(ProductInfo,ProductInfo.product_id==Product.id).order_by(Product.name)
    return [{**row(p),'category':i.category if i else 'Unsorted','brand':i.brand if i else 'No brand','model_no':i.model_no if i else '','quantity':qty.get(p.id,0)} for p,i in db.execute(q)]

class Serial(Base):
    __tablename__='serials'
    number: Mapped[str]=text(60,primary_key=True); outdoor: Mapped[str]=text(60); product_id: Mapped[int]=fk('products.id'); branch_id: Mapped[int]=fk('branches.id')
    status: Mapped[str]=text(10); warranty_months: Mapped[int]; sold_at: Mapped[datetime|None]=mapped_column(nullable=True)
class SerialEvent(Base):
    __tablename__='serial_events'
    id: Mapped[int]=pk(); number: Mapped[str]=text(60,index=True); action: Mapped[str]=text(20); reference: Mapped[str]=text(16,index=True); created_at: Mapped[datetime]=mapped_column(default=now)
make_tables()
def sold_serials(db,invoice_no): return list(db.scalars(select(SerialEvent.number).where(SerialEvent.reference==invoice_no,SerialEvent.action=='sold')))
def use_serials(db,given,wanted,conds,changes,action,ref):
    given=[s.strip().upper() for s in given if s.strip()]
    if len(given)!=len(set(given)): raise HTTPException(409,'A serial number is entered twice')
    used=0
    for pid,qty in wanted.items():
        if not db.scalar(select(Serial.number).where(Serial.product_id==pid).limit(1)): continue
        mine=list(db.scalars(select(Serial.number).where(Serial.product_id==pid,Serial.number.in_(given),*conds)))
        if len(mine)!=qty: raise HTTPException(409,f'{db.get(Product,pid).name}: enter {qty} valid serial number(s)')
        for n in mine:
            if db.execute(update(Serial).where(Serial.number==n,*conds).values(**changes)).rowcount!=1: raise HTTPException(409,f'Serial {n} is no longer available')
            db.add(SerialEvent(number=n,action=action,reference=ref)); used+=1
    if used!=len(given): raise HTTPException(409,'A serial number does not belong to these items')
class SerialIn(In):
    branch_id:int; product_id:int; number:str=Field(pattern=r'^[A-Za-z0-9/_.-]{3,60}$'); outdoor:str=Field(default='',max_length=60); warranty_months:int=Field(ge=0,le=240)
@app.post('/api/serials')
def add_serial(d:SerialIn, db:Session=Depends(get_db)):
    s=db.scalar(select(Stock).where(Stock.branch_id==d.branch_id,Stock.product_id==d.product_id).with_for_update())
    have=db.scalar(select(func.count()).select_from(Serial).where(Serial.branch_id==d.branch_id,Serial.product_id==d.product_id,Serial.status=='stock'))
    if not s or have>=s.quantity: raise HTTPException(409,'All units in stock already have serials. Add stock first.')
    number=d.number.upper(); db.add(SerialEvent(number=number,action='registered',reference=''))
    save(db,Serial(**{**d.model_dump(),'number':number},status='stock'),'This serial number already exists')
    return {'ok':True}
@app.get('/api/serials')
def serials(db:Session=Depends(get_db)):
    q=select(Serial,Product.name,Branch.name).join(Product,Product.id==Serial.product_id).join(Branch,Branch.id==Serial.branch_id).order_by(Serial.number).limit(500)
    out=[]
    for s,product,branch in db.execute(q):
        events=db.scalars(select(SerialEvent).where(SerialEvent.number==s.number).order_by(SerialEvent.id)).all()
        until=None
        if s.sold_at:
            m=s.sold_at.month-1+s.warranty_months; until=f'{s.sold_at.year+m//12}-{m%12+1:02d}'
        out.append({**row(s),'product':product,'branch':branch,'until':until,'history':' → '.join(f'{e.action} {e.reference}'.strip() for e in events)})
    return out

class LoginIn(BaseModel): username:str=Field(min_length=1,max_length=40); password:str=Field(min_length=1,max_length=100)
@app.get('/login')
def login_page(): return FileResponse(BASE/'static'/'login.html')
@app.post('/api/login')
def login(d:LoginIn, request:Request, response:Response):
    ip=client_ip(request)
    if blocked(ip): raise HTTPException(429,'Too many failed logins. Wait 5 minutes.')
    role,name=basic_user('Basic '+base64.b64encode(f'{d.username}:{d.password}'.encode()).decode())
    if not role:
        FAILS[ip].append(time.time()); record(d.username,'login failed',401); raise HTTPException(401,'Wrong username or password')
    value=f'{name}|{int(time.time())+43200}'
    response.set_cookie('ef_session',value+'|'+sign(value),max_age=43200,httponly=True,samesite='strict',secure=request.url.scheme=='https' or bool(os.getenv('VERCEL')))
    record(name,'login',200)
    return {'role':role}

@app.post('/api/logout')
def logout(response:Response):
    response.delete_cookie('ef_session'); return {'ok':True}

@app.get('/api/reports/churn')
def churn(db:Session=Depends(get_db)):
    t=now(); this=t.year*12+t.month; history={}
    for cid,when,total in db.execute(select(Invoice.customer_id,Invoice.created_at,Invoice.total)):
        history.setdefault(cid,[]).append((when,total))
    lost=[]
    for cid,bills in history.items():
        months={w.year*12+w.month for w,_ in bills}
        if this-1 in months and this not in months:
            c=db.get(Customer,cid)
            lost.append(dict(name=c.name,phone=c.phone,last=max(w for w,_ in bills),bills=len(bills),spent=sum(v for _,v in bills)))
    return {'months':[dict(month=m['month'],churn=m['churn'],lost=m['lost'],customers=m['customers']) for m in analytics(12,db)['months']],'lost':sorted(lost,key=lambda x:-x['spent'])}
