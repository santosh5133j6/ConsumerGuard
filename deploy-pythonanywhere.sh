bash <<'CONSUMERGUARD_SETUP'
set -eu
if [ -z "${API_TOKEN:-}" ]; then
  printf '%s\n' 'In PythonAnywhere, open Account > API Token and create a token. Then open a new Bash console and run this setup again.'
  exit 1
fi

cd "$HOME"
if [ ! -d ConsumerGuard ]; then
  git clone https://github.com/santosh5133j6/ConsumerGuard.git ConsumerGuard
fi
cd ConsumerGuard
python3.13 -m venv "$HOME/.virtualenvs/consumerguard"
"$HOME/.virtualenvs/consumerguard/bin/python" -m pip --disable-pip-version-check install -r requirements.txt
if [ ! -f .env ]; then
  (umask 077; "$HOME/.virtualenvs/consumerguard/bin/python" -c 'import secrets; print("SECRET_KEY=" + secrets.token_hex(32)); print("COOKIE_SECURE=1")' > .env)
fi

"$HOME/.virtualenvs/consumerguard/bin/python" - <<'PYTHON'
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app import app

username = Path.home().name
domain = f"{username}.pythonanywhere.com"
project = Path.cwd()
venv = Path.home() / ".virtualenvs" / "consumerguard"
base = f"https://www.pythonanywhere.com/api/v0/user/{username}/webapps/"

with app.test_client() as client:
    assert client.get("/", base_url=f"https://{domain}").status_code == 200


def api(method, suffix="", data=None):
    headers = {"Authorization": "Token " + os.environ["API_TOKEN"]}
    body = None
    if data is not None and method == "POST":
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(data).encode()
    elif data is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(data).encode()
    try:
        with urlopen(Request(base + suffix, data=body, headers=headers, method=method), timeout=60) as response:
            return response.read()
    except HTTPError as error:
        detail = ""
        if error.headers.get_content_type() == "application/json":
            raw = error.read(1000).decode("utf-8", errors="replace")
            detail = " " + raw.replace(os.environ["API_TOKEN"], "[redacted]").strip()
        raise SystemExit(f"PythonAnywhere HTTP {error.code} for {method} {suffix or 'webapps'}.{detail}") from None


webapp = f"{domain}/"
apps = json.loads(api("GET"))
if any(item["domain_name"] == domain for item in apps):
    existing = json.loads(api("GET", webapp))
    if existing.get("source_directory") not in ("", None, str(project)):
        raise SystemExit("This domain is already used by another application.")
else:
    api("POST", data={"domain_name": domain, "python_version": "python313"})

api("PATCH", webapp, {
    "source_directory": str(project),
    "virtualenv_path": str(venv),
    "force_https": True,
})
wsgi = Path("/var/www") / f"{domain.replace('.', '_')}_wsgi.py"
wsgi.write_text(f"import sys\nsys.path.insert(0, {str(project)!r})\nfrom app import app as application\n")
api("POST", webapp + "reload/")
print(f"ConsumerGuard deployed at https://{domain}/")
PYTHON
CONSUMERGUARD_SETUP
