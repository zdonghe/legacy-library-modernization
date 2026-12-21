      *> Fixed-width loan input record layouts for the COBOL fines batch.
      *> loans.dat is line-sequential:
      *>   H<YYYYMMDD>                                         (9 chars)
      *>   D<loanId(5)><memberId(5)><bookId(5)><dueDate(8)><status(1)> (25 chars)
       01  LOAN-HEADER.
           05  LH-RECORD-TYPE        PIC X(1).
           05  LH-AS-OF-DATE         PIC 9(8).
           05  FILLER                PIC X(16).
       01  LOAN-DETAIL.
           05  LD-RECORD-TYPE        PIC X(1).
           05  LD-LOAN-ID            PIC 9(5).
           05  LD-MEMBER-ID          PIC 9(5).
           05  LD-BOOK-ID            PIC 9(5).
           05  LD-DUE-DATE           PIC 9(8).
           05  LD-STATUS             PIC X(1).
