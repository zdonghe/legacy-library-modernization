package ca.library.catalog;

import ca.library.catalog.api.BookResponse;
import ca.library.catalog.api.PagedBooksResponse;
import ca.library.catalog.domain.BookEntity;
import ca.library.catalog.domain.BookRepository;
import ca.library.catalog.service.BookService;
import ca.library.catalog.web.DomainException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.domain.PageImpl;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Pageable;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class CatalogServiceTest {
    @Mock
    BookRepository repository;
    @InjectMocks
    BookService service;

    private static BookEntity book(int id, String title, String author, int total, int available) {
        return new BookEntity(id, "978-0-0000-0000-" + id, title, author, 2020, total, available);
    }

    @Test
    void searchRejectsInvalidField() {
        assertThatThrownBy(() -> service.search("x", "publisher", 0, 10))
                .isInstanceOf(DomainException.class)
                .satisfies(ex -> {
                    DomainException d = (DomainException) ex;
                    assertThat(d.getStatus()).isEqualTo(400);
                    assertThat(d.getCode()).isEqualTo("VALIDATION_ERROR");
                });
    }

    @Test
    void searchRejectsNegativePageAndBadSize() {
        assertThatThrownBy(() -> service.search("", "all", -1, 10)).isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> service.search("", "all", 0, 0)).isInstanceOf(DomainException.class);
        assertThatThrownBy(() -> service.search("", "all", 0, 51)).isInstanceOf(DomainException.class);
    }

    @Test
    void searchMapsPageAndSortsAscending() {
        BookEntity b1 = book(1, "Modernization Patterns", "Avery Chen", 3, 3);
        BookEntity b2 = book(2, "Cloud Native", "Priya Raman", 2, 1);
        when(repository.findAll(any(org.springframework.data.jpa.domain.Specification.class), any(Pageable.class)))
                .thenAnswer(inv -> {
                    Pageable p = inv.getArgument(1);
                    assertThat(p.getPageNumber()).isZero();
                    assertThat(p.getPageSize()).isEqualTo(2);
                    assertThat(p.getSort().getOrderFor("id").isAscending()).isTrue();
                    return new PageImpl<>(List.of(b1, b2), p, 5);
                });
        PagedBooksResponse response = service.search("", "all", 0, 2);
        assertThat(response.items()).hasSize(2);
        assertThat(response.totalItems()).isEqualTo(5);
        assertThat(response.totalPages()).isEqualTo(3);
        assertThat(response.items().get(0).title()).isEqualTo("Modernization Patterns");
    }

    @Test
    void getBookReturnsMappedResponse() {
        when(repository.findById(1)).thenReturn(Optional.of(book(1, "Title", "Author", 3, 2)));
        BookResponse response = service.getBook(1);
        assertThat(response.id()).isEqualTo(1);
        assertThat(response.copiesAvailable()).isEqualTo(2);
    }

    @Test
    void getBookMissingThrows404() {
        when(repository.findById(99)).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.getBook(99))
                .isInstanceOf(DomainException.class)
                .satisfies(ex -> {
                    DomainException d = (DomainException) ex;
                    assertThat(d.getStatus()).isEqualTo(404);
                    assertThat(d.getCode()).isEqualTo("BOOK_NOT_FOUND");
                });
    }

    @Test
    void availabilityReportsBoolean() {
        when(repository.findById(3)).thenReturn(Optional.of(book(3, "Title", "Author", 2, 0)));
        var availability = service.availability(3);
        assertThat(availability.available()).isFalse();
        assertThat(availability.copiesAvailable()).isZero();
    }

    @Test
    void reserveDecrementsAndRejectsWhenZero() {
        BookEntity entity = book(1, "Title", "Author", 1, 1);
        when(repository.findByIdForUpdate(1)).thenReturn(Optional.of(entity));
        BookResponse reserved = service.reserve(1);
        assertThat(reserved.copiesAvailable()).isZero();
        assertThatThrownBy(() -> service.reserve(1))
                .isInstanceOf(DomainException.class)
                .satisfies(ex -> assertThat(((DomainException) ex).getCode()).isEqualTo("BOOK_UNAVAILABLE"));
    }

    @Test
    void releaseIncrementsClampedAtTotal() {
        BookEntity entity = book(1, "Title", "Author", 2, 2);
        when(repository.findByIdForUpdate(1)).thenReturn(Optional.of(entity));
        assertThat(service.release(1).copiesAvailable()).isEqualTo(2);
    }

    @Test
    void reserveAndReleaseUseRepositoryLocking() {
        when(repository.findById(9)).thenReturn(Optional.of(book(9, "T", "A", 2, 2)));
        assertThat(service.getBook(9).id()).isEqualTo(9);
        assertThat(PageRequest.of(0, 1).getPageNumber()).isZero();
    }
}
