# AI Application Deployment Toolkit

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.

## Proprietary source snapshot

This repository contains proprietary JAVA1KIND™ source code created by Devin B. Royal. Publication of this source does not grant a licence to use, copy, modify, distribute, or create derivative works, except where a separate licence file in this repository expressly grants those rights.

Repository visibility at publication: **public**.

### Included source components

- `.` — source component `portfolio-completion-20261211/07-AI-APPLICATION-DEPLOYMENT` (33 files)

Runtime state, credentials, private keys, environment files, dependency directories, databases, logs, backups, and generated build caches were excluded from this snapshot.

---

## Project README

# Copyright © 2026 Devin B. Royal. All Rights Reserved.
# AI Application Deployment Toolkit (J1K-ADT-007)

Local-first Flask app: point it at a local project folder and it detects the
runtime/framework/port, runs deployment-readiness checks, and generates a
reviewable deployment package for the target you pick — Docker, Podman,
Cloudflare Pages, or Linux/nginx — including a target-specific
`DEPLOYMENT_GUIDE.generated.md` and an `.env.example.generated` template
(variable names only, no values).

Honest scope: it prepares and checks deployment files; it does not deploy to
a cloud provider for you and makes no AI-model calls. Generated files are
starting points — review them, fill in real environment values, and test in
staging before production.

## Run (no Docker required to run the toolkit itself)
```bash
./install.sh   # venv under ~/.java1kind/adt (DATA_DIR overridable)
./start.sh     # http://127.0.0.1:5007 (PORT overridable)
```
Create the administrator account at `/setup` on first run.

## Tests
```bash
python -m pytest tests/ -q
```

# Copyright © 2026 Devin B. Royal. All Rights Reserved.

---

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.
