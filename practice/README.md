# Practice domains

Five public domains (blocksworld, ferry, gripper, lamps, logistics) for building and testing a learner. Each directory holds the reference domain, its problems, its held-out problems and a `recipe.json` saying how its datasets are generated. `SOURCE.md` gives each domain's origin and licence. The ready-made datasets are in `bundles/<domain>/`, generated with the public seed `seed.json`.

## The recipe

Every practice domain uses the same recipe:

```json
{
  "format_version": 1,
  "hide_rate": 0.25,
  "flip_rate": "auto"
}
```

- `hide_rate` (Partial): each state hides exactly `int(0.25 × |pool|)` atoms as unknown, where the pool is every type-consistent ground atom of the domain, true or false.
- `flip_rate` (Noisy): `"auto"` sets the rate per domain so that each state gets about 10% as many flips as it has true atoms. With `k` set to 10% of the mean number of true atoms per state (at least 1), the rate is `(k + 0.5) / |pool|`, so exactly `k` atoms flip in each state. Since most atoms in a state are false, nearly every flip makes a false atom true. Each bundle's `noisy/dataset.json` gives the resolved rate, with `flip_mode` `"auto"` and `k` as `flip_target` (2 in ferry, 1 in the other practice domains).

Every other setting (traces per problem, trace length, sub-tracks) is the toolkit default.

## Regenerating a bundle

```
rm -rf bundles/<domain>
ipc-dlt generate <domain> seed.json bundles/<domain>
```

Run this from `practice/`. CI checks that every committed bundle matches its domain and the seed exactly.
