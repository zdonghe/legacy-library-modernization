#!/usr/bin/env bash
# Validates Helm charts locally: dependency build (file:// library chart), lint, template render.
set -euo pipefail
cd "$(dirname "$0")/../.."
HELM_BIN="${HELM_BIN:-helm}"
OUT_DIR="${1:-runtime/helm-rendered}"
mkdir -p "$OUT_DIR"
for chart in catalog-service circulation-service fines-service notification-service api-gateway ai-modernization-service frontend; do
  "$HELM_BIN" dependency build "platform/helm/$chart" >/dev/null
  "$HELM_BIN" lint "platform/helm/$chart" --strict
done
"$HELM_BIN" dependency build platform/helm/library-platform >/dev/null
"$HELM_BIN" lint platform/helm/library-platform --strict
"$HELM_BIN" template library-platform platform/helm/library-platform -n library-modernization > "$OUT_DIR/umbrella-default.yaml"
"$HELM_BIN" template library-platform platform/helm/library-platform -n library-modernization -f platform/helm/library-platform/values-openshift.yaml > "$OUT_DIR/umbrella-openshift.yaml"
echo "Helm validation passed. Rendered manifests: $OUT_DIR/umbrella-default.yaml, $OUT_DIR/umbrella-openshift.yaml"
