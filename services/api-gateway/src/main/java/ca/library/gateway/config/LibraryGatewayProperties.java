package ca.library.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.LinkedHashMap;
import java.util.Map;

@ConfigurationProperties(prefix = "library.gateway")
public class LibraryGatewayProperties {
    public enum Mode { LEGACY, MODERN, PARALLEL, CANARY }

    private String legacyBaseUrl = "http://localhost:8088";
    private Map<String, String> services = new LinkedHashMap<>();
    private Map<String, RouteConfig> routes = new LinkedHashMap<>();
    private RateLimit rateLimit = new RateLimit();
    private Parallel parallel = new Parallel();

    public String getLegacyBaseUrl() { return legacyBaseUrl; }
    public void setLegacyBaseUrl(String legacyBaseUrl) { this.legacyBaseUrl = legacyBaseUrl; }
    public Map<String, String> getServices() { return services; }
    public void setServices(Map<String, String> services) { this.services = services; }
    public Map<String, RouteConfig> getRoutes() { return routes; }
    public void setRoutes(Map<String, RouteConfig> routes) { this.routes = routes; }
    public RateLimit getRateLimit() { return rateLimit; }
    public void setRateLimit(RateLimit rateLimit) { this.rateLimit = rateLimit; }
    public Parallel getParallel() { return parallel; }
    public void setParallel(Parallel parallel) { this.parallel = parallel; }

    public RouteConfig route(String domain) {
        return routes.getOrDefault(domain, new RouteConfig());
    }

    public String serviceUrl(String domain) {
        String url = services.get(domain);
        if (url == null || url.isBlank()) {
            throw new IllegalStateException("No downstream service URL configured for domain " + domain);
        }
        return url.endsWith("/") ? url.substring(0, url.length() - 1) : url;
    }

    public String legacyUrl() {
        return legacyBaseUrl.endsWith("/") ? legacyBaseUrl.substring(0, legacyBaseUrl.length() - 1) : legacyBaseUrl;
    }

    public static class RouteConfig {
        private Mode mode = Mode.MODERN;
        private int modernPercent = 100;

        public Mode getMode() { return mode; }
        public void setMode(Mode mode) { this.mode = mode; }
        public int getModernPercent() { return modernPercent; }
        public void setModernPercent(int modernPercent) { this.modernPercent = modernPercent; }
    }

    public static class RateLimit {
        private int requestsPerMinute = 6000;
        private int burstCapacity = 600;

        public int getRequestsPerMinute() { return requestsPerMinute; }
        public void setRequestsPerMinute(int requestsPerMinute) { this.requestsPerMinute = requestsPerMinute; }
        public int getBurstCapacity() { return burstCapacity; }
        public void setBurstCapacity(int burstCapacity) { this.burstCapacity = burstCapacity; }
    }

    public static class Parallel {
        private int maxRecords = 500;

        public int getMaxRecords() { return maxRecords; }
        public void setMaxRecords(int maxRecords) { this.maxRecords = maxRecords; }
    }
}
