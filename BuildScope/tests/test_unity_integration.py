import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from buildscope.cli import main
from buildscope.common import run, save_json
from buildscope.unity_planner import make_plan, write_plan
from test_unity_planner import inputs


COMPILER = os.environ.get("BUILDSCOPE_TEST_COMPILER", "clang++")
AVAILABLE = all(shutil.which(tool) for tool in [COMPILER, "cmake", "ninja"])


@unittest.skipUnless(AVAILABLE, "Unity integration tests require Clang, CMake, and Ninja")
class UnityIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="buildscope unity ")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / "src").mkdir()
        for name, number in [("one", 1), ("two", 2), ("hot", 3)]:
            (self.root / f"src/{name}.cpp").write_text(f"int {name}() {{ return {number}; }}\n")
        (self.root / "src/main.cpp").write_text(
            "int one(); int two(); int hot();\nint main() { return one() + two() + hot() == 6 ? 0 : 1; }\n"
        )
        sources = [f"src/{name}.cpp" for name in ["one", "two", "hot", "main"]]
        self.profile, self.history = inputs(sources, {source: 20 if "hot" in source else 0 for source in sources})
        write_plan(self.root / "unity.cmake", make_plan(self.profile, self.history, batch_size=4))
        (self.root / "src/CMakeLists.txt").write_text("add_executable(probe one.cpp two.cpp hot.cpp main.cpp)\n")
        (self.root / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.25)\nproject(probe LANGUAGES CXX)\n"
            "add_subdirectory(src)\ninclude(unity.cmake)\n"
            'buildscope_apply_unity(probe "${CMAKE_CURRENT_SOURCE_DIR}")\n'
            "enable_testing()\nadd_test(NAME arithmetic COMMAND probe)\n"
        )
        self.build = self.root / "build"

    def configure(self):
        run(["cmake", "-S", self.root, "-B", self.build, "-G", "Ninja",
             f"-DCMAKE_CXX_COMPILER={COMPILER}", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"], self.root)

    def test_applies_to_subdirectory_target_and_keeps_hot_source_separate(self):
        self.configure()
        run(["ninja", "-C", self.build], self.root)
        run(["ctest", "--test-dir", self.build, "--output-on-failure"], self.root)
        commands = json.loads((self.build / "compile_commands.json").read_text())
        files = [row["file"] for row in commands]
        self.assertEqual(len(files), 2)
        self.assertTrue(any(path.endswith("src/hot.cpp") for path in files))
        self.assertTrue(any("Unity/" in path for path in files))

    def test_source_specific_compile_options_remain_excluded_by_cmake(self):
        path = self.root / "src/CMakeLists.txt"
        path.write_text(path.read_text() + 'set_source_files_properties(one.cpp PROPERTIES COMPILE_DEFINITIONS "SPECIAL=1")\n')
        self.configure()
        run(["ninja", "-C", self.build], self.root)
        commands = json.loads((self.build / "compile_commands.json").read_text())
        self.assertEqual(len(commands), 3)
        one = next(row for row in commands if row["file"].endswith("src/one.cpp"))
        self.assertIn("SPECIAL=1", one["command"])

    def test_symbol_collision_is_a_real_build_failure(self):
        for name, number in [("one", 1), ("two", 2)]:
            (self.root / f"src/{name}.cpp").write_text(f"static int value() {{ return {number}; }}\nint {name}() {{ return value(); }}\n")
        self.configure()
        with self.assertRaisesRegex(RuntimeError, "redefinition"):
            run(["ninja", "-C", self.build], self.root)

    def test_unknown_target_is_rejected_by_generated_cmake(self):
        path = self.root / "CMakeLists.txt"
        path.write_text(path.read_text().replace("buildscope_apply_unity(probe", "buildscope_apply_unity(missing"))
        with self.assertRaisesRegex(RuntimeError, "target does not exist"):
            self.configure()

    def test_cli_writes_relocatable_cmake_and_manifest(self):
        save_json(self.root / "profile.json", self.profile)
        save_json(self.root / "churn.json", {"schema_version": 1, "kind": "churn", "history": self.history})
        output = self.root / "generated.cmake"
        with contextlib.redirect_stdout(io.StringIO()):
            status = main(["unity-plan", "--profile", str(self.root / "profile.json"),
                           "--churn", str(self.root / "churn.json"), "--out", str(output)])
        self.assertEqual(status, 0)
        self.assertTrue(output.with_suffix(".json").is_file())
        self.assertNotIn(str(self.root), output.read_text())
