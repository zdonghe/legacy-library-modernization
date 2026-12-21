package ca.library.catalog.api;

import java.util.List;

public record PagedBooksResponse(
        List<BookResponse> items,
        int page,
        int size,
        long totalItems,
        int totalPages) {
}
