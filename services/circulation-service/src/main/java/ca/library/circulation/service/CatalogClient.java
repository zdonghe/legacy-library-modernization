package ca.library.circulation.service;

import ca.library.circulation.web.DomainException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

/**
 * Synchronous internal client for catalog-service copy lookup/reservation.
 * catalog-service owns book metadata and copy availability; circulation asks it
 * to reserve/release copies and compensates on local transaction rollback.
 */
@Component
public class CatalogClient {
    private static final Logger log = LoggerFactory.getLogger(CatalogClient.class);
    private final RestClient restClient;
    private final ObjectMapper objectMapper;

    public CatalogClient(RestClient.Builder builder, ObjectMapper objectMapper,
                         @Value("${services.catalog.url:http://localhost:8081}") String baseUrl,
                         @Value("${internal.api-token}") String internalToken) {
        this.restClient = builder.baseUrl(baseUrl).defaultHeader("X-Internal-Token", internalToken).build();
        this.objectMapper = objectMapper;
    }

    public CatalogBook getBook(Integer bookId) {
        return execute(() -> restClient.get().uri("/internal/catalog/books/{id}", bookId).retrieve().body(CatalogBook.class), bookId);
    }

    public CatalogBook reserve(Integer bookId) {
        return execute(() -> restClient.post().uri("/internal/catalog/books/{id}/reserve", bookId)
                .contentType(MediaType.APPLICATION_JSON).retrieve().body(CatalogBook.class), bookId);
    }

    public CatalogBook release(Integer bookId) {
        return execute(() -> restClient.post().uri("/internal/catalog/books/{id}/release", bookId)
                .contentType(MediaType.APPLICATION_JSON).retrieve().body(CatalogBook.class), bookId);
    }

    private CatalogBook execute(java.util.function.Supplier<CatalogBook> call, Integer bookId) {
        try {
            CatalogBook result = call.get();
            if (result == null) {
                throw new DomainException(503, "CATALOG_UNAVAILABLE", "Catalog returned an empty response for book " + bookId);
            }
            return result;
        } catch (DomainException e) {
            throw e;
        } catch (RestClientResponseException e) {
            int status = e.getStatusCode().value();
            String code = parseCode(e.getResponseBodyAsString());
            if (status == 404) {
                throw new DomainException(404, "BOOK_NOT_FOUND", "Book " + bookId + " does not exist");
            }
            if (status == 409) {
                throw new DomainException(409, code == null ? "BOOK_UNAVAILABLE" : code,
                        "Book " + bookId + " is not available");
            }
            log.warn("Catalog internal call failed with status {} for book {}", status, bookId);
            throw new DomainException(503, "CATALOG_UNAVAILABLE", "Catalog service is unavailable");
        } catch (ResourceAccessException e) {
            log.warn("Catalog internal call I/O failure for book {}: {}", bookId, e.getMessage());
            throw new DomainException(503, "CATALOG_UNAVAILABLE", "Catalog service is unavailable");
        }
    }

    private String parseCode(String body) {
        if (body == null || body.isBlank()) {
            return null;
        }
        try {
            JsonNode node = objectMapper.readTree(body);
            if (node.hasNonNull("code")) {
                return node.get("code").asText();
            }
            if (node.hasNonNull("error")) {
                return node.get("error").asText();
            }
        } catch (Exception ignored) {
            return null;
        }
        return null;
    }

    public record CatalogBook(Integer id, String title, Integer copiesTotal, Integer copiesAvailable) {
    }
}
