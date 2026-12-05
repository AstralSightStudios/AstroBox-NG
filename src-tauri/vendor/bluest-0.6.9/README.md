This is the `bluest` crate (a cross-platform Bluetooth Low Energy library), version 0.6.9.
The upstream README is kept as `README.upstream.md`.

AstroBox carries two patches.

The first is in `src/corebluetooth/delegates.rs`: on macOS and iOS every event
of a peripheral (notifications, write-without-response readiness, discovery results, ...) goes
through a single `async_broadcast` channel shared by all receivers, with overflow enabled.
Upstream gives that channel a capacity of 16, so when the task draining a notification stream
falls behind for a moment (a busy runtime, the app being in the background), the oldest events
are dropped silently and the band's SAR frames are lost. The patch raises the capacity to 1024
for peripherals and 256 for the central. The backlog only fills while a receiver lags.

The second is in `Cargo.toml`: the Linux backend dependency `bluer` is bumped from 0.16.1 to
0.17.4. `bluer` 0.16.1 no longer compiles on current rustc: the return type of `call_method`
is only constrained by a trait bound, so type inference now falls back to `!` instead of `()`
and the build fails with `the trait bound !: ReadAll is not satisfied` (rust-lang/rust#148922).
0.17.4 fixes exactly those call sites with `let () = ...`. The 0.16 -> 0.17 API is otherwise
compatible with bluest 0.6.9, and the only behavior change (`DiscoveryFilter::duplicate_data`
defaulting to false) does not affect bluest, which does not use `DiscoveryFilter`.

When upgrading bluest, check whether upstream has made the capacity configurable before
carrying the first patch forward, and whether upstream now depends on bluer 0.17+ before
carrying the second.
