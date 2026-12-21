#!/usr/bin/env python3
"""Native local stack manager (Windows-first, also usable on Linux) for the
library modernization proof-of-concept when Docker is unavailable.

Tools are located via environment variables or PATH:
  LIBRARY_TOOLS_DIR   extracted tool cache (postgres, mongo, keycloak, ...)
  LIBRARY_KAFKA_HOME  Kafka distribution home (bin/windows/kafka-server-start.bat)
  POSTGRES_BIN, MONGOD_BIN, LIBRARY_KEYCLOAK_HOME optional explicit overrides

Usage:
  python scripts/dev/stack.py start-infra
  python scripts/dev/stack.py start-services
  python scripts/dev/stack.py start-all
  python scripts/dev/stack.py status
  python scripts/dev/stack.py stop-services
  python scripts/dev/stack.py stop-infra
  python scripts/dev/stack.py restart-service catalog-service
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "runtime"
LOGS = RUNTIME / "logs"
PID_FILE = RUNTIME / "pids.json"
TOOLS = Path(os.environ.get("LIBRARY_TOOLS_DIR", "")) if os.environ.get("LIBRARY_TOOLS_DIR") else None
IS_WINDOWS = os.name == "nt"

SERVICES = {
    "catalog-service": {"jar": "services/catalog-service/target/catalog-service-1.0.0-exec.jar", "port": 8081, "health": "/actuator/health"},
    "circulation-service": {"jar": "services/circulation-service/target/circulation-service-1.0.0-exec.jar", "port": 8082, "health": "/actuator/health"},
    "fines-service": {"jar": "services/fines-service/target/fines-service-1.0.0-exec.jar", "port": 8083, "health": "/actuator/health"},
    "notification-service": {"jar": "services/notification-service/target/notification-service-1.0.0-exec.jar", "port": 8084, "health": "/actuator/health"},
    "api-gateway": {"jar": "services/api-gateway/target/api-gateway-1.0.0-exec.jar", "port": 8080, "health": "/actuator/health"},
    "legacy-monolith": {"jar": "legacy/monolith/target/legacy-monolith.jar", "port": 8088, "health": "/health"},
    "ai-modernization-service": {"type": "python", "port": 8085, "health": "/api/v1/ai/health"},
}


def load_pids() -> dict[str, int]:
    if PID_FILE.exists():
        try:
            return json.loads(PID_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_pids(pids: dict[str, int]) -> None:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(json.dumps(pids, indent=2), encoding="utf-8")


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def http_ok(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def wait_for(description: str, predicate, timeout: float = 90.0, interval: float = 1.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return
        time.sleep(interval)
    raise TimeoutError(f"Timed out waiting for {description}")


def tool_path(env_name: str, relative_candidates: list[str], which_name: str | None = None) -> Path:
    explicit = os.environ.get(env_name)
    if explicit and Path(explicit).exists():
        return Path(explicit)
    if TOOLS:
        for rel in relative_candidates:
            candidate = TOOLS / rel
            if candidate.exists():
                return candidate
    if which_name:
        found = shutil.which(which_name)
        if found:
            return Path(found)
    raise FileNotFoundError(f"Cannot locate tool {env_name}; set {env_name} or LIBRARY_TOOLS_DIR")


def spawn(name: str, args: list[str], cwd: Path, env: dict[str, str] | None = None,
          pids: dict[str, int] | None = None, log_name: str | None = None) -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    log = LOGS / f"{log_name or name}.log"
    log_handle = open(log, "ab")
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    flags = 0
    if IS_WINDOWS:
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS  # type: ignore[attr-defined]
    proc = subprocess.Popen(args, cwd=str(cwd), env=full_env, stdout=log_handle, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    log_handle.close()
    if pids is not None:
        pids[name] = proc.pid
        save_pids(pids)
    print(f"started {name} pid={proc.pid} log={log.relative_to(ROOT)}")
    return proc.pid


def kill_pid(pid: int) -> None:
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    else:
        try:
            os.kill(pid, 15)
        except OSError:
            pass


def postgres_bin() -> Path:
    return tool_path("POSTGRES_BIN", ["postgres/pgsql/bin/pg_ctl.exe", "postgres/pgsql/bin/pg_ctl"], "pg_ctl").parent


def start_postgres(pids: dict[str, int]) -> None:
    if port_open(5432):
        print("postgres already listening on 5432")
        return
    pg = postgres_bin()
    data = RUNTIME / "pgdata"
    RUNTIME.mkdir(exist_ok=True)
    if not (data / "PG_VERSION").exists():
        subprocess.run([str(pg / "initdb.exe"), "-D", str(data), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"], check=True)
    subprocess.run([str(pg / "pg_ctl.exe"), "-D", str(data), "-l", str(RUNTIME / "postgres.log"), "-o", '"-p 5432"', "start"], check=True)
    wait_for("postgres", lambda: port_open(5432), timeout=30)


def start_mongo(pids: dict[str, int]) -> None:
    if port_open(27017):
        print("mongo already listening on 27017")
        return
    mongod = tool_path("MONGOD_BIN", ["extracted/mongo/mongodb-win32-x86_64-windows-7.0.14/bin/mongod.exe", "mongo/bin/mongod"], "mongod")
    data = RUNTIME / "mongo"
    data.mkdir(parents=True, exist_ok=True)
    spawn("mongo", [str(mongod), "--dbpath", str(data), "--port", "27017", "--bind_ip", "127.0.0.1",
                    "--logpath", str(RUNTIME / "mongo.log"), "--logappend"], cwd=ROOT, pids=pids)
    wait_for("mongo", lambda: port_open(27017), timeout=30)


def kafka_home() -> Path:
    explicit = os.environ.get("LIBRARY_KAFKA_HOME")
    if explicit and Path(explicit).exists():
        return Path(explicit)
    if TOOLS:
        candidate = TOOLS / "extracted" / "kafka_2.13-3.9.0"
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Set LIBRARY_KAFKA_HOME to a Kafka 3.9 distribution")


def start_kafka(pids: dict[str, int]) -> None:
    if port_open(9092):
        print("kafka already listening on 9092")
        return
    home = kafka_home()
    # Kafka's Windows batch scripts hit the cmd.exe line limit with long tool paths;
    # docs/runbooks recommend a short path such as C:\k\kafka if needed.
    cfg_dir = RUNTIME / "kafka"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    template = (ROOT / "infra" / "kafka" / "server.properties").read_text(encoding="utf-8")
    log_dirs = (RUNTIME / "kafka-logs").as_posix()
    cfg = cfg_dir / "server.properties"
    cfg.write_text(template.replace("log.dirs=runtime/kafka-logs", f"log.dirs={log_dirs}"), encoding="ascii")
    env = {"KAFKA_HEAP_OPTS": "-Xmx512M -Xms256M"}
    if not (RUNTIME / "kafka-logs" / "meta.properties").exists():
        random_uuid = subprocess.run([str(home / "bin" / "windows" / "kafka-storage.bat"), "random-uuid"],
                                     cwd=str(home), env={**os.environ, **env}, capture_output=True, text=True, check=True)
        cluster_id = random_uuid.stdout.strip().splitlines()[-1].strip()
        subprocess.run([str(home / "bin" / "windows" / "kafka-storage.bat"), "format", "-t", cluster_id, "-c", str(cfg)],
                       cwd=str(home), env={**os.environ, **env}, capture_output=True, text=True, check=True)
    script = home / "bin" / "windows" / "kafka-server-start.bat"
    spawn("kafka", ["cmd", "/c", str(script), str(cfg)], cwd=home, env=env, pids=pids)
    wait_for("kafka", lambda: port_open(9092), timeout=120)
    topics = home / "bin" / "windows" / "kafka-topics.bat"
    for topic in ("loan-events", "fine-events", "notification-events", "dead-letter-events"):
        subprocess.run(["cmd", "/c", str(topics), "--bootstrap-server", "localhost:9092", "--create", "--if-not-exists",
                        "--topic", topic, "--partitions", "1", "--replication-factor", "1"],
                       cwd=str(home), capture_output=True, text=True)


def keycloak_home() -> Path:
    explicit = os.environ.get("LIBRARY_KEYCLOAK_HOME")
    if explicit and Path(explicit).exists():
        return Path(explicit)
    if TOOLS:
        candidate = TOOLS / "extracted" / "keycloak" / "keycloak-26.4.0"
        if candidate.exists():
            return candidate
    raise FileNotFoundError("Set LIBRARY_KEYCLOAK_HOME or LIBRARY_TOOLS_DIR with extracted Keycloak")


def start_keycloak(pids: dict[str, int]) -> None:
    if http_ok("http://localhost:8090/realms/library"):
        print("keycloak realm already available on 8090")
        return
    home = keycloak_home()
    import_dir = home / "data" / "import"
    import_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "infra" / "keycloak" / "library-realm.json", import_dir / "library-realm.json")
    env = {
        "KC_BOOTSTRAP_ADMIN_USERNAME": "admin",
        "KC_BOOTSTRAP_ADMIN_PASSWORD": "library-keycloak-dev",
    }
    spawn("keycloak", ["cmd", "/c", str(home / "bin" / "kc.bat"), "start-dev", "--import-realm", "--http-port", "8090"],
          cwd=home, env=env, pids=pids)
    wait_for("keycloak realm", lambda: http_ok("http://localhost:8090/realms/library"), timeout=120)


def service_env() -> dict[str, str]:
    tracing = "1.0" if port_open(4318) else "0.0"
    env = {
        "OIDC_ISSUER_URI": "http://localhost:8090/realms/library",
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "",
        "KAFKA_BOOTSTRAP_SERVERS": "localhost:9092",
        "OTEL_TRACING_SAMPLE_RATE": tracing,
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://localhost:4318/v1/traces",
        "INTERNAL_API_TOKEN": "library-internal-dev-token",
        "MONGO_URI": "mongodb://localhost:27017",
        "MONGO_DATABASE": "library_notifications",
        "DOCUMENT_STORE_MODE": os.environ.get("DOCUMENT_STORE_MODE", "mongo"),
        "MONGO_NOTIFICATIONS_DB": "library_notifications",
        "MONGO_AUDIT_DB": "library_audit",
        "NOTIFICATION_EMAIL_ENABLED": "false",
        "OUTBOX_PUBLISHER_ENABLED": "true",
        "KAFKA_LISTENER_AUTO_STARTUP": "true",
        "STRANGLER_CATALOG_MODE": os.environ.get("STRANGLER_CATALOG_MODE", "modern"),
        "STRANGLER_CIRCULATION_MODE": os.environ.get("STRANGLER_CIRCULATION_MODE", "modern"),
        "STRANGLER_FINES_MODE": os.environ.get("STRANGLER_FINES_MODE", "modern"),
        "GATEWAY_RATE_LIMIT_RPM": os.environ.get("GATEWAY_RATE_LIMIT_RPM", "6000"),
        "GATEWAY_RATE_LIMIT_BURST": os.environ.get("GATEWAY_RATE_LIMIT_BURST", "600"),
    }
    for key, value in os.environ.items():
        if key.startswith("CLOUDANT_"):
            env[key] = value
    return env


SERVICE_ENV_OVERRIDES: dict[str, dict[str, str]] = {
    "catalog-service": {"CATALOG_SERVICE_PORT": "8081", "CATALOG_DB_URL": "jdbc:postgresql://localhost:5432/catalog_db"},
    "circulation-service": {"CIRCULATION_SERVICE_PORT": "8082", "CIRCULATION_DB_URL": "jdbc:postgresql://localhost:5432/circulation_db",
                            "CATALOG_SERVICE_URL": "http://localhost:8081"},
    "fines-service": {"FINES_SERVICE_PORT": "8083", "FINES_DB_URL": "jdbc:postgresql://localhost:5432/fines_db"},
    "notification-service": {"NOTIFICATION_SERVICE_PORT": "8084"},
    "api-gateway": {"API_GATEWAY_PORT": "8080", "CATALOG_SERVICE_URL": "http://localhost:8081",
                    "CIRCULATION_SERVICE_URL": "http://localhost:8082", "FINES_SERVICE_URL": "http://localhost:8083",
                    "NOTIFICATION_SERVICE_URL": "http://localhost:8084", "AI_SERVICE_URL": "http://localhost:8085",
                    "LEGACY_BASE_URL": "http://localhost:8088"},
    "legacy-monolith": {"LEGACY_MONOLITH_PORT": "8088", "LEGACY_DB_URL": "jdbc:postgresql://localhost:5432/legacy_db"},
}


def start_ollama(pids: dict[str, int]) -> None:
    if port_open(11434):
        print("ollama already listening on 11434")
        return
    ollama = tool_path("OLLAMA_BIN", ["extracted/ollama/ollama.exe", "ollama/ollama"], "ollama")
    models = RUNTIME / "ollama-models"
    models.mkdir(parents=True, exist_ok=True)
    env = {"OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_MODELS": str(models)}
    spawn("ollama", [str(ollama), "serve"], cwd=ROOT, env=env, pids=pids, log_name="ollama")
    wait_for("ollama", lambda: port_open(11434), timeout=30)


def ai_service_env() -> dict[str, str]:
    provider = os.environ.get("AI_PROVIDER", "ollama")
    env = {
        "AI_PROVIDER": provider,
        "OLLAMA_BASE_URL": os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        "OLLAMA_MODEL": os.environ.get("OLLAMA_MODEL", "granite3.2:2b"),
        "WATSONX_URL": os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com"),
        "WATSONX_APIKEY": os.environ.get("WATSONX_APIKEY", ""),
        "WATSONX_PROJECT_ID": os.environ.get("WATSONX_PROJECT_ID", ""),
        "WATSONX_MODEL_ID": os.environ.get("WATSONX_MODEL_ID", "ibm/granite-3-3-8b-instruct"),
        "VECTOR_STORE": "faiss-local",
        "AI_DB_URL": os.environ.get("AI_DB_URL", "postgresql://postgres@localhost:5432/ai_db"),
        "AI_EVAL_RESULTS_PATH": str(ROOT / "docs" / "ai-evaluation" / "results.json"),
        "AI_REBUILD_INDEX": os.environ.get("AI_REBUILD_INDEX", "false"),
        "OIDC_ISSUER_URI": "http://localhost:8090/realms/library",
    }
    if port_open(4318):
        env["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"] = "http://localhost:4318/v1/traces"
    return env


def start_services(pids: dict[str, int], only: list[str] | None = None) -> None:
    python_service = ROOT / ".venv" / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
    for name, meta in SERVICES.items():
        if only and name not in only:
            continue
        if port_open(meta["port"]):
            print(f"{name} already listening on {meta['port']}")
            continue
        if meta.get("type") == "python":
            provider = os.environ.get("AI_PROVIDER", "ollama")
            if provider == "ollama":
                start_ollama(pids)
            env = ai_service_env()
            spawn(name, [str(python_service), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8085"],
                  cwd=ROOT / "services" / "ai-modernization-service", env=env, pids=pids)
            wait_for(f"{name} health", lambda port=meta["port"], path=meta["health"]: http_ok(f"http://localhost:{port}{path}", 1.0), timeout=120)
            print(f"{name} healthy on {meta['port']}")
            continue
        jar = ROOT / meta["jar"]
        if not jar.exists():
            raise FileNotFoundError(f"{jar} missing; build with: mvn -f services/pom.xml package -DskipTests")
        env = {**service_env(), **SERVICE_ENV_OVERRIDES[name]}
        spawn(name, ["java", "-jar", str(jar)], cwd=ROOT, env=env, pids=pids)
        wait_for(f"{name} health", lambda port=meta["port"], path=meta["health"]: http_ok(f"http://localhost:{port}{path}", 1.0), timeout=120)
        print(f"{name} healthy on {meta['port']}")


def stop_names(names: list[str], pids: dict[str, int]) -> None:
    for name in names:
        pid = pids.pop(name, None)
        if pid:
            kill_pid(int(pid))
            print(f"stopped {name} pid={pid}")
    save_pids(pids)


def start_observability(pids: dict[str, int]) -> None:
    (RUNTIME / "otel").mkdir(parents=True, exist_ok=True)
    (RUNTIME / "prometheus").mkdir(parents=True, exist_ok=True)
    for sub in ("grafana", "grafana-plugins"):
        (RUNTIME / sub).mkdir(parents=True, exist_ok=True)
    (LOGS / "grafana").mkdir(parents=True, exist_ok=True)
    if not port_open(4318):
        collector = tool_path("OTELCOL_BIN", ["extracted/otelcol/otelcol-contrib.exe", "otelcol-contrib/otelcol-contrib.exe"], "otelcol-contrib")
        spawn("otel-collector", [str(collector), "--config", str(ROOT / "platform" / "observability" / "otel-collector.yaml")],
              cwd=ROOT, pids=pids, log_name="otel-collector")
        wait_for("otel collector", lambda: port_open(4318) and port_open(8889), timeout=30)
    if not port_open(9090):
        prometheus = tool_path("PROMETHEUS_BIN", ["extracted/prometheus/prometheus-3.17.0.windows-amd64/prometheus.exe", "prometheus/prometheus"], "prometheus")
        spawn("prometheus", [str(prometheus), "--config.file=platform/observability/prometheus.yml",
                             "--storage.tsdb.path=runtime/prometheus", "--web.listen-address=127.0.0.1:9090",
                             "--web.enable-lifecycle"], cwd=ROOT, pids=pids, log_name="prometheus")
        wait_for("prometheus", lambda: http_ok("http://localhost:9090/-/healthy"), timeout=30)
    if not port_open(3000):
        grafana = tool_path("GRAFANA_BIN", ["extracted/grafana/grafana-12.3.0/bin/grafana.exe", "grafana/bin/grafana"], "grafana")
        grafana_home = grafana.parent.parent
        env = {
            "GF_SECURITY_ADMIN_USER": "admin",
            "GF_SECURITY_ADMIN_PASSWORD": "library-grafana-dev",
            "GF_SERVER_HTTP_ADDR": "127.0.0.1",
            "GF_SERVER_HTTP_PORT": "3000",
            "GF_PATHS_DATA": str(RUNTIME / "grafana"),
            "GF_PATHS_LOGS": str(LOGS / "grafana"),
            "GF_PATHS_PLUGINS": str(RUNTIME / "grafana-plugins"),
            "GF_PATHS_PROVISIONING": str(ROOT / "platform" / "observability" / "grafana" / "provisioning"),
        }
        spawn("grafana", [str(grafana), "server", "--homepath", str(grafana_home)], cwd=ROOT / "platform" / "observability" / "grafana",
              env=env, pids=pids, log_name="grafana")
        wait_for("grafana", lambda: http_ok("http://localhost:3000/api/health"), timeout=60)


def cmd_start_infra(pids: dict[str, int]) -> None:
    start_postgres(pids)
    start_mongo(pids)
    start_kafka(pids)
    start_keycloak(pids)


def cmd_status(pids: dict[str, int]) -> None:
    checks = [
        ("postgres", 5432, None), ("mongo", 27017, None), ("kafka", 9092, None),
        ("keycloak", 8090, "http://localhost:8090/realms/library"),
        ("otel-collector", 4318, None), ("prometheus", 9090, "http://localhost:9090/-/healthy"),
        ("grafana", 3000, "http://localhost:3000/api/health"),
        ("ollama", 11434, None),
    ]
    for name, port, url in checks:
        ok = port_open(port) and (url is None or http_ok(url))
        print(f"{name:18s} port={port:<5d} {'UP' if ok else 'DOWN'}")
    for name, meta in SERVICES.items():
        ok = http_ok(f"http://localhost:{meta['port']}{meta['health']}", 1.0)
        print(f"{name:18s} port={meta['port']:<5d} {'UP' if ok else 'DOWN'}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["start-infra", "start-observability", "start-services", "start-all",
                                            "stop-services", "stop-observability", "stop-infra",
                                            "status", "restart-service"])
    parser.add_argument("service", nargs="?")
    args = parser.parse_args()
    pids = load_pids()
    if args.command == "start-infra":
        cmd_start_infra(pids)
    elif args.command == "start-observability":
        start_observability(pids)
    elif args.command == "start-services":
        start_services(pids)
    elif args.command == "start-all":
        cmd_start_infra(pids)
        start_observability(pids)
        start_services(pids)
    elif args.command == "status":
        cmd_status(pids)
    elif args.command == "stop-services":
        stop_names(list(SERVICES.keys()) + ["ollama"], pids)
    elif args.command == "stop-observability":
        stop_names(["grafana", "prometheus", "otel-collector"], pids)
    elif args.command == "stop-infra":
        stop_names(["keycloak", "kafka", "mongo"], pids)
    elif args.command == "restart-service":
        if not args.service or args.service not in SERVICES:
            parser.error("restart-service requires one of: " + ", ".join(SERVICES))
        stop_names([args.service], pids)
        time.sleep(2)
        start_services(pids, only=[args.service])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
