      *> Fixed-width fine output record layout: 32 characters per record.
      *> F<loanId(5)><memberId(5)><bookId(5)><daysOverdue(3)><fineCents(5)><asOfYYYYMMDD(8)>
       01  FINE-DETAIL-LINE.
           05  FD-RECORD-TYPE        PIC X(1).
           05  FD-LOAN-ID            PIC 9(5).
           05  FD-MEMBER-ID          PIC 9(5).
           05  FD-BOOK-ID            PIC 9(5).
           05  FD-DAYS-OVERDUE       PIC 9(3).
           05  FD-FINE-CENTS         PIC 9(5).
           05  FD-AS-OF-DATE         PIC 9(8).
