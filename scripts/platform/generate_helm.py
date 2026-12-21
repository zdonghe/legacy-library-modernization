#!/usr/bin/env python3
"""Generates the reusable Helm library chart, per-component charts and umbrella chart
under platform/helm/. Run this script after editing template/values definitions.
"""
from __future__ import annotations

from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]
HELM = ROOT / "platform" / "helm"

LIBRARY_CHART = """apiVersion: v2
name: library-chart
description: Reusable Deployment/Service/ConfigMap/HPA/PDB/NetworkPolicy/Route templates
type: library
version: 0.1.0
appVersion: "1.0.0"
"""

LIBRARY_TEMPLATES = r'''{{- define "library-chart.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "library-chart.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- include "library-chart.name" . -}}
{{- end -}}
{{- end -}}

{{- define "library-chart.labels" -}}
app.kubernetes.io/name: {{ include "library-chart.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: library-modernization
{{- end -}}

{{- define "library-chart.selectorLabels" -}}
app.kubernetes.io/name: {{ include "library-chart.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "library-chart.image" -}}
{{- $repo := .Values.image.repository -}}
{{- if and .Values.global .Values.global.imageRegistry -}}
{{- if not (hasPrefix .Values.global.imageRegistry $repo) -}}
{{- $repo = printf "%s/%s" .Values.global.imageRegistry $repo -}}
{{- end -}}
{{- end -}}
{{- printf "%s:%s" $repo (.Values.image.tag | default .Chart.AppVersion) -}}
{{- end -}}

{{- define "library-chart.configmap" -}}
{{- if .Values.config }}
apiVersion: v1
kind: ConfigMap
metadata:
  name: {{ include "library-chart.fullname" . }}-config
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
data:
{{- range $key, $value := .Values.config }}
  {{ $key }}: {{ $value | quote }}
{{- end }}
{{- end }}
{{- end -}}

{{- define "library-chart.deployment" -}}
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  {{- if not .Values.autoscaling.enabled }}
  replicas: {{ .Values.replicaCount | default 1 }}
  {{- end }}
  revisionHistoryLimit: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  selector:
    matchLabels:
      {{- include "library-chart.selectorLabels" . | nindent 6 }}
  template:
    metadata:
      labels:
        {{- include "library-chart.selectorLabels" . | nindent 8 }}
    spec:
      securityContext:
        runAsNonRoot: true
        runAsUser: 10001
        runAsGroup: 10001
        fsGroup: 10001
        seccompProfile:
          type: RuntimeDefault
      containers:
        - name: {{ include "library-chart.name" . }}
          image: {{ include "library-chart.image" . }}
          imagePullPolicy: {{ .Values.image.pullPolicy | default "IfNotPresent" }}
          ports:
            - name: http
              containerPort: {{ .Values.service.targetPort | default .Values.service.port }}
              protocol: TCP
          {{- if or .Values.config .Values.secretName }}
          envFrom:
            {{- if .Values.config }}
            - configMapRef:
                name: {{ include "library-chart.fullname" . }}-config
            {{- end }}
            {{- if .Values.secretName }}
            - secretRef:
                name: {{ .Values.secretName }}
                optional: true
            {{- end }}
          {{- end }}
          {{- if .Values.env }}
          env:
            {{- toYaml .Values.env | nindent 12 }}
          {{- end }}
          livenessProbe:
            httpGet:
              path: {{ .Values.probes.livenessPath | default "/actuator/health/liveness" }}
              port: http
            initialDelaySeconds: {{ .Values.probes.initialDelaySeconds | default 30 }}
            periodSeconds: 15
            timeoutSeconds: 3
            failureThreshold: 3
          readinessProbe:
            httpGet:
              path: {{ .Values.probes.readinessPath | default "/actuator/health/readiness" }}
              port: http
            initialDelaySeconds: {{ .Values.probes.initialDelaySeconds | default 20 }}
            periodSeconds: 10
            timeoutSeconds: 3
            failureThreshold: 6
          startupProbe:
            httpGet:
              path: {{ .Values.probes.startupPath | default "/actuator/health" }}
              port: http
            periodSeconds: 5
            failureThreshold: 36
          resources:
            {{- toYaml .Values.resources | nindent 12 }}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: {{ .Values.securityContext.readOnlyRootFilesystem | default true }}
            capabilities:
              drop: ["ALL"]
          volumeMounts:
            - name: tmp
              mountPath: /tmp
            {{- with .Values.extraVolumeMounts }}
            {{- toYaml . | nindent 12 }}
            {{- end }}
      volumes:
        - name: tmp
          emptyDir: {}
        {{- with .Values.extraVolumes }}
        {{- toYaml . | nindent 8 }}
        {{- end }}
{{- end -}}

{{- define "library-chart.service" -}}
apiVersion: v1
kind: Service
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  type: ClusterIP
  selector:
    {{- include "library-chart.selectorLabels" . | nindent 4 }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: http
      protocol: TCP
{{- end -}}

{{- define "library-chart.hpa" -}}
{{- if .Values.autoscaling.enabled }}
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: {{ include "library-chart.fullname" . }}
  minReplicas: {{ .Values.autoscaling.minReplicas | default 2 }}
  maxReplicas: {{ .Values.autoscaling.maxReplicas | default 6 }}
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: {{ .Values.autoscaling.targetCPUUtilizationPercentage | default 70 }}
{{- end }}
{{- end -}}

{{- define "library-chart.pdb" -}}
{{- if .Values.podDisruptionBudget.enabled }}
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  minAvailable: {{ .Values.podDisruptionBudget.minAvailable | default 1 }}
  selector:
    matchLabels:
      {{- include "library-chart.selectorLabels" . | nindent 6 }}
{{- end }}
{{- end -}}

{{- define "library-chart.networkpolicy" -}}
{{- if .Values.networkPolicy.enabled }}
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  podSelector:
    matchLabels:
      {{- include "library-chart.selectorLabels" . | nindent 6 }}
  policyTypes: ["Ingress", "Egress"]
  ingress:
    - from:
        - podSelector: {}
        - namespaceSelector:
            matchLabels:
              network.openshift.io/policy-group: ingress
      ports:
        - protocol: TCP
          port: {{ .Values.service.targetPort | default .Values.service.port }}
  egress:
    - to:
        - podSelector: {}
        - namespaceSelector: {}
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
        - protocol: TCP
          port: 5432
        - protocol: TCP
          port: 27017
        - protocol: TCP
          port: 9092
        - protocol: TCP
          port: 8090
        - protocol: TCP
          port: 4318
        - protocol: TCP
          port: 11434
{{- end }}
{{- end -}}

{{- define "library-chart.route" -}}
{{- if .Values.route.enabled }}
apiVersion: route.openshift.io/v1
kind: Route
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  {{- if .Values.route.host }}
  host: {{ .Values.route.host }}
  {{- end }}
  to:
    kind: Service
    name: {{ include "library-chart.fullname" . }}
  port:
    targetPort: http
  tls:
    termination: edge
    insecureEdgeTerminationPolicy: Redirect
  wildcardPolicy: None
{{- end }}
{{- end -}}

{{- define "library-chart.ingress" -}}
{{- if .Values.ingress.enabled }}
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {{ include "library-chart.fullname" . }}
  labels:
    {{- include "library-chart.labels" . | nindent 4 }}
spec:
  ingressClassName: {{ .Values.ingress.className | default "nginx" }}
  {{- if .Values.ingress.tls }}
  tls:
    {{- toYaml .Values.ingress.tls | nindent 4 }}
  {{- end }}
  rules:
    - host: {{ .Values.ingress.host | quote }}
      http:
        paths:
          - path: {{ .Values.ingress.path | default "/" }}
            pathType: Prefix
            backend:
              service:
                name: {{ include "library-chart.fullname" . }}
                port:
                  name: http
{{- end }}
{{- end -}}

{{- define "library-chart.render" -}}
{{ include "library-chart.configmap" . }}
---
{{ include "library-chart.deployment" . }}
---
{{ include "library-chart.service" . }}
---
{{ include "library-chart.hpa" . }}
---
{{ include "library-chart.pdb" . }}
---
{{ include "library-chart.networkpolicy" . }}
---
{{ include "library-chart.route" . }}
---
{{ include "library-chart.ingress" . }}
{{- end -}}
'''

COMPONENTS = {
    "catalog-service": {
        "description": "Catalog service (Spring Boot 4.2.1, Java 21, PostgreSQL catalog_db)",
        "port": 8081,
        "config": {"CATALOG_DB_URL": "jdbc:postgresql://postgres:5432/catalog_db", "OIDC_ISSUER_URI": "http://localhost:8090/realms/library"},
        "resources": {"requests": {"cpu": "150m", "memory": "384Mi"}, "limits": {"cpu": "750m", "memory": "768Mi"}},
        "route": False,
    },
    "circulation-service": {
        "description": "Circulation service (Spring Boot, loans/idempotency/outbox, PostgreSQL circulation_db)",
        "port": 8082,
        "config": {"CIRCULATION_DB_URL": "jdbc:postgresql://postgres:5432/circulation_db", "CATALOG_SERVICE_URL": "http://catalog-service:8081", "OIDC_ISSUER_URI": "http://localhost:8090/realms/library", "KAFKA_BOOTSTRAP_SERVERS": "redpanda:29092", "OUTBOX_PUBLISHER_ENABLED": "true"},
        "resources": {"requests": {"cpu": "200m", "memory": "448Mi"}, "limits": {"cpu": "1000m", "memory": "896Mi"}},
        "route": False,
    },
    "fines-service": {
        "description": "Fines service (COBOL-equivalent fine rules, reconciliation, fines_db)",
        "port": 8083,
        "config": {"FINES_DB_URL": "jdbc:postgresql://postgres:5432/fines_db", "OIDC_ISSUER_URI": "http://localhost:8090/realms/library", "KAFKA_BOOTSTRAP_SERVERS": "redpanda:29092", "OUTBOX_PUBLISHER_ENABLED": "true", "KAFKA_LISTENER_AUTO_STARTUP": "true"},
        "resources": {"requests": {"cpu": "200m", "memory": "448Mi"}, "limits": {"cpu": "1000m", "memory": "896Mi"}},
        "route": False,
    },
    "notification-service": {
        "description": "Notification service (Kafka consumers, Cloudant/Mongo document repository)",
        "port": 8084,
        "config": {"OIDC_ISSUER_URI": "http://localhost:8090/realms/library", "KAFKA_BOOTSTRAP_SERVERS": "redpanda:29092", "DOCUMENT_STORE_MODE": "cloudant", "CLOUDANT_URL": "https://placeholder.cloudantnosqldb.appdomain.cloud", "CLOUDANT_AUDIT_DB": "library_audit", "CLOUDANT_NOTIFICATIONS_DB": "library_notifications", "KAFKA_LISTENER_AUTO_STARTUP": "true"},
        "resources": {"requests": {"cpu": "150m", "memory": "384Mi"}, "limits": {"cpu": "750m", "memory": "768Mi"}},
        "route": False,
    },
    "api-gateway": {
        "description": "API gateway (Spring Cloud Gateway, JWT/RBAC, rate limit, strangler)",
        "port": 8080,
        "config": {"OIDC_ISSUER_URI": "http://localhost:8090/realms/library", "CATALOG_SERVICE_URL": "http://catalog-service:8081", "CIRCULATION_SERVICE_URL": "http://circulation-service:8082", "FINES_SERVICE_URL": "http://fines-service:8083", "NOTIFICATION_SERVICE_URL": "http://notification-service:8084", "AI_SERVICE_URL": "http://ai-modernization-service:8085", "LEGACY_BASE_URL": "http://legacy-monolith:8088", "STRANGLER_CATALOG_MODE": "modern", "STRANGLER_CIRCULATION_MODE": "modern", "STRANGLER_FINES_MODE": "modern", "GATEWAY_RATE_LIMIT_RPM": "6000", "GATEWAY_RATE_LIMIT_BURST": "600"},
        "resources": {"requests": {"cpu": "200m", "memory": "384Mi"}, "limits": {"cpu": "1000m", "memory": "768Mi"}},
        "route": True,
    },
    "ai-modernization-service": {
        "description": "AI modernization assistant (FastAPI, RAG, citations, human review)",
        "port": 8085,
        "config": {"AI_PROVIDER": "ollama", "OLLAMA_BASE_URL": "http://ollama:11434", "OLLAMA_MODEL": "granite3.2:2b", "VECTOR_STORE": "faiss-local", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://otel-collector:4318/v1/traces"},
        "resources": {"requests": {"cpu": "250m", "memory": "512Mi"}, "limits": {"cpu": "1500m", "memory": "2Gi"}},
        "probes": {"livenessPath": "/api/v1/ai/health", "readinessPath": "/api/v1/ai/health", "startupPath": "/api/v1/ai/health", "initialDelaySeconds": 10},
        "route": False,
    },
    "frontend": {
        "description": "React/TypeScript frontend served by unprivileged Nginx",
        "port": 8080,
        "config": {},
        "resources": {"requests": {"cpu": "50m", "memory": "64Mi"}, "limits": {"cpu": "250m", "memory": "192Mi"}},
        "route": True,
        "probes": {"livenessPath": "/healthz", "readinessPath": "/healthz", "startupPath": "/healthz", "initialDelaySeconds": 5},
        "readOnlyRootFilesystem": False,
    },
}


def dump_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, width=120), encoding="utf-8", newline="\n")


def main() -> int:
    lib = HELM / "library-chart"
    dump_yaml(lib / "Chart.yaml", yaml.safe_load(LIBRARY_CHART))
    (lib / "templates").mkdir(parents=True, exist_ok=True)
    (lib / "templates" / "_library.tpl").write_text(LIBRARY_TEMPLATES, encoding="utf-8", newline="\n")
    (lib / "values.yaml").write_text("{}\n", encoding="utf-8", newline="\n")

    for name, spec in COMPONENTS.items():
        chart_dir = HELM / name
        chart = {
            "apiVersion": "v2",
            "name": name,
            "description": spec["description"],
            "type": "application",
            "version": "0.1.0",
            "appVersion": "1.0.0",
            "dependencies": [{"name": "library-chart", "version": "0.1.0", "repository": "file://../library-chart"}],
        }
        dump_yaml(chart_dir / "Chart.yaml", chart)
        values = {
            "nameOverride": name,
            "replicaCount": 2 if name in {"api-gateway", "catalog-service"} else 1,
            "image": {"repository": f"ghcr.io/your-github-user/library-modernization/{name}", "tag": "1.0.0", "pullPolicy": "IfNotPresent"},
            "service": {"port": spec["port"], "targetPort": spec["port"]},
            "config": spec["config"],
            "secretName": "library-secrets",
            "env": [],
            "resources": spec["resources"],
            "autoscaling": {"enabled": name in {"api-gateway", "catalog-service"}, "minReplicas": 2, "maxReplicas": 6, "targetCPUUtilizationPercentage": 70},
            "podDisruptionBudget": {"enabled": name in {"api-gateway", "catalog-service", "circulation-service"}, "minAvailable": 1},
            "networkPolicy": {"enabled": True},
            "securityContext": {"readOnlyRootFilesystem": spec.get("readOnlyRootFilesystem", True)},
            "probes": spec.get("probes", {"livenessPath": "/actuator/health/liveness", "readinessPath": "/actuator/health/readiness", "startupPath": "/actuator/health", "initialDelaySeconds": 30}),
            "route": {"enabled": spec["route"], "host": ""},
            "ingress": {"enabled": False, "className": "nginx", "host": "library.example.test", "path": "/", "tls": []},
            "extraVolumes": [],
            "extraVolumeMounts": [],
        }
        dump_yaml(chart_dir / "values.yaml", values)
        (chart_dir / "templates").mkdir(parents=True, exist_ok=True)
        (chart_dir / "templates" / "all.yaml").write_text('{{- include "library-chart.render" . -}}\n', encoding="utf-8", newline="\n")

    umbrella = HELM / "library-platform"
    deps = [
        {"name": name, "version": "0.1.0", "repository": f"file://../{name}", "condition": f"{name}.enabled"}
        for name in COMPONENTS
    ]
    dump_yaml(umbrella / "Chart.yaml", {
        "apiVersion": "v2",
        "name": "library-platform",
        "description": "Umbrella chart for the fictional Library Modernization Program (gateway, services, AI, frontend)",
        "type": "application",
        "version": "1.0.0",
        "appVersion": "1.0.0",
        "dependencies": deps,
    })
    umbrella_values: dict = {"global": {"imageRegistry": ""}}
    for name, spec in COMPONENTS.items():
        values = yaml.safe_load((HELM / name / "values.yaml").read_text(encoding="utf-8"))
        values["enabled"] = True
        if name == "frontend":
            values["route"] = {"enabled": True, "host": ""}
        if name in {"api-gateway", "catalog-service"}:
            values["image"]["tag"] = "1.0.0"
        umbrella_values[name] = values
    dump_yaml(umbrella / "values.yaml", umbrella_values)
    dump_yaml(umbrella / "values-openshift.yaml", {
        "global": {"imageRegistry": "ca-tor.icr.io/library-modernization"},
        "api-gateway": {"route": {"enabled": True, "host": ""}},
        "frontend": {"route": {"enabled": True, "host": ""}},
    })
    (umbrella / "templates").mkdir(parents=True, exist_ok=True)
    (umbrella / "templates" / "NOTES.txt").write_text(
        "Library Modernization platform deployed.\n"
        "Gateway route: oc get route api-gateway -n {{ .Release.Namespace }} -o jsonpath='{.spec.host}'\n"
        "Frontend route: oc get route frontend -n {{ .Release.Namespace }} -o jsonpath='{.spec.host}'\n"
        "Create secret 'library-secrets' before rollout with: INTERNAL_API_TOKEN, CLOUDANT_BEARER_TOKEN,\n"
        "AI_DB_URL, WATSONX_APIKEY, WATSONX_PROJECT_ID, POSTGRES_USER, POSTGRES_PASSWORD.\n"
        "Secrets are referenced via secretRef (optional) and are never placed in ConfigMaps.\n",
        encoding="utf-8", newline="\n",
    )
    print("generated Helm charts:", ", ".join(COMPONENTS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
