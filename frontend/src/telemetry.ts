import { trace, type Tracer } from '@opentelemetry/api';

let tracer: Tracer | null = null;

/**
 * Browser tracing is opt-in via VITE_OTEL_ENABLED=true. Traces are exported
 * over OTLP/HTTP to the local OpenTelemetry Collector, which forwards them to
 * Prometheus/Grafana (or is swapped for IBM Instana in cloud deployments).
 */
export async function initTelemetry(): Promise<void> {
  if (tracer || import.meta.env.VITE_OTEL_ENABLED !== 'true') {
    return;
  }
  try {
    const [{ WebTracerProvider, BatchSpanProcessor }, { OTLPTraceExporter }, { resourceFromAttributes }, { ATTR_SERVICE_NAME }] =
      await Promise.all([
        import('@opentelemetry/sdk-trace-web'),
        import('@opentelemetry/exporter-trace-otlp-http'),
        import('@opentelemetry/resources'),
        import('@opentelemetry/semantic-conventions'),
      ]);
    const endpoint = import.meta.env.VITE_OTEL_EXPORTER_OTLP_ENDPOINT || 'http://localhost:4318/v1/traces';
    const exporter = new OTLPTraceExporter({ url: endpoint });
    const provider = new WebTracerProvider({
      resource: resourceFromAttributes({ [ATTR_SERVICE_NAME]: 'library-frontend' }),
      spanProcessors: [new BatchSpanProcessor(exporter)],
    });
    provider.register();
    tracer = trace.getTracer('library-frontend');
  } catch (error) {
    console.warn('OpenTelemetry browser instrumentation not initialized', error);
  }
}

export function getTracer(): Tracer | null {
  return tracer;
}

export function injectTraceparent(headers: Record<string, string>): void {
  const spanContext = trace.getActiveSpan()?.spanContext();
  if (spanContext) {
    headers.traceparent = `00-${spanContext.traceId}-${spanContext.spanId}-01`;
  }
}
