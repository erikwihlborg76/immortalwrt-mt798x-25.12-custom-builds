#!/usr/bin/env python3
"""Offline wireless build regression coverage."""

import importlib.util
import io
from pathlib import Path
import shutil
import tarfile
import unittest
from unittest.mock import patch
from uuid import uuid4


SPEC = importlib.util.spec_from_file_location("wireless_build", Path(__file__).with_name("wireless-build.py"))
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)
CONFIG = BUILD.ROOT / "defconfig"
GLINET = "glinet_gl-mt3000"
ZYXEL = "zyxel_ex5601-t0-ubootmod"
REF = "refs/heads/25.12"
STANDARD_RADIO_DATES = {GLINET: "20261117", ZYXEL: "20260601"}


def reference_config(device, radio_date, driver="7673"):
    chip = BUILD.SPECS["devices"][device]["chip"]
    return (f"CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_{device}=y\n"
            f"CONFIG_MTK_MT_WIFI_DRIVER_VERSION_{driver}=y\n"
            f"CONFIG_MTK_MT_WIFI_{chip.upper()}_{radio_date}=y\n"
            f'CONFIG_MTK_MT_WIFI_FIRMWARE_PATH_{chip.upper()}="{chip}-fw-{radio_date}"\n')


class Fixture(unittest.TestCase):
    def setUp(self):
        fixtures = BUILD.ROOT / "logs/wireless-tests"
        fixtures.mkdir(parents=True, exist_ok=True)
        self.root = fixtures / uuid4().hex
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path


class PlanTests(Fixture):
    def test_standard_keeps_ref_and_all_twelve_jobs(self):
        plan = BUILD.plan("standard", "all", "all", "all", CONFIG, REF, archive_date="261223")
        self.assertEqual(plan["wireless_profile"], "standard")
        self.assertEqual(plan["upstream_ref"], REF)
        self.assertEqual(plan["count"], 12)
        self.assertEqual(plan["single_artifact"], "")

    def test_filter_and_pin_both_experiments(self):
        for profile in ("tw641-warp2025", "tw641"):
            plan = BUILD.plan(profile, ZYXEL, "ap", "10.0.2", CONFIG, REF)
            self.assertEqual(plan["matrix"], '{"profile":["zyxel_ex5601-t0-ubootmod"],"variant":["ap"],"lan_prefix":["10.0.2"]}')
            self.assertEqual(plan["count"], 1)
            self.assertEqual(plan["wireless_profile"], profile)
            self.assertEqual(plan["upstream_ref"], BUILD.SPECS["upstream_commit"])

    def test_invalid_inputs_and_empty_matrix(self):
        for filters in (("x", "all", "all", "all"), ("standard", "../fake", "all", "all"),
                        ("standard", "all", "bridge", "all"), ("standard", "all", "all", "10.0.9")):
            with self.subTest(filters=filters), self.assertRaises(ValueError):
                BUILD.plan(*filters, CONFIG, REF)
        self.put("mt798x_baseline.config", "")
        self.put("wireless/nested.config", "")
        with self.assertRaisesRegex(ValueError, "No device configs"):
            BUILD.plan("standard", "all", "all", "all", self.root, REF)
        self.put("other_device.config", "")
        with self.assertRaisesRegex(ValueError, "lack an experimental"):
            BUILD.plan("tw641", "all", "all", "all", self.root, REF)

    def test_artifact_names(self):
        self.assertEqual(BUILD.artifact_name(GLINET, "ap", "10.0.1", "standard", "261223"),
                         "gl-mt3000-standard-ap-10.0.1.9-261223")
        self.assertEqual(BUILD.artifact_name(ZYXEL, "router", "10.0.2", "standard", "261223"),
                         "ex5601-t0-ubootmod-router-10.0.2.1-261223")
        self.assertEqual(BUILD.artifact_name(ZYXEL, "ap", "10.0.0", "tw641", "261223"),
                         "ex5601-t0-ubootmod-ap-10.0.0.9-tw641-261223")
        self.assertEqual(BUILD.artifact_name(GLINET, "ap", "10.0.0", "tw641-warp2025", "261223"),
                         "gl-mt3000-standard-ap-10.0.0.9-tw641-warp2025-261223")

    def test_single_artifact_download_uses_the_uploaded_name(self):
        manual_runs = (
            ("tw641-warp2025", ZYXEL, "ap", "10.0.1", "ex5601-t0-ubootmod-ap-10.0.1.9-tw641-warp2025-261223"),
            ("standard", GLINET, "router", "10.0.0", "gl-mt3000-standard-router-10.0.0.1-261223"),
        )
        for profile, device, role, prefix, name in manual_runs:
            with self.subTest(profile=profile):
                plan = BUILD.plan(profile, device, role, prefix, CONFIG, REF, archive_date="261223")
                self.assertEqual(plan["count"], 1)
                self.assertEqual(plan["single_artifact"], name)


class StandardConfigTests(Fixture):
    def test_imports_only_wireless_selections_from_each_upstream_device_config(self):
        profiles = ((GLINET, "mt7981-ax3000.config", "MT7981", "7851", "20270102"),
                    (ZYXEL, "mt7986-ax6000.config", "MT7986", "7852", "20270103"))
        for device, name, _, driver, radio_date in profiles:
            self.put("defconfig/" + name, reference_config(device, radio_date, driver) + "CONFIG_PACKAGE_htop=y\n")
        for device, _, chip, driver, radio_date in profiles:
            with self.subTest(device=device):
                original = reference_config(device, "20250408", "7672") + "CONFIG_MTK_MEMORY_SHRINK=y\n"
                upstream = BUILD.standard_config(self.root, device)
                config = BUILD.merge_config(original, upstream)
                actual = BUILD.parse_config(config.splitlines())
                self.assertEqual(upstream, {
                    f"MTK_MT_WIFI_DRIVER_VERSION_{driver}": "y",
                    f"MTK_MT_WIFI_{chip}_{radio_date}": "y",
                    f"MTK_MT_WIFI_FIRMWARE_PATH_{chip}": f'"{chip.lower()}-fw-{radio_date}"',
                })
                self.assertEqual({name: value for name, value in actual.items() if BUILD.wireless_choice(name)},
                                 upstream)
                self.assertEqual(actual["MTK_MEMORY_SHRINK"], "y")
                self.assertNotIn("PACKAGE_htop", actual)
                BUILD.verify_config_values(actual, upstream)

    def test_rejects_missing_or_ambiguous_upstream_selections(self):
        original = reference_config(GLINET, "20261117")
        reference = "defconfig/mt7981-ax3000.config"
        with self.assertRaises(FileNotFoundError):
            BUILD.standard_config(self.root, GLINET)
        for config, message in (
            (original.replace(GLINET, ZYXEL), "expected the glinet_gl-mt3000 device"),
            (original.replace("CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7673=y\n", ""), "DRIVER_VERSION_"),
            (original + "CONFIG_MTK_MT_WIFI_DRIVER_VERSION_9999=y\n", "DRIVER_VERSION_"),
            (original + "CONFIG_MTK_MT_WIFI_MT7981_20261222=y\n", "MT_WIFI_MT7981_"),
            (original.replace('"mt7981-fw-20261117"', "y"), "FIRMWARE_PATH_MT7981"),
        ):
            with self.subTest(message=message):
                self.put(reference, config)
                with self.assertRaisesRegex(ValueError, message):
                    BUILD.standard_config(self.root, GLINET)

    def test_expanded_config_rejects_dropped_or_conflicting_upstream_choices(self):
        reference = reference_config(ZYXEL, "20260601")
        self.put("defconfig/mt7986-ax6000.config", reference)
        expected = BUILD.standard_config(self.root, ZYXEL)
        expanded = BUILD.parse_config(reference.splitlines())
        for key in expected:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, f"Expanded config requires CONFIG_{key}"):
                BUILD.verify_config_values({name: value for name, value in expanded.items() if name != key}, expected)
        expanded["MTK_MT_WIFI_MT7986_20240823"] = "y"
        with self.assertRaisesRegex(ValueError, "Conflicting wireless selections"):
            BUILD.verify_config_values(expanded, expected)


class ConfigTests(unittest.TestCase):
    def config(self, device):
        seed = (CONFIG / f"{device}.config").read_text(encoding="utf-8")
        baseline = (CONFIG / "mt798x_baseline.config").read_text(encoding="utf-8")
        dependencies = "".join(f"CONFIG_PACKAGE_{name}=y\n" for name in (*BUILD.SQM, *BUILD.WIRELESS))
        return seed, baseline + "\n" + seed + "\n" + dependencies

    def test_overlay_changes_only_wireless_choices(self):
        for device in (GLINET, ZYXEL):
            with self.subTest(device=device):
                seed, original = self.config(device)
                config = BUILD.merge_config(original, BUILD.experimental_config(device))
                BUILD.verify_config(device, config, seed)
                before = BUILD.parse_config(original.splitlines())
                after = BUILD.parse_config(config.splitlines())
                for name, value in before.items():
                    if not BUILD.wireless_choice(name):
                        self.assertEqual(after[name], value, name)
                self.assertEqual(config.count("CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7673"), 1)
                self.assertNotIn("20260601", config)
                self.assertNotIn("20250408", config)

    def test_expanded_config_rejects_dropped_and_conflicting_symbols(self):
        seed, original = self.config(GLINET)
        config = BUILD.merge_config(original, BUILD.experimental_config(GLINET))
        for fragment in ("CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7672=y",
                         "CONFIG_MTK_MT_WIFI_MT7981_20240823=y",
                         'CONFIG_WARP_CHIPSET="mt7981"', "CONFIG_MTK_MEMORY_SHRINK_AGGRESS=y",
                         "CONFIG_PACKAGE_kmod-warp=y", "CONFIG_PACKAGE_luci-app-sqm=y"):
            with self.subTest(fragment=fragment), self.assertRaisesRegex(ValueError, "Expanded config requires"):
                BUILD.verify_config(GLINET, config.replace(fragment, ""), seed)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            BUILD.verify_config(GLINET, config + f"CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_{ZYXEL}=y\n", seed)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            BUILD.verify_config(GLINET, config + "CONFIG_MTK_MT_WIFI_MT7981_20250408=y\n", seed)


class ReleaseComponentsTests(Fixture):
    def build(self, device, role, prefix, profile, **package_overrides):
        tree = self.root / BUILD.artifact_name(device, role, prefix, profile, "261223")
        config = (CONFIG / "mt798x_baseline.config").read_text(encoding="utf-8") + "\n"
        config += (CONFIG / f"{device}.config").read_text(encoding="utf-8")
        if profile == "standard":
            self.put(tree / "defconfig" / BUILD.STANDARD_DEFCONFIGS[device],
                     reference_config(device, STANDARD_RADIO_DATES[device]))
            overrides = BUILD.standard_config(tree, device)
        else:
            overrides = BUILD.experimental_config(device)
        self.put(tree / ".config", BUILD.merge_config(config, overrides))
        driver = "7.6.7.3" if profile == "standard" else "7.6.7.2"
        warp = "20231229" if profile == "tw641" else "20250408"
        packages = {
            "kernel": "6.12.118~abcdef-r1",
            "kmod-mt_wifi": f"6.12.118.{driver}-r2",
            "kmod-warp": f"6.12.118.{warp}-r1",
            "kmod-conninfra": "6.12.118.20231229-r1",
            "kmod-mediatek_hnat": "6.12.118-r1",
            "sqm-scripts": "1.7.2-r1",
            "kmod-sched-cake": "6.12.118-r1",
        }
        packages.update(package_overrides)
        output = tree / "bin/targets/mediatek/filogic"
        self.put(output / "openwrt-mediatek-filogic.manifest", "kernel - 6.12.10-r1\n")
        self.put(output / f"openwrt-mediatek-filogic-{device}.manifest",
                 "".join(f"{name} - {version}\n" for name, version in packages.items() if version is not None))
        return tree

    def collect(self, tree, device):
        components = BUILD.collect_components(tree, device)
        BUILD.write_json(tree / BUILD.COMPONENTS_FILE, components)
        return components

    def test_standard_full_matrix_lists_one_column_per_device(self):
        artifacts = []
        for device in (GLINET, ZYXEL):
            for role in BUILD.ROLES:
                for prefix in BUILD.LAN_PREFIXES:
                    artifact = self.build(device, role, prefix, "standard")
                    components = self.collect(artifact, device)
                    self.assertTrue(components["manifest"].endswith(f"-{device}.manifest"))
                    self.assertEqual(components["packages"]["kmod-mt_wifi"], "6.12.118.7.6.7.3-r2")
                    artifacts.append(artifact)
        notes = BUILD.release_components(artifacts)
        self.assertIn("| Component | GL.iNet GL-MT3000 (MT7981) | Zyxel EX5601-T0 (MT7986) |", notes)
        self.assertIn("| MediaTek Wi-Fi host driver (`mt_wifi`) | `7.6.7.3` | `7.6.7.3` |", notes)
        self.assertIn("| Wi-Fi radio firmware | `2026-11-17` | `2026-06-01` |", notes)
        self.assertIn("| Linux kernel | `6.12.118` | `6.12.118` |", notes)
        self.assertIn("| MediaTek HNAT | `6.12.118-r1` | `6.12.118-r1` |", notes)
        self.assertIn("| Smart Queue Management (SQM) | `1.7.2-r1` | `1.7.2-r1` |", notes)
        self.assertIn("| CAKE queue scheduler | `6.12.118-r1` | `6.12.118-r1` |", notes)
        self.assertNotIn("<br>", notes)

    def test_single_device_experimental_release_uses_built_versions(self):
        for device, chipset, other in ((GLINET, "mt7981", "Zyxel"), (ZYXEL, "mt7986", "GL.iNet")):
            for profile, warp in (("tw641", "2023-12-29"), ("tw641-warp2025", "2025-04-08")):
                with self.subTest(device=device, profile=profile):
                    artifact = self.build(device, "ap", "10.0.1", profile)
                    components = self.collect(artifact, device)
                    self.assertEqual(components["radio_firmware"], f"{chipset}-fw-20240823")
                    notes = BUILD.release_components([artifact])
                    self.assertIn("| MediaTek Wi-Fi host driver (`mt_wifi`) | `7.6.7.2` |", notes)
                    self.assertIn("| Wi-Fi radio firmware | `2024-08-23` |", notes)
                    self.assertIn(f"| MediaTek WARP | `{warp}` |", notes)
                    self.assertIn("| MediaTek Conninfra | `2023-12-29` |", notes)
                    self.assertNotIn(other, notes)

    def test_release_identifies_variants_when_component_values_differ(self):
        ap = self.build(GLINET, "ap", "10.0.0", "standard")
        router = self.build(GLINET, "router", "10.0.0", "standard", **{"kmod-warp": None})
        self.collect(ap, GLINET)
        self.collect(router, GLINET)
        notes = BUILD.release_components([router, ap])
        self.assertIn(f"| MediaTek WARP | `2025-04-08` ({ap.name}.zip)<br>Absent ({router.name}.zip) |", notes)
        self.assertIn("| Wi-Fi radio firmware | `2026-11-17` |", notes)

    def test_release_reports_unspecified_radio_bundle(self):
        tree = self.build(GLINET, "ap", "10.0.0", "standard")
        config = tree / ".config"
        expanded = config.read_text(encoding="utf-8").replace(
            'CONFIG_MTK_MT_WIFI_FIRMWARE_PATH_MT7981="mt7981-fw-20261117"',
            'CONFIG_MTK_MT_WIFI_FIRMWARE_PATH_MT7981=""',
        )
        config.write_text(expanded, encoding="utf-8")
        self.assertIsNone(self.collect(tree, GLINET)["radio_firmware"])
        notes = BUILD.release_components([tree])
        self.assertIn("| Wi-Fi radio firmware | Bundle unspecified |", notes)
        self.assertIn("| MediaTek WARP | `2025-04-08` |", notes)

    def test_malformed_or_ambiguous_metadata_stops_release(self):
        tree = self.build(GLINET, "ap", "10.0.0", "standard", kernel=None)
        with self.assertRaisesRegex(ValueError, "Missing kernel version"):
            self.collect(tree, GLINET)
        with self.assertRaises(FileNotFoundError):
            BUILD.release_components([tree])
        output = tree / "bin/targets/mediatek/filogic"
        self.put(output / f"another-{GLINET}.manifest", "kernel - 6.12.118-r1\n")
        with self.assertRaisesRegex(ValueError, "No unambiguous package manifest"):
            self.collect(tree, GLINET)


class BundleTests(Fixture):
    name = "patches-7672/001-test.patch"

    def bundle(self, members, inventory=None):
        archive = self.root / "test.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            folder = tarfile.TarInfo("patches-7672/")
            folder.type = tarfile.DIRTYPE
            tar.addfile(folder)
            for name, value in members:
                info = tarfile.TarInfo(name)
                if value is None:
                    info.type = tarfile.SYMTYPE
                    info.linkname = "001-test.patch"
                    tar.addfile(info)
                else:
                    info.size = len(value)
                    tar.addfile(info, io.BytesIO(value))
        digest = BUILD.file_hash(archive)
        inventory = {self.name: BUILD.sha256(b"patch")} if inventory is None else inventory
        checksums = self.put("checksums", f"{digest}  {archive.name}\n" +
                             "".join(f"{sha}  {member}\n" for member, sha in inventory.items()))
        return {"archive": archive.name, "sha256": digest, "checksums": checksums.name,
                "checksums_sha256": BUILD.file_hash(checksums), "patch_count": 1}

    def test_verified_bundle(self):
        spec = self.bundle([(self.name, b"patch")])
        patches, checksums = BUILD.verified_bundle(spec, self.root)
        self.assertEqual(patches, {self.name: b"patch"})
        self.assertEqual(checksums, {self.name: BUILD.sha256(b"patch")})

    def test_invalid_archive_metadata_and_patch_digests(self):
        spec = self.bundle([(self.name, b"patch")])
        for key in ("sha256", "checksums_sha256"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                BUILD.verified_bundle(dict(spec, **{key: "0" * 64}), self.root)
        spec = self.bundle([(self.name, b"changed")])
        with self.assertRaisesRegex(ValueError, "Patch checksum mismatch"):
            BUILD.verified_bundle(spec, self.root)

    def test_rejects_missing_extra_duplicate_and_unsafe_members(self):
        for members in ([], [(self.name, b"patch"), (self.name, b"patch")],
                        [(self.name, None)], [("patches-7672/../outside.patch", b"x")],
                        [("patches-7672\\outside.patch", b"x")],
                        [("/patches-7672/001-test.patch", b"x")],
                        [(self.name, b"patch"), ("patches-7672/002-extra.patch", b"x")]):
            with self.subTest(members=members), self.assertRaises(ValueError):
                BUILD.verified_bundle(self.bundle(members), self.root)

    def test_rejects_unexpected_checksum_entries(self):
        spec = self.bundle([(self.name, b"patch")], {self.name: "a" * 64, "outside.patch": "b" * 64})
        with self.assertRaisesRegex(ValueError, "Unexpected bundle checksum"):
            BUILD.verified_bundle(spec, self.root)


class SourceTests(Fixture):
    def test_rejects_incompatible_commit_and_kernel(self):
        pinned = BUILD.SPECS["upstream_commit"]
        kernel = BUILD.SPECS["kernel"]
        lock = {"upstream": {"commit": pinned}}
        path = self.put("target/linux/generic/kernel-6.12", "LINUX_VERSION-6.12 = .117\n")
        with patch.object(BUILD, "git", return_value=pinned):
            with self.assertRaisesRegex(ValueError, "requires Linux"):
                BUILD.verify_baseline(self.root, lock)
            path.write_text(f'LINUX_VERSION-6.12 = .118\nLINUX_KERNEL_HASH-6.12.118 = {kernel["sha256"]}\n',
                            encoding="utf-8")
            BUILD.verify_baseline(self.root, lock)
        with patch.object(BUILD, "git", return_value="b" * 40), self.assertRaisesRegex(ValueError, pinned):
            BUILD.verify_baseline(self.root, lock)

    def test_checks_resolved_package_identity_even_with_cached_downloads(self):
        def makefile(spec):
            return (f'PKG_SOURCE:={spec["archive"]}\nPKG_VERSION:={spec["version"]}\n'
                    f'PKG_HASH:={spec["sha256"]}\nPKG_SOURCE_URL:=https://example.invalid\n')
        self.put(BUILD.DRIVERS / "mt_wifi/Makefile",
                 "ifeq ($(CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7672),y)\n"
                 + makefile(BUILD.SPECS["wifi"]) + "PATCH_DIR:=patches-7672\nendif\n"
                 "ifeq ($(CONFIG_MTK_MT_WIFI_DRIVER_VERSION_7673),y)\nPKG_SOURCE:=something-else\nendif\n")
        self.put(BUILD.DRIVERS / "conninfra/Makefile", makefile(BUILD.SPECS["conninfra"]))
        upstream = BUILD.SPECS["profiles"]["tw641-warp2025"]
        self.put(BUILD.DRIVERS / "warp/Makefile", makefile(upstream))
        packages = BUILD.verify_sources(self.root, upstream)
        self.assertEqual(packages["mt_wifi"]["version"], "7.6.7.2")
        self.put("dl/" + upstream["archive"], "cached but incorrect bytes")
        lock = {"wireless_profile": "tw641-warp2025", "packages": packages}
        with self.assertRaises(OSError):
            BUILD.verify_downloads(self.root, lock)
        self.put("dl/" + packages["mt_wifi"]["archive"], "cached but incorrect bytes")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            BUILD.verify_downloads(self.root, lock)
        with self.assertRaisesRegex(ValueError, "warp package selection"):
            BUILD.verify_sources(self.root, BUILD.SPECS["profiles"]["tw641"])


class BuildAuditTests(Fixture):
    def test_artifact_audit_checks_packages_images_firmware_and_both_roles(self):
        packages = {"mt_wifi": BUILD.SPECS["wifi"], "conninfra": BUILD.SPECS["conninfra"],
                    "warp": dict(BUILD.SPECS["profiles"]["tw641-warp2025"], wo_firmware={})}
        lock = {"kernel": BUILD.SPECS["kernel"], "packages": packages, "radio_firmware": {}}
        kernel = lock["kernel"]["version"]
        installed = {name: "1-r1" for name in (*BUILD.SQM, *BUILD.WIRELESS)}
        installed.update({f"kmod-{name}": f'{kernel}.{info["version"]}-r1' for name, info in packages.items()})

        with patch.object(BUILD, "verify_downloads"):
            for device, role, extension in ((GLINET, "ap", "bin"), (ZYXEL, "router", "itb")):
                root = self.root / role
                out = root / "bin/targets/mediatek/filogic"
                image = self.put(out / f"test-{device}-squashfs-sysupgrade.{extension}", "image")
                self.put(out / "sha256sums", f"{BUILD.file_hash(image)} *{image.name}\n")
                self.put(out / "test.manifest", "".join(f"{name} - {version}\n" for name, version in installed.items()))
                fs = root / "build_dir/target-test/root-mediatek"
                defaults = (BUILD.ROOT / "uci-defaults" / role).read_text(encoding="utf-8")
                self.put(fs / "etc/uci-defaults/99-custom", defaults.replace("lan_prefix='10.0.0'", "lan_prefix='10.0.2'"))
                firmware = self.put(fs / "lib/firmware/test.bin", "firmware")
                lock["radio_firmware"][device] = dict(BUILD.SPECS["devices"][device],
                                                     files={firmware.name: BUILD.file_hash(firmware)})
                for module in ("mt_wifi", "mtk_warp", "mtk_warp_proxy", "conninfra"):
                    self.put(fs / f"lib/modules/{kernel}/{module}.ko", "module")
                audit = BUILD.verify_build(root, lock, device, role, "10.0.2")
                self.assertEqual(audit["image"], image.name)
                self.assertEqual(len(audit["roots"]["build_dir/target-test/root-mediatek"]["module_sha256"]), 4)
                with self.assertRaisesRegex(ValueError, "role and prefix"):
                    BUILD.verify_build(root, lock, device, role, "10.0.1")
                firmware.write_text("wrong firmware", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    BUILD.verify_build(root, lock, device, role, "10.0.2")


if __name__ == "__main__":
    unittest.main()
