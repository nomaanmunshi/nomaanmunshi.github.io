import math
from collections import defaultdict
from pathlib import Path, PurePosixPath

from .common import CPP_SUFFIXES, read_json, save_json


def load_inputs(profile_path, churn_path):
    profile = read_json(profile_path)
    churn_path = Path(churn_path)
    if churn_path.suffix.lower() == ".csv":
        churn_path = churn_path.with_suffix(".json")
    churn = read_json(churn_path)
    for data, kind in [(profile, "profile"), (churn, "churn")]:
        if data.get("kind") != kind or data.get("schema_version") != 1:
            raise ValueError(f"Expected a BuildScope v1 {kind}")
    if profile["revision"] != churn["history"]["revision"]:
        raise ValueError("Profile and churn data refer to different commits")
    return profile, churn["history"]


def source_paths(profile):
    sources = set()
    for row in profile["ninja"]["objects"]:
        source = row.get("source")
        if not source or PurePosixPath(source).suffix not in CPP_SUFFIXES:
            continue
        path = PurePosixPath(source)
        if path.is_absolute() or ".." in path.parts or ":" in source:
            continue
        if any(character in source for character in ";\n\r\0\\"):
            raise ValueError(f"Unsupported CMake source path: {source!r}")
        sources.add(path.as_posix())
    if not sources:
        raise ValueError("Profile has no repository-relative C++ source files")
    return sorted(sources)


def make_plan(profile, history, batch_size=8, hot_fraction=0.2):
    if batch_size < 2:
        raise ValueError("batch size must be at least 2")
    if not math.isfinite(hot_fraction) or not 0 <= hot_fraction <= 1:
        raise ValueError("hot fraction must be between 0 and 1")
    if profile["revision"] != history["revision"]:
        raise ValueError("Profile and churn data refer to different commits")
    sources = source_paths(profile)
    frequency = history["edit_frequency"]
    for source in sources:
        count = frequency.get(source)
        if count is not None and (not isinstance(count, int) or count < 0):
            raise ValueError(f"Invalid edit count for {source}")
    known = [source for source in sources if source in frequency]
    edited = sorted((source for source in known if frequency[source] > 0),
                    key=lambda source: (-frequency[source], source))
    hot = set(edited[:math.ceil(len(known) * hot_fraction)])
    directories = defaultdict(list)
    standalone = []
    for source in sources:
        reason = "missing history" if source not in frequency else "high churn" if source in hot else None
        if reason:
            standalone.append({"source": source, "reason": reason})
        else:
            directories[PurePosixPath(source).parent.as_posix()].append(source)
    groups = []
    for directory, files in sorted(directories.items()):
        for start in range(0, len(files), batch_size):
            batch = files[start:start + batch_size]
            if len(batch) == 1:
                standalone.append({"source": batch[0], "reason": "directory singleton"})
            else:
                groups.append({"name": f"buildscope_{len(groups) + 1:03}", "directory": directory, "sources": batch})
    return {
        "schema_version": 1, "kind": "unity_plan", "revision": profile["revision"],
        "batch_size": batch_size, "hot_fraction": hot_fraction, "source_count": len(sources),
        "groups": groups, "standalone": sorted(standalone, key=lambda row: row["source"]),
        "warnings": [
            "Unity compatibility is unverified until the generated groups compile and tests pass.",
            "Groups may contain symbol collisions or macro leakage. No speedup is predicted.",
            "CMake source-specific flags, exclusions, and target membership can change the final grouping.",
        ] + profile.get("warnings", []),
    }


def cmake_literal(value):
    equals = "="
    while f"]{equals}]" in value:
        equals += "="
    return f"[{equals}[{value}]{equals}]"


def render_cmake(plan):
    assignments = {row["source"]: None for row in plan["standalone"]}
    for group in plan["groups"]:
        assignments.update({source: group["name"] for source in group["sources"]})
    lines = [
        "# Apply after the selected target has been defined. The source root is explicit so plans can move.",
        "function(buildscope_apply_unity target source_root)",
        '  if(NOT TARGET "${target}")',
        '    message(FATAL_ERROR "BuildScope target does not exist: ${target}")',
        "  endif()",
        '  get_target_property(_bs_imported "${target}" IMPORTED)',
        '  get_target_property(_bs_alias "${target}" ALIASED_TARGET)',
        '  get_target_property(_bs_type "${target}" TYPE)',
        '  if(_bs_imported OR _bs_alias OR NOT _bs_type MATCHES "^(EXECUTABLE|STATIC_LIBRARY|SHARED_LIBRARY|MODULE_LIBRARY|OBJECT_LIBRARY)$")',
        '    message(FATAL_ERROR "BuildScope requires a non-imported build target")',
        "  endif()",
        '  cmake_path(ABSOLUTE_PATH source_root NORMALIZE OUTPUT_VARIABLE _bs_root)',
        '  get_target_property(_bs_directory "${target}" SOURCE_DIR)',
        '  get_target_property(_bs_sources "${target}" SOURCES)',
        '  set_target_properties("${target}" PROPERTIES UNITY_BUILD ON UNITY_BUILD_MODE GROUP)',
        "  foreach(_bs_source IN LISTS _bs_sources)",
        '    if(_bs_source MATCHES "\\\\$<")',
        "      continue()",
        "    endif()",
        '    cmake_path(ABSOLUTE_PATH _bs_source BASE_DIRECTORY "${_bs_directory}" NORMALIZE OUTPUT_VARIABLE _bs_absolute)',
        '    file(RELATIVE_PATH _bs_relative "${_bs_root}" "${_bs_absolute}")',
    ]
    for index, (source, group) in enumerate(sorted(assignments.items())):
        keyword = "if" if index == 0 else "elseif"
        lines.append(f"    {keyword}(_bs_relative STREQUAL {cmake_literal(source)})")
        property_value = f'UNITY_GROUP "{group}"' if group else "SKIP_UNITY_BUILD_INCLUSION ON"
        lines.append('      set_property(SOURCE "${_bs_absolute}" TARGET_DIRECTORY "${target}" PROPERTY ' + property_value + ")")
    if assignments:
        lines.append("    endif()")
    lines.extend(["  endforeach()", "endfunction()", ""])
    return "\n".join(lines)


def write_plan(path, plan):
    path = Path(path)
    if path.suffix.lower() != ".cmake":
        raise ValueError("Unity output must end with .cmake; its JSON plan uses the same stem")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_cmake(plan), encoding="utf-8")
    save_json(path.with_suffix(".json"), plan)
