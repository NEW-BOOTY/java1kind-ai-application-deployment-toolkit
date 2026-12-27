# Copyright © 2026 Devin B. Royal. All Rights Reserved.
"""
JAVA1KIND™ AI Application Deployment Toolkit
Product ID: J1K-ADT-007
Version: 1.0.0

Simplify the process of converting locally developed applications
into deployable software with Dockerfile generation, deployment
manifests, environment validation, health checks, and more.

Supported targets: Local, Docker, Podman, Cloudflare Pages,
Cloudflare Workers, Standard Linux servers.
"""

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────────────────────────── #
# PROJECT DETECTION
# ─────────────────────────────────────────────────────────────────── #

@dataclass
class ProjectProfile:
    root_path: str
    framework: str           # flask | fastapi | express | nextjs | react | static | unknown
    runtime: str             # python | node | go | rust | unknown
    runtime_version: str     # e.g. "3.11" or "20"
    has_dockerfile: bool
    has_requirements: bool
    has_package_json: bool
    has_database: bool
    database_type: str       # sqlite | postgres | mysql | mongodb | none
    env_file_exists: bool
    detected_port: Optional[int]
    static_output_dir: Optional[str]
    build_command: Optional[str]
    start_command: Optional[str]
    test_command: Optional[str]


FRAMEWORK_SIGNALS = {
    "flask": "Flask",
    "fastapi": "FastAPI",
    "django": "Django",
    "express": "Express.js",
    "next": "Next.js",
    "react": "React (SPA)",
    "vue": "Vue.js",
    "svelte": "SvelteKit",
    "astro": "Astro",
}

PORT_PATTERNS = [
    re.compile(r'port\s*=\s*(\d{4,5})', re.IGNORECASE),
    re.compile(r'PORT["\']?\s*[:=]\s*(\d{4,5})'),
    re.compile(r'\.listen\((\d{4,5})'),
    re.compile(r'\.run\(.*port\s*=\s*(\d{4,5})'),
]


class ProjectDetector:
    """Detects project type, runtime, framework, and deployment requirements."""

    def detect(self, root_path: str) -> ProjectProfile:
        root = Path(root_path)
        has_dockerfile = (root / "Dockerfile").exists()
        has_requirements = (root / "requirements.txt").exists() or (root / "pyproject.toml").exists()
        has_package_json = (root / "package.json").exists()
        has_pipfile = (root / "Pipfile").exists()
        has_py = any(root.rglob("*.py"))
        has_js = any(root.rglob("*.js")) or any(root.rglob("*.ts"))

        # Determine runtime
        if has_requirements or has_pipfile or has_py:
            runtime = "python"
            runtime_version = self._detect_python_version(root)
        elif has_package_json or has_js:
            runtime = "node"
            runtime_version = self._detect_node_version(root)
        elif (root / "go.mod").exists():
            runtime = "go"
            runtime_version = "1.21"
        elif (root / "Cargo.toml").exists():
            runtime = "rust"
            runtime_version = "stable"
        else:
            runtime = "unknown"
            runtime_version = ""

        # Detect framework
        framework = self._detect_framework(root, runtime)

        # Detect database
        db_type, has_db = self._detect_database(root)

        # Detect port
        port = self._detect_port(root)

        # Detect static output
        static_dir = None
        for candidate in ["dist", "build", "out", "_site", "public", "static"]:
            if (root / candidate).exists():
                static_dir = candidate
                break

        # Detect commands
        build_cmd, start_cmd, test_cmd = self._detect_commands(root, runtime, has_package_json)

        return ProjectProfile(
            root_path=root_path,
            framework=framework,
            runtime=runtime,
            runtime_version=runtime_version,
            has_dockerfile=has_dockerfile,
            has_requirements=has_requirements,
            has_package_json=has_package_json,
            has_database=has_db,
            database_type=db_type,
            env_file_exists=(root / ".env").exists() or (root / ".env.example").exists(),
            detected_port=port,
            static_output_dir=static_dir,
            build_command=build_cmd,
            start_command=start_cmd,
            test_command=test_cmd,
        )

    def _detect_python_version(self, root: Path) -> str:
        for candidate in [".python-version", "runtime.txt"]:
            f = root / candidate
            if f.exists():
                content = f.read_text().strip()
                m = re.search(r'(\d+\.\d+)', content)
                if m:
                    return m.group(1)
        return "3.11"

    def _detect_node_version(self, root: Path) -> str:
        f = root / ".nvmrc"
        if f.exists():
            return f.read_text().strip().lstrip("v")
        pkg = root / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text())
                engines = data.get("engines", {})
                node_ver = engines.get("node", "")
                m = re.search(r'(\d+)', node_ver)
                if m:
                    return m.group(1)
            except Exception:
                pass
        return "20"

    def _detect_framework(self, root: Path, runtime: str) -> str:
        if runtime == "python":
            for f in root.rglob("*.py"):
                try:
                    content = f.read_text(errors="ignore").lower()
                    if "fastapi" in content:
                        return "fastapi"
                    if "from flask" in content or "import flask" in content:
                        return "flask"
                    if "django" in content:
                        return "django"
                except Exception:
                    pass
        if runtime == "node":
            pkg = root / "package.json"
            if pkg.exists():
                try:
                    data = json.loads(pkg.read_text())
                    deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                    if "next" in deps:
                        return "nextjs"
                    if "express" in deps:
                        return "express"
                    if "react" in deps:
                        return "react"
                    if "vue" in deps:
                        return "vue"
                except Exception:
                    pass
        return "unknown"

    def _detect_database(self, root: Path) -> tuple[str, bool]:
        indicators = {
            "sqlite": ["*.db", "*.sqlite", "*.sqlite3"],
            "postgres": [],
            "mysql": [],
        }
        for f in root.rglob("*.py"):
            try:
                content = f.read_text(errors="ignore").lower()
                if "postgresql" in content or "psycopg" in content:
                    return "postgres", True
                if "mysql" in content or "pymysql" in content:
                    return "mysql", True
                if "sqlite" in content:
                    return "sqlite", True
            except Exception:
                pass
        for pattern in indicators["sqlite"]:
            if any(root.rglob(pattern)):
                return "sqlite", True
        return "none", False

    def _detect_port(self, root: Path) -> Optional[int]:
        for f in root.rglob("*.py"):
            try:
                content = f.read_text(errors="ignore")
                for pattern in PORT_PATTERNS:
                    m = pattern.search(content)
                    if m:
                        return int(m.group(1))
            except Exception:
                pass
        env_file = root / ".env.example"
        if not env_file.exists():
            env_file = root / ".env"
        if env_file.exists():
            m = re.search(r'PORT\s*=\s*(\d+)', env_file.read_text())
            if m:
                return int(m.group(1))
        return None

    def _detect_commands(self, root: Path, runtime: str, has_pkg: bool) -> tuple[Optional[str], Optional[str], Optional[str]]:
        if has_pkg:
            try:
                data = json.loads((root / "package.json").read_text())
                scripts = data.get("scripts", {})
                return scripts.get("build"), scripts.get("start") or scripts.get("dev"), scripts.get("test")
            except Exception:
                pass
        if runtime == "python":
            # Look for common entry points
            for entry in ["src/app.py", "app.py", "main.py", "server.py", "wsgi.py"]:
                if (root / entry).exists():
                    return None, f"python {entry}", "python -m pytest tests/"
        return None, None, None


# ─────────────────────────────────────────────────────────────────── #
# DOCKERFILE GENERATOR
# ─────────────────────────────────────────────────────────────────── #

class DockerfileGenerator:
    """Generates optimized, secure Dockerfiles from project profiles."""

    def generate(self, profile: ProjectProfile) -> str:
        if profile.runtime == "python":
            return self._python_dockerfile(profile)
        elif profile.runtime == "node":
            return self._node_dockerfile(profile)
        elif profile.runtime == "go":
            return self._go_dockerfile(profile)
        else:
            return self._generic_dockerfile(profile)

    def _python_dockerfile(self, profile: ProjectProfile) -> str:
        port = profile.detected_port or 8000
        entry = profile.start_command or "python app.py"
        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Generated Dockerfile for {profile.framework} ({profile.runtime} {profile.runtime_version})
FROM python:{profile.runtime_version}-slim AS base

# Security: run as non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app

# Install dependencies first (cached layer)
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Switch to non-root user
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \\
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:{port}/health')" || exit 1

EXPOSE {port}

ENV PORT={port}
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

CMD [{", ".join(f'"{part}"' for part in entry.split())}]
"""

    def _node_dockerfile(self, profile: ProjectProfile) -> str:
        port = profile.detected_port or 3000
        build_step = f"RUN npm run build" if profile.build_command else "# No build step detected"
        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Generated Dockerfile for {profile.framework} (Node.js {profile.runtime_version})
FROM node:{profile.runtime_version}-alpine AS deps
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production

FROM node:{profile.runtime_version}-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
{build_step}

FROM node:{profile.runtime_version}-alpine AS runner
RUN addgroup -S appgroup && adduser -S appuser -G appgroup
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY --from=builder /app .
USER appuser
EXPOSE {port}
ENV PORT={port} NODE_ENV=production
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \\
  CMD wget -q --spider http://localhost:{port}/health || exit 1
CMD ["node", "index.js"]
"""

    def _go_dockerfile(self, profile: ProjectProfile) -> str:
        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Generated Dockerfile for Go application
FROM golang:{profile.runtime_version}-alpine AS builder
WORKDIR /app
COPY go.* ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -a -installsuffix cgo -o app .

FROM scratch
COPY --from=builder /app/app /app
EXPOSE 8080
ENTRYPOINT ["/app"]
"""

    def _generic_dockerfile(self, profile: ProjectProfile) -> str:
        return """# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ — Generic Dockerfile template
# Review and customize before use
FROM alpine:3.19
WORKDIR /app
COPY . .
# TODO: Add appropriate build steps for your runtime
EXPOSE 8080
CMD ["sh", "-c", "echo 'Configure CMD for your application'"]
"""


# ─────────────────────────────────────────────────────────────────── #
# DEPLOYMENT MANIFEST GENERATORS
# ─────────────────────────────────────────────────────────────────── #

class DockerComposeGenerator:
    """Generates docker-compose.yml for local/staging deployment."""

    def generate(self, profile: ProjectProfile, service_name: str = "app") -> str:
        port = profile.detected_port or 8000
        db_service = ""
        db_env = ""
        db_depends = ""

        if profile.database_type == "postgres":
            db_service = f"""
  db:
    image: postgres:16-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${{POSTGRES_DB:-appdb}}
      POSTGRES_USER: ${{POSTGRES_USER:-appuser}}
      POSTGRES_PASSWORD: ${{POSTGRES_PASSWORD:?POSTGRES_PASSWORD required}}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER"]
      interval: 10s
      retries: 5"""
            db_env = "\n      DATABASE_URL: postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}"
            db_depends = "\n    depends_on:\n      db:\n        condition: service_healthy"

        volumes = "\nvolumes:\n  postgres_data:" if profile.database_type == "postgres" else ""

        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Generated docker-compose.yml

version: '3.9'
services:
  {service_name}:
    build: .
    restart: unless-stopped
    ports:
      - "${{APP_PORT:-{port}}}:{port}"
    environment:
      PORT: {port}
      DEBUG: false{db_env}
    env_file:
      - .env{db_depends}
    healthcheck:
      test: ["CMD", "wget", "-q", "--spider", "http://localhost:{port}/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 30s
{db_service}
{volumes}
"""


class CloudflarePagesGenerator:
    """Generates Cloudflare Pages deployment configuration."""

    def generate(self, profile: ProjectProfile) -> str:
        build_cmd = profile.build_command or "npm run build"
        output_dir = profile.static_output_dir or "dist"
        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Cloudflare Pages configuration

[build]
  command = "{build_cmd}"
  publish = "{output_dir}"

[build.environment]
  NODE_VERSION = "{profile.runtime_version}"

[[redirects]]
  from = "/*"
  to = "/index.html"
  status = 200
  # Remove the above redirect if this is NOT a single-page application
"""


class NginxConfigGenerator:
    """Generates reverse proxy configuration for nginx."""

    def generate(self, profile: ProjectProfile, domain: str = "your-domain.com") -> str:
        port = profile.detected_port or 8000
        return f"""# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# JAVA1KIND™ AI Application Deployment Toolkit — J1K-ADT-007
# Generated nginx reverse proxy configuration
# Install certbot and run: certbot --nginx -d {domain}

server {{
    listen 80;
    server_name {domain} www.{domain};
    return 301 https://$host$request_uri;
}}

server {{
    listen 443 ssl http2;
    server_name {domain} www.{domain};

    # TLS — configure with certbot
    ssl_certificate /etc/letsencrypt/live/{domain}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{domain}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256;
    ssl_prefer_server_ciphers off;

    # Security headers
    add_header Strict-Transport-Security "max-age=63072000" always;
    add_header X-Content-Type-Options nosniff;
    add_header X-Frame-Options DENY;
    add_header X-XSS-Protection "1; mode=block";
    add_header Referrer-Policy strict-origin-when-cross-origin;

    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
        proxy_read_timeout 60s;
    }}
}}
"""


# ─────────────────────────────────────────────────────────────────── #
# DEPLOYMENT READINESS CHECKER
# ─────────────────────────────────────────────────────────────────── #

@dataclass
class ReadinessCheck:
    name: str
    passed: bool
    severity: str   # REQUIRED | WARNING | INFO
    message: str
    remediation: Optional[str] = None


@dataclass
class ReadinessReport:
    project_path: str
    framework: str
    runtime: str
    checks: list[ReadinessCheck] = field(default_factory=list)
    is_deployment_ready: bool = False
    blocking_issues: int = 0
    warnings: int = 0

    @property
    def summary(self) -> str:
        if self.is_deployment_ready:
            return f"✓ Deployment ready ({self.warnings} warnings)"
        return f"✗ Not ready — {self.blocking_issues} blocking issues"


class DeploymentReadinessChecker:
    """Runs pre-deployment readiness checks on a project."""

    def check(self, profile: ProjectProfile) -> ReadinessReport:
        checks = []

        # Required checks
        checks.append(ReadinessCheck(
            name="Dependency manifest exists",
            passed=profile.has_requirements or profile.has_package_json,
            severity="REQUIRED",
            message="requirements.txt or package.json found" if (profile.has_requirements or profile.has_package_json) else "No dependency manifest found",
            remediation="Create requirements.txt (Python) or package.json (Node.js)",
        ))
        checks.append(ReadinessCheck(
            name="Start command identified",
            passed=profile.start_command is not None,
            severity="REQUIRED",
            message=f"Start command: {profile.start_command}" if profile.start_command else "Cannot determine how to start the application",
            remediation="Add a start script to package.json or identify the main entry point",
        ))
        checks.append(ReadinessCheck(
            name="Environment configuration template",
            passed=profile.env_file_exists,
            severity="WARNING",
            message=".env or .env.example found" if profile.env_file_exists else "No .env.example found",
            remediation="Create .env.example with all required environment variables documented",
        ))
        checks.append(ReadinessCheck(
            name="Dockerfile present",
            passed=profile.has_dockerfile,
            severity="WARNING",
            message="Dockerfile found" if profile.has_dockerfile else "No Dockerfile — container deployment requires one",
            remediation="Generate a Dockerfile using this toolkit",
        ))
        checks.append(ReadinessCheck(
            name="Application port identified",
            passed=profile.detected_port is not None,
            severity="WARNING",
            message=f"Port detected: {profile.detected_port}" if profile.detected_port else "Could not detect application port",
            remediation="Ensure PORT is configurable via environment variable",
        ))

        blocking = sum(1 for c in checks if c.severity == "REQUIRED" and not c.passed)
        warnings = sum(1 for c in checks if c.severity == "WARNING" and not c.passed)
        is_ready = blocking == 0

        return ReadinessReport(
            project_path=profile.root_path,
            framework=profile.framework,
            runtime=profile.runtime,
            checks=checks,
            is_deployment_ready=is_ready,
            blocking_issues=blocking,
            warnings=warnings,
        )


# ─────────────────────────────────────────────────────────────────── #
# DEPLOYMENT ORCHESTRATOR
# ─────────────────────────────────────────────────────────────────── #

@dataclass
class DeploymentPackage:
    project_path: str
    target: str
    files_generated: list[str] = field(default_factory=list)
    readiness_report: Optional[ReadinessReport] = None
    env_template_path: Optional[str] = None
    guide: str = ""
    created_at: int = field(default_factory=lambda: int(time.time()))


class DeploymentOrchestrator:
    """
    Coordinates full deployment package generation.
    Generates Dockerfile, compose, nginx config, env template,
    and deployment documentation.
    """

    def __init__(self):
        self.detector = ProjectDetector()
        self.dockerfile_gen = DockerfileGenerator()
        self.compose_gen = DockerComposeGenerator()
        self.cf_gen = CloudflarePagesGenerator()
        self.nginx_gen = NginxConfigGenerator()
        self.checker = DeploymentReadinessChecker()

    def prepare(self, project_path: str, target: str = "docker",
                output_dir: Optional[str] = None) -> DeploymentPackage:
        if target not in ("docker", "podman", "cloudflare", "linux"):
            raise ValueError(f"Unknown deployment target: {target!r} "
                             "(expected docker, podman, cloudflare, or linux)")
        profile = self.detector.detect(project_path)
        output = Path(output_dir or project_path)
        output.mkdir(parents=True, exist_ok=True)
        files = []
        package = DeploymentPackage(project_path=project_path, target=target)

        # Readiness check
        package.readiness_report = self.checker.check(profile)

        # Generate Dockerfile if not present
        if not profile.has_dockerfile and target in ("docker", "podman"):
            df_content = self.dockerfile_gen.generate(profile)
            df_path = output / "Dockerfile.generated"
            df_path.write_text(df_content)
            files.append(str(df_path))

        # Generate docker-compose
        if target in ("docker", "podman"):
            compose_content = self.compose_gen.generate(profile)
            compose_path = output / "docker-compose.generated.yml"
            compose_path.write_text(compose_content)
            files.append(str(compose_path))

        # Cloudflare Pages config
        if target == "cloudflare":
            cf_content = self.cf_gen.generate(profile)
            cf_path = output / "wrangler.generated.toml"
            cf_path.write_text(cf_content)
            files.append(str(cf_path))

        # Nginx config
        if target == "linux":
            nginx_content = self.nginx_gen.generate(profile)
            nginx_path = output / "nginx.generated.conf"
            nginx_path.write_text(nginx_content)
            files.append(str(nginx_path))

        # Always generate env template
        env_vars = self._extract_env_vars(project_path)
        if env_vars:
            env_template_path = output / ".env.example.generated"
            env_template_path.write_text(
                "# JAVA1KIND™ — Generated environment variable template\n"
                "# Copyright © 2026 Devin B. Royal. All Rights Reserved.\n"
                "# Review and populate before deployment\n\n" +
                "\n".join(f"{k}=YOUR_VALUE_HERE" for k in env_vars)
            )
            files.append(str(env_template_path))
            package.env_template_path = str(env_template_path)

        # Generate deployment guide
        guide = self._generate_guide(profile, target, package.readiness_report)
        guide_path = output / "DEPLOYMENT_GUIDE.generated.md"
        guide_path.write_text(guide)
        package.guide = guide
        files.append(str(guide_path))

        package.files_generated = files
        return package

    def _extract_env_vars(self, root_path: str) -> list[str]:
        """Extract environment variable names from source files."""
        vars_found = set()
        env_pattern = re.compile(r'os\.environ\.get\(["\']([A-Z_]+)["\']')
        env_pattern2 = re.compile(r'os\.getenv\(["\']([A-Z_]+)["\']')
        env_pattern3 = re.compile(r'process\.env\.([A-Z_]+)')
        for root, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__"}]
            for fname in files:
                if not fname.endswith((".py", ".js", ".ts")):
                    continue
                try:
                    content = open(os.path.join(root, fname), errors="ignore").read()
                    for pattern in [env_pattern, env_pattern2, env_pattern3]:
                        vars_found.update(m.group(1) for m in pattern.finditer(content))
                except OSError:
                    pass
        return sorted(vars_found)


    def _target_steps(self, profile: ProjectProfile, target: str) -> str:
        name = Path(profile.root_path).name
        if target == "docker":
            return ("```bash\n"
                    f"docker build -t {name}:latest .\n"
                    "docker compose -f docker-compose.generated.yml up -d\n```\n"
                    "If no Dockerfile existed, one was generated as "
                    "`Dockerfile.generated` — review it and rename to `Dockerfile` before building.")
        if target == "podman":
            return ("```bash\n"
                    f"podman build -t {name}:latest .\n"
                    "podman compose -f docker-compose.generated.yml up -d\n```\n"
                    "If no Dockerfile existed, one was generated as "
                    "`Dockerfile.generated` — review it and rename to `Dockerfile` before building.")
        if target == "cloudflare":
            return ("Review `wrangler.generated.toml`, set your account/project values, then:\n"
                    "```bash\nnpx wrangler pages deploy <your-build-output-dir>\n```")
        return ("Run the app under your process manager, then put nginx in front of it:\n"
                "```bash\n"
                "sudo cp nginx.generated.conf /etc/nginx/sites-available/app\n"
                "sudo ln -s /etc/nginx/sites-available/app /etc/nginx/sites-enabled/\n"
                "sudo certbot --nginx -d your-domain.com\n"
                "sudo systemctl restart nginx\n```")

    def _generate_guide(self, profile: ProjectProfile, target: str, readiness: ReadinessReport) -> str:
        status = "✓ READY" if readiness.is_deployment_ready else f"⚠ {readiness.blocking_issues} blocking issues"
        return f"""# JAVA1KIND™ Deployment Guide
## Project: {Path(profile.root_path).name}
**Generated by:** JAVA1KIND™ AI Application Deployment Toolkit (J1K-ADT-007)
**Target:** {target}  |  **Framework:** {profile.framework}  |  **Runtime:** {profile.runtime} {profile.runtime_version}
**Deployment Readiness:** {status}

## Readiness Checks

| Check | Status | Severity |
|-------|--------|----------|
{''.join(f"| {c.name} | {'✓' if c.passed else '✗'} | {c.severity} |" + chr(10) for c in readiness.checks)}

## Deployment Steps

### 1. Configure Environment
```bash
cp .env.example.generated .env
# Edit .env with actual values — NEVER commit .env to source control
```

### 2. Build & Deploy ({target})

{self._target_steps(profile, target)}

## Important Notes
- Review all generated files before use — they are starting points, not final configurations
- Always test in a staging environment before production deployment
- Configure TLS/HTTPS for all production deployments
- Rotate credentials and API keys before go-live

---
*Copyright © 2026 Devin B. Royal. All Rights Reserved.*
"""


# Copyright © 2026 Devin B. Royal. All Rights Reserved.
