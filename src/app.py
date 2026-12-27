# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007"""
import os, sys, secrets, shutil
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from flask import (Flask, Blueprint, render_template, request,
                   redirect, url_for, flash, jsonify)
from flask_login import (LoginManager, UserMixin, login_required,
                         login_user, logout_user, current_user)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect, generate_csrf
from werkzeug.security import generate_password_hash, check_password_hash

try:
    from core.deployment_toolkit import (DeploymentOrchestrator, ProjectDetector,
                                          DockerfileGenerator, DockerComposeGenerator,
                                          DeploymentReadinessChecker)
    _orchestrator = DeploymentOrchestrator()
    _detector = ProjectDetector()
    _checker = DeploymentReadinessChecker()
    _HAS_ENGINE = True
except Exception:
    _HAS_ENGINE = False; _orchestrator = None; _detector = None; _checker = None

DATA_DIR = os.environ.get("DATA_DIR", str(Path.home() / ".java1kind" / "adt"))
Path(DATA_DIR).mkdir(parents=True, exist_ok=True)

app = Flask(__name__, template_folder="templates")
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(32)),
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", f"sqlite:///{DATA_DIR}/app.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False, WTF_CSRF_TIME_LIMIT=None)
db = SQLAlchemy(app); csrf = CSRFProtect(app)
login_manager = LoginManager(app); login_manager.login_view = "auth.login"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(200), unique=True, nullable=False)
    password_hash = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    def set_password(self, p): self.password_hash = generate_password_hash(p)
    def check_password(self, p): return check_password_hash(self.password_hash, p)

class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    path = db.Column(db.String(500), default="")
    runtime = db.Column(db.String(50), default="")
    framework = db.Column(db.String(50), default="")
    port = db.Column(db.Integer, default=0)
    status = db.Column(db.String(50), default="configured")
    readiness_ready = db.Column(db.Boolean, default=False)
    readiness_issues = db.Column(db.Integer, default=0)
    output_dir = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    deployments = db.relationship("Deployment", backref="application", lazy="dynamic", cascade="all, delete-orphan")

class Deployment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    app_id = db.Column(db.Integer, db.ForeignKey("application.id"), nullable=False)
    target = db.Column(db.String(50), default="docker")
    status = db.Column(db.String(50), default="prepared")
    files_generated = db.Column(db.Integer, default=0)
    guide = db.Column(db.Text, default="")
    output_dir = db.Column(db.String(500), default="")
    blocked_reason = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(uid): return db.session.get(User, int(uid))

def _safe_next(target):
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("main.dashboard")


auth = Blueprint("auth", __name__)

@auth.route("/setup", methods=["GET","POST"])
def setup():
    if User.query.first(): return redirect(url_for("auth.login"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email or len(password) < 8:
            flash("Name, a valid email, and a password of at least 8 characters are required.", "error")
            return render_template("setup.html")
        if request.form.get("confirm_password", password) != password:
            flash("Passwords do not match.", "error")
            return render_template("setup.html")
        u = User(name=name, email=email)
        u.set_password(password)
        db.session.add(u); db.session.commit(); login_user(u)
        flash("Account created!", "success"); return redirect(url_for("main.dashboard"))
    return render_template("setup.html")

@auth.route("/login", methods=["GET","POST"])
def login():
    if current_user.is_authenticated: return redirect(url_for("main.dashboard"))
    if not User.query.first(): return redirect(url_for("auth.setup"))
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.check_password(request.form.get("password", "")):
            login_user(u); return redirect(_safe_next(request.args.get("next")))
        flash("Invalid credentials.", "error")
    return render_template("login.html")

@auth.route("/logout")
@login_required
def logout(): logout_user(); return redirect(url_for("auth.login"))

main = Blueprint("main", __name__)

@main.route("/")
@login_required
def dashboard():
    apps = Application.query.count()
    ready = Application.query.filter_by(readiness_ready=True).count()
    deployments = Deployment.query.count()
    recent = Application.query.order_by(Application.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", apps=apps, ready=ready,
                           deployments=deployments, recent=recent)

@main.route("/applications", methods=["GET","POST"])
@login_required
def applications():
    if request.method == "POST":
        name = request.form.get("name","").strip()
        path = request.form.get("path","").strip()
        if not name or not path:
            flash("Application name and project path are required.", "error")
            return redirect(url_for("main.applications"))
        a = Application(name=name, path=path)
        db.session.add(a); db.session.commit()
        flash(f"Application '{name}' added.", "success")
        return redirect(url_for("main.app_detail", aid=a.id))
    return render_template("applications.html",
        apps=Application.query.order_by(Application.created_at.desc()).all())

@main.route("/applications/<int:aid>")
@login_required
def app_detail(aid):
    a = Application.query.get_or_404(aid)
    deps = a.deployments.order_by(Deployment.created_at.desc()).all()
    return render_template("app_detail.html", app=a, deployments=deps)

@main.route("/applications/<int:aid>/analyze", methods=["POST"])
@login_required
def analyze_app(aid):
    a = Application.query.get_or_404(aid)
    if not _HAS_ENGINE:
        return jsonify({"ok": False, "error": "Engine not available"}), 500
    path = a.path.strip()
    if not path or not Path(path).exists():
        return jsonify({"ok": False, "error": f"Path does not exist: {path}"}), 400
    try:
        profile = _detector.detect(path)
        report = _checker.check(profile)
        a.runtime = profile.runtime
        a.framework = profile.framework
        a.port = profile.detected_port or 0
        a.readiness_ready = report.is_deployment_ready
        a.readiness_issues = report.blocking_issues
        a.status = "analyzed"
        db.session.commit()
        checks = [{"name": c.name, "passed": c.passed, "severity": c.severity,
                   "message": c.message} for c in report.checks]
        return jsonify({"ok": True, "runtime": profile.runtime, "framework": profile.framework,
                        "port": profile.detected_port, "ready": report.is_deployment_ready,
                        "blocking": report.blocking_issues, "checks": checks})
    except Exception as ex:
        return jsonify({"ok": False, "error": str(ex)}), 500

@main.route("/applications/<int:aid>/prepare", methods=["POST"])
@login_required
def prepare_deployment(aid):
    a = Application.query.get_or_404(aid)
    if not _HAS_ENGINE:
        return jsonify({"ok": False, "error": "Engine not available"}), 500
    path = a.path.strip()
    if not path or not Path(path).exists():
        return jsonify({"ok": False, "error": f"Path does not exist: {path}"}), 400
    target = request.form.get("target", "docker").lower()
    if target not in ("docker", "podman", "cloudflare", "linux"):
        return jsonify({"ok": False, "error": f"Unknown target: {target}"}), 400
    out_dir = str(Path(DATA_DIR) / "deployments" / f"app-{aid}-{target}")
    try:
        # Ensure output directory exists before orchestrator writes to it
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        package = _orchestrator.prepare(path, target=target, output_dir=out_dir)
        # Verify files were actually written
        generated = [f for f in package.files_generated if Path(f).exists()]
        # Accept Dockerfile.generated as valid — the engine writes this name
        df_check = any('Dockerfile' in Path(f).name for f in generated)
        status = "prepared"
        blocked = ""
        if not package.readiness_report.is_deployment_ready:
            status = "blocked"
            blocked = f"{package.readiness_report.blocking_issues} blocking issue(s)"
        d = Deployment(app_id=aid, target=target, status=status,
                       files_generated=len(generated),
                       guide=getattr(package, 'guide', '') or getattr(package, 'deployment_guide', '') or '',
                       output_dir=out_dir,
                       blocked_reason=blocked)
        db.session.add(d); db.session.commit()
        return jsonify({"ok": True, "deployment_id": d.id, "files": len(generated),
                        "ready": package.readiness_report.is_deployment_ready,
                        "status": status, "blocked_reason": blocked,
                        "output_dir": out_dir,
                        "file_list": [str(Path(f).name) for f in generated]})
    except Exception as ex:
        return jsonify({"ok": False, "error": str(ex)}), 500

@main.route("/deployments")
@login_required
def deployments():
    return render_template("deployments.html",
        deployments=Deployment.query.order_by(Deployment.created_at.desc()).all())

@main.route("/api/stats")
@login_required
def api_stats():
    return jsonify({"apps": Application.query.count(),
                    "deployments": Deployment.query.count(),
                    "ready": Application.query.filter_by(readiness_ready=True).count(),
                    "engine_active": _HAS_ENGINE})

app.register_blueprint(auth); app.register_blueprint(main)

@app.after_request
def inject_csrf_cookie(response):
    try: response.set_cookie("csrf_token", generate_csrf(), httponly=False, samesite="Lax")
    except: pass
    return response

@app.before_request
def first_run_check():
    from flask import request as req
    allowed = ["auth.setup","auth.login","static"]
    if req.endpoint and not any(req.endpoint.startswith(e) for e in allowed):
        if not User.query.first(): return redirect(url_for("auth.setup"))

with app.app_context(): db.create_all()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", os.environ.get("FLASK_PORT", 5007)))
    print(f"JAVA1KIND™ Application Deployment Toolkit — http://{os.environ.get('HOST', '127.0.0.1')}:{port}")
    print("Copyright © 2026 Devin B. Royal. All Rights Reserved.")
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port)
# Copyright © 2026 Devin B. Royal. All Rights Reserved.
