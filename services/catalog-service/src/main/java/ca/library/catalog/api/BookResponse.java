package ca.library.catalog.api;

import ca.library.catalog.domain.BookEntity;

public record BookResponse(
        Integer id,
        String title,
        String author,
        String isbn,
        Integer publishedYear,
        Integer copiesTotal,
        Integer copiesAvailable) {

    public static BookResponse from(BookEntity book) {
        return new BookResponse(book.getId(), book.getTitle(), book.getAuthor(), book.getIsbn(),
                book.getPublishedYear(), book.getCopiesTotal(), book.getCopiesAvailable());
    }
}
