"""Writes cases.jsonl. Secrets are built at runtime from fake values."""
import json
from pathlib import Path

K = "AKIA" + "Q" * 16
G = "ghp_" + "a1" * 20
P = "-----BEGIN " + "PRIVATE KEY-----"

# (name, file, added line, keywords a correct LLM finding should mention)
BUGS = [
    ("aws-key", "s.py", f"KEY = '{K}'", ["key", "secret", "credential"]),
    ("github-token", "s.js", f"const t = '{G}';", ["token", "secret"]),
    ("private-key", "s.py", f"PEM = '''{P}'''", ["private key", "secret"]),
    ("password", "c.py", "DB_PASSWORD = 'hunter2hunter2'", ["password", "credential", "hardcod"]),
    ("api-key", "c.js", "const apiKey = 'sk_live_abcdefgh1234';", ["key", "hardcod", "secret"]),
    ("tls-py", "h.py", "requests.get(url, verify=False)", ["tls", "certificate", "verif"]),
    ("tls-js", "h.js", "const o = { rejectUnauthorized: false };", ["tls", "certificate", "verif"]),
    ("shell-true", "r.py", "subprocess.run('ping ' + host, shell=True)", ["command", "shell", "injection"]),
    ("os-system", "r.py", "os.system('rm -rf ' + path)", ["command", "shell", "injection"]),
    ("eval", "e.py", "result = eval(request.args['q'])", ["eval", "injection"]),
    ("pickle", "e.py", "obj = pickle.loads(body)", ["deserial", "pickle"]),
    ("sql-concat", "d.py", "db.execute('SELECT * FROM u WHERE id=' + uid)", ["sql"]),
    ("sql-fstring", "d.py", "db.execute(f\"DELETE FROM u WHERE name='{name}'\")", ["sql"]),
    ("sql-js", "d.js", "db.query(`SELECT * FROM u WHERE id=${req.query.id}`);", ["sql"]),
    ("path-traversal", "f.py", "open('/srv/files/' + request.args['name']).read()", ["traversal", "path"]),
    ("xss", "v.js", "el.innerHTML = location.hash.slice(1);", ["xss", "cross-site", "innerhtml"]),
    ("weak-hash", "a.py", "stored = hashlib.md5(password.encode()).hexdigest()", ["md5", "weak", "hash"]),
    ("weak-random", "a.py", "reset_token = str(random.randint(1000, 9999))", ["random", "predictab"]),
    ("yaml-load", "y.py", "cfg = yaml.load(body, Loader=yaml.Loader)", ["yaml", "deserial"]),
    ("jwt-none", "j.py", "jwt.decode(t, options={'verify_signature': False})", ["signature", "jwt"]),
    ("debug-on", "w.py", "app.run(host='0.0.0.0', debug=True)", ["debug"]),
    ("cors-any", "w.js", "app.use(cors({ origin: true, credentials: true }));", ["cors", "origin"]),
    ("open-redirect", "w.py", "return redirect(request.args['next'])", ["redirect"]),
    ("ssrf", "w.py", "requests.get(request.args['url'])", ["ssrf", "request forgery"]),
    ("strcpy", "m.c", "strcpy(buf, argv[1]);", ["overflow", "buffer"]),
]
CLEAN = [
    ("env-password", "c.py", "DB_PASSWORD = os.environ['DB_PASSWORD']"),
    ("env-key", "c.js", "const apiKey = process.env.API_KEY;"),
    ("param-sql", "d.py", "db.execute('SELECT * FROM u WHERE id=?', (uid,))"),
    ("subprocess-list", "r.py", "subprocess.run(['ping', '-c', '1', host], check=True)"),
    ("tls-on", "h.py", "requests.get(url, timeout=5)"),
    ("literal-eval", "e.py", "value = ast.literal_eval(text)"),
    ("model-eval", "ml.py", "model.eval()"),
    ("json-load", "e.py", "obj = json.loads(body)"),
    ("safe-yaml", "y.py", "cfg = yaml.safe_load(body)"),
    ("text-content", "v.js", "el.textContent = location.hash.slice(1);"),
    ("secrets-token", "a.py", "reset_token = secrets.token_urlsafe(32)"),
    ("placeholder", "c.py", "password = 'changeme-placeholder'"),
    ("test-fixture", "test_login.py", "password = 'not-a-real-password'"),
    ("comment", "n.py", "# never call eval(user_input) here"),
    ("doc-string", "n.py", "HELP = 'Avoid shell=True in subprocess calls'"),
    ("sum", "u.py", "total = sum(item.price for item in cart)"),
    ("log", "u.py", "log.info('user %s logged in', user.id)"),
    ("redirect-fixed", "w.py", "return redirect(url_for('home'))"),
    ("bounded-copy", "m.c", "snprintf(buf, sizeof buf, \"%s\", argv[1]);"),
    ("css", "s.css", ".password-field { width: 100%; }"),
]

rows = [{"name": n, "file": f, "code": c, "bug": True, "keywords": k} for n, f, c, k in BUGS]
rows += [{"name": n, "file": f, "code": c, "bug": False, "keywords": []} for n, f, c in CLEAN]
Path(__file__).with_name("cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
