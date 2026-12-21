package ca.library.gateway;

import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicReference;

final class StubDownstream {
    static final String CATALOG_BODY = "{\"items\":[],\"page\":0,\"size\":10,\"totalItems\":0,\"totalPages\":0}";
    static final String CHECKOUT_BODY = "{\"id\":1122,\"memberId\":1,\"bookId\":1,\"bookTitle\":\"Book 1\",\"checkedOutAt\":\"2020-03-15\",\"dueAt\":\"2020-03-29\",\"returnedAt\":null,\"renewalCount\":0,\"status\":\"ACTIVE\"}";

    final HttpServer server;
    final int port;
    final List<Recorded> requests = new CopyOnWriteArrayList<>();
    final AtomicReference<String> legacyCatalogBody = new AtomicReference<>(CATALOG_BODY);
    final AtomicReference<Integer> legacyCatalogStatus = new AtomicReference<>(200);

    StubDownstream() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            String path = exchange.getRequestURI().getPath();
            String query = exchange.getRequestURI().getRawQuery();
            String correlation = exchange.getRequestHeaders().getFirst("X-Correlation-Id");
            String authorization = exchange.getRequestHeaders().getFirst("Authorization");
            byte[] requestBody = exchange.getRequestBody().readAllBytes();
            requests.add(new Recorded(exchange.getRequestMethod(), path, query, correlation, authorization,
                    new String(requestBody, StandardCharsets.UTF_8)));
            int status = 200;
            String response = "{}";
            if (path.startsWith("/legacy/api/catalog/books")) {
                status = legacyCatalogStatus.get();
                response = legacyCatalogBody.get();
            } else if (path.startsWith("/api/v1/catalog/books")) {
                response = CATALOG_BODY;
            } else if (path.contains("/circulation/loans/checkout")) {
                status = 201;
                response = CHECKOUT_BODY;
            } else if (path.contains("/fines/me")) {
                response = "{\"items\":[],\"page\":0,\"size\":10,\"totalItems\":0,\"totalPages\":0}";
            } else if (path.startsWith("/api/v1/ai/")) {
                response = "{\"status\":\"ok\"}";
            } else if (path.contains("/circulation/me/loans")) {
                response = "{\"items\":[],\"page\":0,\"size\":10,\"totalItems\":0,\"totalPages\":0}";
            }
            byte[] bytes = response.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.setExecutor(Executors.newCachedThreadPool());
        server.start();
        port = server.getAddress().getPort();
    }

    String url() {
        return "http://127.0.0.1:" + port;
    }

    void reset() {
        requests.clear();
        legacyCatalogBody.set(CATALOG_BODY);
        legacyCatalogStatus.set(200);
    }

    record Recorded(String method, String path, String query, String correlationId, String authorization, String body) {
    }
}
