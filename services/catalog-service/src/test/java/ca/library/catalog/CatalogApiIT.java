package ca.library.catalog;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.jdbc.Sql;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.hasSize;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(classes = CatalogServiceApplication.class)
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Import(TestJwtConfig.class)
@Sql(scripts = "/sql/catalog-test-data.sql", executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD)
class CatalogApiIT {
    @Autowired
    MockMvc mvc;

    private static org.springframework.test.web.servlet.request.RequestPostProcessor member() {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_MEMBER"));
    }

    private static org.springframework.test.web.servlet.request.RequestPostProcessor librarian() {
        return jwt().authorities(new SimpleGrantedAuthority("ROLE_LIBRARIAN"));
    }

    @Test
    void searchByTitleReturnsFilteredBooks() throws Exception {
        mvc.perform(get("/api/v1/catalog/books").param("q", "Modernization").param("field", "title").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(header().exists("X-Correlation-Id"))
                .andExpect(jsonPath("$.items", hasSize(1)))
                .andExpect(jsonPath("$.items[0].id").value(1))
                .andExpect(jsonPath("$.totalItems").value(1))
                .andExpect(jsonPath("$.totalPages").value(1));
    }

    @Test
    void searchAllPaginatesSortedById() throws Exception {
        mvc.perform(get("/api/v1/catalog/books").param("page", "1").param("size", "2").with(member()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.items[0].id").value(3))
                .andExpect(jsonPath("$.totalItems").value(5))
                .andExpect(jsonPath("$.totalPages").value(3));
    }

    @Test
    void searchAuthorIsCaseInsensitive() throws Exception {
        mvc.perform(get("/api/v1/catalog/books").param("q", "avery chen").param("field", "author").with(member()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items", hasSize(2)))
                .andExpect(jsonPath("$.items[0].id").value(1))
                .andExpect(jsonPath("$.items[1].id").value(4));
    }

    @Test
    void invalidFieldReturnsProblemDetails() throws Exception {
        mvc.perform(get("/api/v1/catalog/books").param("field", "publisher").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"))
                .andExpect(jsonPath("$.status").value(400))
                .andExpect(jsonPath("$.instance").value("/api/v1/catalog/books"));
    }

    @Test
    void invalidSizeReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/catalog/books").param("size", "0").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void getBookAndAvailability() throws Exception {
        mvc.perform(get("/api/v1/catalog/books/2").with(librarian()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.title").value("Cloud Native Archival Practices"))
                .andExpect(jsonPath("$.copiesAvailable").value(1));
        mvc.perform(get("/api/v1/catalog/books/5/availability").with(member()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.available").value(false))
                .andExpect(jsonPath("$.copiesAvailable").value(0));
    }

    @Test
    void missingBookReturns404() throws Exception {
        mvc.perform(get("/api/v1/catalog/books/999").with(librarian()))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("BOOK_NOT_FOUND"));
    }

    @Test
    void nonNumericBookIdReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/catalog/books/abc").with(librarian()))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_ERROR"));
    }

    @Test
    void unauthenticatedRequestReturns401Problem() throws Exception {
        mvc.perform(get("/api/v1/catalog/books"))
                .andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
    }

    @Test
    void internalReserveAndReleaseAdjustAvailability() throws Exception {
        mvc.perform(post("/internal/catalog/books/1/reserve").header("X-Internal-Token", "library-internal-dev-token"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.copiesAvailable").value(2));
        mvc.perform(get("/api/v1/catalog/books/1").with(librarian()))
                .andExpect(jsonPath("$.copiesAvailable").value(2));
        mvc.perform(post("/internal/catalog/books/1/release").header("X-Internal-Token", "library-internal-dev-token"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.copiesAvailable").value(3));
    }

    @Test
    void internalEndpointRejectsBadToken() throws Exception {
        mvc.perform(post("/internal/catalog/books/1/reserve").header("X-Internal-Token", "wrong"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void internalReserveUnavailableReturns409() throws Exception {
        mvc.perform(post("/internal/catalog/books/5/reserve").header("X-Internal-Token", "library-internal-dev-token"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("BOOK_UNAVAILABLE"));
    }
}
