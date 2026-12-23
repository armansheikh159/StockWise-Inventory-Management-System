from __future__ import annotations
import os, sqlite3, secrets
from pathlib import Path
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps
from flask import Flask, g, request, redirect, url_for, render_template, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data'
DATA.mkdir(exist_ok=True)
DB_PATH = DATA / 'stockwise_internal.db'
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('STOCKWISE_SECRET_KEY', 'replace-this-secret-before-real-use')
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

NAV = [
 ('Purchase', '🛒', [('Purchase Requisition','/purchase/requisitions'),('PR Approval List','/purchase/pr-approval'),('PR Approved','/purchase/pr-approved'),('Supplier Quotation List','/purchase/quotations'),('PO List','/purchase/orders'),('PO List Admin','/purchase/orders/admin'),('PO Approved List','/purchase/orders/approved'),('PO Receive List','/purchase/receipts'),('Product Receive Report','/purchase/receive-report'),('Product Receive 360','/purchase/receive-360')]),
 ('Store', '🏬', [('Requisition List','/store/requisitions'),('Issue Approval List','/store/issue-approvals'),('Stock Ledger','/store/ledger'),('Product Stock Summary','/store/summary'),('Inventory Stock','/store/inventory'),('Issue Summary','/store/issues')]),
 ('MIS Report', '📊', [('Consumption 360 View','/reports/consumption'),('Deleted Assets Receive','/reports/deleted-assets'),('Deleted Item Issues','/reports/deleted-issues')]),
 ('Product', '📦', [('Add Product','/products/add'),('Product List','/products'),('Archived Products','/products/archived'),('Product Category','/categories'),('Product In/Out','/products/movements')]),
 ('Settings', '⚙️', [('Security Settings','/settings/security/create-user'),('Organization Info','/settings/organization')]),
]

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'Employee', is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS organization_settings(id INTEGER PRIMARY KEY CHECK(id=1), organization_name TEXT NOT NULL DEFAULT 'Your Organization', address TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT '', currency_symbol TEXT NOT NULL DEFAULT '৳');
INSERT OR IGNORE INTO organization_settings(id) VALUES(1);
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, employee_code TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL, department TEXT NOT NULL, designation TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT '', is_active INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, supplier_code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, contact_person TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT '', address TEXT DEFAULT '', tax_id TEXT DEFAULT '', notes TEXT DEFAULT '', is_active INTEGER DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, description TEXT DEFAULT '', is_active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, sku TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category_id INTEGER, unit TEXT DEFAULT 'pcs', unit_price_paisa INTEGER DEFAULT 0, quantity REAL DEFAULT 0, reorder_level REAL DEFAULT 5, is_active INTEGER DEFAULT 1, archived_at TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(category_id) REFERENCES categories(id));
CREATE TABLE IF NOT EXISTS purchase_requisitions(id INTEGER PRIMARY KEY, pr_no TEXT UNIQUE NOT NULL, requested_by INTEGER, department TEXT NOT NULL, purpose TEXT NOT NULL, required_date TEXT, status TEXT DEFAULT 'Pending', requested_at TEXT DEFAULT CURRENT_TIMESTAMP, approved_by INTEGER, approved_at TEXT, FOREIGN KEY(requested_by) REFERENCES employees(id), FOREIGN KEY(approved_by) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS purchase_requisition_items(id INTEGER PRIMARY KEY, pr_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), FOREIGN KEY(pr_id) REFERENCES purchase_requisitions(id), FOREIGN KEY(product_id) REFERENCES products(id));
CREATE TABLE IF NOT EXISTS supplier_quotations(id INTEGER PRIMARY KEY, quotation_no TEXT UNIQUE NOT NULL, pr_id INTEGER NOT NULL, supplier_id INTEGER NOT NULL, quoted_total_paisa INTEGER NOT NULL, delivery_days INTEGER DEFAULT 0, terms TEXT DEFAULT '', submitted_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(pr_id) REFERENCES purchase_requisitions(id), FOREIGN KEY(supplier_id) REFERENCES suppliers(id));
CREATE TABLE IF NOT EXISTS supplier_quotation_items(id INTEGER PRIMARY KEY, quotation_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), unit_price_paisa INTEGER NOT NULL CHECK(unit_price_paisa>=0), FOREIGN KEY(quotation_id) REFERENCES supplier_quotations(id) ON DELETE CASCADE, FOREIGN KEY(product_id) REFERENCES products(id));
CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY, po_no TEXT UNIQUE NOT NULL, pr_id INTEGER NOT NULL, supplier_id INTEGER NOT NULL, status TEXT DEFAULT 'Draft', order_date TEXT NOT NULL, expected_date TEXT, total_amount_paisa INTEGER DEFAULT 0, created_by INTEGER, approved_by INTEGER, approved_at TEXT, FOREIGN KEY(pr_id) REFERENCES purchase_requisitions(id), FOREIGN KEY(supplier_id) REFERENCES suppliers(id), FOREIGN KEY(created_by) REFERENCES users(id), FOREIGN KEY(approved_by) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS purchase_order_items(id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), received_quantity REAL DEFAULT 0, unit_price_paisa INTEGER DEFAULT 0, FOREIGN KEY(po_id) REFERENCES purchase_orders(id), FOREIGN KEY(product_id) REFERENCES products(id));
CREATE TABLE IF NOT EXISTS purchase_order_details(id INTEGER PRIMARY KEY, po_id INTEGER NOT NULL UNIQUE, quotation_reference TEXT DEFAULT '', payment_terms TEXT DEFAULT '', notes TEXT DEFAULT '', FOREIGN KEY(po_id) REFERENCES purchase_orders(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS goods_received_notes(id INTEGER PRIMARY KEY, grn_no TEXT UNIQUE NOT NULL, po_id INTEGER NOT NULL, received_by INTEGER, received_at TEXT DEFAULT CURRENT_TIMESTAMP, note TEXT DEFAULT '', FOREIGN KEY(po_id) REFERENCES purchase_orders(id), FOREIGN KEY(received_by) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS goods_received_items(id INTEGER PRIMARY KEY, grn_id INTEGER NOT NULL, po_item_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), FOREIGN KEY(grn_id) REFERENCES goods_received_notes(id), FOREIGN KEY(po_item_id) REFERENCES purchase_order_items(id), FOREIGN KEY(product_id) REFERENCES products(id));
CREATE TABLE IF NOT EXISTS store_requisitions(id INTEGER PRIMARY KEY, sr_no TEXT UNIQUE NOT NULL, requested_by INTEGER, department TEXT NOT NULL, purpose TEXT NOT NULL, status TEXT DEFAULT 'Pending', requested_at TEXT DEFAULT CURRENT_TIMESTAMP, approved_by INTEGER, approved_at TEXT, FOREIGN KEY(requested_by) REFERENCES employees(id), FOREIGN KEY(approved_by) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS store_requisition_items(id INTEGER PRIMARY KEY, sr_id INTEGER NOT NULL, product_id INTEGER NOT NULL, quantity REAL NOT NULL CHECK(quantity>0), FOREIGN KEY(sr_id) REFERENCES store_requisitions(id), FOREIGN KEY(product_id) REFERENCES products(id));
CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL, movement_type TEXT NOT NULL CHECK(movement_type IN ('IN','OUT')), quantity REAL NOT NULL CHECK(quantity>0), reference_type TEXT NOT NULL, reference_id INTEGER, note TEXT DEFAULT '', performed_by INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(product_id) REFERENCES products(id), FOREIGN KEY(performed_by) REFERENCES users(id));
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, user_id INTEGER, action TEXT NOT NULL, details TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(id));
CREATE INDEX IF NOT EXISTS idx_stock_product ON stock_movements(product_id,created_at);
CREATE INDEX IF NOT EXISTS idx_pr_status ON purchase_requisitions(status);
CREATE INDEX IF NOT EXISTS idx_sr_status ON store_requisitions(status);
'''

def db():
    if 'db' not in g:
        c = sqlite3.connect(DB_PATH, timeout=20)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=20000')
        g.db = c
    return g.db

@app.teardown_appcontext
def close_db(exc=None):
    c = g.pop('db', None)
    if c is not None: c.close()

def init_db():
    c = sqlite3.connect(DB_PATH, timeout=20)
    c.execute('PRAGMA foreign_keys=ON')
    c.executescript(SCHEMA)
    existing={r[1] for r in c.execute('PRAGMA table_info(supplier_quotations)')}
    for name,definition in [('quote_reference',"TEXT NOT NULL DEFAULT ''"),('quotation_date',"TEXT NOT NULL DEFAULT ''"),('valid_until',"TEXT DEFAULT ''")]:
        if name not in existing: c.execute(f'ALTER TABLE supplier_quotations ADD COLUMN {name} {definition}')
    product_columns={r[1] for r in c.execute('PRAGMA table_info(products)')}
    if 'archived_at' not in product_columns:
        c.execute("ALTER TABLE products ADD COLUMN archived_at TEXT")
    c.commit(); c.close()

def me():
    uid = session.get('user_id')
    return db().execute('SELECT id,username,full_name,role,is_active FROM users WHERE id=?',(uid,)).fetchone() if uid else None

def audit(action, details=''):
    db().execute('INSERT INTO audit_logs(user_id,action,details) VALUES(?,?,?)',(session.get('user_id'),action,details))

def csrf():
    if '_csrf' not in session: session['_csrf'] = secrets.token_hex(24)
    return session['_csrf']

@app.context_processor
def globals_for_templates():
    return {'nav_groups': NAV, 'current_user': me(), 'csrf_token': csrf,
            'org': db().execute('SELECT organization_name,currency_symbol FROM organization_settings WHERE id=1').fetchone()}

@app.before_request
def gate_and_csrf():
    if request.endpoint == 'static': return
    if request.method == 'POST' and request.form.get('_csrf_token') != session.get('_csrf'):
        abort(400, description='Your form session expired. Refresh the page and try again.')
    if request.endpoint in ('setup','login'): return
    count = db().execute('SELECT COUNT(*) FROM users').fetchone()[0]
    if count == 0: return redirect(url_for('setup'))
    user = me()
    if not user or not user['is_active']:
        session.clear(); return redirect(url_for('login'))

def admin_only(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not me() or me()['role'] != 'Admin': abort(403)
        return fn(*a,**kw)
    return wrapped

def code(prefix): return f"{prefix}-{datetime.now():%y%m%d%H%M%S}-{secrets.token_hex(2).upper()}"
def qty(v):
    try:
        n=Decimal(str(v));
        if n<=0: raise ValueError()
        return float(n.quantize(Decimal('0.001'),rounding=ROUND_HALF_UP))
    except Exception: raise ValueError('Enter a quantity greater than zero.')
def paisa(v):
    try:
        n=Decimal(str(v or '0')).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
        if n<0: raise ValueError()
        return int(n*100)
    except Exception: raise ValueError('Enter a valid non-negative amount.')
def opts(sql, args=()): return [{'value':r[0],'label':r[1]} for r in db().execute(sql,args).fetchall()]
def product_opts(): return opts("SELECT id,sku||' — '||name||' (Stock: '||printf('%g',quantity)||')' FROM products WHERE is_active=1 ORDER BY name")
def employee_opts(): return opts("SELECT id,employee_code||' — '||full_name FROM employees WHERE is_active=1 ORDER BY full_name")
def supplier_opts(): return opts("SELECT id,supplier_code||' — '||name FROM suppliers WHERE is_active=1 ORDER BY name")
def category_opts(): return opts('SELECT id,name FROM categories WHERE is_active=1 ORDER BY name')
def page(title, subtitle, cols, rows, fields=None, form_title='Add Record', filters=None, empty='No records found.'):
    return render_template('module.html',title=title,subtitle=subtitle,columns=cols,rows=rows,fields=fields,
                           form_title=form_title,filters=filters,empty_message=empty)
def rows_as_dict(sql,args=()): return [dict(r) for r in db().execute(sql,args).fetchall()]
def add_actions(rows, action_builder):
    for r in rows: r['actions']=action_builder(r)
    return rows

@app.route('/setup',methods=['GET','POST'])
def setup():
    if db().execute('SELECT COUNT(*) FROM users').fetchone()[0]: return redirect(url_for('login'))
    if request.method=='POST':
        username=request.form.get('username','').strip(); full=request.form.get('full_name','').strip()
        pw=request.form.get('password',''); confirm=request.form.get('confirm_password','')
        if not username or not full or len(pw)<8: flash('Enter your name, username and a password of at least 8 characters.','danger')
        elif pw!=confirm: flash('Passwords do not match.','danger')
        else:
            db().execute('INSERT INTO users(username,full_name,password_hash,role) VALUES(?,?,?,\'Admin\')',(username,full,generate_password_hash(pw)))
            db().commit(); flash('Administrator created. Please sign in.','success'); return redirect(url_for('login'))
    return render_template('auth.html',setup=True)

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        u=db().execute('SELECT * FROM users WHERE username=? AND is_active=1',(request.form.get('username','').strip(),)).fetchone()
        if u and check_password_hash(u['password_hash'],request.form.get('password','')):
            session.clear(); session['user_id']=u['id']; session['_csrf']=secrets.token_hex(24)
            audit('Login',u['username']); db().commit(); return redirect(url_for('home'))
        flash('Incorrect username or password.','danger')
    return render_template('auth.html',setup=False)

@app.route('/logout',methods=['POST'])
def logout():
    if me(): audit('Logout',me()['username']); db().commit()
    session.clear(); return redirect(url_for('login'))

@app.route('/')
def home():
    d=db(); stats={
      'products':d.execute('SELECT COUNT(*) FROM products WHERE is_active=1').fetchone()[0],
      'suppliers':d.execute('SELECT COUNT(*) FROM suppliers WHERE is_active=1').fetchone()[0],
      'employees':d.execute('SELECT COUNT(*) FROM employees WHERE is_active=1').fetchone()[0],
      'purchase_pending':d.execute("SELECT COUNT(*) FROM purchase_requisitions WHERE status='Pending'").fetchone()[0],
      'store_pending':d.execute("SELECT COUNT(*) FROM store_requisitions WHERE status='Pending'").fetchone()[0],
      'low_stock':d.execute('SELECT COUNT(*) FROM products WHERE is_active=1 AND quantity<=reorder_level').fetchone()[0]}
    recent=rows_as_dict("SELECT m.created_at,p.sku,p.name,m.movement_type,m.quantity,m.reference_type FROM stock_movements m JOIN products p ON p.id=m.product_id ORDER BY m.id DESC LIMIT 8")
    return render_template('dashboard.html',stats=stats,recent=recent)

# Supplier and employee registers
@app.route('/suppliers')
def suppliers():
    data=rows_as_dict("SELECT id,supplier_code,name,contact_person,phone,email,address,'Active' status FROM suppliers WHERE is_active=1 ORDER BY id DESC")
    add_actions(data,lambda r:[
        {'label':'Edit','url':url_for('supplier_edit',sid=r['id']),'style':'secondary'},
        {'label':'Deactivate','url':url_for('supplier_toggle',sid=r['id']),'style':'danger'}
    ])
    return page('Supplier List','View and manage active supplier information.',[('supplier_code','Code'),('name','Supplier'),('contact_person','Contact'),('phone','Phone'),('email','Email'),('address','Address'),('status','Status')],data)

@app.route('/suppliers/add',methods=['GET','POST'])
def supplier_add():
    d=db()
    if request.method=='POST':
        name=request.form.get('name','').strip()
        if not name:
            flash('Supplier name is required.','danger')
        else:
            try:
                supplier_code=request.form.get('supplier_code','').strip() or code('SUP')
                d.execute('INSERT INTO suppliers(supplier_code,name,contact_person,phone,email,address,tax_id,notes) VALUES(?,?,?,?,?,?,?,?)',
                  (supplier_code,name,request.form.get('contact_person','').strip(),request.form.get('phone','').strip(),request.form.get('email','').strip(),request.form.get('address','').strip(),request.form.get('tax_id','').strip(),request.form.get('notes','').strip()))
                audit('Supplier added',name)
                d.commit()
                flash('Supplier saved successfully.','success')
                return redirect(url_for('suppliers'))
            except sqlite3.IntegrityError:
                d.rollback()
                flash('Supplier code already exists. Please use a different code.','danger')
    return render_template('supplier_add.html',title='Add Supplier')

@app.route('/suppliers/deactivated')
def deactivated_suppliers():
    data=rows_as_dict("SELECT id,supplier_code,name,contact_person,phone,email,address,'Inactive' status FROM suppliers WHERE is_active=0 ORDER BY id DESC")
    add_actions(data,lambda r:[
        {'label':'Edit','url':url_for('supplier_edit',sid=r['id']),'style':'secondary'},
        {'label':'Activate','url':url_for('supplier_toggle',sid=r['id']),'style':'success'}
    ])
    return page('Supplier List (Deactivated)','Review deactivated suppliers and reactivate them when needed.',[('supplier_code','Code'),('name','Supplier'),('contact_person','Contact'),('phone','Phone'),('email','Email'),('address','Address'),('status','Status')],data,empty='No deactivated suppliers found.')

@app.route('/suppliers/<int:sid>/edit',methods=['GET','POST'])
def supplier_edit(sid):
    d=db()
    supplier=d.execute('SELECT * FROM suppliers WHERE id=?',(sid,)).fetchone()
    if not supplier:
        abort(404)
    if request.method=='POST':
        code_value=request.form.get('supplier_code','').strip() or supplier['supplier_code']
        name=request.form.get('name','').strip()
        if not name:
            flash('Supplier name is required.','danger')
        else:
            try:
                d.execute("""UPDATE suppliers
                    SET supplier_code=?,name=?,contact_person=?,phone=?,email=?,address=?,tax_id=?,notes=?
                    WHERE id=?""",
                    (code_value,name,request.form.get('contact_person','').strip(),
                     request.form.get('phone','').strip(),request.form.get('email','').strip(),
                     request.form.get('address','').strip(),request.form.get('tax_id','').strip(),
                     request.form.get('notes','').strip(),sid))
                audit('Supplier updated',f"{code_value} / {name}")
                d.commit()
                flash('Supplier details updated successfully.','success')
                return redirect(url_for('suppliers'))
            except sqlite3.IntegrityError:
                d.rollback()
                flash('That supplier code is already used by another supplier.','danger')
    supplier=d.execute('SELECT * FROM suppliers WHERE id=?',(sid,)).fetchone()
    fields=[
        {'name':'supplier_code','label':'Supplier Code (optional)','value':supplier['supplier_code']},
        {'name':'name','label':'Supplier / Vendor Name','required':1,'value':supplier['name']},
        {'name':'contact_person','label':'Contact Person','value':supplier['contact_person']},
        {'name':'phone','label':'Phone','value':supplier['phone']},
        {'name':'email','label':'Email','type':'email','value':supplier['email']},
        {'name':'address','label':'Address','wide':1,'value':supplier['address']},
        {'name':'tax_id','label':'Trade License / Tax ID','value':supplier['tax_id']},
        {'name':'notes','label':'Notes','type':'textarea','wide':1,'value':supplier['notes']}
    ]
    return render_template('supplier_edit.html',supplier=supplier,fields=fields)

@app.route('/suppliers/<int:sid>/toggle',methods=['POST'])
def supplier_toggle(sid):
    d=db()
    supplier=d.execute('SELECT id,is_active,name FROM suppliers WHERE id=?',(sid,)).fetchone()
    if not supplier: abort(404)
    new_status=1-int(supplier['is_active'])
    d.execute('UPDATE suppliers SET is_active=? WHERE id=?',(new_status,sid))
    audit('Supplier activated' if new_status else 'Supplier deactivated',supplier['name'])
    d.commit()
    flash('Supplier activated successfully.' if new_status else 'Supplier deactivated successfully.','success')
    return redirect(url_for('suppliers') if new_status else url_for('deactivated_suppliers'))

@app.route('/employees')
def employees():
    data=rows_as_dict("SELECT id,employee_code,full_name,department,designation,phone,email,'Active' status FROM employees WHERE is_active=1 ORDER BY id DESC")
    add_actions(data,lambda r:[
        {'label':'Edit','url':url_for('employee_edit',eid=r['id']),'style':'secondary'},
        {'label':'Deactivate','url':url_for('employee_toggle',eid=r['id']),'style':'danger','confirm':'Deactivate this employee?'} ,
        {'label':'Delete','url':url_for('employee_delete',eid=r['id']),'style':'danger','confirm':'Permanently delete this employee? This cannot be undone.'}
    ])
    return page('Employee List','View and manage active employee records.',[('employee_code','Employee ID'),('full_name','Employee Name'),('department','Department'),('designation','Designation'),('phone','Phone'),('email','Email'),('status','Status')],data,empty='No active employees found.')

@app.route('/employees/add',methods=['GET','POST'])
def employee_add():
    d=db()
    if request.method=='POST':
        name=request.form.get('full_name','').strip(); dept=request.form.get('department','').strip()
        if not name or not dept:
            flash('Employee name and department are required.','danger')
        else:
            try:
                employee_code=request.form.get('employee_code','').strip() or code('EMP')
                d.execute('INSERT INTO employees(employee_code,full_name,department,designation,phone,email) VALUES(?,?,?,?,?,?)',
                    (employee_code,name,dept,request.form.get('designation','').strip(),request.form.get('phone','').strip(),request.form.get('email','').strip()))
                audit('Employee added',name); d.commit(); flash('Employee saved successfully.','success'); return redirect(url_for('employees'))
            except sqlite3.IntegrityError:
                d.rollback(); flash('Employee ID already exists. Please use a different ID.','danger')
    return render_template('employee_add.html',title='Add Employee')

@app.route('/employees/deactivated')
def deactivated_employees():
    data=rows_as_dict("SELECT id,employee_code,full_name,department,designation,phone,email,'Inactive' status FROM employees WHERE is_active=0 ORDER BY id DESC")
    add_actions(data,lambda r:[
        {'label':'Edit','url':url_for('employee_edit',eid=r['id']),'style':'secondary'},
        {'label':'Activate','url':url_for('employee_toggle',eid=r['id']),'style':'success'},
        {'label':'Delete','url':url_for('employee_delete',eid=r['id']),'style':'danger','confirm':'Permanently delete this employee? This cannot be undone.'}
    ])
    return page('Employee List (Deactivated)','View deactivated employees and reactivate them when needed.',[('employee_code','Employee ID'),('full_name','Employee Name'),('department','Department'),('designation','Designation'),('phone','Phone'),('email','Email'),('status','Status')],data,empty='No deactivated employees found.')

@app.route('/employees/<int:eid>/edit',methods=['GET','POST'])
def employee_edit(eid):
    d=db(); employee=d.execute('SELECT * FROM employees WHERE id=?',(eid,)).fetchone()
    if not employee: abort(404)
    if request.method=='POST':
        employee_code=request.form.get('employee_code','').strip() or employee['employee_code']
        name=request.form.get('full_name','').strip(); dept=request.form.get('department','').strip()
        if not name or not dept: flash('Employee name and department are required.','danger')
        else:
            try:
                d.execute('UPDATE employees SET employee_code=?,full_name=?,department=?,designation=?,phone=?,email=? WHERE id=?',
                    (employee_code,name,dept,request.form.get('designation','').strip(),request.form.get('phone','').strip(),request.form.get('email','').strip(),eid))
                audit('Employee updated',name); d.commit(); flash('Employee updated successfully.','success')
                return redirect(url_for('deactivated_employees') if employee['is_active']==0 else url_for('employees'))
            except sqlite3.IntegrityError:
                d.rollback(); flash('Employee ID already exists.','danger')
        employee=d.execute('SELECT * FROM employees WHERE id=?',(eid,)).fetchone()
    return render_template('employee_edit.html',employee=employee)

@app.route('/employees/<int:eid>/toggle',methods=['POST'])
def employee_toggle(eid):
    d=db(); employee=d.execute('SELECT id,is_active,full_name FROM employees WHERE id=?',(eid,)).fetchone()
    if not employee: abort(404)
    d.execute('UPDATE employees SET is_active=1-is_active WHERE id=?',(eid,)); audit('Employee status changed',employee['full_name']); d.commit()
    flash('Employee activated successfully.' if employee['is_active']==0 else 'Employee deactivated successfully.','success')
    return redirect(url_for('employees') if employee['is_active']==0 else url_for('deactivated_employees'))

@app.route('/employees/<int:eid>/delete',methods=['POST'])
def employee_delete(eid):
    d=db(); employee=d.execute('SELECT id,full_name FROM employees WHERE id=?',(eid,)).fetchone()
    if not employee: abort(404)
    try:
        d.execute('DELETE FROM employees WHERE id=?',(eid,)); audit('Employee deleted',employee['full_name']); d.commit()
        flash('Employee deleted successfully.','success')
    except sqlite3.IntegrityError:
        d.rollback(); flash('This employee is linked to existing requisitions or records and cannot be permanently deleted. Deactivate the employee instead.','danger')
    return redirect(url_for('employees'))

@app.route('/categories',methods=['GET','POST'])
def categories():
    d=db()
    if request.method=='POST':
        try:
            d.execute('INSERT INTO categories(name,description) VALUES(?,?)',(request.form.get('name','').strip(),request.form.get('description','').strip()))
            audit('Category added',request.form.get('name','')); d.commit(); flash('Category saved.','success'); return redirect(url_for('categories'))
        except sqlite3.IntegrityError: d.rollback(); flash('Category name is required and must be unique.','danger')
    data=rows_as_dict('SELECT c.name,c.description,COUNT(p.id) product_count FROM categories c LEFT JOIN products p ON p.category_id=c.id AND p.is_active=1 WHERE c.is_active=1 GROUP BY c.id ORDER BY c.name')
    f=[{'name':'name','label':'Category Name','required':1},{'name':'description','label':'Description','type':'textarea','wide':1}]
    return page('Product Category','Create and maintain inventory categories.',[('name','Category'),('description','Description'),('product_count','Active Products')],data,f,'Add Category')

@app.route('/products/add', methods=['GET', 'POST'])
def add_product():
    d = db()
    if request.method == 'POST':
        try:
            sku = request.form.get('sku', '').strip()
            name = request.form.get('name', '').strip()
            opening = float(request.form.get('opening_qty') or 0)
            reorder = float(request.form.get('reorder_level') or 5)
            price = paisa(request.form.get('unit_price') or 0)
            if not sku or not name or opening < 0 or reorder < 0:
                raise ValueError('SKU and product name are required; quantities cannot be negative.')
            cur = d.execute(
                'INSERT INTO products(sku,name,category_id,unit,unit_price_paisa,reorder_level) VALUES(?,?,?,?,?,?)',
                (sku, name, request.form.get('category_id') or None,
                 request.form.get('unit', 'pcs'), price, reorder)
            )
            pid = cur.lastrowid
            if opening > 0:
                d.execute('UPDATE products SET quantity=? WHERE id=?', (opening, pid))
                d.execute("INSERT INTO stock_movements(product_id,movement_type,quantity,reference_type,note,performed_by) VALUES(?,'IN',?,'Opening Stock','Initial stock',?)",
                          (pid, opening, session['user_id']))
            audit('Product added', f'{sku} - {name}')
            d.commit()
            flash('Product saved successfully.', 'success')
            return redirect(url_for('products'))
        except (ValueError, sqlite3.IntegrityError) as e:
            d.rollback()
            flash(str(e) if isinstance(e, ValueError) else 'SKU already exists. Please use a unique SKU.', 'danger')

    fields = [
        {'name':'sku','label':'SKU / Item Code','required':1},
        {'name':'name','label':'Product Name','required':1},
        {'name':'category_id','label':'Category','type':'select','options':category_opts()},
        {'name':'unit','label':'Unit','value':'pcs'},
        {'name':'opening_qty','label':'Opening Quantity','type':'number','value':'0','step':'0.001'},
        {'name':'reorder_level','label':'Reorder Level','type':'number','value':'5','step':'0.001'},
        {'name':'unit_price','label':'Unit Price','type':'number','value':'0','step':'0.01'}
    ]
    return render_template('add_product.html', title='Add Product', subtitle='Register a new product in the inventory.', fields=fields)

@app.route('/products', methods=['GET'])
def products():
    q = request.args.get('q', '').strip()
    like = f'%{q}%'
    data = rows_as_dict(
        "SELECT p.id,p.sku,p.name,COALESCE(c.name,'Uncategorised') category,p.unit,p.quantity,p.reorder_level,printf('%.2f',p.unit_price_paisa/100.0) unit_price "
        "FROM products p LEFT JOIN categories c ON c.id=p.category_id "
        "WHERE p.is_active=1 AND (?='' OR p.name LIKE ? OR p.sku LIKE ?) ORDER BY p.name",
        (q, like, like)
    )
    add_actions(data, lambda r: [{'label':'Archive','url':url_for('product_archive',pid=r['id']),'style':'danger','confirm':'Archive this product? It must have zero stock.'}])
    filters = [{'name':'q','label':'Search by Product Name or SKU','type':'search','value':q}]
    return page(
        'Product List',
        'View product records and search by product name or SKU. Use Add Product to register a new item.',
        [('sku','SKU / Product Code'),('name','Product Name'),('category','Category'),('unit','Unit'),('quantity','Available Quantity'),('reorder_level','Reorder Level'),('unit_price','Unit Price (৳)')],
        data, filters=filters, empty='No matching products found.'
    )

@app.route('/products/<int:pid>/archive',methods=['POST'])
def product_archive(pid):
    p=db().execute('SELECT * FROM products WHERE id=? AND is_active=1',(pid,)).fetchone()
    if not p: abort(404)
    if p['quantity']>0: flash('Product cannot be archived while stock remains. Issue or adjust stock to zero first.','danger')
    else: db().execute('UPDATE products SET is_active=0,archived_at=CURRENT_TIMESTAMP WHERE id=?',(pid,)); audit('Product archived',p['sku']); db().commit(); flash('Product archived; historical movement records are retained.','success')
    return redirect(url_for('products'))

@app.route('/products/archived', methods=['GET'])
def archived_products():
    q = request.args.get('q', '').strip()
    like = f'%{q}%'
    data = rows_as_dict(
        "SELECT p.id,p.sku,p.name,COALESCE(c.name,'Uncategorised') category,p.unit,p.quantity,p.archived_at "
        "FROM products p LEFT JOIN categories c ON c.id=p.category_id "
        "WHERE p.is_active=0 AND (?='' OR p.name LIKE ? OR p.sku LIKE ?) ORDER BY p.archived_at DESC,p.name",
        (q, like, like)
    )
    add_actions(data, lambda r: [{'label':'Restore','url':url_for('product_restore',pid=r['id']),'style':'success','confirm':'Restore this product to the active Product List?'}])
    filters = [{'name':'q','label':'Search by Product Name or SKU','type':'search','value':q}]
    return page('Archived Products','Archived products are hidden from active workflows; their historical stock movements remain available in MIS reports.',
        [('sku','SKU'),('name','Product'),('category','Category'),('unit','Unit'),('quantity','Stock at Archive'),('archived_at','Archived At')],
        data, filters=filters, empty='No archived products found.')

@app.route('/products/<int:pid>/restore', methods=['POST'])
def product_restore(pid):
    p = db().execute('SELECT * FROM products WHERE id=? AND is_active=0',(pid,)).fetchone()
    if not p: abort(404)
    db().execute('UPDATE products SET is_active=1,archived_at=NULL WHERE id=?',(pid,))
    audit('Product restored',p['sku'])
    db().commit()
    flash('Product restored to the active Product List. Historical movements were preserved.','success')
    return redirect(url_for('archived_products'))

# Purchase requisition and approvals
@app.route('/purchase/requisitions',methods=['GET','POST'])
def purchase_requisitions():
    d=db()
    if request.method=='POST':
        try:
            q=qty(request.form.get('quantity')); pid=int(request.form.get('product_id')); dept=request.form.get('department','').strip(); purpose=request.form.get('purpose','').strip()
            if not dept or not purpose: raise ValueError('Department and purpose are required.')
            cur=d.execute('INSERT INTO purchase_requisitions(pr_no,requested_by,department,purpose,required_date) VALUES(?,?,?,?,?)',(code('PR'),request.form.get('requested_by') or None,dept,purpose,request.form.get('required_date') or None))
            d.execute('INSERT INTO purchase_requisition_items(pr_id,product_id,quantity) VALUES(?,?,?)',(cur.lastrowid,pid,q)); audit('Purchase requisition submitted',str(cur.lastrowid)); d.commit(); flash('Purchase requisition submitted.','success'); return redirect(url_for('purchase_requisitions'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: d.rollback(); flash(str(e),'danger')
    data=rows_as_dict("SELECT pr.pr_no,COALESCE(e.full_name,'Not assigned') requester,pr.department,p.name product,pri.quantity,pr.required_date,pr.status,pr.requested_at FROM purchase_requisitions pr LEFT JOIN employees e ON e.id=pr.requested_by JOIN purchase_requisition_items pri ON pri.pr_id=pr.id JOIN products p ON p.id=pri.product_id ORDER BY pr.id DESC")
    f=[{'name':'requested_by','label':'Requested By','type':'select','options':employee_opts()},{'name':'department','label':'Department','required':1},{'name':'product_id','label':'Product','type':'select','options':product_opts(),'required':1},{'name':'quantity','label':'Required Quantity','type':'number','step':'0.001','required':1},{'name':'required_date','label':'Required Date','type':'date'},{'name':'purpose','label':'Purpose / Justification','type':'textarea','wide':1,'required':1}]
    return page('Purchase Requisition','Submit requests for products that need to be purchased.',[('pr_no','PR No.'),('requester','Requester'),('department','Department'),('product','Product'),('quantity','Qty'),('required_date','Required Date'),('status','Status'),('requested_at','Submitted')],data,f,'Issue Purchase Requisition')

@app.route('/purchase/pr-approval')
def pr_approval():
    data=rows_as_dict("SELECT pr.id,pr.pr_no,COALESCE(e.full_name,'Not assigned') requester,pr.department,p.name product,pri.quantity,pr.purpose,pr.required_date FROM purchase_requisitions pr LEFT JOIN employees e ON e.id=pr.requested_by JOIN purchase_requisition_items pri ON pri.pr_id=pr.id JOIN products p ON p.id=pri.product_id WHERE pr.status='Pending' ORDER BY pr.id")
    for r in data: r['actions']=[{'label':'Approve','url':url_for('pr_decide',pid=r['id'],decision='Approved'),'style':'success'},{'label':'Reject','url':url_for('pr_decide',pid=r['id'],decision='Rejected'),'style':'danger'}]
    return page('PR Approval List','Review and approve or reject pending purchase requisitions.',[('pr_no','PR No.'),('requester','Requester'),('department','Department'),('product','Product'),('quantity','Qty'),('purpose','Purpose'),('required_date','Required Date')],data,empty='No purchase requisitions are waiting for approval.')

@app.route('/purchase/pr-approved')
def pr_approved():
    data=rows_as_dict("SELECT pr.pr_no,COALESCE(e.full_name,'Not assigned') requester,pr.department,p.name product,pri.quantity,pr.purpose,pr.required_date,COALESCE(u.full_name,'Not recorded') approved_by,pr.approved_at FROM purchase_requisitions pr LEFT JOIN employees e ON e.id=pr.requested_by LEFT JOIN users u ON u.id=pr.approved_by JOIN purchase_requisition_items pri ON pri.pr_id=pr.id JOIN products p ON p.id=pri.product_id WHERE pr.status='Approved' ORDER BY pr.approved_at DESC,pr.id DESC")
    return page('PR Approved','View purchase requisitions that have been approved.',[('pr_no','PR No.'),('requester','Requester'),('department','Department'),('product','Product'),('quantity','Qty'),('purpose','Purpose'),('required_date','Required Date'),('approved_by','Approved By'),('approved_at','Approved At')],data,empty='No approved purchase requisitions found.')

@app.route('/purchase/pr/<int:pid>/<decision>',methods=['POST'])
def pr_decide(pid,decision):
    if decision not in ('Approved','Rejected'): abort(400)
    cur=db().execute('UPDATE purchase_requisitions SET status=?,approved_by=?,approved_at=CURRENT_TIMESTAMP WHERE id=? AND status=\'Pending\'',(decision,session['user_id'],pid))
    if cur.rowcount: audit('Purchase requisition '+decision,str(pid)); db().commit(); flash('Purchase requisition '+decision.lower()+'.','success')
    else: flash('This requisition is no longer pending.','warning')
    return redirect(url_for('pr_approval'))

@app.route('/purchase/quotations',methods=['GET','POST'])
def quotations():
    d=db()
    if request.method=='POST':
        try:
            pr=int(request.form.get('pr_id') or 0); sup=int(request.form.get('supplier_id') or 0)
            quote_ref=request.form.get('quote_reference','').strip()
            qdate=request.form.get('quotation_date') or date.today().isoformat()
            valid=request.form.get('valid_until') or ''
            delivery=int(request.form.get('delivery_days') or 0)
            if delivery < 0: raise ValueError('Delivery days cannot be negative.')
            try: date.fromisoformat(qdate)
            except ValueError: raise ValueError('Enter a valid quotation date.')
            if valid:
                try: date.fromisoformat(valid)
                except ValueError: raise ValueError('Enter a valid quotation expiry date.')
            terms=request.form.get('terms','').strip()
            product_ids=request.form.getlist('product_id[]')
            quantities=request.form.getlist('quantity[]')
            prices=request.form.getlist('unit_price[]')
            if not quote_ref: raise ValueError('Enter the supplier quotation reference.')
            if not d.execute("SELECT id FROM purchase_requisitions WHERE id=? AND status='Approved'",(pr,)).fetchone(): raise ValueError('Select an approved purchase requisition.')
            if not d.execute('SELECT id FROM suppliers WHERE id=? AND is_active=1',(sup,)).fetchone(): raise ValueError('Select an active supplier.')
            if valid and valid < qdate: raise ValueError('Quotation expiry date cannot be earlier than quotation date.')
            if not (len(product_ids)==len(quantities)==len(prices)) or not product_ids: raise ValueError('Add at least one quotation item.')
            lines=[]; total=0
            pr_items={r['product_id']:float(r['quantity']) for r in d.execute('SELECT product_id,quantity FROM purchase_requisition_items WHERE pr_id=?',(pr,)).fetchall()}
            for pid_raw,qty_raw,price_raw in zip(product_ids,quantities,prices):
                pid=int(pid_raw); quantity=qty(qty_raw); unit_paisa=paisa(price_raw)
                if pid not in pr_items: raise ValueError('Every quotation product must belong to the selected approved PR.')
                if quantity > pr_items[pid]: raise ValueError('Quoted quantity cannot exceed the requested PR quantity.')
                if any(x[0]==pid for x in lines): raise ValueError('A product can appear only once per quotation.')
                lines.append((pid,quantity,unit_paisa)); total += int((Decimal(str(quantity))*Decimal(unit_paisa)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
            cur=d.execute('INSERT INTO supplier_quotations(quotation_no,pr_id,supplier_id,quoted_total_paisa,delivery_days,terms,quote_reference,quotation_date,valid_until) VALUES(?,?,?,?,?,?,?,?,?)',(code('QT'),pr,sup,total,delivery,terms,quote_ref,qdate,valid))
            for pid,quantity,unit_paisa in lines:
                d.execute('INSERT INTO supplier_quotation_items(quotation_id,product_id,quantity,unit_price_paisa) VALUES(?,?,?,?)',(cur.lastrowid,pid,quantity,unit_paisa))
            audit('Supplier quotation added',f'{quote_ref} / PR {pr}'); d.commit(); flash('Supplier quotation saved with item details.','success'); return redirect(url_for('quotations'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e:
            d.rollback(); flash(str(e),'danger')
    data=rows_as_dict("SELECT q.quotation_no,q.quote_reference,pr.pr_no,s.name supplier,q.quotation_date,q.valid_until,printf('%.2f',q.quoted_total_paisa/100.0) quoted_total,q.delivery_days,q.terms,CASE WHEN q.valid_until<>'' AND q.valid_until<date('now') THEN 'Expired' ELSE 'Valid' END validity,CASE WHEN q.quoted_total_paisa=(SELECT MIN(q2.quoted_total_paisa) FROM supplier_quotations q2 WHERE q2.pr_id=q.pr_id) THEN 'Lowest for PR' ELSE '—' END price_position,(SELECT COUNT(*) FROM supplier_quotation_items qi WHERE qi.quotation_id=q.id) item_count FROM supplier_quotations q JOIN purchase_requisitions pr ON pr.id=q.pr_id JOIN suppliers s ON s.id=q.supplier_id ORDER BY q.id DESC")
    prs=opts("SELECT id,pr_no||' — '||department FROM purchase_requisitions WHERE status='Approved' ORDER BY id DESC")
    products=rows_as_dict("SELECT p.id,p.sku,p.name,p.unit,pri.quantity,pri.pr_id FROM purchase_requisition_items pri JOIN products p ON p.id=pri.product_id JOIN purchase_requisitions pr ON pr.id=pri.pr_id WHERE pr.status='Approved' ORDER BY p.name")
    suppliers=supplier_opts()
    return render_template('quotations.html',title='Supplier Quotation List',subtitle='Record, review and compare supplier quotations against approved purchase requisitions.',prs=prs,products=products,suppliers=suppliers,rows=data,today=date.today().isoformat(),csrf_token=csrf)

def po_data(where='',args=()):
    return rows_as_dict("SELECT po.id,po.po_no,pr.pr_no,s.name supplier,p.name product,poi.quantity,poi.received_quantity,poi.unit_price_paisa/100.0 unit_price,po.status,po.order_date,po.expected_date,printf('%.2f',po.total_amount_paisa/100.0) total_amount,COALESCE(pod.quotation_reference,'') quotation_reference,COALESCE(pod.payment_terms,'') payment_terms,COALESCE(pod.notes,'') notes FROM purchase_orders po JOIN purchase_requisitions pr ON pr.id=po.pr_id JOIN suppliers s ON s.id=po.supplier_id JOIN purchase_order_items poi ON poi.po_id=po.id JOIN products p ON p.id=poi.product_id LEFT JOIN purchase_order_details pod ON pod.po_id=po.id "+where+" ORDER BY po.id DESC",args)

@app.route('/purchase/orders',methods=['GET','POST'])
def purchase_orders():
    d=db()
    if request.method=='POST':
        try:
            pr=int(request.form.get('pr_id') or 0)
            sup=int(request.form.get('supplier_id') or 0)
            price=paisa(request.form.get('unit_price'))
            expected=request.form.get('expected_date') or None
            if expected:
                try: date.fromisoformat(expected)
                except ValueError: raise ValueError('Enter a valid expected delivery date.')
            item=d.execute("SELECT pri.product_id,pri.quantity,pr.status FROM purchase_requisition_items pri JOIN purchase_requisitions pr ON pr.id=pri.pr_id WHERE pr.id=?",(pr,)).fetchone()
            if not item or item['status']!='Approved': raise ValueError('A PO can only be created from an approved PR.')
            if not d.execute('SELECT id FROM suppliers WHERE id=? AND is_active=1',(sup,)).fetchone(): raise ValueError('Select an active supplier.')
            total=int(price*item['quantity'])
            cur=d.execute("INSERT INTO purchase_orders(po_no,pr_id,supplier_id,status,order_date,expected_date,total_amount_paisa,created_by) VALUES(?,?,?,'Draft',?,?,?,?)",(code('PO'),pr,sup,date.today().isoformat(),expected,total,session['user_id']))
            d.execute('INSERT INTO purchase_order_items(po_id,product_id,quantity,unit_price_paisa) VALUES(?,?,?,?)',(cur.lastrowid,item['product_id'],item['quantity'],price))
            d.execute('INSERT INTO purchase_order_details(po_id,quotation_reference,payment_terms,notes) VALUES(?,?,?,?)',(cur.lastrowid,request.form.get('quotation_reference','').strip(),request.form.get('payment_terms','').strip(),request.form.get('notes','').strip()))
            audit('Purchase order created',str(cur.lastrowid)); d.commit(); flash('Purchase order created as Draft. Inventory stock has not changed.','success'); return redirect(url_for('purchase_orders'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: d.rollback(); flash(str(e),'danger')
    f=[{'name':'pr_id','label':'Approved PR','type':'select','options':opts("SELECT pr.id,pr.pr_no||' — '||pr.department||' — '||p.name||' (Qty: '||printf('%g',pri.quantity)||')' FROM purchase_requisitions pr JOIN purchase_requisition_items pri ON pri.pr_id=pr.id JOIN products p ON p.id=pri.product_id WHERE pr.status='Approved'"),'required':1,'wide':1},
       {'name':'supplier_id','label':'Supplier','type':'select','options':supplier_opts(),'required':1},
       {'name':'quotation_reference','label':'Quotation Reference','placeholder':'e.g. OM-QTN-001'},
       {'name':'unit_price','label':'Unit Price (৳)','type':'number','step':'0.01','required':1},
       {'name':'expected_date','label':'Expected Delivery','type':'date'},
       {'name':'payment_terms','label':'Payment Terms','type':'textarea','wide':1,'placeholder':'e.g. 50% advance, 50% after delivery'},
       {'name':'notes','label':'Notes / Special Instructions','type':'textarea','wide':1}]
    cols=[('po_no','PO Number'),('pr_no','Approved PR'),('supplier','Supplier'),('quotation_reference','Quotation Ref.'),('product','Product'),('quantity','Quantity'),('unit_price','Unit Price (৳)'),('total_amount','Total Amount (৳)'),('expected_date','Expected Delivery'),('payment_terms','Payment Terms'),('notes','Notes'),('status','Status')]
    return page('PO List','Create purchase orders from approved requisitions. Product and quantity are taken from the approved PR; total is calculated automatically.',cols,po_data(),f,'Create Purchase Order')

@app.route('/purchase/orders/admin')
def po_admin():
    data=po_data()
    for r in data:
        r['actions']=[]
        if r['status']=='Draft':
            r['actions'].append({'label':'Approve PO','url':url_for('po_approve',poid=r['id']),'style':'success'})
            r['actions'].append({'label':'Delete Draft','url':url_for('po_delete_draft',poid=r['id']),'style':'danger','confirm':'Delete this draft purchase order permanently? This cannot be undone.'})
    return page('PO List Admin','Administrative review, approval and draft deletion of purchase orders.',[('po_no','PO No.'),('pr_no','PR No.'),('supplier','Supplier'),('product','Product'),('quantity','Qty'),('total_amount','Amount'),('status','Status'),('expected_date','Expected Date')],data)

@app.route('/purchase/orders/<int:poid>/delete-draft',methods=['POST'])
def po_delete_draft(poid):
    d=db()
    try:
        d.execute('BEGIN IMMEDIATE')
        po=d.execute('SELECT id,po_no,status FROM purchase_orders WHERE id=?',(poid,)).fetchone()
        if not po:
            d.rollback(); flash('Purchase order was not found.','warning')
        elif po['status']!='Draft':
            d.rollback(); flash('Only Draft purchase orders can be deleted.','warning')
        elif d.execute('SELECT 1 FROM goods_received_notes WHERE po_id=? LIMIT 1',(poid,)).fetchone():
            d.rollback(); flash('This PO has receiving records and cannot be deleted.','danger')
        else:
            d.execute('DELETE FROM purchase_order_details WHERE po_id=?',(poid,))
            d.execute('DELETE FROM purchase_order_items WHERE po_id=?',(poid,))
            d.execute("DELETE FROM purchase_orders WHERE id=? AND status='Draft'",(poid,))
            audit('Draft purchase order deleted',po['po_no'])
            d.commit(); flash(f"Draft purchase order {po['po_no']} was deleted. Inventory stock was not changed.",'success')
    except sqlite3.IntegrityError:
        d.rollback(); flash('This PO is linked to other records and cannot be deleted safely.','danger')
    except Exception:
        d.rollback(); raise
    return redirect(url_for('po_admin'))

@app.route('/purchase/orders/<int:poid>/approve',methods=['POST'])
def po_approve(poid):
    cur=db().execute("UPDATE purchase_orders SET status='Approved',approved_by=?,approved_at=CURRENT_TIMESTAMP WHERE id=? AND status='Draft'",(session['user_id'],poid))
    if cur.rowcount: audit('PO approved',str(poid)); db().commit(); flash('Purchase order approved.','success')
    else: flash('PO cannot be approved in its current status.','warning')
    return redirect(url_for('po_admin'))

@app.route('/purchase/orders/approved')
def po_approved():
    return page('PO Approved List','Approved purchase orders and receiving progress.',[('po_no','PO No.'),('pr_no','PR No.'),('supplier','Supplier'),('product','Product'),('quantity','Ordered'),('received_quantity','Received'),('status','Status'),('expected_date','Expected Date')],po_data("WHERE po.status IN ('Approved','Partially Received','Received')"))

@app.route('/purchase/receipts',methods=['GET','POST'])
def receipts():
    d=db()
    if request.method=='POST':
        try:
            poid=int(request.form.get('po_id')); q=qty(request.form.get('quantity'))
            po=d.execute("SELECT po.id,po.po_no,po.status,poi.id item_id,poi.product_id,poi.quantity,poi.received_quantity FROM purchase_orders po JOIN purchase_order_items poi ON poi.po_id=po.id WHERE po.id=?",(poid,)).fetchone()
            if not po or po['status'] not in ('Approved','Partially Received'): raise ValueError('Select an approved PO awaiting receipt.')
            remaining=po['quantity']-po['received_quantity']
            if q>remaining+0.000001: raise ValueError(f'Receive quantity is above remaining quantity ({remaining:g}).')
            cur=d.execute('INSERT INTO goods_received_notes(grn_no,po_id,received_by,note) VALUES(?,?,?,?)',(code('GRN'),poid,session['user_id'],request.form.get('note',''))); gid=cur.lastrowid
            d.execute('INSERT INTO goods_received_items(grn_id,po_item_id,product_id,quantity) VALUES(?,?,?,?)',(gid,po['item_id'],po['product_id'],q))
            d.execute('UPDATE products SET quantity=quantity+? WHERE id=?',(q,po['product_id']))
            d.execute("INSERT INTO stock_movements(product_id,movement_type,quantity,reference_type,reference_id,note,performed_by) VALUES(?,'IN',?,'GRN',?,?,?)",(po['product_id'],q,gid,po['po_no'],session['user_id']))
            rec=po['received_quantity']+q; status='Received' if rec>=po['quantity']-0.000001 else 'Partially Received'
            d.execute('UPDATE purchase_order_items SET received_quantity=? WHERE id=?',(rec,po['item_id'])); d.execute('UPDATE purchase_orders SET status=? WHERE id=?',(status,poid))
            audit('Goods received',po['po_no']); d.commit(); flash('Goods received. Inventory and stock ledger updated.','success'); return redirect(url_for('receipts'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: d.rollback(); flash(str(e),'danger')
    po_opts=opts("SELECT po.id,po.po_no||' — '||p.name||' (remaining '||printf('%g',poi.quantity-poi.received_quantity)||')' FROM purchase_orders po JOIN purchase_order_items poi ON poi.po_id=po.id JOIN products p ON p.id=poi.product_id WHERE po.status IN ('Approved','Partially Received') AND poi.quantity>poi.received_quantity")
    data=rows_as_dict('SELECT grn.grn_no,po.po_no,s.name supplier,p.name product,gri.quantity,grn.received_at FROM goods_received_notes grn JOIN purchase_orders po ON po.id=grn.po_id JOIN suppliers s ON s.id=po.supplier_id JOIN goods_received_items gri ON gri.grn_id=grn.id JOIN products p ON p.id=gri.product_id ORDER BY grn.id DESC')
    f=[{'name':'po_id','label':'Purchase Order','type':'select','options':po_opts,'required':1},{'name':'quantity','label':'Quantity Received','type':'number','step':'0.001','required':1},{'name':'note','label':'Receiving Note','type':'textarea','wide':1}]
    return page('PO Receive List','Receive full or partial quantities against approved purchase orders.',[('grn_no','GRN No.'),('po_no','PO No.'),('supplier','Supplier'),('product','Product'),('quantity','Received Qty'),('received_at','Received At')],data,f,'Receive Goods')

@app.route('/purchase/receive-report')
def receive_report():
    data=rows_as_dict('SELECT grn.grn_no,po.po_no,s.name supplier,p.sku,p.name product,gri.quantity,grn.received_at,grn.note FROM goods_received_notes grn JOIN purchase_orders po ON po.id=grn.po_id JOIN suppliers s ON s.id=po.supplier_id JOIN goods_received_items gri ON gri.grn_id=grn.id JOIN products p ON p.id=gri.product_id ORDER BY grn.id DESC')
    return page('Product Receive Report','Supplier receiving history.',[('grn_no','GRN No.'),('po_no','PO No.'),('supplier','Supplier'),('sku','SKU'),('product','Product'),('quantity','Received Qty'),('received_at','Date'),('note','Note')],data)

@app.route('/purchase/receive-360')
def receive_360():
    data=rows_as_dict("SELECT p.sku,p.name,p.unit,p.quantity current_stock,COALESCE(SUM(CASE WHEN m.movement_type='IN' AND m.reference_type='GRN' THEN m.quantity ELSE 0 END),0) total_received,MAX(CASE WHEN m.reference_type='GRN' THEN m.created_at END) last_received FROM products p LEFT JOIN stock_movements m ON m.product_id=p.id GROUP BY p.id ORDER BY p.name")
    return page('Product Receive 360','Product-wise supplier receiving and current stock view.',[('sku','SKU'),('name','Product'),('unit','Unit'),('total_received','Total Received'),('current_stock','Current Stock'),('last_received','Last Received')],data)

# Store requests: approval is the only workflow that issues inventory from requisitions.
@app.route('/store/requisitions',methods=['GET','POST'])
def store_requisitions():
    d=db()
    if request.method=='POST':
        try:
            q=qty(request.form.get('quantity'))
            purpose=request.form.get('purpose','').strip()
            requester=request.form.get('requested_by') or None
            product_id=int(request.form.get('product_id'))
            if not purpose: raise ValueError('Purpose is required.')
            if not d.execute('SELECT 1 FROM products WHERE id=? AND is_active=1',(product_id,)).fetchone():
                raise ValueError('Select a valid product.')
            if requester and not d.execute('SELECT 1 FROM employees WHERE id=? AND is_active=1',(requester,)).fetchone():
                raise ValueError('Select a valid requester.')
            # The legacy database column is NOT NULL; retain it as an empty value
            # for backward compatibility without displaying or asking for Department.
            sr_number=code('STR-REQ')
            while d.execute('SELECT 1 FROM store_requisitions WHERE sr_no=?',(sr_number,)).fetchone():
                sr_number=code('STR-REQ')
            cur=d.execute('INSERT INTO store_requisitions(sr_no,requested_by,department,purpose) VALUES(?,?,?,?)',
                          (sr_number,requester,'',purpose))
            d.execute('INSERT INTO store_requisition_items(sr_id,product_id,quantity) VALUES(?,?,?)',
                      (cur.lastrowid,product_id,q))
            audit('Store requisition submitted',sr_number)
            d.commit()
            flash(f'Store requisition {sr_number} submitted for approval.','success')
            return redirect(url_for('store_requisitions'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e:
            d.rollback(); flash(str(e),'danger')
    data=rows_as_dict("SELECT sr.sr_no,COALESCE(e.full_name,'Not assigned') requester,p.name product,sri.quantity,sr.purpose,sr.status,sr.requested_at FROM store_requisitions sr LEFT JOIN employees e ON e.id=sr.requested_by JOIN store_requisition_items sri ON sri.sr_id=sr.id JOIN products p ON p.id=sri.product_id ORDER BY sr.id DESC")
    f=[{'name':'requested_by','label':'Requested By','type':'select','options':employee_opts(),'required':1},
       {'name':'product_id','label':'Product','type':'select','options':product_opts(),'required':1},
       {'name':'quantity','label':'Quantity Required','type':'number','step':'0.001','required':1},
       {'name':'purpose','label':'Purpose','type':'textarea','wide':1,'required':1}]
    return page('Requisition List','Create store requisitions. Requisition numbers are generated automatically.',
                [('sr_no','Requisition Number'),('requester','Requested By'),('product','Product'),('quantity','Quantity Required'),('purpose','Purpose'),('status','Status'),('requested_at','Requested Date')],
                data,f,'Add Requisition')

@app.route('/store/issue-approvals')
def issue_approvals():
    data=rows_as_dict("SELECT sr.id,sr.sr_no,COALESCE(e.full_name,'Not assigned') requester,sr.department,p.name product,p.quantity available,sri.quantity requested,sr.purpose FROM store_requisitions sr LEFT JOIN employees e ON e.id=sr.requested_by JOIN store_requisition_items sri ON sri.sr_id=sr.id JOIN products p ON p.id=sri.product_id WHERE sr.status='Pending' ORDER BY sr.id")
    for r in data: r['actions']=[{'label':'Approve & Issue','url':url_for('sr_decide',srid=r['id'],decision='Approved'),'style':'success','confirm':'Approve and reduce inventory?'},{'label':'Reject','url':url_for('sr_decide',srid=r['id'],decision='Rejected'),'style':'danger'}]
    return page('Issue Approval List','Approved requests automatically reduce inventory and create an OUT ledger entry.',[('sr_no','SR No.'),('requester','Requester'),('department','Department'),('product','Product'),('available','Available'),('requested','Requested'),('purpose','Purpose')],data,empty='No store requisitions are waiting for approval.')

@app.route('/store/requisitions/<int:srid>/<decision>',methods=['POST'])
def sr_decide(srid,decision):
    if decision not in ('Approved','Rejected'): abort(400)
    d=db(); r=d.execute("SELECT sr.status,sr.sr_no,sri.product_id,sri.quantity,p.quantity available FROM store_requisitions sr JOIN store_requisition_items sri ON sri.sr_id=sr.id JOIN products p ON p.id=sri.product_id WHERE sr.id=?",(srid,)).fetchone()
    if not r or r['status']!='Pending': flash('This requisition is no longer pending.','warning'); return redirect(url_for('issue_approvals'))
    if decision=='Approved' and r['available']+0.000001<r['quantity']: flash(f"Insufficient stock. Available {r['available']:g}; requested {r['quantity']:g}.",'danger'); return redirect(url_for('issue_approvals'))
    if decision=='Approved':
        d.execute('UPDATE products SET quantity=quantity-? WHERE id=?',(r['quantity'],r['product_id']))
        d.execute("INSERT INTO stock_movements(product_id,movement_type,quantity,reference_type,reference_id,note,performed_by) VALUES(?,'OUT',?,'Store Requisition',?,?,?)",(r['product_id'],r['quantity'],srid,r['sr_no'],session['user_id']))
    d.execute('UPDATE store_requisitions SET status=?,approved_by=?,approved_at=CURRENT_TIMESTAMP WHERE id=?',(decision,session['user_id'],srid)); audit('Store requisition '+decision,r['sr_no']); d.commit(); flash('Stock issued successfully.' if decision=='Approved' else 'Requisition rejected.','success'); return redirect(url_for('issue_approvals'))

@app.route('/store/ledger')
def ledger():
    pid=request.args.get('product_id',''); where='WHERE m.product_id=?' if pid else ''; args=(pid,) if pid else ()
    data=rows_as_dict(f"SELECT m.created_at,p.sku,p.name product,m.movement_type,m.quantity,m.reference_type,m.reference_id,m.note,COALESCE(u.full_name,'System') performed_by FROM stock_movements m JOIN products p ON p.id=m.product_id LEFT JOIN users u ON u.id=m.performed_by {where} ORDER BY m.id DESC",args)
    return page('Stock Ledger','Chronological record of all stock receipts and issues.',[('created_at','Date / Time'),('sku','SKU'),('product','Product'),('movement_type','Type'),('quantity','Qty'),('reference_type','Reference'),('reference_id','Reference ID'),('note','Note'),('performed_by','Performed By')],data,filters=[{'name':'product_id','label':'Product','type':'select','options':product_opts(),'value':pid}])

@app.route('/store/summary')
def stock_summary():
    data=rows_as_dict("SELECT p.sku,p.name,COALESCE(c.name,'Uncategorised') category,p.unit,p.quantity, p.reorder_level,COALESCE(SUM(CASE WHEN m.movement_type='IN' THEN m.quantity ELSE 0 END),0) total_in,COALESCE(SUM(CASE WHEN m.movement_type='OUT' THEN m.quantity ELSE 0 END),0) total_out,printf('%.2f',p.quantity*p.unit_price_paisa/100.0) stock_value FROM products p LEFT JOIN categories c ON c.id=p.category_id LEFT JOIN stock_movements m ON m.product_id=p.id WHERE p.is_active=1 GROUP BY p.id ORDER BY p.name")
    return page('Product Stock Summary','Current balances, total movements and inventory valuation.',[('sku','SKU'),('name','Product'),('category','Category'),('unit','Unit'),('quantity','Balance'),('reorder_level','Reorder Level'),('total_in','Total IN'),('total_out','Total OUT'),('stock_value','Stock Value')],data)

@app.route('/store/inventory')
def inventory():
    data=rows_as_dict("SELECT p.sku,p.name,COALESCE(c.name,'Uncategorised') category,p.unit,p.quantity,p.reorder_level,printf('%.2f',p.unit_price_paisa/100.0) unit_price,CASE WHEN p.quantity<=p.reorder_level THEN 'Low Stock' ELSE 'Available' END stock_status FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.is_active=1 ORDER BY p.name")
    return page('Inventory Stock','Live inventory balance for all active products.',[('sku','SKU'),('name','Product'),('category','Category'),('unit','Unit'),('quantity','Available'),('reorder_level','Reorder Level'),('unit_price','Unit Price'),('stock_status','Status')],data)

@app.route('/store/movements',methods=['GET','POST'])
@app.route('/products/movements',methods=['GET','POST'])
def movements():
    d=db()
    if request.method=='POST':
        try:
            pid=int(request.form.get('product_id')); q=qty(request.form.get('quantity')); typ=request.form.get('movement_type'); p=d.execute('SELECT * FROM products WHERE id=? AND is_active=1',(pid,)).fetchone()
            if not p or typ not in ('IN','OUT'): raise ValueError('Select an active product and valid IN/OUT movement.')
            if typ=='OUT' and p['quantity']+0.000001<q: raise ValueError(f"Insufficient stock. Available: {p['quantity']:g}.")
            d.execute('UPDATE products SET quantity=quantity+? WHERE id=?',(q if typ=='IN' else -q,pid)); d.execute("INSERT INTO stock_movements(product_id,movement_type,quantity,reference_type,note,performed_by) VALUES(?,?,?,'Manual Adjustment',?,?)",(pid,typ,q,request.form.get('note',''),session['user_id'])); audit('Manual stock '+typ,p['sku']); d.commit(); flash('Stock movement recorded.','success'); return redirect(url_for('movements'))
        except (ValueError,TypeError,sqlite3.IntegrityError) as e: d.rollback(); flash(str(e),'danger')
    data=rows_as_dict('SELECT m.created_at,p.sku,p.name product,m.movement_type,m.quantity,m.reference_type,m.note FROM stock_movements m JOIN products p ON p.id=m.product_id ORDER BY m.id DESC LIMIT 100')
    f=[{'name':'product_id','label':'Product','type':'select','options':product_opts(),'required':1},{'name':'movement_type','label':'Movement','type':'select','options':[{'value':'IN','label':'Stock IN'},{'value':'OUT','label':'Stock OUT'}],'required':1},{'name':'quantity','label':'Quantity','type':'number','step':'0.001','required':1},{'name':'note','label':'Reason / Reference','type':'textarea','wide':1,'required':1}]
    return page('Product In/Out','Record authorized manual stock receipts or issues.',[('created_at','Date'),('sku','SKU'),('product','Product'),('movement_type','Type'),('quantity','Qty'),('reference_type','Source'),('note','Note')],data,f,'Record Stock Movement')

@app.route('/store/issues')
def issues():
    data=rows_as_dict("SELECT m.created_at,COALESCE(sr.sr_no,'—') sr_no,COALESCE(e.full_name,'—') employee,COALESCE(sr.department,'—') department,p.sku,p.name product,m.quantity,COALESCE(u.full_name,'System') processed_by FROM stock_movements m JOIN products p ON p.id=m.product_id LEFT JOIN store_requisitions sr ON m.reference_type='Store Requisition' AND m.reference_id=sr.id LEFT JOIN employees e ON e.id=sr.requested_by LEFT JOIN users u ON u.id=m.performed_by WHERE m.movement_type='OUT' ORDER BY m.id DESC")
    return page('Issue Summary','All outgoing stock transactions and employee store issues.',[('created_at','Date'),('sr_no','SR No.'),('employee','Employee'),('department','Department'),('sku','SKU'),('product','Product'),('quantity','Issued Qty'),('processed_by','Processed By')],data)

@app.route('/low-stock')
def low_stock():
    data=rows_as_dict("SELECT p.sku,p.name,COALESCE(c.name,'Uncategorised') category,p.quantity,p.reorder_level,p.unit FROM products p LEFT JOIN categories c ON c.id=p.category_id WHERE p.is_active=1 AND p.quantity<=p.reorder_level ORDER BY p.reorder_level-p.quantity DESC")
    return page('Low Stock Alerts','Products at or below their reorder level.',[('sku','SKU'),('name','Product'),('category','Category'),('quantity','Available'),('reorder_level','Reorder Level'),('unit','Unit')],data,empty='No low-stock products right now.')

@app.route('/reports/consumption')
def consumption():
    data=rows_as_dict("SELECT p.sku,p.name product,p.unit,COALESCE(SUM(CASE WHEN m.movement_type='OUT' THEN m.quantity ELSE 0 END),0) total_consumed,COUNT(CASE WHEN m.movement_type='OUT' THEN 1 END) issue_count,MAX(CASE WHEN m.movement_type='OUT' THEN m.created_at END) last_issue,p.quantity current_stock FROM products p LEFT JOIN stock_movements m ON m.product_id=p.id WHERE p.is_active=1 GROUP BY p.id ORDER BY total_consumed DESC")
    return page('Consumption 360 View','Product-wise consumption, issue frequency and remaining stock.',[('sku','SKU'),('product','Product'),('unit','Unit'),('total_consumed','Total Consumed'),('issue_count','Issue Count'),('last_issue','Last Issue'),('current_stock','Current Stock')],data)

@app.route('/reports/deleted-assets')
def deleted_assets():
    data=rows_as_dict("SELECT p.sku,p.name product,COALESCE(SUM(CASE WHEN m.movement_type='IN' THEN m.quantity ELSE 0 END),0) received_before_archive,MAX(CASE WHEN m.movement_type='IN' THEN m.created_at END) last_receive,p.archived_at FROM products p LEFT JOIN stock_movements m ON m.product_id=p.id WHERE p.is_active=0 GROUP BY p.id ORDER BY p.archived_at DESC")
    return page('Deleted Assets Receive','Historical receiving records retained for archived products.',[('sku','SKU'),('product','Product'),('received_before_archive','Historical Received'),('last_receive','Last Receive'),('archived_at','Archived At')],data)

@app.route('/reports/deleted-issues')
def deleted_issues():
    data=rows_as_dict("SELECT p.sku,p.name product,m.created_at,m.quantity,m.reference_type,m.note FROM stock_movements m JOIN products p ON p.id=m.product_id WHERE p.is_active=0 AND m.movement_type='OUT' ORDER BY m.id DESC")
    return page('Deleted Item Issues','Historical issues associated with archived products.',[('sku','SKU'),('product','Product'),('created_at','Issue Date'),('quantity','Issued Qty'),('reference_type','Reference'),('note','Note')],data)

@app.route('/settings/security')
@admin_only
def security():
    return redirect(url_for('create_user'))

@app.route('/settings/security/create-user', methods=['GET', 'POST'])
@admin_only
def create_user():
    d = db()
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        name = request.form.get('full_name', '').strip()
        password = request.form.get('password', '')
        role = request.form.get('role', 'Employee')
        if role not in ('Admin', 'Purchase', 'Store', 'Employee', 'Viewer') or not username or not name or len(password) < 8:
            flash('Complete all fields and use a password of at least 8 characters.', 'danger')
        else:
            try:
                d.execute('INSERT INTO users(username,full_name,password_hash,role) VALUES(?,?,?,?)',
                          (username, name, generate_password_hash(password), role))
                audit('User created', username); d.commit()
                flash('User account created.', 'success')
                return redirect(url_for('create_user'))
            except sqlite3.IntegrityError:
                d.rollback(); flash('Username already exists.', 'danger')
    return render_template('user_create.html')

@app.route('/settings/security/change-password', methods=['GET', 'POST'])
@admin_only
def change_my_password():
    d = db()
    if request.method == 'POST':
        user = d.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
        old = request.form.get('old_password', '')
        new = request.form.get('new_password', '')
        confirm = request.form.get('confirm_password', '')
        if not check_password_hash(user['password_hash'], old):
            flash('Current password is incorrect.', 'danger')
        elif len(new) < 8 or new != confirm:
            flash('New passwords must match and contain at least 8 characters.', 'danger')
        else:
            d.execute('UPDATE users SET password_hash=? WHERE id=?', (generate_password_hash(new), user['id']))
            audit('Password changed'); d.commit()
            flash('Password changed successfully.', 'success')
            return redirect(url_for('change_my_password'))
    return render_template('user_change_password.html')

@app.route('/settings/security/user-accounts')
@admin_only
def user_accounts():
    users = rows_as_dict("SELECT id,username,full_name,role,CASE is_active WHEN 1 THEN 'Active' ELSE 'Inactive' END status,created_at FROM users ORDER BY id")
    return render_template('user_accounts.html', users=users)

@app.route('/settings/security/user-accounts/<int:uid>/edit', methods=['GET', 'POST'])
@admin_only
def edit_user_account(uid):
    d = db()
    user = d.execute('SELECT id,username,full_name,role,is_active FROM users WHERE id=?', (uid,)).fetchone()
    if not user: abort(404)
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        full_name = request.form.get('full_name', '').strip()
        role = request.form.get('role', 'Employee')
        active = 1 if request.form.get('is_active') == '1' else 0
        if not username or not full_name or role not in ('Admin', 'Purchase', 'Store', 'Employee', 'Viewer'):
            flash('Enter a username, full name and valid role.', 'danger')
        elif uid == session['user_id'] and active == 0:
            flash('You cannot deactivate your own account.', 'danger')
        else:
            try:
                d.execute('UPDATE users SET username=?,full_name=?,role=?,is_active=? WHERE id=?',
                          (username, full_name, role, active, uid))
                audit('User account updated', username); d.commit()
                flash('User account updated.', 'success')
                return redirect(url_for('user_accounts'))
            except sqlite3.IntegrityError:
                d.rollback(); flash('That username is already in use.', 'danger')
    return render_template('user_edit.html', user=user)

@app.route('/settings/security/user-accounts/<int:uid>/delete', methods=['POST'])
@admin_only
def delete_user_account(uid):
    if uid == session['user_id']:
        flash('You cannot delete the account currently in use.', 'danger')
        return redirect(url_for('user_accounts'))
    d = db()
    user = d.execute('SELECT username FROM users WHERE id=?', (uid,)).fetchone()
    if not user:
        flash('User account was not found.', 'danger')
        return redirect(url_for('user_accounts'))
    try:
        # Preserve transaction and audit history while removing the account's personal link.
        for table, column in [('purchase_requisitions','approved_by'), ('purchase_orders','created_by'),
                              ('purchase_orders','approved_by'), ('goods_received_notes','received_by'),
                              ('store_requisitions','approved_by'), ('stock_movements','performed_by'),
                              ('audit_logs','user_id')]:
            d.execute(f'UPDATE {table} SET {column}=NULL WHERE {column}=?', (uid,))
        d.execute('DELETE FROM users WHERE id=?', (uid,))
        audit('User account deleted', user['username'])
        d.commit()
        flash('User account deleted.', 'success')
    except sqlite3.IntegrityError:
        d.rollback()
        flash('This account is linked to existing records and cannot be deleted. Deactivate it instead.', 'danger')
    return redirect(url_for('user_accounts'))

@app.route('/settings/organization',methods=['GET','POST'])
@admin_only
def organization():
    d=db()
    if request.method=='POST':
        d.execute('UPDATE organization_settings SET organization_name=?,address=?,phone=?,email=?,currency_symbol=? WHERE id=1',(request.form.get('organization_name','').strip(),request.form.get('address','').strip(),request.form.get('phone','').strip(),request.form.get('email','').strip(),request.form.get('currency_symbol','৳').strip() or '৳')); audit('Organization information updated'); d.commit(); flash('Organization information saved.','success'); return redirect(url_for('organization'))
    settings=d.execute('SELECT * FROM organization_settings WHERE id=1').fetchone()
    return render_template('organization.html',settings=settings)

@app.errorhandler(403)
def forbidden(e): return render_template('error.html',code=403,message='You do not have permission to access this section.'),403
@app.errorhandler(404)
def missing(e): return render_template('error.html',code=404,message='The requested page could not be found.'),404
@app.errorhandler(400)
def bad_request(e): return render_template('error.html',code=400,message=getattr(e,'description','Invalid request.')),400

with app.app_context(): init_db()
if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)
