# BuildScope

BuildScope profiles CMake/Ninja C++ builds, ranks header dependencies with Clang traces and Git history, and compares precompiled headers, compiler caching and unity build configurations. The aim is to evaluate both clean compilation and the rebuilds developers actually trigger.

[Benchmark report](BENCHMARKS.md) · [Interactive results](https://nomaanmunshi.github.io/BuildScope/) · [Raw public measurement records](evidence/)

## Run

Install Python 3.11+, Git, CMake 3.25+, Ninja, Clang and ccache. From this directory:

    python -m pip install .
    python -m unittest discover -s tests -v
    python benchmarks/run_catch2.py /path/to/new-results --compiler clang++ --jobs 2

The repeat script clones the pinned Catch2 revision and measures five configurations, then checks out a separate 30-commit historical window. Use an empty results directory. A nonzero exit can indicate measured build failures; consult the JSON completion status. Do not execute CMake commands from untrusted repositories.

To profile a different CMake project:

    buildscope profile --repo /path/to/cpp-repo --build-dir /path/to/new-build --out profile.json
    buildscope churn --repo /path/to/cpp-repo --profile profile.json --commits 500 --out amplifiers.csv

See the CLI help for inspect, unity-plan, benchmark, replay and report.

## Findings

- 75 controlled Catch2 builds show the difference between clean and incremental build costs.
- Naive unity builds made the measured synthetic C++ edit more expensive despite improving cold build time.
- Historical checkouts exposed a missing header dependency that unity compilation concealed.

See the [full benchmark report](BENCHMARKS.md) for precise timings, environment, checkpoint status, build failures and limitations. The generated unity settings are opt-in. Header scores are investigative heuristics; the smoke check is intentionally small.
