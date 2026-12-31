# Configuration

[Documentation index](../README.md#documentation)

## AP and router defaults

The workflow selects [`uci-defaults/ap`](../uci-defaults/ap) or [`uci-defaults/router`](../uci-defaults/router), sets its `lan_prefix` for the selected subnet, and installs it as `/etc/uci-defaults/99-custom`. The firmware applies it during first boot, after upstream configuration creation and before normal network service startup. The scripts default to `10.0.0.0/24` when used directly outside the workflow; edit the single `lan_prefix` assignment to change that subnet.

The release subnets are `10.0.0.0/24`, `10.0.1.0/24`, and `10.0.2.0/24`. The selected image sets the router LAN to `.1` or the AP management address to `.9`, including after a sysupgrade that preserves settings. When moving a device to a different subnet, reconnect from the selected subnet after boot.

| Setting | AP | Router |
| --- | --- | --- |
| Gateway and DNS override on LAN | Selected subnet's `.1` address | Removed; WAN supplies upstream connectivity |
| DHCPv4 on LAN | Disabled | `.100`–`.249` in the selected subnet, 12-hour leases |
| Physical WAN port | Unused | Dedicated WAN |
| WAN and WAN6 interfaces | Disabled; definitions retained | AP disable flags removed; saved protocols retained |
| LAN IPv6 prefix assignment | Disabled; local ULA removed | `/60` assignment; ULA restored if missing |
| IPv6 router advertisements / SLAAC | Disabled | Enabled |
| DHCPv6 server on LAN | Disabled | Disabled; clients use SLAAC |

On a clean installation the upstream WAN defaults use DHCP, with DHCPv6 on WAN6. Existing WAN settings, such as PPPoE credentials, are retained. Global IPv6 connectivity on the router depends on the upstream connection providing IPv6 and a suitable delegated prefix.

Connect the AP uplink to a LAN port on the AP. The upstream router provides DHCP and routing. The LAN bridge still passes IPv6 traffic and the AP can use its IPv6 link-local address. Both images remove WAN bridge membership saved by older AP builds when defaults apply.

Both scripts expect the generated LAN bridge and a separate physical WAN device. They validate topology, radio bands, and interface modes and require at least one radio and AP interface before staging UCI changes. Review custom VLAN/bridge layouts before flashing. Missing topology, missing Wi-Fi sections, or failed required UCI writes cause the script to fail; see [Troubleshooting defaults](troubleshooting.md#defaults-failed-or-remain-pending) for partial changes and retry behavior.

The Zyxel uses `wan` as its physical WAN device in OpenWrt/ImmortalWrt 25.12. The GL-MT3000 uses `eth0`. The Zyxel naming follows [OpenWrt's intentional `eth1` to `wan` change](https://github.com/openwrt/openwrt/commit/f26260c7e75112429901fff59ef0a0f5601c5675). On a Zyxel with `wan` present and `eth1` absent, the defaults update saved `eth1` bindings for WAN, WAN6, and the optional device section, and remove `eth1` from the LAN bridge if present. Legacy `eth1.VLAN` references and conflicting `eth1`/`wan` device sections require manual review and stop the defaults before any UCI changes. Existing SQM interface selections must be checked separately after a device rename.

## Wireless and DFS

Both roles set the timezone to `Europe/Stockholm` and the Wi-Fi country to `SE`. The Wi-Fi security reset described under [Installation](../README.md#installation) applies to every existing interface whose mode is `ap`, including those in router images. The scripts preserve SSIDs and radio/interface enable flags; a disabled radio or interface stays disabled.

| Band | Channel | Width |
| --- | --- | --- |
| 2.4 GHz | Automatic | `HE40` |
| 5 GHz | Automatic | `HE80` |

Automatic selection is local to each radio; separate APs do not coordinate channel assignments or continuously rebalance them.

On 5 GHz in supported regulatory domains, including Sweden, automatic channel selection enables MediaTek's dedicated Zero-Wait DFS. The radio can serve clients on an available non-DFS channel while a dedicated detector performs the Channel Availability Check (CAC) for a candidate DFS channel. It can switch to that channel after successful CAC, with a possible brief interruption.

A fixed 5 GHz channel disables dedicated Zero-Wait DFS and its background CAC. In either mode, 802.11h and regulatory DFS remain enabled. The driver must complete CAC before starting service on an uncleared DFS channel, monitor for radar during service, vacate an affected channel, and observe its non-occupancy period. DFS applies to the full occupied bandwidth. For example, channel 36 at `HE80` is a non-DFS control in Sweden, while channel 36 at `HE160` includes DFS subchannels.

Applying a channel mode change in LuCI restarts the MediaTek wireless interfaces and reloads the DAT profile without a device reboot. Clients on both bands can briefly disconnect. The normal interface restart lets the driver carry its non-occupancy list across the change.

### Hardware validation

Use wired management and test both the GL-MT3000 and Zyxel EX5601-T0.

1. Select manual channel 36 at `HE80` as a non-DFS control. On an uncleared channel 100, test `HE80` and `HE160` where allowed. Confirm the applicable CAC completes before the AP starts transmitting on the DFS channel using driver status and a passive capture.
2. Select AUTO and verify that the driver starts dedicated background CAC and prepares alternative channels when eligible DFS candidates are available.
3. Switch from AUTO to a fixed channel and back in LuCI. Verify that the dedicated detector stops in manual mode and resumes when AUTO is restored, and check that clients can reconnect on both bands.
4. Use a compliant radar test setup or an observed radar event to confirm the radio vacates the affected channel in both modes. Verify that the channel remains unavailable for the required non-occupancy period, including after a normal channel mode change.

### MediaTek Wi-Fi security

Standard router and AP builds take the `mt_wifi` driver and chipset-specific radio firmware selections from the [locked Chasey-dev defconfig](building.md#wireless-profiles). The driver and radio firmware have separate fix histories. Check `build-components.json` in the firmware ZIP for the selected versions and `upstream.commit` in `source-lock.json` for the source revision and upstream patch set.

- **SAEnguine (December 12).** The disclosure reports WPA2/WPA3 authentication bypass, WPA3 session-key recovery and denial of service on a GL-MT6000 running `mt_wifi` 7.6.7.1. The older `7.6.7.3` source used by this project also had the reported weak SAE random generator. The project's upstream `25.12` branch, checked at `419ca3e139f3052a243fed30ae2795552910ac59`, carries patches for key randomness, handshake and association checks, and management-frame validation. These are source fixes. A build must include them before its behavior can be validated on the GL-MT3000 and Zyxel. [Researcher disclosure](https://www.openwall.com/lists/oss-security/2026/12/12/5), [reviewed upstream patch set](https://github.com/chasey-dev/immortalwrt-mt798x-rebase/tree/419ca3e139f3052a243fed30ae2795552910ac59/package/mtk/drivers/mt_wifi/patches-7673).
- **CVE-2025-20674** is the earlier WPA2 frame-injection issue. MediaTek lists SDK 7.6.7.2 and earlier, and the researcher identifies its fix in the 7.6.7.3 source. The fixes for the other issues need to be verified separately. [MediaTek June 2025 bulletin](https://www.mediatek.com/product-security-bulletin/June-2025), [researcher disclosure](https://www.openwall.com/lists/oss-security/2026/12/12/5).
- **MediaTek 2026 WLAN bulletins.** Both chipsets are listed for five high-severity December issues (`CVE-2026-79062`, `CVE-2026-68597`, `CVE-2026-68598`, `CVE-2026-68599`, `CVE-2026-68603`) and earlier WLAN issues including `CVE-2026-20430` in AP radio firmware, `CVE-2026-20452` in the AP driver, and `CVE-2026-20465`. Fix coverage for the selected driver and radio binaries could not be established for these entries. [December bulletin](https://www.mediatek.com/product-security-bulletin/December-2026), [March CVE record](https://www.cve.org/CVERecord?id=CVE-2026-20430), [June bulletin](https://www.mediatek.com/product-security-bulletin/June-2026), [August bulletin](https://www.mediatek.com/product-security-bulletin/August-2026).

For existing images from before the host-driver fixes, disabling the radios and using Ethernet removes exposure through those radios while you verify an update. A build with `mt76` avoids the proprietary host-driver paths but still uses separate MediaTek radio firmware. [Firmware scope discussion](https://www.openwall.com/lists/oss-security/2026/12/14/1).

#### Experimental TW641-inspired profiles

The two manual [wireless profiles](building.md#wireless-profiles) use the December 17 TW641 backport for MTWiFi 7.6.7.2 and chipset-specific 2024-08-23 radio firmware. The locked bundle contains the original SAEnguine backport and separate receive-path authorization and validation patches. The December 20 Hanwckf follow-up for 7.6.7.3 is absent as a separate patch in the bundle. Equivalent coverage for that follow-up, CVE-2025-20674 on both chipsets, and the bulletins affecting the radio firmware remains unresolved. The profiles are restricted to manual experimental builds pending security review and hardware validation. The MT7981 version is an adaptation of the Flint 2 reference. [TW641 bundle audit](https://github.com/TW641/MediaTek-MTK-SAEnguine-mt_wifi-Backport-Patches/releases/tag/v7.6.7.2-chasey-dev-k6.12.118-6b6cb497), [Hanwckf follow-up](https://github.com/hanwckf/immortalwrt-mt798x/commit/ec1e64bfe4f24198553f53689239d03f9d701ec0), [MediaTek CVE-2025-20674 bulletin](https://www.mediatek.com/product-security-bulletin/June-2025).

For a controlled AP comparison, start with `standard`, then test `tw641-warp2025`, then `tw641`. The first transition changes the driver and radio firmware together and may also change the pinned upstream and feeds relative to a current standard run. Compare the locks before attributing differences. The second transition holds the driver and radio firmware fixed and changes WARP, including the WO firmware from its archive. Use the same AP, client, wired traffic endpoint, placement, country, channel and width, and keep the rest of the configuration fixed. Record actual acceleration state, RSSI, MCS, reported TX power, throughput, RRUL latency under load, packet loss, DFS events, driver resets and WARP logs, CPU and memory use, uptime, and client compatibility. Reported TX power is driver telemetry. Radiated power requires RF measurement.

## SQM

SQM packages are included in **both AP and router images**. Keeping them in [`defconfig/mt798x_baseline.config`](../defconfig/mt798x_baseline.config) avoids variant-specific package scripts and keeps normal package management intact.

The baseline selects `luci-app-sqm`, `sqm-scripts`, `tc-full`, `kmod-sched-cake`, `kmod-ifb`, and `kmod-sched-core`. The build system resolves the remaining dependencies. `tc-full` supplies the complete traffic-control utility.

On a clean installation SQM queues are disabled until configured. Installing the packages alone does not enable shaping. Preserved SQM settings can remain active across upgrades, so review them when changing a device's role.

To use SQM on the router:

1. Open **Network → SQM QoS** in LuCI.
2. Select the actual WAN network device, not the LAN bridge. With the default Ethernet WAN layout this is `wan` on the Zyxel and `eth0` on the GL-MT3000; PPPoE or VLAN configurations can use a different device. Review preserved SQM settings that still reference the Zyxel's former `eth1` name.
3. Set download/upload rates for the connection, choose `cake` and `piece_of_cake.qos`, and configure link-layer overhead for the WAN type.
4. Disable hardware NAT/flow acceleration, including MediaTek HNAT in TurboACC. Hardware acceleration bypasses SQM's CPU traffic shaping. Avoid running another QoS/shaper on the same interface at the same time.
5. Enable the queue, save/apply, and measure latency under load. SQM uses the CPU, so available throughput depends on the device and chosen settings.

Normally leave SQM disabled on a bridged AP and shape the internet connection on its upstream router. See the [OpenWrt SQM guide](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm) for rate selection, link-layer settings, and verification.

Configuration and source checks cannot replace a firmware build and an on-device test of networking, wireless, and SQM performance.
