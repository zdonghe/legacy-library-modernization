package ca.library.legacy;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

import javax.servlet.http.HttpServlet;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.sql.Connection;
import java.sql.Date;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Legacy "controller" containing routing, request parsing, validation, SQL,
 * business rules, transaction management, and response serialization in one
 * 600+ line class.
 *
 * Deliberate tech debt (see docs/assessment/tech-debt.md):
 *  - SQL is embedded directly in the servlet/controller.
 *  - Validation is duplicated across checkout, return, renew and fine import.
 *  - Error responses use a bespoke {"error","message"} shape instead of RFC 7807.
 *  - Transactions use raw JDBC with manual commit/rollback and no service layer.
 *  - No automated tests live in this module; golden scenarios exercise it over HTTP.
 */
public class LegacyApiServlet extends HttpServlet {
    // TODO: move SQL and transaction logic into a service layer.
    // FIXME: duplicate validation across checkout, return, renew and fine import.
    private static final long serialVersionUID = 1L;
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final DateTimeFormatter BASIC_DATE = DateTimeFormatter.BASIC_ISO_DATE;
    private static final Set<String> SEARCH_FIELDS = new HashSet<>(Arrays.asList("all", "title", "author", "isbn"));
    private static final int LOAN_PERIOD_DAYS = 14;
    private static final int MAX_ACTIVE_LOANS = 5;
    private static final int FINE_CENTS_PER_DAY = 50;
    private static final int FINE_CAP_CENTS = 2000;

    private static final class DomainException extends Exception {
        private static final long serialVersionUID = 1L;
        final int status;
        final String code;

        DomainException(int status, String code, String message) {
            super(message);
            this.status = status;
            this.code = code;
        }
    }

    @Override
    protected void doGet(HttpServletRequest req, HttpServletResponse resp) throws IOException {
        String path = req.getPathInfo() == null ? "/" : req.getPathInfo();
        try {
            if (path.equals("/catalog/books")) {
                searchBooks(req, resp);
            } else if (path.startsWith("/catalog/books/")) {
                getBook(path, resp);
            } else if (path.startsWith("/circulation/members/") && path.endsWith("/loans")) {
                memberLoans(path, req, resp);
            } else if (path.startsWith("/circulation/members/")) {
                getMember(path, resp);
            } else if (path.equals("/circulation/loans/overdue")) {
                overdueLoans(req, resp);
            } else if (path.startsWith("/circulation/loans/")) {
                getLoan(path, resp);
            } else if (path.equals("/fines")) {
                listFines(req, resp);
            } else {
                sendError(resp, 404, "NOT_FOUND", "No legacy route for GET " + path);
            }
        } catch (DomainException e) {
            sendError(resp, e.status, e.code, e.getMessage());
        } catch (Exception e) {
            sendError(resp, 500, "INTERNAL_ERROR", "Legacy monolith error: " + e.getClass().getSimpleName());
        }
    }

    @Override
    protected void doPost(HttpServletRequest req, HttpServletResponse resp) throws IOException {
        String path = req.getPathInfo() == null ? "/" : req.getPathInfo();
        try {
            if (path.equals("/circulation/loans/checkout")) {
                checkout(req, resp);
            } else if (path.startsWith("/circulation/loans/") && path.endsWith("/return")) {
                returnLoan(path, req, resp);
            } else if (path.startsWith("/circulation/loans/") && path.endsWith("/renew")) {
                renewLoan(path, req, resp);
            } else if (path.equals("/fines/import")) {
                importFines(req, resp);
            } else {
                sendError(resp, 404, "NOT_FOUND", "No legacy route for POST " + path);
            }
        } catch (DomainException e) {
            sendError(resp, e.status, e.code, e.getMessage());
        } catch (Exception e) {
            sendError(resp, 500, "INTERNAL_ERROR", "Legacy monolith error: " + e.getClass().getSimpleName());
        }
    }

    // ---------------------------------------------------------------------
    // Catalog
    // ---------------------------------------------------------------------

    private void searchBooks(HttpServletRequest req, HttpServletResponse resp) throws Exception {
        String q = req.getParameter("q") == null ? "" : req.getParameter("q").trim();
        String field = req.getParameter("field") == null ? "all" : req.getParameter("field").trim();
        int page = parseIntParam(req.getParameter("page"), 0, "page");
        int size = parseIntParam(req.getParameter("size"), 10, "size");
        if (!SEARCH_FIELDS.contains(field)) {
            throw new DomainException(400, "VALIDATION_ERROR", "field must be one of all,title,author,isbn");
        }
        if (page < 0) {
            throw new DomainException(400, "VALIDATION_ERROR", "page must be >= 0");
        }
        if (size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "size must be between 1 and 50");
        }
        String like = "%" + q + "%";
        String where;
        List<Object> params = new ArrayList<>();
        if (q.isEmpty()) {
            where = "";
        } else if (field.equals("title")) {
            where = " WHERE title ILIKE ?";
            params.add(like);
        } else if (field.equals("author")) {
            where = " WHERE author ILIKE ?";
            params.add(like);
        } else if (field.equals("isbn")) {
            where = " WHERE isbn ILIKE ?";
            params.add(like);
        } else {
            where = " WHERE (title ILIKE ? OR author ILIKE ? OR isbn ILIKE ?)";
            params.add(like);
            params.add(like);
            params.add(like);
        }
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            int total;
            try (PreparedStatement countStmt = connection.prepareStatement("SELECT COUNT(*) FROM books" + where)) {
                bind(countStmt, params);
                try (ResultSet rs = countStmt.executeQuery()) {
                    rs.next();
                    total = rs.getInt(1);
                }
            }
            List<Map<String, Object>> items = new ArrayList<>();
            String sql = "SELECT book_id, isbn, title, author, published_year, copies_total, copies_available FROM books"
                    + where + " ORDER BY book_id ASC LIMIT ? OFFSET ?";
            try (PreparedStatement stmt = connection.prepareStatement(sql)) {
                int idx = bind(stmt, params);
                stmt.setInt(idx++, size);
                stmt.setInt(idx, page * size);
                try (ResultSet rs = stmt.executeQuery()) {
                    while (rs.next()) {
                        items.add(bookMap(rs));
                    }
                }
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("items", items);
            body.put("page", page);
            body.put("size", size);
            body.put("totalItems", total);
            body.put("totalPages", total == 0 ? 0 : (total + size - 1) / size);
            sendJson(resp, 200, body);
        }
    }

    private void getBook(String path, HttpServletResponse resp) throws Exception {
        int id = parseId(path.substring("/catalog/books/".length()));
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection();
             PreparedStatement stmt = connection.prepareStatement(
                     "SELECT book_id, isbn, title, author, published_year, copies_total, copies_available FROM books WHERE book_id = ?")) {
            stmt.setInt(1, id);
            try (ResultSet rs = stmt.executeQuery()) {
                if (!rs.next()) {
                    throw new DomainException(404, "BOOK_NOT_FOUND", "Book " + id + " does not exist");
                }
                sendJson(resp, 200, bookMap(rs));
            }
        }
    }

    // ---------------------------------------------------------------------
    // Members and loans
    // ---------------------------------------------------------------------

    private void getMember(String path, HttpServletResponse resp) throws Exception {
        int id = parseId(path.substring("/circulation/members/".length()));
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            Map<String, Object> member = loadMember(connection, id);
            if (member == null) {
                throw new DomainException(404, "MEMBER_NOT_FOUND", "Member " + id + " does not exist");
            }
            sendJson(resp, 200, member);
        }
    }

    private void memberLoans(String path, HttpServletRequest req, HttpServletResponse resp) throws Exception {
        String tail = path.substring("/circulation/members/".length());
        if (!tail.endsWith("/loans")) {
            throw new DomainException(404, "NOT_FOUND", "Unknown member route");
        }
        int id = parseId(tail.substring(0, tail.length() - "/loans".length()));
        int page = parseIntParam(req.getParameter("page"), 0, "page");
        int size = parseIntParam(req.getParameter("size"), 10, "size");
        if (page < 0 || size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "Invalid pagination");
        }
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            if (loadMember(connection, id) == null) {
                throw new DomainException(404, "MEMBER_NOT_FOUND", "Member " + id + " does not exist");
            }
            int total;
            try (PreparedStatement count = connection.prepareStatement(
                    "SELECT COUNT(*) FROM loans WHERE member_id = ? AND status = 'ACTIVE'")) {
                count.setInt(1, id);
                try (ResultSet rs = count.executeQuery()) {
                    rs.next();
                    total = rs.getInt(1);
                }
            }
            List<Map<String, Object>> items = new ArrayList<>();
            String sql = "SELECT l.loan_id, l.member_id, l.book_id, b.title, l.checked_out_at, l.due_at, l.returned_at, l.renewal_count, l.status "
                    + "FROM loans l JOIN books b ON b.book_id = l.book_id "
                    + "WHERE l.member_id = ? AND l.status = 'ACTIVE' ORDER BY l.loan_id ASC LIMIT ? OFFSET ?";
            try (PreparedStatement stmt = connection.prepareStatement(sql)) {
                stmt.setInt(1, id);
                stmt.setInt(2, size);
                stmt.setInt(3, page * size);
                try (ResultSet rs = stmt.executeQuery()) {
                    while (rs.next()) {
                        items.add(loanMap(rs));
                    }
                }
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("items", items);
            body.put("page", page);
            body.put("size", size);
            body.put("totalItems", total);
            body.put("totalPages", total == 0 ? 0 : (total + size - 1) / size);
            sendJson(resp, 200, body);
        }
    }

    private void overdueLoans(HttpServletRequest req, HttpServletResponse resp) throws Exception {
        LocalDate asOf = parseRequiredDate(req.getParameter("asOf"), "asOf");
        String sql = "SELECT loan_id, member_id, book_id, due_at FROM loans WHERE status = 'ACTIVE' AND due_at < ? ORDER BY due_at ASC, loan_id ASC";
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection();
             PreparedStatement stmt = connection.prepareStatement(sql)) {
            stmt.setDate(1, Date.valueOf(asOf));
            List<Map<String, Object>> items = new ArrayList<>();
            try (ResultSet rs = stmt.executeQuery()) {
                while (rs.next()) {
                    long days = ChronoUnit.DAYS.between(rs.getDate("due_at").toLocalDate(), asOf);
                    int cents = (int) Math.min(days * FINE_CENTS_PER_DAY, FINE_CAP_CENTS);
                    Map<String, Object> item = new LinkedHashMap<>();
                    item.put("loanId", rs.getInt("loan_id"));
                    item.put("memberId", rs.getInt("member_id"));
                    item.put("bookId", rs.getInt("book_id"));
                    item.put("dueAt", rs.getDate("due_at").toLocalDate().toString());
                    item.put("daysOverdue", (int) days);
                    item.put("fineCents", cents);
                    items.add(item);
                }
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("asOf", asOf.toString());
            body.put("items", items);
            sendJson(resp, 200, body);
        }
    }

    private void getLoan(String path, HttpServletResponse resp) throws Exception {
        int id = parseId(path.substring("/circulation/loans/".length()));
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            Map<String, Object> loan = loadLoan(connection, id, false);
            if (loan == null) {
                throw new DomainException(404, "LOAN_NOT_FOUND", "Loan " + id + " does not exist");
            }
            sendJson(resp, 200, loan);
        }
    }

    private void checkout(HttpServletRequest req, HttpServletResponse resp) throws Exception {
        JsonNode body = readJson(req);
        int memberId = requiredInt(body, "memberId");
        int bookId = requiredInt(body, "bookId");
        LocalDate asOf = optionalAsOf(body);
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            connection.setAutoCommit(false);
            try {
                // Deliberately duplicated existence/limit/availability checks in controller.
                Map<String, Object> member = loadMember(connection, memberId);
                if (member == null) {
                    throw new DomainException(404, "MEMBER_NOT_FOUND", "Member " + memberId + " does not exist");
                }
                int copiesAvailable;
                String bookTitle;
                try (PreparedStatement stmt = connection.prepareStatement(
                        "SELECT copies_available, title FROM books WHERE book_id = ? FOR UPDATE")) {
                    stmt.setInt(1, bookId);
                    try (ResultSet rs = stmt.executeQuery()) {
                        if (!rs.next()) {
                            throw new DomainException(404, "BOOK_NOT_FOUND", "Book " + bookId + " does not exist");
                        }
                        copiesAvailable = rs.getInt("copies_available");
                        bookTitle = rs.getString("title");
                    }
                }
                int activeCount;
                try (PreparedStatement stmt = connection.prepareStatement(
                        "SELECT COUNT(*) FROM loans WHERE member_id = ? AND status = 'ACTIVE'")) {
                    stmt.setInt(1, memberId);
                    try (ResultSet rs = stmt.executeQuery()) {
                        rs.next();
                        activeCount = rs.getInt(1);
                    }
                }
                if (activeCount >= MAX_ACTIVE_LOANS) {
                    throw new DomainException(409, "LOAN_LIMIT_REACHED", "Member already has " + activeCount + " active loans");
                }
                try (PreparedStatement stmt = connection.prepareStatement(
                        "SELECT COUNT(*) FROM loans WHERE member_id = ? AND book_id = ? AND status = 'ACTIVE'")) {
                    stmt.setInt(1, memberId);
                    stmt.setInt(2, bookId);
                    try (ResultSet rs = stmt.executeQuery()) {
                        rs.next();
                        if (rs.getInt(1) > 0) {
                            throw new DomainException(409, "ALREADY_ACTIVE_LOAN", "Member already has an active loan for this book");
                        }
                    }
                }
                if (copiesAvailable <= 0) {
                    throw new DomainException(409, "BOOK_UNAVAILABLE", "No copy of book " + bookId + " is available");
                }
                int newLoanId;
                try (PreparedStatement stmt = connection.prepareStatement("SELECT COALESCE(MAX(loan_id), 1000) + 1 FROM loans");
                     ResultSet rs = stmt.executeQuery()) {
                    rs.next();
                    newLoanId = rs.getInt(1);
                }
                LocalDate due = asOf.plusDays(LOAN_PERIOD_DAYS);
                try (PreparedStatement stmt = connection.prepareStatement(
                        "INSERT INTO loans (loan_id, member_id, book_id, checked_out_at, due_at, returned_at, renewal_count, status) VALUES (?, ?, ?, ?, ?, NULL, 0, 'ACTIVE')")) {
                    stmt.setInt(1, newLoanId);
                    stmt.setInt(2, memberId);
                    stmt.setInt(3, bookId);
                    stmt.setDate(4, Date.valueOf(asOf));
                    stmt.setDate(5, Date.valueOf(due));
                    stmt.executeUpdate();
                }
                try (PreparedStatement stmt = connection.prepareStatement(
                        "UPDATE books SET copies_available = copies_available - 1 WHERE book_id = ?")) {
                    stmt.setInt(1, bookId);
                    stmt.executeUpdate();
                }
                connection.commit();
                NotificationDispatcher.INSTANCE.send("LOAN_CHECKED_OUT", "LOAN-" + newLoanId, memberId,
                        "Book '" + bookTitle + "' checked out to member " + memberId + "; due " + due);
                Map<String, Object> loan = new LinkedHashMap<>();
                loan.put("id", newLoanId);
                loan.put("memberId", memberId);
                loan.put("bookId", bookId);
                loan.put("bookTitle", bookTitle);
                loan.put("checkedOutAt", asOf.toString());
                loan.put("dueAt", due.toString());
                loan.put("returnedAt", null);
                loan.put("renewalCount", 0);
                loan.put("status", "ACTIVE");
                sendJson(resp, 201, loan);
            } catch (DomainException e) {
                connection.rollback();
                throw e;
            } catch (Exception e) {
                connection.rollback();
                throw e;
            } finally {
                connection.setAutoCommit(true);
            }
        }
    }

    private void returnLoan(String path, HttpServletRequest req, HttpServletResponse resp) throws Exception {
        String tail = path.substring("/circulation/loans/".length());
        int loanId = parseId(tail.substring(0, tail.length() - "/return".length()));
        JsonNode body = readJson(req);
        LocalDate asOf = optionalAsOf(body);
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            connection.setAutoCommit(false);
            try {
                LoanRow loan = lockLoan(connection, loanId);
                if (loan == null) {
                    throw new DomainException(404, "LOAN_NOT_FOUND", "Loan " + loanId + " does not exist");
                }
                if (!"ACTIVE".equals(loan.status)) {
                    throw new DomainException(409, "LOAN_NOT_ACTIVE", "Loan " + loanId + " is not active");
                }
                try (PreparedStatement stmt = connection.prepareStatement(
                        "UPDATE loans SET status = 'RETURNED', returned_at = ? WHERE loan_id = ?")) {
                    stmt.setDate(1, Date.valueOf(asOf));
                    stmt.setInt(2, loanId);
                    stmt.executeUpdate();
                }
                try (PreparedStatement stmt = connection.prepareStatement(
                        "UPDATE books SET copies_available = LEAST(copies_total, copies_available + 1) WHERE book_id = ?")) {
                    stmt.setInt(1, loan.bookId);
                    stmt.executeUpdate();
                }
                connection.commit();
                NotificationDispatcher.INSTANCE.send("LOAN_RETURNED", "LOAN-" + loanId, loan.memberId,
                        "Loan " + loanId + " returned on " + asOf);
                Map<String, Object> updated = loadLoan(connection, loanId, false);
                sendJson(resp, 200, updated);
            } catch (DomainException e) {
                connection.rollback();
                throw e;
            } catch (Exception e) {
                connection.rollback();
                throw e;
            } finally {
                connection.setAutoCommit(true);
            }
        }
    }

    private void renewLoan(String path, HttpServletRequest req, HttpServletResponse resp) throws Exception {
        String tail = path.substring("/circulation/loans/".length());
        int loanId = parseId(tail.substring(0, tail.length() - "/renew".length()));
        JsonNode body = readJson(req);
        LocalDate asOf = optionalAsOf(body);
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            connection.setAutoCommit(false);
            try {
                LoanRow loan = lockLoan(connection, loanId);
                if (loan == null) {
                    throw new DomainException(404, "LOAN_NOT_FOUND", "Loan " + loanId + " does not exist");
                }
                if (!"ACTIVE".equals(loan.status)) {
                    throw new DomainException(409, "LOAN_NOT_ACTIVE", "Loan " + loanId + " is not active");
                }
                if (loan.dueAt.isBefore(asOf)) {
                    throw new DomainException(409, "LOAN_OVERDUE", "Overdue loan " + loanId + " cannot be renewed");
                }
                if (loan.renewalCount >= 1) {
                    throw new DomainException(409, "RENEWAL_LIMIT_REACHED", "Loan " + loanId + " has already been renewed once");
                }
                LocalDate newDue = loan.dueAt.plusDays(LOAN_PERIOD_DAYS);
                try (PreparedStatement stmt = connection.prepareStatement(
                        "UPDATE loans SET due_at = ?, renewal_count = renewal_count + 1 WHERE loan_id = ?")) {
                    stmt.setDate(1, Date.valueOf(newDue));
                    stmt.setInt(2, loanId);
                    stmt.executeUpdate();
                }
                connection.commit();
                NotificationDispatcher.INSTANCE.send("LOAN_RENEWED", "LOAN-" + loanId, loan.memberId,
                        "Loan " + loanId + " renewed on " + asOf + "; new due date " + newDue);
                Map<String, Object> updated = loadLoan(connection, loanId, false);
                sendJson(resp, 200, updated);
            } catch (DomainException e) {
                connection.rollback();
                throw e;
            } catch (Exception e) {
                connection.rollback();
                throw e;
            } finally {
                connection.setAutoCommit(true);
            }
        }
    }

    // ---------------------------------------------------------------------
    // Fines
    // ---------------------------------------------------------------------

    private void importFines(HttpServletRequest req, HttpServletResponse resp) throws Exception {
        JsonNode body = readJson(req);
        JsonNode dataNode = body.get("finesData");
        if (dataNode == null || !dataNode.isTextual()) {
            throw new DomainException(400, "VALIDATION_ERROR", "finesData string is required");
        }
        List<Map<String, Object>> parsed = parseFineRecords(dataNode.asText());
        int imported = 0;
        int skipped = 0;
        List<Map<String, Object>> items = new ArrayList<>();
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            connection.setAutoCommit(false);
            try {
                for (Map<String, Object> fine : parsed) {
                    int loanId = (Integer) fine.get("loanId");
                    int memberId = (Integer) fine.get("memberId");
                    int bookId = (Integer) fine.get("bookId");
                    LocalDate asOf = (LocalDate) fine.get("asOfDate");
                    try (PreparedStatement ref = connection.prepareStatement(
                            "SELECT member_id, book_id FROM loans WHERE loan_id = ?")) {
                        ref.setInt(1, loanId);
                        try (ResultSet rs = ref.executeQuery()) {
                            if (!rs.next() || rs.getInt("member_id") != memberId || rs.getInt("book_id") != bookId) {
                                throw new DomainException(400, "VALIDATION_ERROR", "Fine record references unknown or mismatched loan/member/book");
                            }
                        }
                    }
                    boolean exists;
                    try (PreparedStatement stmt = connection.prepareStatement(
                            "SELECT 1 FROM fines WHERE loan_id = ? AND as_of_date = ?")) {
                        stmt.setInt(1, loanId);
                        stmt.setDate(2, Date.valueOf(asOf));
                        try (ResultSet rs = stmt.executeQuery()) {
                            exists = rs.next();
                        }
                    }
                    if (exists) {
                        skipped++;
                        continue;
                    }
                    try (PreparedStatement stmt = connection.prepareStatement(
                            "INSERT INTO fines (loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date) VALUES (?, ?, ?, ?, ?, ?)")) {
                        stmt.setInt(1, loanId);
                        stmt.setInt(2, memberId);
                        stmt.setInt(3, bookId);
                        stmt.setInt(4, (Integer) fine.get("daysOverdue"));
                        stmt.setInt(5, (Integer) fine.get("fineCents"));
                        stmt.setDate(6, Date.valueOf(asOf));
                        stmt.executeUpdate();
                    }
                    imported++;
                    items.add(fineResponse(fine));
                }
                connection.commit();
                NotificationDispatcher.INSTANCE.send("FINES_IMPORTED", "BATCH-IMPORT", null,
                        "Legacy fine import processed " + parsed.size() + " records; imported=" + imported + "; skipped=" + skipped);
            } catch (DomainException e) {
                connection.rollback();
                throw e;
            } catch (Exception e) {
                connection.rollback();
                throw e;
            } finally {
                connection.setAutoCommit(true);
            }
        }
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("imported", imported);
        response.put("skipped", skipped);
        response.put("items", items);
        sendJson(resp, 200, response);
    }

    private void listFines(HttpServletRequest req, HttpServletResponse resp) throws Exception {
        int page = parseIntParam(req.getParameter("page"), 0, "page");
        int size = parseIntParam(req.getParameter("size"), 10, "size");
        if (page < 0 || size < 1 || size > 50) {
            throw new DomainException(400, "VALIDATION_ERROR", "Invalid pagination");
        }
        String memberParam = req.getParameter("memberId");
        Integer memberId = null;
        if (memberParam != null && !memberParam.trim().isEmpty()) {
            try {
                memberId = Integer.parseInt(memberParam.trim());
            } catch (NumberFormatException e) {
                throw new DomainException(400, "VALIDATION_ERROR", "memberId must be an integer");
            }
        }
        String where = memberId == null ? "" : " WHERE member_id = ?";
        try (Connection connection = LegacyDatabase.INSTANCE.getConnection()) {
            int total;
            try (PreparedStatement stmt = connection.prepareStatement("SELECT COUNT(*) FROM fines" + where)) {
                if (memberId != null) {
                    stmt.setInt(1, memberId);
                }
                try (ResultSet rs = stmt.executeQuery()) {
                    rs.next();
                    total = rs.getInt(1);
                }
            }
            List<Map<String, Object>> items = new ArrayList<>();
            String sql = "SELECT loan_id, member_id, book_id, days_overdue, fine_cents, as_of_date FROM fines"
                    + where + " ORDER BY as_of_date ASC, loan_id ASC LIMIT ? OFFSET ?";
            try (PreparedStatement stmt = connection.prepareStatement(sql)) {
                int idx = 1;
                if (memberId != null) {
                    stmt.setInt(idx++, memberId);
                }
                stmt.setInt(idx++, size);
                stmt.setInt(idx, page * size);
                try (ResultSet rs = stmt.executeQuery()) {
                    while (rs.next()) {
                        Map<String, Object> item = new LinkedHashMap<>();
                        item.put("loanId", rs.getInt("loan_id"));
                        item.put("memberId", rs.getInt("member_id"));
                        item.put("bookId", rs.getInt("book_id"));
                        item.put("daysOverdue", rs.getInt("days_overdue"));
                        item.put("fineCents", rs.getInt("fine_cents"));
                        item.put("asOf", rs.getDate("as_of_date").toLocalDate().toString());
                        items.add(item);
                    }
                }
            }
            Map<String, Object> body = new LinkedHashMap<>();
            body.put("items", items);
            body.put("page", page);
            body.put("size", size);
            body.put("totalItems", total);
            body.put("totalPages", total == 0 ? 0 : (total + size - 1) / size);
            sendJson(resp, 200, body);
        }
    }

    private List<Map<String, Object>> parseFineRecords(String finesData) throws DomainException {
        String trimmed = finesData.replaceAll("(\\r?\\n)+$", "");
        if (trimmed.isEmpty()) {
            throw new DomainException(400, "VALIDATION_ERROR", "finesData must contain at least one fixed-width record");
        }
        String[] lines = trimmed.split("\\r?\\n", -1);
        List<Map<String, Object>> result = new ArrayList<>();
        for (int i = 0; i < lines.length; i++) {
            String line = lines[i];
            if (line.length() != 32 || line.charAt(0) != 'F') {
                throw new DomainException(400, "VALIDATION_ERROR", "Invalid fine record at line " + (i + 1) + " (expected 32 chars starting with F)");
            }
            try {
                int loanId = Integer.parseInt(line.substring(1, 6));
                int memberId = Integer.parseInt(line.substring(6, 11));
                int bookId = Integer.parseInt(line.substring(11, 16));
                int days = Integer.parseInt(line.substring(16, 19));
                int cents = Integer.parseInt(line.substring(19, 24));
                LocalDate asOf = LocalDate.parse(line.substring(24, 32), BASIC_DATE);
                if (days < 0 || cents < 0 || cents > FINE_CAP_CENTS) {
                    throw new DomainException(400, "VALIDATION_ERROR", "Invalid fine values at line " + (i + 1));
                }
                Map<String, Object> record = new LinkedHashMap<>();
                record.put("loanId", loanId);
                record.put("memberId", memberId);
                record.put("bookId", bookId);
                record.put("daysOverdue", days);
                record.put("fineCents", cents);
                record.put("asOfDate", asOf);
                result.add(record);
            } catch (NumberFormatException | DateTimeParseException e) {
                throw new DomainException(400, "VALIDATION_ERROR", "Malformed fixed-width fine record at line " + (i + 1));
            }
        }
        return result;
    }

    private Map<String, Object> fineResponse(Map<String, Object> parsed) {
        Map<String, Object> item = new LinkedHashMap<>();
        item.put("loanId", parsed.get("loanId"));
        item.put("memberId", parsed.get("memberId"));
        item.put("bookId", parsed.get("bookId"));
        item.put("daysOverdue", parsed.get("daysOverdue"));
        item.put("fineCents", parsed.get("fineCents"));
        item.put("asOf", ((LocalDate) parsed.get("asOfDate")).toString());
        return item;
    }

    // ---------------------------------------------------------------------
    // Shared JDBC helpers (deliberately duplicated logic lives here too)
    // ---------------------------------------------------------------------

    private static final class LoanRow {
        int loanId;
        int memberId;
        int bookId;
        LocalDate dueAt;
        int renewalCount;
        String status;
    }

    private LoanRow lockLoan(Connection connection, int loanId) throws SQLException {
        try (PreparedStatement stmt = connection.prepareStatement(
                "SELECT loan_id, member_id, book_id, due_at, renewal_count, status FROM loans WHERE loan_id = ? FOR UPDATE")) {
            stmt.setInt(1, loanId);
            try (ResultSet rs = stmt.executeQuery()) {
                if (!rs.next()) {
                    return null;
                }
                LoanRow row = new LoanRow();
                row.loanId = rs.getInt("loan_id");
                row.memberId = rs.getInt("member_id");
                row.bookId = rs.getInt("book_id");
                row.dueAt = rs.getDate("due_at").toLocalDate();
                row.renewalCount = rs.getInt("renewal_count");
                row.status = rs.getString("status");
                return row;
            }
        }
    }

    private Map<String, Object> loadMember(Connection connection, int memberId) throws SQLException {
        try (PreparedStatement stmt = connection.prepareStatement(
                "SELECT m.member_id, m.full_name, m.email, m.status, m.joined_on, "
                        + "(SELECT COUNT(*) FROM loans l WHERE l.member_id = m.member_id AND l.status = 'ACTIVE') AS active_count "
                        + "FROM members m WHERE m.member_id = ?")) {
            stmt.setInt(1, memberId);
            try (ResultSet rs = stmt.executeQuery()) {
                if (!rs.next()) {
                    return null;
                }
                int active = rs.getInt("active_count");
                Map<String, Object> map = new LinkedHashMap<>();
                map.put("id", rs.getInt("member_id"));
                map.put("name", rs.getString("full_name"));
                map.put("email", rs.getString("email"));
                map.put("status", rs.getString("status"));
                map.put("activeLoanCount", active);
                map.put("activeLoanLimit", MAX_ACTIVE_LOANS);
                map.put("canBorrow", active < MAX_ACTIVE_LOANS);
                return map;
            }
        }
    }

    private Map<String, Object> loadLoan(Connection connection, int loanId, boolean unused) throws SQLException {
        String sql = "SELECT l.loan_id, l.member_id, l.book_id, b.title, l.checked_out_at, l.due_at, l.returned_at, l.renewal_count, l.status "
                + "FROM loans l JOIN books b ON b.book_id = l.book_id WHERE l.loan_id = ?";
        try (PreparedStatement stmt = connection.prepareStatement(sql)) {
            stmt.setInt(1, loanId);
            try (ResultSet rs = stmt.executeQuery()) {
                return rs.next() ? loanMap(rs) : null;
            }
        }
    }

    private Map<String, Object> loanMap(ResultSet rs) throws SQLException {
        Map<String, Object> loan = new LinkedHashMap<>();
        loan.put("id", rs.getInt("loan_id"));
        loan.put("memberId", rs.getInt("member_id"));
        loan.put("bookId", rs.getInt("book_id"));
        loan.put("bookTitle", rs.getString("title"));
        loan.put("checkedOutAt", rs.getDate("checked_out_at").toLocalDate().toString());
        loan.put("dueAt", rs.getDate("due_at").toLocalDate().toString());
        Date returned = rs.getDate("returned_at");
        loan.put("returnedAt", returned == null ? null : returned.toLocalDate().toString());
        loan.put("renewalCount", rs.getInt("renewal_count"));
        loan.put("status", rs.getString("status"));
        return loan;
    }

    private Map<String, Object> bookMap(ResultSet rs) throws SQLException {
        Map<String, Object> book = new LinkedHashMap<>();
        book.put("id", rs.getInt("book_id"));
        book.put("title", rs.getString("title"));
        book.put("author", rs.getString("author"));
        book.put("isbn", rs.getString("isbn"));
        book.put("publishedYear", rs.getInt("published_year"));
        book.put("copiesTotal", rs.getInt("copies_total"));
        book.put("copiesAvailable", rs.getInt("copies_available"));
        return book;
    }

    private static int bind(PreparedStatement stmt, List<Object> params) throws SQLException {
        int idx = 1;
        for (Object p : params) {
            stmt.setObject(idx++, p);
        }
        return idx;
    }

    private static int parseIntParam(String value, int fallback, String name) throws DomainException {
        if (value == null || value.trim().isEmpty()) {
            return fallback;
        }
        try {
            return Integer.parseInt(value.trim());
        } catch (NumberFormatException e) {
            throw new DomainException(400, "VALIDATION_ERROR", name + " must be an integer");
        }
    }

    private static int parseId(String raw) throws DomainException {
        try {
            return Integer.parseInt(raw);
        } catch (NumberFormatException e) {
            throw new DomainException(400, "VALIDATION_ERROR", "Identifier must be an integer");
        }
    }

    private static int requiredInt(JsonNode body, String field) throws DomainException {
        JsonNode node = body.get(field);
        if (node == null || !node.isIntegralNumber()) {
            throw new DomainException(400, "VALIDATION_ERROR", field + " must be an integer");
        }
        return node.asInt();
    }

    private static LocalDate optionalAsOf(JsonNode body) throws DomainException {
        JsonNode node = body.get("asOf");
        if (node == null || node.isNull()) {
            return LocalDate.now();
        }
        if (!node.isTextual()) {
            throw new DomainException(400, "VALIDATION_ERROR", "asOf must be an ISO date (YYYY-MM-DD)");
        }
        return parseRequiredDate(node.asText(), "asOf");
    }

    private static LocalDate parseRequiredDate(String raw, String name) throws DomainException {
        if (raw == null || raw.trim().isEmpty()) {
            throw new DomainException(400, "VALIDATION_ERROR", name + " is required (YYYY-MM-DD)");
        }
        try {
            return LocalDate.parse(raw.trim());
        } catch (DateTimeParseException e) {
            throw new DomainException(400, "VALIDATION_ERROR", name + " must be an ISO date (YYYY-MM-DD)");
        }
    }

    private static JsonNode readJson(HttpServletRequest req) throws IOException, DomainException {
        try {
            JsonNode node = JSON.readTree(req.getInputStream());
            if (node == null || !node.isObject()) {
                throw new DomainException(400, "VALIDATION_ERROR", "JSON object body is required");
            }
            return node;
        } catch (IOException e) {
            throw new DomainException(400, "VALIDATION_ERROR", "Malformed JSON body");
        }
    }

    private static void sendJson(HttpServletResponse resp, int status, Object body) throws IOException {
        resp.setStatus(status);
        resp.setContentType("application/json");
        resp.setCharacterEncoding("UTF-8");
        JSON.writeValue(resp.getWriter(), body);
    }

    private static void sendError(HttpServletResponse resp, int status, String code, String message) throws IOException {
        Map<String, Object> error = new LinkedHashMap<>();
        error.put("error", code);
        error.put("message", message);
        sendJson(resp, status, error);
    }
}
