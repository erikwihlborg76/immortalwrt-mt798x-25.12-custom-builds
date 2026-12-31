#!/usr/bin/env python3
"""Plan firmware builds, validate opt-in wireless stacks and report installed components."""

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from urllib.request import urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "defconfig/wireless/profiles.json"
SPECS = json.loads(MANIFEST.read_text(encoding="utf-8"))
STANDARD_DEFCONFIGS = {
    "glinet_gl-mt3000": "mt7981-ax3000.config",
    "zyxel_ex5601-t0-ubootmod": "mt7986-ax6000.config",
}
DRIVERS = Path("package/mtk/drivers")
PATCH_PATH = DRIVERS / "mt_wifi/patches-7672"
LOCK_NAME = "wireless-stack-lock.json"
ROLES = ("ap", "router")
LAN_PREFIXES = ("10.0.0", "10.0.1", "10.0.2")
SQM = ("luci-app-sqm", "sqm-scripts", "tc-full", "kmod-sched-cake", "kmod-ifb", "kmod-sched-core")
WIRELESS = ("kmod-mt_wifi", "kmod-warp", "kmod-conninfra", "wifi-dats",
            "mtwifi-cfg-ucode", "luci-app-mtwifi-cfg")
COMPONENTS_FILE = "build-components.json"
DEVICE_TITLES = {"glinet_gl-mt3000": "GL.iNet GL-MT3000", "zyxel_ex5601-t0-ubootmod": "Zyxel EX5601-T0"}
RELEASE_COMPONENTS = (
    ("kmod-mt_wifi", "MediaTek Wi-Fi host driver (`mt_wifi`)", "Manages the radios and Wi-Fi client connections."),
    ("radio_firmware", "Wi-Fi radio firmware", "Chipset-specific firmware that runs on the radio. The date identifies the firmware bundle."),
    ("kmod-warp", "MediaTek WARP", "Wi-Fi hardware offload. The date identifies the WARP package, which includes offload firmware."),
    ("kmod-conninfra", "MediaTek Conninfra", "Supports initialization of connectivity hardware in the chipset."),
    ("kernel", "Linux kernel", "Provides the networking stack and Ethernet drivers."),
    ("kmod-mediatek_hnat", "MediaTek HNAT", "Hardware flow offload can reduce CPU load during routing."),
    ("sqm-scripts", "Smart Queue Management (SQM)", "Traffic shaping can reduce latency under load when configured."),
    ("kmod-sched-cake", "CAKE queue scheduler", "Manages queue delay and shares bandwidth between flows."),
)
HEX = r"[a-f0-9]{64}"
PATCH_MEMBER = re.compile(r"patches-7672/[0-9]{3}-[A-Za-z0-9_.-]+\.patch")
CONFIG_LINE = re.compile(r"^(?:CONFIG_([^=\s]+)=(.*)|# CONFIG_([^\s]+) is not set)$")
SEED_SYMBOL = re.compile(r"^(?:# )?CONFIG_([^=\s]+)(?:=| is not set$)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    return digest.hexdigest()


def check_hash(path, expected):
    require(file_hash(path) == expected, f"SHA-256 mismatch for {path}")


def git(tree, *args):
    return subprocess.check_output(["git", "-C", str(tree), *args], text=True).strip()


def choose(options, requested, label):
    require(requested == "all" or requested in options, f"Unsupported {label}: {requested}")
    return list(options) if requested == "all" else [requested]


def plan(profile, device, role, lan_prefix, config_dir, standard_ref, *, archive_date=None):
    require(profile in SPECS["profiles"], f"Unsupported wireless profile: {profile}")
    devices = [path.stem for path in sorted(config_dir.glob("*.config"))
               if path.stem != "mt798x_baseline" and path.is_file()]
    selected = choose(devices, device, "device")
    require(selected, f"No device configs found in {config_dir}")
    experimental = profile != "standard"
    if experimental:
        require(all(name in SPECS["devices"] for name in selected),
                "The selected devices lack an experimental wireless profile")
    matrix = {
        "profile": selected,
        "variant": choose(ROLES, role, "role"),
        "lan_prefix": choose(LAN_PREFIXES, lan_prefix, "LAN prefix"),
    }
    count = len(selected) * len(matrix["variant"]) * len(matrix["lan_prefix"])
    single_artifact = ""
    if count == 1 and archive_date is not None:
        single_artifact = artifact_name(selected[0], matrix["variant"][0], matrix["lan_prefix"][0],
                                        profile, archive_date)
    return {
        "matrix": json.dumps(matrix, separators=(",", ":")),
        "count": count,
        "wireless_profile": profile,
        "upstream_ref": SPECS["upstream_commit"] if experimental else standard_ref,
        "single_artifact": single_artifact,
    }


def artifact_name(device, role, prefix, profile, date):
    require(profile in SPECS["profiles"], f"Unsupported wireless profile: {profile}")
    require(role in ROLES and prefix in LAN_PREFIXES and re.fullmatch(r"[0-9]{6}", date),
            "Invalid firmware artifact role, prefix or date")
    model = device.partition("_")[2] or device
    layout = "ubootmod" if model.endswith("-ubootmod") else "standard"
    model = model.removesuffix("-ubootmod")
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", model), "Invalid firmware artifact model")
    ip = f"{prefix}.{9 if role == 'ap' else 1}"
    wireless_suffix = "" if profile == "standard" else f"-{profile}"
    return f"{model}-{layout}-{role}-{ip}{wireless_suffix}-{date}"


def parse_config(lines):
    values = {}
    for line in lines:
        match = CONFIG_LINE.fullmatch(line)
        if match:
            name, value, disabled = match.groups()
            values[name or disabled] = value if name else "n"
    return values


def standard_config(tree, device):
    reference = tree / "defconfig" / STANDARD_DEFCONFIGS[device]
    source = parse_config(reference.read_text(encoding="utf-8").splitlines())
    require(source.get(f"TARGET_DEVICE_mediatek_filogic_DEVICE_{device}") == "y",
            f"{reference}: expected the {device} device to be selected")
    chip = SPECS["devices"][device]["chip"].upper()
    overrides = {}
    for prefix in ("MTK_MT_WIFI_DRIVER_VERSION_", f"MTK_MT_WIFI_{chip}_"):
        enabled = [name for name, value in source.items() if name.startswith(prefix) and value.rstrip() == "y"]
        require(len(enabled) == 1, f"{reference}: expected one enabled CONFIG_{prefix}* option, found {enabled}")
        overrides[enabled[0]] = "y"
    path_key = f"MTK_MT_WIFI_FIRMWARE_PATH_{chip}"
    firmware_path = source.get(path_key, "").rstrip()
    require(re.fullmatch(r'"(?:[^"\\]|\\.)*"', firmware_path),
            f"{reference}: expected a quoted CONFIG_{path_key}")
    overrides[path_key] = firmware_path
    return overrides


def experimental_config(device):
    spec = SPECS["devices"][device]
    chip = spec["chip"]
    radio_date = spec["radio_firmware"].rsplit("-", 1)[1]
    return {
        "MTK_MT_WIFI_DRIVER_VERSION_7672": "y",
        "MTK_MT_WIFI_DRIVER_VERSION_7673": "n",
        f"MTK_MT_WIFI_{chip.upper()}_{radio_date}": "y",
        f"MTK_MT_WIFI_FIRMWARE_PATH_{chip.upper()}": json.dumps(spec["radio_firmware"]),
        "WARP_CHIPSET": json.dumps(chip),
    }


def wireless_choice(name):
    return name.startswith(("MTK_MT_WIFI_DRIVER_VERSION_", "MTK_MT_WIFI_FIRMWARE_PATH_")) or bool(
        re.match(r"MTK_MT_WIFI_MT[0-9]{4}_", name)
    )


def merge_config(config, overrides):
    output = []
    for line in config.splitlines():
        symbol = SEED_SYMBOL.match(line)
        if not symbol or not (wireless_choice(symbol[1]) or symbol[1] in overrides):
            output.append(line)
    output.extend(f"# CONFIG_{name} is not set" if value == "n" else f"CONFIG_{name}={value}"
                  for name, value in overrides.items())
    return "\n".join(output) + "\n"


def verify_config_values(actual, expected):
    for name, value in expected.items():
        require(actual.get(name, "n") == value, f"Expanded config requires CONFIG_{name}={value}")
    unexpected = [name for name, value in actual.items()
                  if wireless_choice(name) and value == "y" and expected.get(name) != "y"]
    require(not unexpected, f"Conflicting wireless selections: {unexpected}")


def verify_config(device, config, seed):
    actual = parse_config(config.splitlines())
    expected = experimental_config(device)
    chip = SPECS["devices"][device]["chip"].upper()
    expected.update({f"MTK_CHIP_{chip}": "y", f"MTK_FIRST_IF_{chip}": "y",
                     f"MTK_CONNINFRA_APSOC_{chip}": "y", "MTK_WIFI_FW_BIN_LOAD": "y"})
    expected.update({f"PACKAGE_{name}": "y" for name in (*SQM, *WIRELESS)})
    requested = parse_config(seed.splitlines())
    for name in ("MTK_MEMORY_SHRINK", "MTK_MEMORY_SHRINK_AGGRESS"):
        expected[name] = requested.get(name, "n")
    selected = {name for name, value in actual.items()
                if name.startswith("TARGET_DEVICE_") and value == "y"}
    require(selected == {f"TARGET_DEVICE_mediatek_filogic_DEVICE_{device}"},
            f"Expected exactly one target device ({device}), found {sorted(selected)}")
    verify_config_values(actual, expected)


def package_fields(makefile, fields):
    result = {}
    for field in fields:
        values = re.findall(rf"^{field}[ \t]*:=[ \t]*(\S+)[ \t]*$", makefile, re.MULTILINE)
        require(len(values) == 1, f"Expected one {field} assignment in package Makefile")
        result[field] = values[0]
    return result


def verify_sources(tree, warp):
    wireless = (tree / DRIVERS / "mt_wifi/Makefile").read_text(encoding="utf-8")
    selection = re.search(
        r"^ifeq \(\$\(CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7672\),y\)\n(.*?)^endif",
        wireless, re.MULTILINE | re.DOTALL,
    )
    require(selection, "Pinned source does not define the 7.6.7.2 package selection")
    require(package_fields(selection[1], ("PATCH_DIR",))["PATCH_DIR"] == PATCH_PATH.name,
            "7.6.7.2 no longer uses patches-7672")
    packages = {}
    for name, expected, makefile in (
        ("mt_wifi", SPECS["wifi"], selection[1]),
        ("conninfra", SPECS["conninfra"], (tree / DRIVERS / "conninfra/Makefile").read_text(encoding="utf-8")),
        ("warp", warp, (tree / DRIVERS / "warp/Makefile").read_text(encoding="utf-8")),
    ):
        fields = package_fields(makefile, ("PKG_SOURCE", "PKG_VERSION", "PKG_HASH", "PKG_SOURCE_URL"))
        require((fields["PKG_SOURCE"], fields["PKG_VERSION"], fields["PKG_HASH"]) ==
                (expected["archive"], expected["version"], expected["sha256"]),
                f"{name} package selection disagrees with the pinned wireless profile")
        source_url = fields["PKG_SOURCE_URL"]
        if source_url == "$(REPO_URL)":
            source_url = package_fields(wireless, ("REPO_URL",))["REPO_URL"]
        require(source_url.startswith("https://") and "$" not in source_url,
                f"Expected a literal HTTPS source for {name}")
        if "source_url" in expected:
            require(source_url == expected["source_url"], f"{name} source URL is not the pinned URL")
        packages[name] = dict(expected, source_url=source_url)
    return packages


def verify_baseline(tree, source_lock):
    pinned = SPECS["upstream_commit"]
    require(source_lock["upstream"]["commit"] == pinned and git(tree, "rev-parse", "HEAD") == pinned,
            f"Experimental profiles require Chasey-dev {pinned}; use the pinned ref when locking sources")
    kernel = SPECS["kernel"]
    series, _, release = kernel["version"].rpartition(".")
    text = (tree / f"target/linux/generic/kernel-{series}").read_text(encoding="utf-8")
    require(f"LINUX_VERSION-{series} = .{release}" in text.splitlines() and
            f'LINUX_KERNEL_HASH-{kernel["version"]} = {kernel["sha256"]}' in text.splitlines(),
            f'Experimental bundle requires Linux {kernel["version"]} with its pinned checksum')


def verified_bundle(bundle, directory):
    archive_path = directory / bundle["archive"]
    checksums_path = directory / bundle["checksums"]
    check_hash(archive_path, bundle["sha256"])
    check_hash(checksums_path, bundle["checksums_sha256"])
    checksums = {}
    for line in checksums_path.read_text(encoding="ascii").splitlines():
        parts = re.fullmatch(rf"({HEX})  (\S+)", line)
        require(parts and parts[2] not in checksums, f"Invalid or duplicate bundle checksum: {line}")
        checksums[parts[2]] = parts[1]
    require(checksums.get(bundle["archive"]) == bundle["sha256"], "Bundle checksum list disagrees with pin")
    expected = {name: digest for name, digest in checksums.items() if PATCH_MEMBER.fullmatch(name)}
    extras = checksums.keys() - expected.keys() - {bundle["archive"], bundle["archive"].removesuffix(".tar.gz") + "-full.zip"}
    require(not extras and len(expected) == bundle["patch_count"], "Unexpected bundle checksum inventory")
    patches = {}
    root_seen = False
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            if member.isdir() and member.name == "patches-7672" and not root_seen:
                root_seen = True
                continue
            name = member.name
            require(member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and name in expected and name not in patches,
                    f"Unexpected or unsafe patch bundle member: {name}")
            content = archive.extractfile(member).read()
            require(sha256(content) == expected[name], f"Patch checksum mismatch: {name}")
            patches[name] = content
    require(root_seen and patches.keys() == expected.keys(), "Patch bundle is incomplete")
    return patches, expected


def fetch_bundle(bundle, directory):
    base = f'https://github.com/{bundle["repository"]}/releases/download/{bundle["tag"]}'
    for key in ("archive", "checksums"):
        name = bundle[key]
        with urlopen(f"{base}/{name}", timeout=60) as response:
            require(response.geturl().startswith("https://"), "Patch bundle download requires HTTPS")
            data = response.read(1024 * 1024 + 1)
            require(len(data) <= 1024 * 1024, f"Unexpected asset size: {name}")
        (directory / name).write_bytes(data)


def project_patches():
    return {path.relative_to(ROOT).as_posix(): sha256(path.read_text(encoding="utf-8-sig").encode("utf-8"))
            for path in sorted((ROOT / "patches").rglob("*"))
            if path.is_file() and path.suffix in (".patch", ".diff")}


def make_lock(tree, directory, profile, fetch=True):
    source_lock_path = directory / "source-lock.json"
    source_lock = json.loads(source_lock_path.read_text(encoding="utf-8"))
    verify_baseline(tree, source_lock)
    if fetch:
        fetch_bundle(SPECS["bundle"], directory)
    _, checksums = verified_bundle(SPECS["bundle"], directory)
    upstream_packages = verify_sources(tree, SPECS["profiles"]["tw641-warp2025"])
    warp = SPECS["profiles"][profile]
    radio = {}
    for device, spec in SPECS["devices"].items():
        files = tree / DRIVERS / "mt_wifi/files" / spec["radio_firmware"]
        require(files.is_dir(), f"Missing radio firmware directory: {files}")
        inventory = {path.name: file_hash(path) for path in sorted(files.iterdir())
                     if path.is_file() and not path.is_symlink() and path.suffix == ".bin"}
        require(inventory and len(inventory) == len(list(files.iterdir())), f"Invalid radio firmware inventory: {files}")
        radio[device] = dict(spec, files=inventory)
    packages = dict(upstream_packages, warp=warp if "source_url" in warp else upstream_packages["warp"])
    lock = {
        "schema_version": 1,
        "wireless_profile": profile,
        "source_lock_sha256": file_hash(source_lock_path),
        "upstream_commit": source_lock["upstream"]["commit"],
        "kernel": SPECS["kernel"],
        "bundle": dict(SPECS["bundle"], patch_sha256=checksums),
        "packages": packages,
        "radio_firmware": radio,
        "project_commit": git(ROOT, "rev-parse", "HEAD"),
        "project_patch_sha256": project_patches(),
    }
    return lock


def prepare(tree, directory, profile):
    lock = json.loads((directory / LOCK_NAME).read_text(encoding="utf-8"))
    require(lock == make_lock(tree, directory, profile, fetch=False),
            "Wireless stack differs from the shared lock or the project's patch set")
    patches, _ = verified_bundle(lock["bundle"], directory)
    target = tree / PATCH_PATH
    require(target.is_dir() and not target.is_symlink(), f"Missing upstream patch directory: {target}")
    staging = target.with_name(f".{target.name}-{uuid4().hex}")
    staged_patches = staging / "new"
    original = staging / "original"
    staged_patches.mkdir(parents=True)
    try:
        for name, content in patches.items():
            (staged_patches / Path(name).name).write_bytes(content)
        target.rename(original)
        try:
            staged_patches.rename(target)
        except OSError:
            original.rename(target)
            raise
        shutil.rmtree(original)
    finally:
        if not original.exists():
            shutil.rmtree(staging)
    warp = SPECS["profiles"][profile]
    if "source_blob" in warp:
        path = tree / DRIVERS / "warp/Makefile"
        text = path.read_text(encoding="utf-8")
        for field, key in (("PKG_VERSION", "version"), ("PKG_SOURCE", "archive"),
                           ("PKG_HASH", "sha256"), ("PKG_SOURCE_URL", "source_url")):
            text = re.sub(rf"^{field}[ \t]*:=.*$", f"{field}:={warp[key]}", text, flags=re.MULTILINE)
        path.write_text(text, encoding="utf-8")
    require(verify_sources(tree, warp) == lock["packages"], "Prepared package sources differ from the lock")


def verify_downloads(tree, lock):
    require(verify_sources(tree, SPECS["profiles"][lock["wireless_profile"]]) == lock["packages"],
            "Package sources differ from the shared wireless lock")
    for package in lock["packages"].values():
        check_hash(tree / "dl" / package["archive"], package["sha256"])


def image_manifest(directory, device):
    manifests = sorted(directory.glob("*.manifest"))
    require(manifests, f"No package manifest in {directory}")
    matches = [path for path in manifests if path.stem.endswith(f"-{device}")]
    candidates = matches or manifests
    require(len(candidates) == 1, f"No unambiguous package manifest for {device}")
    manifest = candidates[0]
    installed = dict(line.split(" - ", 1) for line in manifest.read_text(encoding="utf-8").splitlines()
                     if " - " in line)
    return manifest, installed


def verify_build(tree, lock, device, role, prefix):
    verify_downloads(tree, lock)
    spec = lock["radio_firmware"][device]
    out = tree / "bin/targets/mediatek/filogic"
    images = sorted(out.glob("*-squashfs-sysupgrade.*"))
    require(len(images) == 1 and images[0].name.endswith(f'-{device}-squashfs-sysupgrade.{spec["image"]}'),
            f"Expected exactly one {device} sysupgrade .{spec['image']} image")
    image_hash = file_hash(images[0])
    image_checksums = (out / "sha256sums").read_text(encoding="utf-8").splitlines()
    require(any(line.split(maxsplit=1) in ([image_hash, images[0].name], [image_hash, "*" + images[0].name])
                for line in image_checksums), "Sysupgrade image checksum is missing or incorrect")
    manifest, installed = image_manifest(out, device)
    require(set((*SQM, *WIRELESS)) <= installed.keys(), "Image manifest is missing required package(s)")
    for package, version in lock["packages"].items():
        name = f"kmod-{package}"
        prefix_version = f'{lock["kernel"]["version"]}.{version["version"]}-r'
        require(installed[name].startswith(prefix_version), f"{name} manifest version differs from the locked stack")
    roots = sorted(path for path in tree.glob("build_dir/target-*/linux-mediatek_filogic/target-dir-*") if path.is_dir())
    if not roots:
        roots = sorted(tree.glob("build_dir/target-*/root-mediatek"))
    require(roots, "No image root filesystem found")
    expected_defaults = (ROOT / "uci-defaults" / role).read_text(encoding="utf-8")
    require(prefix in LAN_PREFIXES, f"Unsupported LAN prefix: {prefix}")
    expected_defaults = re.sub(r"^lan_prefix=.*$", f"lan_prefix='{prefix}'", expected_defaults, flags=re.MULTILINE)
    firmware = dict(spec["files"])
    firmware.update({name: digest for name, digest in lock["packages"]["warp"]["wo_firmware"].items()
                     if name.startswith(spec["chip"][2:] + "_")})
    audit = {"image": images[0].name, "image_sha256": image_hash, "manifest": manifest.name,
             "packages": {name: installed[name] for name in (*WIRELESS, *SQM)}, "roots": {}}
    for root in roots:
        defaults = root / "etc/uci-defaults/99-custom"
        require(defaults.read_text(encoding="utf-8") == expected_defaults, "Image defaults differ from the role and prefix selected")
        for name, digest in firmware.items():
            check_hash(root / "lib/firmware" / name, digest)
        modules = {}
        for name in ("mt_wifi", "mtk_warp", "mtk_warp_proxy", "conninfra"):
            matches = list(root.glob(f'lib/modules/{lock["kernel"]["version"]}/{name}.ko*'))
            require(len(matches) == 1, f"Missing or ambiguous {name} module for the locked kernel")
            modules[matches[0].name] = file_hash(matches[0])
        audit["roots"][root.relative_to(tree).as_posix()] = {
            "firmware_sha256": firmware, "module_sha256": modules, "defaults_sha256": file_hash(defaults)}
    return audit


def collect_components(tree, device):
    manifest, installed = image_manifest(tree / "bin/targets/mediatek/filogic", device)
    require(installed.get("kernel"), f"Missing kernel version in {manifest}")
    config = parse_config((tree / ".config").read_text(encoding="utf-8").splitlines())
    chip = next((name.removeprefix("MTK_FIRST_IF_") for name, value in config.items()
                 if value == "y" and re.fullmatch(r"MTK_FIRST_IF_MT[0-9]{4}", name)), None)
    bundle = None
    if chip and "kmod-mt_wifi" in installed and config.get("MTK_WIFI_FW_BIN_LOAD") == "y":
        bundle = json.loads(config.get(f"MTK_MT_WIFI_FIRMWARE_PATH_{chip}", '""')) or None
    return {
        "schema_version": 1,
        "device": device,
        "chipset": chip,
        "manifest": manifest.name,
        "radio_firmware": bundle,
        "packages": {name: installed[name] for name, _, _ in RELEASE_COMPONENTS if name in installed},
    }


def display_date(version):
    if re.fullmatch(r"[0-9]{8}", version):
        try:
            return date.fromisoformat(f"{version[:4]}-{version[4:6]}-{version[6:]}").isoformat()
        except ValueError:
            pass
    return version


def component_versions(build):
    packages = build["packages"]
    kernel = re.sub(r"-r[0-9]+$", "", packages["kernel"].split("~", 1)[0])
    versions = {name: f"`{version}`" for name, version in packages.items()}
    versions["kernel"] = f"`{kernel}`"
    # OpenWrt prefixes external kernel package versions with the Linux version.
    for package in ("kmod-mt_wifi", "kmod-warp", "kmod-conninfra"):
        match = re.fullmatch(rf"{re.escape(kernel)}\.(.+)-r[0-9]+", packages.get(package, ""))
        if match:
            versions[package] = f"`{display_date(match[1])}`"
    if "kmod-mt_wifi" in packages:
        bundle = build["radio_firmware"]
        if bundle:
            stamped = re.fullmatch(r"mt[0-9]{4}-fw-([0-9]{8})", bundle)
            versions["radio_firmware"] = f"`{display_date(stamped[1]) if stamped else bundle}`"
        else:
            versions["radio_firmware"] = "Bundle unspecified"
    return versions


def component_cell(builds, component):
    archives_by_value = {}
    for archive, versions in builds:
        archives_by_value.setdefault(versions.get(component, "Absent"), []).append(archive)
    if len(archives_by_value) == 1:
        return next(iter(archives_by_value))
    return "<br>".join(f"{value} ({', '.join(archives)})" for value, archives in archives_by_value.items())


def release_components(artifacts):
    devices = {}
    for artifact in sorted(artifacts):
        path = artifact / COMPONENTS_FILE
        build = json.loads(path.read_text(encoding="utf-8"))
        require(build["schema_version"] == 1, f"Unsupported component metadata schema in {path}")
        device = DEVICE_TITLES.get(build["device"], build["device"])
        if build["chipset"]:
            device += f' ({build["chipset"]})'
        devices.setdefault(device, []).append((artifact.name + ".zip", component_versions(build)))
    device_names = sorted(devices)
    headers = ["Component", *device_names, "What it does"]
    lines = ["", "## Wi-Fi and networking components", "",
             "| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)]
    for component, label, description in RELEASE_COMPONENTS:
        values = [component_cell(devices[device], component) for device in device_names]
        lines.append("| " + " | ".join([label, *values, description]) + " |")
    lines.extend(["", "Each firmware ZIP includes `build-components.json` with full package versions and the selected radio firmware bundle ID.", "",
                  "HNAT and SQM depend on runtime configuration. SQM queues start disabled on a clean installation."])
    return "\n".join(lines)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    planning = commands.add_parser("plan")
    planning.add_argument("profile")
    planning.add_argument("device")
    planning.add_argument("role")
    planning.add_argument("lan_prefix")
    planning.add_argument("standard_ref")
    planning.add_argument("--config-dir", type=Path, default=ROOT / "defconfig")
    planning.add_argument("--archive-date")
    naming = commands.add_parser("artifact-name")
    for key in ("device", "role", "lan_prefix", "profile", "date"):
        naming.add_argument(key)
    collection = commands.add_parser("collect-components")
    collection.add_argument("tree", type=Path)
    collection.add_argument("device")
    collection.add_argument("output", type=Path)
    release = commands.add_parser("release-components")
    release.add_argument("artifacts", nargs="+", type=Path)
    for name in ("merge-standard-config", "verify-standard-config"):
        action = commands.add_parser(name)
        action.add_argument("tree", type=Path)
        action.add_argument("device", choices=STANDARD_DEFCONFIGS)
        action.add_argument("config", type=Path)
    for name in ("lock", "prepare", "verify-downloads", "verify-build"):
        action = commands.add_parser(name)
        action.add_argument("tree", type=Path)
        action.add_argument("inputs", type=Path)
        action.add_argument("profile", choices=("tw641-warp2025", "tw641"))
        if name == "lock":
            action.add_argument("--offline", action="store_true", help="Use already downloaded, pinned bundle assets")
        if name == "verify-build":
            action.add_argument("device", choices=SPECS["devices"])
            action.add_argument("role", choices=ROLES)
            action.add_argument("lan_prefix", choices=LAN_PREFIXES)
    for name in ("merge-config", "verify-config"):
        action = commands.add_parser(name)
        action.add_argument("device", choices=SPECS["devices"])
        action.add_argument("config", type=Path)
        if name == "verify-config":
            action.add_argument("seed", type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        for key, value in plan(args.profile, args.device, args.role, args.lan_prefix,
                               args.config_dir, args.standard_ref, archive_date=args.archive_date).items():
            print(f"{key}={value}")
    elif args.command == "artifact-name":
        print(artifact_name(args.device, args.role, args.lan_prefix, args.profile, args.date))
    elif args.command == "collect-components":
        write_json(args.output / COMPONENTS_FILE, collect_components(args.tree, args.device))
    elif args.command == "release-components":
        print(release_components(args.artifacts))
    elif args.command in ("merge-config", "merge-standard-config"):
        overrides = (standard_config(args.tree, args.device) if args.command == "merge-standard-config"
                     else experimental_config(args.device))
        args.config.write_text(merge_config(args.config.read_text(encoding="utf-8"), overrides), encoding="utf-8")
    elif args.command == "verify-standard-config":
        expected = standard_config(args.tree, args.device)
        expected.update({"PACKAGE_kmod-mt_wifi": "y", "MTK_WIFI_FW_BIN_LOAD": "y"})
        verify_config_values(parse_config(args.config.read_text(encoding="utf-8").splitlines()), expected)
    elif args.command == "verify-config":
        verify_config(args.device, args.config.read_text(encoding="utf-8"), args.seed.read_text(encoding="utf-8"))
    elif args.command == "lock":
        write_json(args.inputs / LOCK_NAME, make_lock(args.tree, args.inputs, args.profile, not args.offline))
    elif args.command == "prepare":
        prepare(args.tree, args.inputs, args.profile)
    else:
        lock = json.loads((args.inputs / LOCK_NAME).read_text(encoding="utf-8"))
        require(lock["wireless_profile"] == args.profile, "Unexpected wireless profile in shared lock")
        if args.command == "verify-downloads":
            verify_downloads(args.tree, lock)
        else:
            audit = verify_build(args.tree, lock, args.device, args.role, args.lan_prefix)
            write_json(args.tree / "wireless-build-audit.json", audit)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"Wireless build failed: {error}", file=sys.stderr)
        sys.exit(1)
