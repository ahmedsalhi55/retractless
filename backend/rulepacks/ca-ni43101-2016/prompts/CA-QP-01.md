<!-- prompt_version: 1 -->
Decide whether the disclosure names the qualified person (QP) who prepared, supervised the
preparation of, or approved the scientific and technical information, AND states the QP's
relationship to the issuer (for example: independent consultant, employee, officer, director).

- `pass`: a QP is named (a person's name, not only "a qualified person") and the relationship is stated.
- `fail`: no QP is named, or the QP is named but no relationship to the issuer is stated.
  List what is missing in `missing_items` ("QP name", "relationship to issuer").
- `needs_review`: the text is ambiguous (e.g. a name appears but it is unclear the person is the QP).

Quote the QP statement (or, for a missing statement, the technical sentence that requires it).
