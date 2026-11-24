# logistics

- Origin: a small Logistics domain after IPC-2000 (trucks within a city, one airplane between airports), re-typed for the toolkit. Every object is a constant: cities `c1`, `c2`, locations `l1`..`l4` (airports `l1`, `l3`), trucks `t1`, `t2`, airplane `plane1`, packages `p1`..`p3`.
- Problems: written by hand for the toolkit (a throwaway script formatted them; no IPC generator command was run). Dataset problems use 1 to 3 packages; held-out problems add packages `x1`..`x4` (not in the shell), up to 7 packages. Both facts about the map (`in-city`, `airport`) are static and appear in every initial state.
- Licence: the domain is a widely reused textbook domain with no licence of its own. The files here are covered by the toolkit's MIT licence (see `LICENSE`).
- Competition use: public practice domain only. It must never be a private competition domain.
