#!/usr/bin/env python3
"""
MediConnect Azure Database Bootstrap & Migration Runner.

Reads Terraform outputs and Kubernetes Secret `mediconnect-secrets`, then runs
ephemeral AKS pods inside the cluster VNet to:
1. Provision the 8 least-privilege MySQL application users (REQUIRE SSL).
2. Execute schema creation/migrations across all 7 microservices and the Django frontend portal.
3. Optionally seed baseline roles (`seed_roles`).

Prerequisites:
- Phase 2 `terraform apply -var="deploy_k8s_workloads=true"` has completed.
- `az aks get-credentials ...` has been configured for `kubectl`.
"""

import argparse
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

TERRAFORM_DIR = Path(__file__).resolve().parent.parent
CA_PATH = "/etc/ssl/certs/ca-certificates.crt"


def run_cmd(cmd, input_text=None, check=True):
    res = subprocess.run(cmd, input=input_text, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}):\n{res.stderr or res.stdout}")
    return res


def tf_output(name: str, raw: bool = True):
    cmd = ["terraform", f"-chdir={TERRAFORM_DIR}", "output"]
    if raw:
        cmd.append("-raw")
    else:
        cmd.append("-json")
    cmd.append(name)
    out = run_cmd(cmd).stdout.strip()
    return out if raw else json.loads(out)


def get_k8s_secrets(namespace: str) -> dict:
    raw = run_cmd(
        ["kubectl", "get", "secret", "mediconnect-secrets", "-n", namespace, "-o", "json"]
    ).stdout
    data = json.loads(raw).get("data", {})
    return {k: base64.b64decode(v).decode("utf-8") for k, v in data.items()}


def run_ephemeral_pod(namespace: str, pod_name: str, image: str, env_vars: dict, command: list):
    print(f"\n==> Running pod '{pod_name}' ({image})")
    run_cmd(["kubectl", "delete", "pod", pod_name, "-n", namespace, "--ignore-not-found=true"], check=False)

    manifest = {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": pod_name, "namespace": namespace},
        "spec": {
            "restartPolicy": "Never",
            "containers": [
                {
                    "name": "bootstrap",
                    "image": image,
                    "command": command,
                    "env": [{"name": k, "value": str(v)} for k, v in env_vars.items()],
                }
            ],
        },
    }

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(manifest, tmp)
        tmp_path = tmp.name

    try:
        run_cmd(["kubectl", "apply", "-f", tmp_path])
        phase = "Unknown"
        for _ in range(120):
            time.sleep(2)
            phase = run_cmd(
                ["kubectl", "get", "pod", pod_name, "-n", namespace, "-o", "jsonpath={.status.phase}"]
            ).stdout.strip()
            if phase in ("Succeeded", "Failed"):
                break
        logs = run_cmd(["kubectl", "logs", pod_name, "-n", namespace], check=False)
        if logs.stdout:
            print(logs.stdout)
        if logs.stderr:
            print(logs.stderr, file=sys.stderr)
        if phase != "Succeeded":
            raise RuntimeError(f"Pod '{pod_name}' finished with phase '{phase}'")
    finally:
        Path(tmp_path).unlink(missing_ok=True)
        run_cmd(["kubectl", "delete", "pod", pod_name, "-n", namespace, "--ignore-not-found=true"], check=False)


def sql_escape(val: str) -> str:
    return val.replace("\\", "\\\\").replace("'", "\\'")


def provision_mysql_users(namespace: str, mysql_fqdn: str, acr_server: str, image_tag: str, secrets: dict, databases: dict):
    grants_map = [
        ("IDENTITY_DB_USER", "IDENTITY_DB_PASSWORD", databases["identity"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("PATIENT_PROVIDER_DB_USER", "PATIENT_PROVIDER_DB_PASSWORD", databases["patient_provider"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("APPOINTMENT_DB_USER", "APPOINTMENT_DB_PASSWORD", databases["appointment"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("CLINICAL_DB_USER", "CLINICAL_DB_PASSWORD", databases["clinical"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("NOTIFICATION_DB_USER", "NOTIFICATION_DB_PASSWORD", databases["notification"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("TELEHEALTH_DB_USER", "TELEHEALTH_DB_PASSWORD", databases["telehealth"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("BILLING_DB_USER", "BILLING_DB_PASSWORD", databases["billing"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES"),
        ("FRONTEND_DB_USER", "FRONTEND_DB_PASSWORD", databases["frontend"], "SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, TRIGGER"),
    ]

    statements = []
    for user_key, pass_key, db_name, privs in grants_map:
        u = sql_escape(secrets[user_key])
        p = sql_escape(secrets[pass_key])
        statements.append(f"CREATE USER IF NOT EXISTS '{u}'@'%' IDENTIFIED BY '{p}' REQUIRE SSL;")
        statements.append(f"ALTER USER '{u}'@'%' IDENTIFIED BY '{p}' REQUIRE SSL;")
        statements.append(f"GRANT {privs} ON `{db_name}`.* TO '{u}'@'%';")
    statements.append("FLUSH PRIVILEGES;")

    py_script = (
        "import os, pymysql\n"
        "conn = pymysql.connect(\n"
        "    host=os.environ['MYSQL_HOST'], port=3306,\n"
        "    user=os.environ['ADMIN_USER'], password=os.environ['ADMIN_PASSWORD'],\n"
        "    ssl={'ca': os.environ['DB_SSL_CA']},\n"
        ")\n"
        "stmts = os.environ['SQL_STATEMENTS'].split('\\n')\n"
        "with conn.cursor() as cur:\n"
        "    for s in stmts:\n"
        "        if s.strip():\n"
        "            cur.execute(s)\n"
        "conn.commit()\n"
        "conn.close()\n"
        "print('Provisioned all 8 least-privilege MySQL users with REQUIRE SSL.')\n"
    )

    run_ephemeral_pod(
        namespace,
        "mediconnect-db-user-provisioner",
        f"{acr_server}/identity-service:{image_tag}",
        {
            "MYSQL_HOST": mysql_fqdn,
            "ADMIN_USER": secrets["DB_USER"],
            "ADMIN_PASSWORD": secrets["DB_PASSWORD"],
            "DB_SSL_CA": CA_PATH,
            "SQL_STATEMENTS": "\n".join(statements),
        },
        ["python", "-c", py_script],
    )


def run_service_migrations(namespace: str, mysql_fqdn: str, acr_server: str, image_tag: str, secrets: dict, databases: dict, seed_portal: bool):
    ssl_wrapper = (
        "import pymysql\n"
        "_orig = pymysql.connect\n"
        "def _ssl_connect(*a, **kw):\n"
        "    kw['ssl'] = {'ca': '/etc/ssl/certs/ca-certificates.crt'}\n"
        "    return _orig(*a, **kw)\n"
        "pymysql.connect = _ssl_connect\n"
    )

    # 1. Identity Service (Django ORM)
    run_ephemeral_pod(
        namespace,
        "migrate-identity",
        f"{acr_server}/identity-service:{image_tag}",
        {
            "DB_HOST": mysql_fqdn,
            "DB_PORT": "3306",
            "DB_NAME": databases["identity"],
            "DB_USER": secrets["IDENTITY_DB_USER"],
            "DB_PASSWORD": secrets["IDENTITY_DB_PASSWORD"],
            "DB_SSL_CA": CA_PATH,
            "DB_SSL_REQUIRED": "true",
            "DJANGO_SECRET_KEY": secrets["DJANGO_SECRET_KEY"],
        },
        [
            "python", "-c",
            "from src.database import init_django; init_django(); "
            "from django.core.management import call_command; "
            "call_command('migrate', run_syncdb=True); "
            "print('Identity schema initialized.')",
        ],
    )

    # 2. Patient & Provider Service (SQLAlchemy)
    prov_pw = urllib.parse.quote_plus(secrets["PATIENT_PROVIDER_DB_PASSWORD"])
    prov_url = f"mysql+pymysql://{secrets['PATIENT_PROVIDER_DB_USER']}:{prov_pw}@{mysql_fqdn}:3306/{databases['patient_provider']}?charset=utf8mb4"
    run_ephemeral_pod(
        namespace,
        "migrate-patient-provider",
        f"{acr_server}/patient-provider-service:{image_tag}",
        {
            "DATABASE_URL": prov_url,
            "DB_HOST": mysql_fqdn,
            "DB_PORT": "3306",
            "DB_NAME": databases["patient_provider"],
            "DB_USER": secrets["PATIENT_PROVIDER_DB_USER"],
            "DB_PASSWORD": secrets["PATIENT_PROVIDER_DB_PASSWORD"],
            "DB_SSL_CA": CA_PATH,
            "DB_SSL_REQUIRED": "true",
            "DJANGO_SECRET_KEY": secrets["DJANGO_SECRET_KEY"],
        },
        [
            "python", "-c",
            "import os; from sqlalchemy import create_engine, text; import src.models as m; "
            "eng = create_engine(os.environ['DATABASE_URL'], connect_args={'ssl': {'ca': '/etc/ssl/certs/ca-certificates.crt'}}); "
            "m.Base.metadata.create_all(bind=eng); print('Patient & Provider schema initialized.')",
        ],
    )

    # 3-7. Runner-based services
    runner_jobs = [
        ("appointment", "appointment-service", "APPOINTMENT_MIGRATION_DATABASE_URL", "APPOINTMENT_DB_USER", "APPOINTMENT_DB_PASSWORD", "src.migrations.runner"),
        ("clinical", "clinical-service", "CLINICAL_MIGRATION_DATABASE_URL", "CLINICAL_DB_USER", "CLINICAL_DB_PASSWORD", "app.migrations.runner"),
        ("notification", "notification-service", "NOTIFICATION_MIGRATION_DATABASE_URL", "NOTIFICATION_DB_USER", "NOTIFICATION_DB_PASSWORD", "app.migrations.runner"),
        ("telehealth", "telehealth-service", "TELEHEALTH_MIGRATION_DATABASE_URL", "TELEHEALTH_DB_USER", "TELEHEALTH_DB_PASSWORD", "app.migrations.runner"),
        ("billing", "billing-service", "BILLING_MIGRATION_DATABASE_URL", "BILLING_DB_USER", "BILLING_DB_PASSWORD", "app.migrations.runner"),
    ]
    for key, svc_name, url_var, user_key, pass_key, runner_mod in runner_jobs:
        pw = urllib.parse.quote_plus(secrets[pass_key])
        url = f"mysql+pymysql://{secrets[user_key]}:{pw}@{mysql_fqdn}:3306/{databases[key]}"
        run_ephemeral_pod(
            namespace,
            f"migrate-{key}",
            f"{acr_server}/{svc_name}:{image_tag}",
            {
                url_var: url,
                "DJANGO_SECRET_KEY": secrets["DJANGO_SECRET_KEY"],
                "JWT_SECRET_KEY": secrets["JWT_SECRET_KEY"],
            },
            ["python", "-c", f"{ssl_wrapper}\nfrom {runner_mod} import run_migrations\nrun_migrations()\n"],
        )

    # 8. Frontend Web Portal (Django)
    portal_cmds = ["python backend/django_app/manage.py migrate"]
    if seed_portal:
        portal_cmds.append("python backend/django_app/manage.py seed_roles")

    run_ephemeral_pod(
        namespace,
        "migrate-frontend-portal",
        f"{acr_server}/frontend-portal:{image_tag}",
        {
            "DB_HOST": mysql_fqdn,
            "DB_PORT": "3306",
            "DB_NAME": databases["frontend"],
            "DB_USER": secrets["FRONTEND_DB_USER"],
            "DB_PASSWORD": secrets["FRONTEND_DB_PASSWORD"],
            "DB_SSL_CA": CA_PATH,
            "DB_SSL_REQUIRED": "true",
            "DJANGO_SECRET_KEY": secrets["DJANGO_SECRET_KEY"],
            "DJANGO_DEBUG": "False",
            "DJANGO_ALLOWED_HOSTS": "*",
            "DJANGO_CSRF_TRUSTED_ORIGINS": "http://localhost:8080,http://127.0.0.1:8080",
        },
        ["/bin/bash", "-c", "set -e && " + " && ".join(portal_cmds)],
    )


def main():
    parser = argparse.ArgumentParser(description="Bootstrap MediConnect Azure MySQL users and schemas.")
    parser.add_argument("--namespace", default="mediconnect", help="Kubernetes namespace (default: mediconnect)")
    parser.add_argument("--seed-roles", action="store_true", help="Run Django seed_roles after migration")
    args = parser.parse_args()

    mysql_fqdn = tf_output("mysql_fqdn")
    acr_server = tf_output("acr_login_server")
    image_tag = tf_output("image_tag")
    databases = tf_output("database_names", raw=False)
    secrets = get_k8s_secrets(args.namespace)

    provision_mysql_users(args.namespace, mysql_fqdn, acr_server, image_tag, secrets, databases)
    run_service_migrations(args.namespace, mysql_fqdn, acr_server, image_tag, secrets, databases, args.seed_roles)
    print("\nAll MediConnect MySQL users and database schemas are initialized.")


if __name__ == "__main__":
    main()
