package ca.library.catalog.web;

import ca.library.catalog.api.BookAvailabilityResponse;
import ca.library.catalog.api.BookResponse;
import ca.library.catalog.api.PagedBooksResponse;
import ca.library.catalog.service.BookService;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/catalog")
@Validated
public class CatalogController {
    private final BookService bookService;

    public CatalogController(BookService bookService) {
        this.bookService = bookService;
    }

    @GetMapping("/books")
    public PagedBooksResponse search(
            @RequestParam(defaultValue = "") String q,
            @RequestParam(defaultValue = "all") String field,
            @RequestParam(defaultValue = "0") @Min(0) int page,
            @RequestParam(defaultValue = "10") @Min(1) @Max(50) int size) {
        return bookService.search(q, field, page, size);
    }

    @GetMapping("/books/{bookId}")
    public BookResponse getBook(@PathVariable Integer bookId) {
        return bookService.getBook(bookId);
    }

    @GetMapping("/books/{bookId}/availability")
    public BookAvailabilityResponse availability(@PathVariable Integer bookId) {
        return bookService.availability(bookId);
    }
}
