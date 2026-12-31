# Firmware files and checksums

[Documentation index](../README.md#documentation)

## Images and archives

| Device | Model | Variant | Sysupgrade image suffix |
| --- | --- | --- | --- |
| Zyxel EX5601-T0 with OpenWrt U-Boot layout | `ex5601-t0` | `ubootmod` | `-squashfs-sysupgrade.itb` |
| GL.iNet GL-MT3000 / Beryl AX | `gl-mt3000` | `standard` | `-squashfs-sysupgrade.bin` |

The full matrix builds each device as both `ap` and `router` on three LAN subnets, for **six builds per device and 12 firmware archives per successful full run**. Manual runs can select a subset. The [installation table](../README.md#installation) lists the management addresses.

Firmware archives are named `<model>-<variant>-<role>-<ip>-<yymmdd>.zip`. The IP is the router's LAN address or the AP's management address. All archives in a run share the UTC date set before the firmware jobs start.

Examples include `gl-mt3000-standard-ap-10.0.1.9-261215.zip` and `ex5601-t0-ubootmod-router-10.0.2.1-261215.zip`.

Experimental archives insert the wireless profile before the date. For example, `ex5601-t0-ubootmod-ap-10.0.0.9-tw641-261223.zip` uses the Zyxel U-Boot layout and the experimental `tw641` wireless stack. The `standard` element in GL-MT3000 filenames still identifies its image layout.

Each ZIP contains the device's sysupgrade image, `build.log`, the run's `source-lock.json` and `feeds.conf.lock`, and available metadata: `sha256sums`, `profiles.json`, `config.buildinfo`, `version.buildinfo`, and `feeds.buildinfo`. The source lock records the exact upstream and feed commits shared by all variants. The checksum list can also reference upstream outputs omitted from these minimal archives.

The **Wi-Fi and networking components** table in each draft release summarizes the wireless driver, radio firmware, WARP, Conninfra, kernel, HNAT, SQM and CAKE versions for the included devices. Each ZIP includes `build-components.json` with the full package versions from the device's image manifest and the radio firmware bundle ID from the expanded build configuration. The radio date identifies the selected bundle, and the WARP date identifies the package that supplies its offload firmware. HNAT and SQM entries describe what is included in the image. See [SQM configuration](configuration.md#sqm) for runtime settings.

Experimental ZIPs also include `final.config`, the package manifest, `wireless-stack-lock.json`, the TW641 checksum list, and `wireless-build-audit.json` with hashes of the verified image, modules, firmware and first-boot defaults. The source inputs artifact retains the verified patch bundle used by that run.

## Verify checksums

Before flashing, verify the extracted image against its entry in `sha256sums`, when that file is included. On Linux, run this command from the extracted directory:

```sh
sha256sum --check --ignore-missing sha256sums
```

Confirm that the exact sysupgrade image you intend to flash is listed as `OK`. The command skips entries for files omitted from the archive; a successful check of another file alone does not verify your image. Stop if your image is missing from the results or has a checksum mismatch.

In PowerShell, replace `YOUR-SYSUPGRADE-IMAGE` with the extracted image's filename and run:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath '.\YOUR-SYSUPGRADE-IMAGE'
```

Compare the returned hash with the entry for that exact filename in `sha256sums`; letter case does not matter.

[Return to installation](../README.md#installation).
