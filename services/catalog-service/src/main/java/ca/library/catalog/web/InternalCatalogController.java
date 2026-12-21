package ca.library.catalog.web;

import ca.library.catalog.api.BookResponse;
import ca.library.catalog.service.BookService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Internal service-to-service endpoints used by circulation-service to read,
 * reserve and release copies atomically. Protected by a shared internal token
 * (configured via INTERNAL_API_TOKEN) and restricted to cluster-internal
 * traffic by NetworkPolicy in Kubernetes. Not routed through the public gateway.
 */
@RestController
@RequestMapping("/internal/catalog")
public class InternalCatalogController {
    private final BookService bookService;
    private final String internalToken;

    public InternalCatalogController(BookService bookService,
                                     @Value("${internal.api-token}") String internalToken) {
        this.bookService = bookService;
        this.internalToken = internalToken;
    }

    @GetMapping("/books/{bookId}")
    public BookResponse getBook(@PathVariable Integer bookId,
                                @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        requireToken(token);
        return bookService.getBook(bookId);
    }

    @PostMapping("/books/{bookId}/reserve")
    public BookResponse reserve(@PathVariable Integer bookId,
                                @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        requireToken(token);
        return bookService.reserve(bookId);
    }

    @PostMapping("/books/{bookId}/release")
    public BookResponse release(@PathVariable Integer bookId,
                                @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        requireToken(token);
        return bookService.release(bookId);
    }

    private void requireToken(String token) {
        if (token == null || !internalToken.equals(token)) {
            throw new DomainException(403, "FORBIDDEN", "Invalid internal service token");
        }
    }
}
