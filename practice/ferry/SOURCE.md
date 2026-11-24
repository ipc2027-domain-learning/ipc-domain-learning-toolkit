# ferry

- Origin: the classic Ferry domain (a ferry carrying one car at a time), re-typed for the toolkit. As in the classic STRIPS version, `sail` uses a static `not-eq` predicate instead of equality, and every problem's initial state lists `not-eq` for each ordered pair of distinct places. Every object is a constant: places `a`..`e`, cars `car1`..`car5`.
- Problems: written by hand for the toolkit (a throwaway script formatted them; no IPC generator command was run). Dataset problems use 1 to 5 cars; held-out problems add cars `x1`..`x4` (not in the shell), up to 9 cars.
- Licence: the domain is a widely reused textbook domain with no licence of its own. The files here are covered by the toolkit's MIT licence (see `LICENSE`).
- Competition use: public practice domain only. It must never be a private competition domain.
