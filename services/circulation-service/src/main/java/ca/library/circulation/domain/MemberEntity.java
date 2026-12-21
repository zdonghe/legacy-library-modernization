package ca.library.circulation.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.LocalDate;

@Entity
@Table(name = "members")
public class MemberEntity {
    @Id
    @Column(name = "member_id")
    private Integer id;

    @Column(name = "full_name", nullable = false, length = 160)
    private String fullName;

    @Column(nullable = false, unique = true, length = 200)
    private String email;

    @Column(nullable = false, length = 20)
    private String status;

    @Column(name = "joined_on", nullable = false)
    private LocalDate joinedOn;

    protected MemberEntity() {
    }

    public MemberEntity(Integer id, String fullName, String email, String status, LocalDate joinedOn) {
        this.id = id;
        this.fullName = fullName;
        this.email = email;
        this.status = status;
        this.joinedOn = joinedOn;
    }

    public Integer getId() { return id; }
    public String getFullName() { return fullName; }
    public String getEmail() { return email; }
    public String getStatus() { return status; }
    public LocalDate getJoinedOn() { return joinedOn; }
}
