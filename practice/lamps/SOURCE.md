# lamps

- Origin: written for the toolkit. A small STRIPS domain with complementary predicates in place of negative preconditions: `free` (a socket with nothing plugged in) and `dark` (an unlit lamp), kept in step with `plugged` and `lit` by every action. `plug-in` needs a free socket; `unplug` and `switch-on` need a dark lamp. `fits` is a static fact that keeps every parameter in a precondition. Every problem's initial state lists `free` for each empty socket and `dark` for each unlit lamp.
- Problems: written by hand for the toolkit. Dataset problems use up to 4 lamps and 3 sockets (the shell constants); held-out problems add lamps `m1`..`m4` and sockets `t1`..`t3`.
- Licence: MIT, the toolkit's own licence (see `LICENSE`).
- Competition use: public practice domain only. It must never be a private competition domain.
