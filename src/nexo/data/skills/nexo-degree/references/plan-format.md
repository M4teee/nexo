# Degree plan format

A plan is one JSON file (`schema: 1`). `nexo degree check <file> --json` validates it; anything it does not list as an
error is accepted. Unknown values are `null`, never guessed.

```json
{
  "schema": 1,
  "id": "example-engineering-2023",
  "degree": "Bachelor of Example Engineering",
  "institution": "Example University",
  "version": "2023",
  "duration_years": 5,
  "credit_unit": "credits",
  "terms_per_year": 2,
  "course_valid_months": 30,
  "supersedes": "",
  "sources": [{"title": "Official plan (PDF)", "url": "https://...", "path": "25-Courses/Degree/Sources/plan-2023.pdf", "pages": "4-9", "retrieved": "2026-03-01"}],
  "groups": [{"id": "electives", "name": "Electives", "min_subjects": 3, "min_credits": 18}],
  "conditions": [{"id": "english", "text": "English proficiency certificate", "source": "p. 3"}],
  "rules": [{"text": "At most four attempts at each final exam; then the course is taken again.", "source": "p. 2"}],
  "review": [
    {"kind": "assumption", "subject": "LAW1", "text": "'having approved 120 credits' read as passed subjects"},
    {"kind": "ambiguity", "subject": "PRJ1", "text": "the table and the text disagree on the final requirement"},
    {"kind": "missing", "subject": "", "text": "the plan does not say which subjects allow promotion"}
  ],
  "subjects": [
    {"id": "MAT1", "code": "1001", "name": "Calculus I", "year": 1, "term": 1, "credits": 8, "hours": 96,
     "kind": "mandatory", "group": null, "promotion": false, "final_exam": true, "free_exam": null,
     "requires": {"enroll": null, "final": null}, "source": "p. 5"},
    {"id": "MAT2", "name": "Calculus II", "year": 1, "term": 2, "credits": 8,
     "requires": {"enroll": [{"subject": "MAT1", "level": "course"}],
                  "final":  [{"subject": "MAT1", "level": "passed"}]}}
  ]
}
```

`course_valid_months` is how long a course approval lasts before the final (`null` or absent: the plan does not say). Nexo
warns when an approval may have ended; it never ends one by itself, because extensions exist: the student confirms, and the
loss is recorded (`course expired`).

## Subjects

| Field | Meaning |
|---|---|
| `id` | Stable identifier used everywhere; the official code when there is one (letters, digits, `.` `_` `-`) |
| `code` | Official code when it differs from `id` |
| `year`, `term` | Official year (1…) and term within it (1 to 6, or `"annual"` for a subject that lasts the whole year); `0` for entry or admission courses taken before year 1 (they are shown first); `null` for subjects without an official year (electives, a language test, a supervised internship) |
| `credits`, `hours` | Numbers or `null` |
| `kind` | `mandatory` (counts toward completion), `elective` (counts through its `group`), `optional` |
| `promotion` | `true` can be passed by promotion, `false` cannot, `null` unknown |
| `final_exam` | `false` when the subject is passed by approving the course (no final); `null` unknown (treated as having one) |
| `free_exam` | whether the final may be taken without the course (`true`, `false`, `null` unknown) |
| `requires.enroll` | what must be satisfied to enroll in (take) the course |
| `requires.final` | what must be satisfied to sit for the final exam (and to pass the subject by promotion) |

## Requirement expressions

| Expression | Satisfied when |
|---|---|
| `null` | always |
| `[R, ...]` or `{"all": [R, ...]}` | every item |
| `{"any": [R, ...]}` | at least one item |
| `{"subject": "ID", "level": "course"}` | that subject's course is approved (or the subject is passed) |
| `{"subject": "ID", "level": "passed"}` | that subject is passed (final, promotion, equivalence, or course when it has no final) |
| `{"credits": N}` | the credits of passed subjects reach N |
| `{"count": N, "level": L, "from": ["ID", ...]}` | N of the listed subjects (all subjects without `from`) at level L |
| `{"year": Y, "level": L}` | every mandatory subject of official year Y at level L (the subject that has the requirement does not count) |
| `{"condition": "ID"}` | the student marked that plan condition as met |

Typical wordings: "to take X you need Y *regularizada/cursada*" is `course`; "Y *aprobada*" or "final passed" is `passed`;
"to sit the final of X you need Y approved" goes in `requires.final`. When a table has one column of prerequisites and
does not say which kind, ask the user or add an `ambiguity`; do not choose silently.

## Tables (CSV or TSV)

`nexo degree convert` reads a header row with these columns (only `id` and `name` are required): `id, code, name, year,
term, credits, hours, kind, group, promotion, final_exam, free_exam, enroll_course, enroll_passed, final_course,
final_passed, notes`. Requirement columns list subject ids separated by spaces, commas or semicolons, all required.
`term` is a number or `annual`. A cell that cannot be read is an error that names its row and column.
`any`, credits, counts, years and conditions are added to the JSON draft afterwards.
