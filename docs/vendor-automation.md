# Public vendor placement in CI

Push and pull-request CI verify vendored bytes against [`vendor.lock.json`](../vendor.lock.json)
using the shared stdlib tool from
[`myon-bioinformatics/myon-bioinformatics`](https://github.com/myon-bioinformatics/myon-bioinformatics)
at commit `1eda992aa6fa31a902e2c06428e53ab17e8fe3c1` (parent `vendor_sync.py`).

The `vendor-locked` job uses `vendor_sync.py recreate` to verify the checked-in
bytes, recreate the exact upstream snapshot in an empty staging directory, and
check the resulting bytes. Both Python test lanes depend on that gate and
check out the same event revision; they do not repeat the shared vendor command.
The existing Python fleet tests still check the local lock bytes in both lanes.
Deno unit and type checks run once; both Python lanes retain Deno for integration tests.
There is no scheduled or dispatch-driven `promote` / `update` automation in this
repository; lock changes land through normal commits.

`vendor.lock.json` (schema `vendor-lock/1`) is the only provenance record for vendored
files. Each entry's `ref` is a full 40-character commit SHA equal to `commit`.
`tests/test_fleet.py` cross-checks every destination's git blob SHA-1 and SHA-256
against the lock through the parent's shared `vendor/fleet_check.py` (`check_lock`, `parent_refs`).

ALM agents can reproduce verification in a disposable checkout:

```bash
git clone https://github.com/myon-bioinformatics/myon-bioinformatics.git .vendor-sync-tools
git -C .vendor-sync-tools checkout --detach 1eda992aa6fa31a902e2c06428e53ab17e8fe3c1
python -S .vendor-sync-tools/tools/vendor_sync.py check --manifest vendor.lock.json
```

Run the existing Python suite with its test-only dependencies after verification.

