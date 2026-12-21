package ca.library.catalog.service;

import ca.library.catalog.api.BookAvailabilityResponse;
import ca.library.catalog.api.BookResponse;
import ca.library.catalog.api.PagedBooksResponse;
import ca.library.catalog.domain.BookEntity;
import ca.library.catalog.domain.BookRepository;
import ca.library.catalog.web.DomainException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Locale;
import java.util.Set;

@Service
public class BookService {
    private static final Set<String> FIELDS = Set.of("all", "title", "author", "isbn");
    private final BookRepository repository;

    public BookService(BookRepository repository) {
        this.repository = repository;
    }

    @Transactional(readOnly = true)
    public PagedBooksResponse search(String q, String field, int page, int size) {
        String query = q == null ? "" : q.trim();
        String searchField = field == null || field.isBlank() ? "all" : field.trim();
        if (!FIELDS.contains(searchField)) {
            throw new DomainException(400, "VALIDATION_ERROR", "field must be one of all,title,author,isbn");
        }
        if (page < 0) {
            throw new DomainException(400, "VALIDATION_ERROR", "page must be >= 0");
        }
        if (size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "size must be between 1 and 50");
        }
        PageRequest pageable = PageRequest.of(page, size, Sort.by(Sort.Direction.ASC, "id"));
        Page<BookEntity> result = repository.findAll(specification(query, searchField), pageable);
        return new PagedBooksResponse(
                result.getContent().stream().map(BookResponse::from).toList(),
                page,
                size,
                result.getTotalElements(),
                result.getTotalPages());
    }

    private Specification<BookEntity> specification(String q, String field) {
        return (root, query, cb) -> {
            if (q.isEmpty()) {
                return cb.conjunction();
            }
            String needle = "%" + q.toLowerCase(Locale.ROOT) + "%";
            return switch (field) {
                case "title" -> cb.like(cb.lower(root.get("title")), needle);
                case "author" -> cb.like(cb.lower(root.get("author")), needle);
                case "isbn" -> cb.like(cb.lower(root.get("isbn")), needle);
                default -> cb.or(
                        cb.like(cb.lower(root.get("title")), needle),
                        cb.like(cb.lower(root.get("author")), needle),
                        cb.like(cb.lower(root.get("isbn")), needle));
            };
        };
    }

    @Transactional(readOnly = true)
    public BookResponse getBook(Integer bookId) {
        return repository.findById(bookId)
                .map(BookResponse::from)
                .orElseThrow(() -> new DomainException(404, "BOOK_NOT_FOUND", "Book " + bookId + " does not exist"));
    }

    @Transactional(readOnly = true)
    public BookAvailabilityResponse availability(Integer bookId) {
        BookEntity book = repository.findById(bookId)
                .orElseThrow(() -> new DomainException(404, "BOOK_NOT_FOUND", "Book " + bookId + " does not exist"));
        return new BookAvailabilityResponse(book.getId(), book.getCopiesAvailable(), book.getCopiesAvailable() > 0);
    }

    @Transactional
    public BookResponse reserve(Integer bookId) {
        BookEntity book = lockBook(bookId);
        if (book.getCopiesAvailable() <= 0) {
            throw new DomainException(409, "BOOK_UNAVAILABLE", "No copy of book " + bookId + " is available");
        }
        book.setCopiesAvailable(book.getCopiesAvailable() - 1);
        return BookResponse.from(book);
    }

    @Transactional
    public BookResponse release(Integer bookId) {
        BookEntity book = lockBook(bookId);
        int next = Math.min(book.getCopiesTotal(), book.getCopiesAvailable() + 1);
        book.setCopiesAvailable(next);
        return BookResponse.from(book);
    }

    private BookEntity lockBook(Integer bookId) {
        return repository.findByIdForUpdate(bookId)
                .orElseThrow(() -> new DomainException(404, "BOOK_NOT_FOUND", "Book " + bookId + " does not exist"));
    }
}
