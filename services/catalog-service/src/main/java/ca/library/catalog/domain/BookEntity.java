package ca.library.catalog.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

@Entity
@Table(name = "books")
public class BookEntity {
    @Id
    @Column(name = "book_id")
    private Integer id;

    @Column(nullable = false, unique = true, length = 20)
    private String isbn;

    @Column(nullable = false, length = 200)
    private String title;

    @Column(nullable = false, length = 160)
    private String author;

    @Column(name = "published_year", nullable = false)
    private Integer publishedYear;

    @Column(name = "copies_total", nullable = false)
    private Integer copiesTotal;

    @Column(name = "copies_available", nullable = false)
    private Integer copiesAvailable;

    protected BookEntity() {
    }

    public BookEntity(Integer id, String isbn, String title, String author, Integer publishedYear,
                      Integer copiesTotal, Integer copiesAvailable) {
        this.id = id;
        this.isbn = isbn;
        this.title = title;
        this.author = author;
        this.publishedYear = publishedYear;
        this.copiesTotal = copiesTotal;
        this.copiesAvailable = copiesAvailable;
    }

    public Integer getId() { return id; }
    public String getIsbn() { return isbn; }
    public String getTitle() { return title; }
    public String getAuthor() { return author; }
    public Integer getPublishedYear() { return publishedYear; }
    public Integer getCopiesTotal() { return copiesTotal; }
    public Integer getCopiesAvailable() { return copiesAvailable; }

    public void setCopiesAvailable(Integer copiesAvailable) {
        this.copiesAvailable = copiesAvailable;
    }
}
