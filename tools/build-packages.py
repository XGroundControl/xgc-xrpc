#!/usr/bin/env python3
"""Build offline XRPC SDK artifacts from a frozen source snapshot."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
from support import (ABI, ROOT, cpp_package_set, digest, elf_info, run, source_files, suite_cpp_components,
                     suite_languages, system_suite, tar_source, utc_now, write_json)
from node_deb import NODE, TS, build_node_deb, verify_source_tar

LANGUAGES = ("cpp", "go", "node", "python", "rust", "ts")

PLACEHOLDER_RE = re.compile(
    r"(?i)(^|[^A-Za-z0-9_])(PENDING|TODO|FIXME)([^A-Za-z0-9_]|$)|MISSING LICENSE|DO NOT PUBLISH|VERIFY BEFORE"
)
PY_LICENSE_RE = re.compile(r"(?i)^(license|copying|notice)([._-].*)?$")


def _read_notice_text(path, label, *, check_placeholders=True):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"missing or symlinked {label}: {path}")
    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"empty {label}: {path}")
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ValueError(f"blank {label}: {path}")
    if check_placeholders and PLACEHOLDER_RE.search(text):
        raise ValueError(f"forbidden placeholder token in {label}: {path}")
    return text


def _dep5_body(text):
    return "\n".join(" ." if line == "" else " " + line for line in text.rstrip("\n").split("\n"))


def _norm_key(text):
    return " ".join(text.split())


def read_apache_license(source):
    lic = _read_notice_text(Path(source) / "LICENSE", "xgc-xrpc LICENSE")
    if "Apache License" not in lic or "Version 2.0" not in lic:
        raise ValueError("xgc-xrpc LICENSE is not Apache License Version 2.0")
    return lic


def extract_boost_bsl10():
    candidates = sorted(
        p for p in Path("/usr/share/doc").glob("libboost1.*-dev/copyright")
        if "-tools-" not in p.parent.name
    ) or sorted(Path("/usr/share/doc").glob("libboost1.*-dev/copyright"))
    if not candidates:
        raise ValueError("missing /usr/share/doc/libboost1.*-dev/copyright for Boost BSL-1.0 notice")
    # Scan extracted BSL-1.0 paragraph, not unrelated Boost file paths/author names (e.g. boost/pending/, Synge Todo).
    raw = _read_notice_text(candidates[-1], str(candidates[-1]), check_placeholders=False)
    m = re.search(
        r"(?m)^License:\s*BSL-1\.0\n((?:[ \t]+.*\n)+)",
        raw,
    )
    if not m or "Boost Software License" not in m.group(1):
        raise ValueError(f"could not extract Boost Software License 1.0 paragraph from {candidates[-1]}")
    lines = []
    for line in m.group(1).rstrip("\n").splitlines():
        if line.startswith(" "):
            line = line[1:]
        lines.append("" if line.strip() == "." else line)
    bsl_text = "\n".join(lines).strip()
    if PLACEHOLDER_RE.search(bsl_text):
        raise ValueError(f"forbidden placeholder token in extracted BSL-1.0 paragraph from {candidates[-1]}")
    return bsl_text


def extract_nlohmann_json_notice(path=Path("/usr/share/doc/nlohmann-json3-dev/copyright")):
    # Read the target distribution's own attribution rather than hard-coding
    # names or year ranges from a different Ubuntu release.
    raw = _read_notice_text(path, str(path), check_placeholders=False)
    stanzas = []
    licenses = {}
    for block in re.split(r"\n\n+", raw.strip()):
        lines = block.splitlines()
        if lines[0].startswith("License: "):
            licenses[lines[0][9:].strip()] = "\n".join(lines[1:])
        elif lines[0].startswith(("Files: *", "Files: include/", "Files: single_include/")):
            license_id = next((s[9:].strip() for s in lines if s.startswith("License: ")), "")
            if license_id not in ("Expat", "MIT") or "Copyright:" not in block:
                raise ValueError("unrecognized nlohmann/json header attribution")
            lines[0] = "Files: third-party/nlohmann-json/" + lines[0][7:]
            stanzas.append((license_id, "\n".join(lines)))
    result = []
    for license_id, stanza in stanzas:
        body = licenses.get(license_id, "")
        if "Permission is hereby granted, free of charge" not in body or "THE SOFTWARE IS PROVIDED" not in body:
            raise ValueError("incomplete nlohmann/json license: " + license_id)
        result.append(stanza + "\n" + body)
    notice = "\n\n".join(result)
    if "Niels Lohmann" not in notice or PLACEHOLDER_RE.search(notice):
        raise ValueError("missing nlohmann/json attribution")
    return notice


def _parse_python_metadata(meta_path):
    name = version = license_expr = author = home = ""
    if meta_path.is_file() and not meta_path.is_symlink():
        for line in meta_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                break
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower()
            v = v.strip()
            if k == "name" and not name:
                name = v
            elif k == "version" and not version:
                version = v
            elif k == "license-expression" and v:
                license_expr = v
            elif k == "license" and not license_expr and v and len(v) < 80:
                license_expr = v
            elif k in ("author", "author-email") and not author and v:
                author = v
            elif k == "home-page" and not home and v:
                home = v
    return name, version, license_expr, author, home


def write_python_copyright(site, doc_dir, apache_text):
    site = Path(site)
    doc_dir = Path(doc_dir)
    doc_dir.mkdir(parents=True, exist_ok=True)
    apache_key = _norm_key(apache_text)
    chunks = [
        "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/",
        "Upstream-Name: python3-xgc-xrpc",
        "Upstream-Contact: XGroundControl Maintainers <apt@xgroundcontrol.com>",
        "Source: https://github.com/XGroundControl/xgc-xrpc",
        "",
        "Files: usr/lib/xgc2/xrpc/python/lib/python*/site-packages/xgc2_xrpc/*",
        "Copyright: 2026 XGC Team",
        "License: Apache-2.0",
        " Full Apache License 2.0 text appears in the standalone Apache-2.0 stanza below.",
    ]
    bundled_names = []
    for dist_info in sorted(site.glob("*.dist-info")):
        if dist_info.name.startswith("xgc2_xrpc-"):
            continue
        meta_name, meta_ver, meta_lic, meta_author, meta_home = _parse_python_metadata(dist_info / "METADATA")
        display_name = meta_name or dist_info.name.rsplit("-", 1)[0]
        display_ver = meta_ver or "unknown"
        bundled_names.append(display_name)
        found = []
        for base in (dist_info, dist_info / "licenses"):
            if not base.is_dir():
                continue
            for entry in sorted(base.iterdir()):
                if entry.is_file() and not entry.is_symlink() and PY_LICENSE_RE.match(entry.name):
                    found.append(entry)
        if not found:
            raise ValueError(f"bundled Python distribution lacks license/notice file: {dist_info.name}")
        inline_parts = []
        deduped_apache = False
        for f in found:
            rel = f.relative_to(dist_info).as_posix()
            txt = _read_notice_text(f, f"{dist_info.name}:{rel}")
            if re.match(r"(?i)^(license|copying)([._-].*)?$", f.name) and _norm_key(txt) == apache_key:
                deduped_apache = True
                continue
            inline_parts.append(f"--- {rel} ---\n{txt.rstrip()}")
        chunks.append("")
        chunks.append(f"Files: usr/lib/xgc2/xrpc/python/lib/python*/site-packages/{dist_info.name}/*")
        chunks.append(f"Copyright: {meta_author or (display_name + ' contributors')}")
        if meta_home:
            chunks.append(f"Comment: Bundled Python package {display_name} {display_ver} ({meta_home})")
        else:
            chunks.append(f"Comment: Bundled Python package {display_name} {display_ver}")
        chunks.append(f"License: {meta_lic or 'Third-Party'}")
        if deduped_apache and not inline_parts:
            chunks.append(" Full Apache License 2.0 text appears in the standalone Apache-2.0 stanza below.")
        elif deduped_apache and inline_parts:
            chunks.append(" Full Apache License 2.0 text appears in the standalone Apache-2.0 stanza below.")
            chunks.append(" .")
            chunks.append(_dep5_body("\n\n".join(inline_parts)))
        else:
            chunks.append(_dep5_body("\n\n".join(inline_parts)))

    if not bundled_names:
        raise ValueError("no bundled third-party Python distributions found under site-packages")
    chunks.append("")
    chunks.append("License: Apache-2.0")
    chunks.append(_dep5_body(apache_text))
    result = "\n".join(chunks) + "\n"
    if "\r" in result or PLACEHOLDER_RE.search(result):
        raise ValueError("generated python3-xgc-xrpc copyright contains CR or placeholder token")
    for bname in bundled_names:
        if bname not in result:
            raise ValueError(f"generated python3-xgc-xrpc copyright missing {bname}")
    cp_path = doc_dir / "copyright"
    cp_path.write_text(result, encoding="utf-8")
    os.chmod(cp_path, 0o644)
    return bundled_names


def copy_link(source, target_directory):
    target_directory.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target_directory / source.name, follow_symlinks=False)


def build_cpp(args, source, work, out, version, sdk_version, components):
    """Build the selected components once and split the install into Debian packages.

    Every file a component installs carries the component's name as its CMake install
    component (and the CMake package files carry `config`), so each package is assembled
    from exactly the components it ships. Only CMake features of 3.10, the version Ubuntu
    18.04 ships, are used: no -S/-B, --install or --parallel.
    """
    packages = cpp_package_set(components)
    build = work / "cpp-build"
    stage = work / "cpp-stage"
    build.mkdir()
    multiarch = run(["dpkg-architecture", "-qDEB_HOST_MULTIARCH"], capture=True)
    flags = ["-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_INSTALL_PREFIX=/usr",
             "-DCMAKE_INSTALL_LIBDIR=lib/" + multiarch, "-DBUILD_TESTING=OFF",
             "-DXGC2_XRPC_COMPONENTS=" + ";".join(components), "-DCMAKE_CXX_COMPILER=" + args.cxx]
    if args.cmake_prefix:
        flags.append("-DCMAKE_PREFIX_PATH=" + ";".join(args.cmake_prefix))
    run(["cmake", source] + flags, cwd=build)
    run(["cmake", "--build", ".", "--", "-j" + str(args.jobs)], cwd=build)
    for component in list(components) + ["config"]:
        run(["cmake", "-DCMAKE_INSTALL_COMPONENT=" + component, "-P", "cmake_install.cmake"],
            cwd=build, env={"DESTDIR": str(stage / component)})
    lib_relative = Path("usr/lib") / multiarch
    cmake_relative = lib_relative / "cmake/XgcXrpc"
    roots = {}
    accounted = set()
    abi = {}
    shlibs = {}
    for package in packages:
        runtime, dev = package["runtime"], package["dev"]
        generation = ABI["cpp"]["soname"][package["components"][0]]
        for name in (runtime, dev):
            roots[name] = work / "deb-roots" / name
            (roots[name] / "DEBIAN").mkdir(parents=True)
        shlibs[runtime] = ""
        for component in package["components"]:
            installed = stage / component
            lib = installed / lib_relative
            actual = lib / ("libxgc2_xrpc_" + component + ".so." + sdk_version)
            info = elf_info(actual, args.distribution, args.architecture)
            expected_soname = "libxgc2_xrpc_" + component + ".so." + str(generation)
            if info["soname"] != expected_soname:
                raise ValueError("unexpected SONAME: " + str(info))
            abi[actual.name] = info
            for file in (actual, lib / expected_soname):
                copy_link(file, roots[runtime] / lib_relative)
                accounted.add(file)
            link = lib / ("libxgc2_xrpc_" + component + ".so")
            copy_link(link, roots[dev] / lib_relative)
            accounted.add(link)
            shlibs[runtime] += "libxgc2_xrpc_%s %d %s (>= %s)\n" % (component, generation, runtime, version)
            headers = installed / "usr/include/xgc2/xrpc"
            for header in sorted(headers.glob("*")):
                copy_link(header, roots[dev] / "usr/include/xgc2/xrpc")
                accounted.add(header)
            for cmake in sorted((installed / cmake_relative).glob("*")):
                copy_link(cmake, roots[dev] / cmake_relative)
                accounted.add(cmake)
        if package["root"]:
            for cmake in sorted((stage / "config" / cmake_relative).glob("*")):
                copy_link(cmake, roots[dev] / cmake_relative)
                accounted.add(cmake)
    everything = {path for path in stage.rglob("*") if path.is_file() or path.is_symlink()}
    if everything != accounted:
        raise ValueError("the install tree has files no package takes: " +
                         ", ".join(sorted(str(p.relative_to(stage)) for p in everything - accounted)))
    for runtime in shlibs:
        (roots[runtime] / "DEBIAN/shlibs").write_text(shlibs[runtime])
        # ldconfig is run only when dpkg actually installs/removes the runtime package.
        (roots[runtime] / "DEBIAN/triggers").write_text("activate-noawait ldconfig\n")
    deps_work = work / "shlibdeps"
    (deps_work / "debian").mkdir(parents=True)
    (deps_work / "debian/control").write_text("Source: xgc-xrpc\nSection: libs\nPriority: optional\nMaintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>\n\n" +
        "\n".join("Package: " + name + "\nArchitecture: any\n" for name in shlibs))
    (deps_work / "debian/shlibs.local").write_text("".join(shlibs.values()))
    search = [roots[name] / lib_relative for name in shlibs]
    result = []
    for package in packages:
        for name in (package["runtime"], package["dev"]):
            runtime = name == package["runtime"]
            if runtime:
                argv = ["dpkg-shlibdeps", "-O", "-x" + name]
                argv += ["-l" + str(path) for path in search]
                argv += ["-S" + str(Path(p).resolve()) for p in args.shlibdeps_package_root]
                argv += ["-l" + str(Path(p).resolve()) for p in args.shlibdeps_library_path]
                argv += ["-e" + str(roots[name] / lib_relative / ("libxgc2_xrpc_" + c + ".so." + sdk_version)) for c in package["components"]]
                depends = run(argv, cwd=deps_work, capture=True)
                if not depends.startswith("shlibs:Depends=") or not depends.split("=", 1)[1]:
                    raise ValueError("dpkg-shlibdeps produced no runtime dependencies")
                depends = depends.split("=", 1)[1]
            else:
                depends = ", ".join([package["runtime"] + " (= " + version + ")"] +
                                    [item.format(version=version) for item in package["dev_depends"]])
            (roots[name] / "DEBIAN/control").write_text(
                "Package: " + name + "\nVersion: " + version + "\nArchitecture: " + args.architecture +
                "\nMulti-Arch: same\nSection: " + ("libs" if runtime else "libdevel") +
                "\nPriority: optional\nMaintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>\nDepends: " + depends +
                "\nDescription: XGC2 XRPC " + ("native shared library" if runtime else "C++17 development interface") +
                " (" + ", ".join(package["components"]) + ")\n Bounded transport SDK; providers own their domain and lifecycle.\n")
            doc = roots[name] / "usr/share/doc" / name
            doc.mkdir(parents=True)
            apache_text = read_apache_license(source)
            cp_chunks = [
                "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/",
                "Upstream-Name: xgc-xrpc",
                "Upstream-Contact: XGroundControl Maintainers <apt@xgroundcontrol.com>",
                "Source: https://github.com/XGroundControl/xgc-xrpc",
                "",
                "Files: *",
                "Copyright: 2026 XGC Team",
                "License: Apache-2.0",
                "Comment: Dynamically linked system libraries (OpenSSL, gRPC, Protobuf, glibc,",
                " libstdc++) are declared in Depends and remain under their own Debian licenses.",
                _dep5_body(apache_text),
            ]
            if name == "libxgc-xrpc2":
                if "http" in package["components"]:
                    bsl_text = extract_boost_bsl10()
                    cp_chunks += [
                        "",
                        "Files: third-party/boost-headers/*",
                        "Copyright: Boost contributors (Boost.Asio, Boost.Beast, Boost.PropertyTree)",
                        "License: BSL-1.0",
                        "Comment: Header-only Boost templates compiled into libxgc2_xrpc_http.so.",
                        _dep5_body(bsl_text),
                    ]
                if "json_http" in package["components"]:
                    cp_chunks += ["", extract_nlohmann_json_notice()]
            cp_out = "\n".join(cp_chunks) + "\n"
            if "\r" in cp_out or PLACEHOLDER_RE.search(cp_out):
                raise ValueError(f"generated copyright invalid for {name}")
            (doc / "copyright").write_text(cp_out, encoding="utf-8")
            os.chmod(doc / "copyright", 0o644)
            deb = out / (name + "_" + version + "_" + args.architecture + ".deb")
            run(["dpkg-deb", "--root-owner-group", "--build", roots[name], deb])
            result.append({"kind": "deb", "path": deb.name, "package": name, "depends": depends})
    return result, abi


def pack_npm(directory, out, name, sdk_version):
    pack = run(["npm", "pack", "--offline", "--ignore-scripts", "--json", "--pack-destination", out],
               cwd=directory, capture=True)
    metadata = json.loads(pack)[0]
    if metadata["name"] != name or metadata["version"] != sdk_version:
        raise ValueError(name + " manifest version differs from the product version")
    return metadata["filename"]


def prune_python_install(site):
    """Remove staging-only files and their exact entries in pip's install records."""
    removed = set()
    for path in site.glob("*.dist-info/direct_url.json"):
        removed.add(path.relative_to(site).as_posix())
        path.unlink()
    # pip --target collects console entry points under site/bin but records
    # them relative to the usual interpreter install layout.
    scripts = site / "bin"
    if scripts.is_dir():
        for script in scripts.iterdir():
            if not script.is_file() or script.is_symlink():
                raise ValueError("unexpected Python script layout: " + script.name)
            removed.add("../../bin/" + script.name)
        shutil.rmtree(scripts)
    for record in sorted(site.glob("*.dist-info/RECORD")):
        with record.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        kept = []
        for row in rows:
            if len(row) != 3 or not row[0]:
                raise ValueError("malformed Python install record: " + str(record))
            name = row[0]
            if name in removed:
                continue
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or not (site / relative).is_file():
                raise ValueError("invalid installed Python file: " + name)
            kept.append(row)
        if len(kept) != len(rows):
            with record.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream).writerows(kept)


def build_python_deb(args, wheel, work, out, version, apache_license_text=None):
    """Package the wheel and offline dependencies in a system-Python virtual environment."""
    name = "python3-xgc-xrpc"
    root = work / "deb-roots" / name
    (root / "DEBIAN").mkdir(parents=True)
    python_version = run([args.python, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"], capture=True)
    private = root / "usr/lib/xgc2/xrpc/python"
    run([args.python, "-m", "venv", "--system-site-packages", "--without-pip", "--symlinks", private])
    site = private / "lib" / ("python" + python_version) / "site-packages"
    # Shell activation embeds the build path and is not a consumer interface.
    for path in (private / "bin").iterdir():
        if path.name != "python3":
            path.unlink()
    (private / "lib64").unlink(missing_ok=True)
    # Python >=3.11 can include the build command and path in this file.
    (private / "pyvenv.cfg").write_text("home = /usr/bin\ninclude-system-site-packages = true\nversion = " + python_version + "\n")
    report = work / "python-deb-install.json"
    run([args.python, "-m", "pip", "install", "--no-index", "--only-binary=:all:",
         "--ignore-installed", "--no-compile", "--find-links", args.wheelhouse,
         "--target", site, "--report", report, wheel],
        env={"PYTHONPATH": "", "PYTHONNOUSERSITE": "1", "PIP_CONFIG_FILE": "/dev/null"})
    prune_python_install(site)
    next_python = python_version.split(".")
    next_python = next_python[0] + "." + str(int(next_python[1]) + 1)
    (root / "DEBIAN/control").write_text(
        "Package: " + name + "\nVersion: " + version + "\nArchitecture: " + args.architecture +
        "\nSection: python\nPriority: optional\nMaintainer: XGroundControl Maintainers <apt@xgroundcontrol.com>\n"
        "Depends: python3 (>= " + python_version + "), python3 (<< " + next_python + ")\nDescription: XGC2 Python XRPC runtime\n"
        " Private Python SDK and offline dependency closure using the system interpreter.\n")
    deb = out / (name + "_" + version + "_" + args.architecture + ".deb")
    installed = json.loads(report.read_text())["install"]
    dependencies = [{"name": item["metadata"]["name"], "version": item["metadata"]["version"],
                     "sha256": item["download_info"]["archive_info"]["hashes"]["sha256"]} for item in installed]
    # The SDK's one build image already owns this hash lock; do not duplicate it
    # or install unrelated lock entries into the consumer's private environment.
    lock = args.wheel_lock.read_text()
    locked = {}
    for block in re.split(r"(?m)^(?=[A-Za-z0-9][A-Za-z0-9_.-]*==)", lock):
        match = re.match(r"([A-Za-z0-9_.-]+)==([^\s\\]+)", block)
        if match:
            key = re.sub(r"[-_.]+", "-", match.group(1)).lower()
            locked[key] = (match.group(2), set(re.findall(r"--hash=sha256:([0-9a-f]{64})", block)))
    for item in dependencies:
        key = re.sub(r"[-_.]+", "-", item["name"]).lower()
        if key == "xgc2-xrpc":
            if item["sha256"] != digest(wheel):
                raise ValueError("installed Python SDK differs from its wheel")
        elif key not in locked or item["version"] != locked[key][0] or item["sha256"] not in locked[key][1]:
            raise ValueError("Python dependency does not match the build image lock: " + key)
    write_python_copyright(site, root / "usr/share/doc" / name, apache_license_text or read_apache_license(ROOT))
    run(["dpkg-deb", "--root-owner-group", "--build", root, deb])
    return {"kind": "python-deb", "path": deb.name, "package": name,
            "wheel_sha256": digest(wheel), "dependency_lock_sha256": digest(args.wheel_lock), "dependencies": dependencies}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new directory outside the source checkout")
    parser.add_argument("--distribution", choices=ABI["distributions"], required=True)
    parser.add_argument("--architecture", choices=ABI["architectures"], required=True)
    parser.add_argument("--language", choices=LANGUAGES, action="append",
                        help="default: every language the distribution ships (Bionic: only the C++ udp component)")
    parser.add_argument("--cpp-components", help="comma-separated C++ components (default: every component of the distribution)")
    parser.add_argument("--cxx", default=os.environ.get("CXX", "c++"))
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--wheelhouse", type=Path, default=Path(os.environ.get("XGC2_WHEELHOUSE", "/opt/xgc2/python-xrpc-wheels")))
    parser.add_argument("--wheel-lock", type=Path, default=Path(os.environ.get("XGC2_WHEEL_LOCK", "/opt/xgc2/python-xrpc.lock")))
    parser.add_argument("--cmake-prefix", action="append", default=[])
    parser.add_argument("--shlibdeps-package-root", action="append", default=[], help="preprovisioned dependency data + DEBIAN metadata (local isolated validation)")
    parser.add_argument("--shlibdeps-library-path", action="append", default=[])
    parser.add_argument("--release-source-sha", help="require a clean exact committed source for a release candidate")
    parser.add_argument("--node-tarball", type=Path, help="local probe: install an exact committed npm artifact instead of the working Node tree")
    parser.add_argument("--node-tarball-sha256")
    parser.add_argument("--node-source-sha")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--source-date-epoch", type=int, default=int(os.environ.get("SOURCE_DATE_EPOCH", "0")))
    args = parser.parse_args()
    if args.source_date_epoch < 0:
        raise ValueError("SOURCE_DATE_EPOCH must be nonnegative")
    out = args.output.resolve()
    if out == ROOT or ROOT in out.parents or out.exists():
        raise ValueError("output must be a new directory outside the checkout")
    if system_suite() != args.distribution:
        raise ValueError("build suite must match /etc/os-release; no cross-suite relabeling")
    actual_arch = run(["dpkg", "--print-architecture"], capture=True)
    if actual_arch != args.architecture:
        raise ValueError("native build architecture must match the requested cell")
    shipped = suite_languages(args.distribution)
    languages = sorted(set(args.language or shipped))
    if not set(languages) <= set(shipped):
        raise ValueError(args.distribution + " ships only: " + ", ".join(shipped))
    suite_components = suite_cpp_components(args.distribution)
    components = args.cpp_components.split(",") if args.cpp_components else suite_components
    if not set(components) <= set(suite_components):
        raise ValueError(args.distribution + " ships only the C++ components: " + ", ".join(suite_components))
    if any((args.node_tarball, args.node_tarball_sha256, args.node_source_sha)):
        if not all((args.node_tarball, args.node_tarball_sha256, args.node_source_sha)) or "node" not in languages or args.release_source_sha:
            raise ValueError("pinned Node artifact requires tarball, SHA256 and exact Node commit; local probes only")
        if not re.fullmatch(r"[0-9a-f]{64}", args.node_tarball_sha256) or args.node_tarball.is_symlink() or digest(args.node_tarball) != args.node_tarball_sha256:
            raise ValueError("pinned Node npm artifact SHA256 mismatch")
        verify_source_tar(args.node_tarball, args.node_source_sha)
    source_sha = None
    committed = {}
    if args.release_source_sha:
        if not re.fullmatch(r"[0-9a-f]{40}", args.release_source_sha):
            raise ValueError("release source SHA must be a full lowercase commit ID")
        source_sha = run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture=True)
        if source_sha != args.release_source_sha or run(["git", "status", "--porcelain"], cwd=ROOT, capture=True):
            raise ValueError("release candidate requires clean exact-source checkout")
        if languages != shipped or components != suite_components:
            raise ValueError("release candidate requires every SDK and C++ component the distribution ships")
        if args.cmake_prefix or args.shlibdeps_package_root or args.shlibdeps_library_path:
            raise ValueError("release toolchains must be installed in the controlled image; local dependency extraction is not release evidence")
        tree = run(["git", "ls-tree", "-rz", source_sha], cwd=ROOT, capture=True)
        for record in tree.split("\0"):
            if record:
                identity, name = record.split("\t", 1)
                mode, kind, oid = identity.split()
                if kind == "blob" and mode in ("100644", "100755"):
                    committed[name] = oid
    product = ".xgc2/product.yml"
    if (ROOT / ".xgc2/release.yml").is_file():
        if (ROOT / product).exists():
            raise ValueError("multiple package manifests")
        product = ".xgc2/release.yml"
    text = (ROOT / product).read_text()
    product_version = re.search(r"^version: (\S+)$", text, re.M).group(1)
    sdk_version = product_version.split("-", 1)[0]
    version = product_version + "~" + args.distribution
    out.mkdir(parents=True)
    work = out / "work"
    source = work / "source"
    source.mkdir(parents=True)
    inputs = {}
    # Every selected language is snapshotted before any compiler/backend is invoked.
    for directory in languages + ["contracts", "packaging", "tools", ".xgc2"]:
        for path in source_files(ROOT / directory):
            relative = path.relative_to(ROOT)
            if source_sha and str(relative) not in committed:
                continue
            target = source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            inputs[str(relative)] = digest(target)
    for name in ("CMakeLists.txt", "LICENSE", product, "packaging/runtime-abi.json"):
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
        inputs[name] = digest(target)
    for sdk in set(languages) - {"cpp"}:
        if (source / sdk / "LICENSE").read_bytes() != (source / "LICENSE").read_bytes():
            raise ValueError("SDK license differs from the project license: " + sdk)
    snapshot_id = hashlib.sha256(json.dumps({"files": inputs, "languages": languages,
        "cpp_components": components, "source_date_epoch": args.source_date_epoch,
        "node_artifact_override": {"sha256": args.node_tarball_sha256, "source_sha": args.node_source_sha}},
        sort_keys=True).encode()).hexdigest()
    if source_sha:
        for name in inputs:
            if name not in committed or run(["git", "hash-object", "--no-filters", source / name], cwd=ROOT, capture=True) != committed[name]:
                raise ValueError("build input is not exact committed source: " + name)
    if not args.release_source_sha:
        version = product_version + "+probe." + snapshot_id[:12] + "~" + args.distribution
    evidence = {"schema": "xgc2.xrpc.package-evidence.v1", "created_at": utc_now(),
                "distribution": args.distribution, "architecture": args.architecture,
                "version": product_version, "languages": languages, "cpp_components": components if "cpp" in languages else [],
                "source_files": inputs, "snapshot_id": snapshot_id, "deb_version": version,
                "source_date_epoch": args.source_date_epoch,
        "source_sha": source_sha, "release_candidate": bool(source_sha),
                "artifacts": [], "elf": {}, "trusted_release": False}
    if "cpp" in languages:
        artifacts, evidence["elf"] = build_cpp(args, source, work, out, version, sdk_version, components)
        evidence["artifacts"] += artifacts
    if "python" in languages:
        run([args.python, "-c", "import sys; assert sys.version_info >= (3,8), 'XRPC requires Python >= 3.8'"])
        wheels = work / "wheels"
        wheels.mkdir()
        run([args.python, "-m", "pip", "wheel", "--no-deps", "--no-index", "--no-build-isolation",
             "--wheel-dir", wheels, source / "python"])
        found = list(wheels.glob("xgc2_xrpc-" + sdk_version + "-*.whl"))
        if len(found) != 1:
            raise ValueError("expected one exact-version Python wheel")
        shutil.copy2(found[0], out / found[0].name)
        evidence["artifacts"].append({"kind": "python", "path": found[0].name})
        evidence["artifacts"].append(build_python_deb(args, found[0], work, out, version, read_apache_license(source)))
    if "go" in languages:
        name = "xgc2-xrpc-go-" + sdk_version + ".tar.gz"
        tar_source(source / "go", out / name, "go", args.source_date_epoch)
        evidence["artifacts"].append({"kind": "go", "path": name})
    if "rust" in languages:
        cargo_target = work / "cargo-target"
        run(["cargo", "package", "--offline", "--locked", "--no-verify", "--allow-dirty", "--manifest-path",
             source / "rust/Cargo.toml", "--target-dir", cargo_target])
        crate = cargo_target / "package" / ("xgc2-xrpc-" + sdk_version + ".crate")
        shutil.copy2(crate, out / crate.name)
        evidence["artifacts"].append({"kind": "rust", "path": crate.name})
    if "node" in languages:
        node_sha = args.node_source_sha or source_sha
        if args.node_tarball:
            name = "xgc2-xrpc-" + sdk_version + ".tgz"
            shutil.copyfile(args.node_tarball, out / name)
            if digest(out / name) != args.node_tarball_sha256:
                raise ValueError("pinned Node artifact changed while copying")
            lock = work / "committed-node-package-lock.json"
            lock.write_text(run(["git", "show", node_sha + ":node/package-lock.json"], cwd=ROOT, capture=True) + "\n")
        else:
            name = pack_npm(source / "node", out, NODE.npm_name, sdk_version)
            lock = source / "node/package-lock.json"
        evidence["artifacts"].append({"kind": "node", "path": name, "node_source_sha": node_sha})
        evidence["artifacts"].append(build_node_deb(NODE, out / name, lock, work, out, version, sdk_version,
                                                   args.source_date_epoch, node_sha, license_file=source / "LICENSE"))
    if "ts" in languages:
        # The package is built TypeScript: install the locked compiler from the npm cache,
        # compile, then pack. Neither step runs a lifecycle script.
        typescript = source / "ts"
        run(["npm", "ci", "--offline", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=typescript)
        run(["npm", "run", "build"], cwd=typescript)
        name = pack_npm(typescript, out, TS.npm_name, sdk_version)
        evidence["artifacts"].append({"kind": "ts", "path": name, "node_source_sha": source_sha})
        evidence["artifacts"].append(build_node_deb(TS, out / name, None, work, out, version, sdk_version,
                                                   args.source_date_epoch, source_sha, license_file=source / "LICENSE"))
    for artifact in evidence["artifacts"]:
        artifact["sha256"] = digest(out / artifact["path"])
        artifact["bytes"] = (out / artifact["path"]).stat().st_size
    evidence["toolchain"] = {"python": run([args.python, "--version"], capture=True),
                             "cxx": run([args.cxx, "--version"], capture=True).splitlines()[0] if "cpp" in languages else None,
                             "cmake": run(["cmake", "--version"], capture=True).splitlines()[0] if "cpp" in languages else None,
                             "node": run(["node", "--version"], capture=True) if {"node", "ts"} & set(languages) else None,
                             "npm": run(["npm", "--version"], capture=True) if {"node", "ts"} & set(languages) else None}
    if source_sha:
        if run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture=True) != source_sha or run(["git", "status", "--porcelain"], cwd=ROOT, capture=True):
            raise ValueError("source changed while constructing release artifacts")
        if any(digest(ROOT / name) != value for name, value in inputs.items()):
            raise ValueError("source bytes changed while constructing release artifacts")
    write_json(out / "package-evidence.json", evidence)
    print("Package evidence: " + str(out / "package-evidence.json"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, AttributeError) as error:
        sys.exit(str(error))
