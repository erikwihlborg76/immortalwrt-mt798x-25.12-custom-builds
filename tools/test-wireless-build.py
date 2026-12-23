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
        plan = BUILD.plan("standard", "all", "all", "all", CONFIG, REF)
        self.assertEqual(plan["wireless_profile"], "standard")
        self.assertEqual(plan["upstream_ref"], REF)
        self.assertEqual(plan["count"], 12)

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
                config = BUILD.merge_config(device, original)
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
        config = BUILD.merge_config(GLINET, original)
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
