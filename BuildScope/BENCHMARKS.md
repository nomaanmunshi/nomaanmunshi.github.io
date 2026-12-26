# BuildScope benchmark report

[Interactive report](https://nomaanmunshi.github.io/BuildScope/) · [Source and repeat instructions](README.md) · [Controlled build CSV](evidence/controlled-builds.csv) · [Historical replay CSV](evidence/replay-dec26.csv)

## Controlled Catch2 builds

Target: Catch2 v3.8.1 ([revision](https://github.com/catchorg/Catch2/commit/2b60af89e23d28eefc081bc930831ee9d45ea58b)), Release library target, two jobs. Catch2's full self-test suite was disabled. Cold builds were checked by linking and running a two-assertion smoke executable.

75 successful measured builds (five configurations, five scenarios, three repeats). The table shows median Ninja wall seconds. Configuration, smoke checks and source restoration were timed separately or excluded. Cold means fresh build outputs and a new compiler cache where applicable.

| Configuration | Cold | No-op | C++ edit | Header edit | Warm clean |
| --- | ---: | ---: | ---: | ---: | ---: |
| baseline | 38.376 | 0.007 | 0.529 | 32.717 | 38.830 |
| pch | 21.484 | 0.009 | 0.109 | 17.435 | 19.706 |
| ccache | 44.230 | 0.008 | 0.532 | 36.371 | 0.512 |
| naive-unity | 17.702 | 0.009 | 1.964 | 19.047 | 0.127 |
| churn-unity | 28.055 | 0.006 | 0.546 | 27.065 | 0.268 |

- Precompiled headers: 38.376 to 21.484 s for cold builds.
- Naive unity: 38.376 to 17.702 s for cold builds; 0.529 to 1.964 s for the single edited C++ file.
- Churn-aware unity: 0.546 s for that edit. This does not establish a general incremental-build improvement.
- Both unity configurations used ccache. The independent ccache configuration also used a private cache; baseline and PCH did not.

**Conditions.** AMD EPYC 9V74 80-Core Processor; 9 exposed logical CPUs; 10,451,402,752 bytes RAM; Linux-6.18.64-x86_64-with-glibc2.41. compiler: Debian clang version 19.1.7 (3+b1); cmake: cmake version 4.5.1; ninja: 1.13.2.git.kitware.jobserver-pipe-1; ccache: ccache version 4.11.2; git: git version 2.56.1. Filesystem caches were uncontrolled. PCH consists of five explicit standard-library headers. Unity batch size 8. The edit probes add a token-changing static assertion in catch_version.cpp and catch_stringref.hpp. These are synthetic changes. The maximum of three repeats is not a reliable p95 estimate.

[All 75 recorded samples, command arguments, configuration settings and cache counters (JSON)](evidence/controlled-builds.json) · [Plan](evidence/controlled-unity.json)

## Historical replay

Completed 30-commit replay. 90 of 90 attempts, 88 successful and 2 failed. The unity plan was frozen at [bd70515c0831](https://github.com/catchorg/Catch2/commit/bd70515c0831bb741eb1865e9ed31d321417d735) using 500 earlier non-merge commits. The evaluation uses the next 30 first-parent commits. Each configuration has its own output directory and cache. Three priming builds are excluded. New source files remain ungrouped. Configurations rotate order at every commit.

| Configuration | Succeeded | Failed | Median seconds (successes only) | P95 seconds (successes only) |
| --- | ---: | ---: | ---: | ---: |
| ccache | 28 | 2 | 0.005 | 6.271 |
| churn-unity | 30 | 0 | 0.056 | 6.291 |
| naive-unity | 30 | 0 | 0.062 | 8.587 |

**Conditions.** AMD EPYC 9V74 80-Core Processor; 9 exposed logical CPUs; 10,451,402,752 bytes RAM; Linux-6.18.64-x86_64-with-glibc2.41. compiler: Debian clang version 19.1.7 (3+b1); cmake: cmake version 4.5.1; ninja: 1.13.2.git.kitware.jobserver-pipe-1; ccache: ccache version 4.11.2; git: git version 2.56.1. Filesystem caches were uncontrolled. Configuration and linked smoke-check time are excluded. The earlier interrupted run is retained separately from the fresh run; samples are never combined.

### Correctness finding

In two historical revisions, separate compilation with ccache exposed a missing uint8_t declaration, while unity compilation succeeded through an incidental include. Catch2 subsequently [added the cstdint header and qualified std::uint8_t](https://github.com/catchorg/Catch2/commit/e200443b84acbfbfab849a032300e6544d3ee9aa). These are upstream revisions and an upstream fix.

| Commit index | Revision | Configuration | Failure |
| ---: | --- | --- | --- |
| 4 | [18df97df0084](https://github.com/catchorg/Catch2/commit/18df97df00848e91bfe1b63408bba19f8b8237ae) | ccache | Missing uint8_t declaration |
| 5 | [ce22c0fe8a6a](https://github.com/catchorg/Catch2/commit/ce22c0fe8a6afed61aca682e47ddc9b084c60d4a) | ccache | Missing uint8_t declaration |

A failed build may leave partial outputs, shifting work into later commits. The success denominators differ. The success-only medians and p95s therefore cannot support an overall claim that one strategy is faster. A successful smoke test does not prove equivalence of complete program behaviour.

[Replay records, exact revisions and errors (JSON)](evidence/replay-dec26.json) · [Earlier interrupted 68-attempt checkpoint](evidence/replay-dec24-interrupted.json) · [Frozen grouping plan](evidence/replay-plan.json) · [Header ranking](evidence/training-amplifiers.json)

## Verification and reproducibility

Run python -m unittest discover -s tests -v from this project after installing the recorded toolchain. The 26 December source recheck passed 75 tests, including compiled integration tests; [test output](evidence/tests.log).

The [repeat script](benchmarks/run_catch2.py) pins the Catch2 revision. [The smoke-check script](benchmarks/check_catch2.py) documents exactly what executable verification covers.

The evidence files are public exports of measured records. Machine-specific scratch directories were replaced with a placeholder and private local log-location fields were omitted. Sample values, exit statuses, revisions, command options, cache counters and failure details are unchanged. The public CSVs are projections of the JSON rows. [SHA-256 manifest](evidence/SHA256SUMS.txt) covers the public exports.

Header scores use fanout × Git edit count × observed average inclusive parse time. These spans overlap and do not predict additive savings. One library, synthetic edits, a short historical window and a shared machine limit generalisation.
