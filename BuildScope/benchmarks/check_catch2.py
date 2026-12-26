import subprocess
import sys
from pathlib import Path


def main():
    source, build, compiler = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    probe = build / "buildscope-smoke.cpp"
    probe.write_text(
        '#include <catch2/catch_session.hpp>\n#include <catch2/catch_test_macros.hpp>\n'
        'TEST_CASE("linked library arithmetic") { CHECK(2 + 2 == 4); CHECK(3 * 3 == 9); }\n'
        'int main(int argc, char** argv) { return Catch::Session().run(argc, argv); }\n', encoding="utf-8",
    )
    binary = build / "buildscope-smoke"
    subprocess.run([compiler, "-std=c++14", "-I", str(source / "src"), "-I", str(build / "generated-includes"),
                    str(probe), str(build / "src/libCatch2.a"), "-pthread", "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    main()
