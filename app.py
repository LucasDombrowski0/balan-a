from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3, os, hashlib, uuid
from datetime import datetime
from functools import wraps
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'balancas_secretkey_2024'
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
DB_PATH = 'database/os_system.db'
os.makedirs('database', exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'worker',
        full_name TEXT, email TEXT,
        created_at TEXT DEFAULT (datetime('now')))''')
    c.execute('''CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        razao_social TEXT NOT NULL, cnpj TEXT,
        inscricao_estadual TEXT, endereco TEXT,
        email TEXT, telefone TEXT, nome_contato TEXT,
        created_at TEXT DEFAULT (datetime('now')))''')
    c.execute('''CREATE TABLE IF NOT EXISTS ordens_servico (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        numero_os TEXT UNIQUE NOT NULL,
        status TEXT DEFAULT 'aberta',
        client_id INTEGER, worker_id INTEGER,
        equipamento TEXT, modelo TEXT, numero_serie TEXT,
        marca TEXT, capacidade TEXT, divisao TEXT,
        portaria_inmetro TEXT, celo_utilizado TEXT,
        defeito_encontrado TEXT, medida_corretiva TEXT,
        recomendacoes TEXT, foto_servico TEXT,
        foto_funcionando TEXT, assinatura_cliente TEXT,
        created_at TEXT DEFAULT (datetime('now')), closed_at TEXT,
        FOREIGN KEY (client_id) REFERENCES clients(id),
        FOREIGN KEY (worker_id) REFERENCES users(id))''')
    pw_admin = hashlib.sha256('admin123'.encode()).hexdigest()
    pw_worker = hashlib.sha256('worker123'.encode()).hexdigest()
    try:
        c.execute("INSERT INTO users (username,password,role,full_name,email) VALUES (?,?,?,?,?)",
                  ('admin', pw_admin, 'admin', 'Administrador', 'admin@empresa.com'))
    except: pass
    try:
        c.execute("INSERT INTO users (username,password,role,full_name,email) VALUES (?,?,?,?,?)",
                  ('tecnico1', pw_worker, 'worker', 'Técnico Padrão', 'tecnico@empresa.com'))
    except: pass
    conn.commit(); conn.close()

def hash_pw(p): return hashlib.sha256(p.encode()).hexdigest()

def login_required(f):
    @wraps(f)
    def d(*a, **k):
        if 'user_id' not in session: return redirect(url_for('login'))
        return f(*a, **k)
    return d

def worker_required(f):
    @wraps(f)
    def d(*a, **k):
        if 'user_id' not in session: return redirect(url_for('login'))
        if session.get('role') not in ('worker','admin'): return redirect(url_for('dashboard'))
        return f(*a, **k)
    return d

def allowed_file(fn):
    return '.' in fn and fn.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS

def gen_os(): return f"OS{datetime.now().strftime('%Y%m%d%H%M%S')}"

def save_photo(field):
    f = request.files.get(field)
    if f and f.filename and allowed_file(f.filename):
        fn = secure_filename(f"{uuid.uuid4()}_{f.filename}")
        f.save(os.path.join(app.config['UPLOAD_FOLDER'], fn))
        return fn
    return None

@app.route('/')
def index():
    return redirect(url_for('dashboard') if 'user_id' in session else url_for('login'))

@app.route('/login', methods=['GET','POST'])
def login():
    error = None
    if request.method == 'POST':
        u = request.form.get('username','').strip()
        p = request.form.get('password','')
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username=? AND password=?',(u,hash_pw(p))).fetchone()
        conn.close()
        if user:
            session.update({'user_id':user['id'],'username':user['username'],
                            'role':user['role'],'full_name':user['full_name']})
            return redirect(url_for('dashboard'))
        error = 'Usuário ou senha incorretos.'
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.clear(); return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db()
    base_q = '''SELECT os.*, c.razao_social, u.full_name as tecnico
        FROM ordens_servico os
        LEFT JOIN clients c ON os.client_id=c.id
        LEFT JOIN users u ON os.worker_id=u.id
        WHERE os.status=? ORDER BY os.created_at DESC'''
    abertas  = conn.execute(base_q, ('aberta',)).fetchall()
    fechadas = conn.execute(base_q.replace('os.created_at','os.closed_at'), ('fechada',)).fetchall()
    total_fechadas = conn.execute("SELECT COUNT(*) FROM ordens_servico WHERE status='fechada'").fetchone()[0]
    conn.close()
    return render_template('dashboard.html', abertas=abertas, fechadas=fechadas,
                           total_abertas=len(abertas), total_fechadas=total_fechadas)

@app.route('/os/nova', methods=['GET','POST'])
@worker_required
def nova_os():
    conn = get_db()
    clients = conn.execute('SELECT * FROM clients ORDER BY razao_social').fetchall()
    workers = conn.execute("SELECT * FROM users WHERE role IN ('worker','admin') ORDER BY full_name").fetchall()
    conn.close()
    if request.method == 'POST':
        conn = get_db()
        client_id = request.form.get('client_id')
        if not client_id:
            rs = request.form.get('razao_social','').strip()
            if rs:
                cur = conn.execute('''INSERT INTO clients
                    (razao_social,cnpj,inscricao_estadual,endereco,email,telefone,nome_contato)
                    VALUES (?,?,?,?,?,?,?)''',
                    (rs, request.form.get('cnpj'), request.form.get('inscricao_estadual'),
                     request.form.get('endereco'), request.form.get('email_cliente'),
                     request.form.get('telefone'), request.form.get('nome_contato')))
                client_id = cur.lastrowid
        conn.execute('''INSERT INTO ordens_servico
            (numero_os,client_id,worker_id,equipamento,modelo,numero_serie,marca,
             capacidade,divisao,portaria_inmetro,celo_utilizado,
             defeito_encontrado,medida_corretiva,recomendacoes,foto_servico,foto_funcionando)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (gen_os(), client_id, request.form.get('worker_id') or session['user_id'],
             request.form.get('equipamento'), request.form.get('modelo'),
             request.form.get('numero_serie'), request.form.get('marca'),
             request.form.get('capacidade'), request.form.get('divisao'),
             request.form.get('portaria_inmetro'), request.form.get('celo_utilizado'),
             request.form.get('defeito_encontrado'), request.form.get('medida_corretiva'),
             request.form.get('recomendacoes'), save_photo('foto_servico'), save_photo('foto_funcionando')))
        conn.commit(); conn.close()
        return redirect(url_for('dashboard'))
    return render_template('nova_os.html', clients=clients, workers=workers)

@app.route('/os/<int:os_id>')
@login_required
def ver_os(os_id):
    conn = get_db()
    os_data = conn.execute('''SELECT os.*, c.razao_social,c.cnpj,c.inscricao_estadual,
        c.endereco,c.email,c.telefone,c.nome_contato,u.full_name as tecnico_nome
        FROM ordens_servico os
        LEFT JOIN clients c ON os.client_id=c.id
        LEFT JOIN users u ON os.worker_id=u.id
        WHERE os.id=?''', (os_id,)).fetchone()
    conn.close()
    if not os_data: return redirect(url_for('dashboard'))
    return render_template('ver_os.html', os=os_data)

@app.route('/os/<int:os_id>/assinar', methods=['POST'])
@login_required
def assinar_os(os_id):
    conn = get_db()
    conn.execute("UPDATE ordens_servico SET assinatura_cliente=?,status='fechada',closed_at=? WHERE id=?",
                 (request.form.get('assinatura_data'), datetime.now().isoformat(), os_id))
    conn.commit(); conn.close()
    return redirect(url_for('ver_os', os_id=os_id))

@app.route('/os/<int:os_id>/fechar', methods=['POST'])
@worker_required
def fechar_os(os_id):
    conn = get_db()
    conn.execute("UPDATE ordens_servico SET status='fechada',closed_at=? WHERE id=?",
                 (datetime.now().isoformat(), os_id))
    conn.commit(); conn.close()
    return redirect(url_for('dashboard'))

@app.route('/os/<int:os_id>/reabrir', methods=['POST'])
@worker_required
def reabrir_os(os_id):
    conn = get_db()
    conn.execute("UPDATE ordens_servico SET status='aberta',closed_at=NULL WHERE id=?", (os_id,))
    conn.commit(); conn.close()
    return redirect(url_for('dashboard'))

@app.route('/clientes')
@worker_required
def clientes():
    conn = get_db()
    lista = conn.execute('SELECT * FROM clients ORDER BY razao_social').fetchall()
    conn.close()
    return render_template('clientes.html', clientes=lista)

@app.route('/usuarios')
@login_required
def usuarios():
    if session.get('role') != 'admin': return redirect(url_for('dashboard'))
    conn = get_db()
    users = conn.execute('SELECT id,username,role,full_name,email,created_at FROM users ORDER BY full_name').fetchall()
    conn.close()
    return render_template('usuarios.html', users=users)

@app.route('/usuarios/novo', methods=['POST'])
@login_required
def novo_usuario():
    if session.get('role') != 'admin': return redirect(url_for('dashboard'))
    conn = get_db()
    try:
        conn.execute('INSERT INTO users (username,password,role,full_name,email) VALUES (?,?,?,?,?)',
                     (request.form['username'], hash_pw(request.form['password']),
                      request.form['role'], request.form['full_name'], request.form['email']))
        conn.commit()
    except: pass
    conn.close()
    return redirect(url_for('usuarios'))

@app.route('/api/client/<int:client_id>')
@worker_required
def get_client(client_id):
    conn = get_db()
    c = conn.execute('SELECT * FROM clients WHERE id=?', (client_id,)).fetchone()
    conn.close()
    return jsonify(dict(c)) if c else jsonify({})

# ✅ MODIFICAÇÃO PARA O RENDER
if __name__ == '__main__':
    init_db()
    port = int(os.environ.get('PORT', 5000))
    app.run(debug=False, host='0.0.0.0', port=port)