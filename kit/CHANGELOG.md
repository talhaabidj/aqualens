# Science Gate Kit releases

## 1.1.0

- Install a standalone wheel with a `science-gate` command, version output and typing marker.
- Detect removed cases and ambiguous case names. Report removals in `summary.removed`.
- Compare numeric outputs using the configured absolute tolerance only. Large values
  and exact comparisons may now flag changes that previously passed.
- Reject duplicate JSON keys, non-finite numbers, invalid tolerances, empty or
  nested output objects and non-boolean check decisions. Convert library scalars
  to built-in Python types and encode missing values explicitly before upgrading.
- Replace each report and baseline file atomically. Ordinary check errors produce
  an error report when the output directory is writable.
- Include runnable examples for percentages, solar geometry and station pressure.

## 1.0.0

Original source kit with golden cases, invariants and a GitLab owner gate.
