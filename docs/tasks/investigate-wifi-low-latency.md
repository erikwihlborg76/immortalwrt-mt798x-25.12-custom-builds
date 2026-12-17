---
title: MediaTek Wi-Fi Low-Latency Optimisation
type: investigation
status: in_progress
priority: high
targets:
  - MT7981
  - MT7986
implementation_approved: false
---

# MediaTek Filogic Wi-Fi Low-Latency Optimisation

## Objective

Investigate opportunities to improve Wi-Fi latency, jitter and bufferbloat in this repository's ImmortalWrt builds using the proprietary MediaTek `mt_wifi` driver. Recommend changes only when evidence supports everyday stability and broad client compatibility.

Target platforms:

- GL.iNet GL-MT3000 (MT7981)
- Zyxel EX5601-T0 ubootmod (MT7986)

Use mac80211 Airtime Queue Limits (AQL) as a conceptual reference for queue management, not as a requirement to reproduce aggressive `mt76` tuning in a different driver. A valid outcome is to recommend keeping the existing settings.

Prioritise in this order:

- Everyday stability, broad device compatibility and reliable connectivity.
- Existing security, regulatory compliance, client power-saving behaviour and service discovery.
- Low latency under Wi-Fi saturation.
- Low p95 and p99 latency.
- Minimal jitter.
- Fair airtime allocation between clients.
- Low latency for gaming and other interactive applications.
- High sustained throughput.
- Compatibility with hardware acceleration where beneficial.

## Scope and decision rules

This is an investigation specification, not an approved configuration or implementation task. Keep `implementation_approved: false` until implementation is explicitly authorised. Source analysis and read-only observations do not authorise changing a live device, restarting its radios or running disruptive saturation tests; use an agreed test device and test window for those activities.

Start with the configuration actually shipped and used on each target, including preserved settings. Do not silently apply the candidate values in this document to create a baseline. Establish and report existing faults separately so that retaining a baseline is not mistaken for proving it reliable.

All parameter names, build flags and example values below are search leads, not verified support, recommended defaults or commands to execute. Verify each against the exact chipset, driver, firmware and configuration converter. A compiled feature, accepted command or profile entry does not prove runtime activation or a benefit.

Reject a recommendation if it introduces instability, excludes previously working client classes, weakens security or regulatory behaviour, or relies on unresolved compatibility risks. A lower latency measurement does not override these requirements. Do not recommend a risky tweak for everyday use merely by labelling it optional or experimental; keep it in the research record with its risks and exclusion reason.

## Compatibility and risk review

Assess every candidate before proposing an experiment. Record the current value and its origin, proposed change, evidence, possible failure modes, affected clients and roles, test coverage, recovery procedure and remaining uncertainty. Assess interaction risks again for any combination of settings that passed individually. Unknown risk is unassessed, not low risk.

Use the following as a checklist of possible failure modes to investigate, not claims that each feature is faulty in the target driver:

| Setting family | Potential stability or compatibility effects to check | Required constraint |
| --- | --- | --- |
| RED, VOW, queue thresholds and scheduler weights | Excessive drops, starvation of slow or weak clients, unfair service between stations or access categories | Establish defaults, units, scope and runtime behaviour; test mixed-rate clients and both traffic directions |
| WMM, DSCP, EDCA, TXOP and ACK policies | Unfair contention, priority starvation, retry increases or degraded legacy-client operation | Preserve working WMM and acknowledgement behaviour; do not prioritise benchmark probes or trust arbitrary client markings |
| Aggregation, Block ACK windows, TX bursting, rate and PHY controls | Negotiation failures, retry bursts, throughput collapse or poor weak-signal behaviour | Test legacy and mixed-generation clients; do not disable aggregation or force rates as a general latency fix |
| OFDMA, MU-MIMO, beamforming, spatial reuse and BSS colouring | Client-specific interoperability problems, scheduling regressions or increased interference | Verify target support and mixed-client operation; enabling more features is not automatically an improvement |
| U-APSD, TWT, GreenAP, PCIe ASPM, DTIM and beacon intervals | Missed buffered traffic, sleep/wake or reconnect failures, battery drain, increased heat or multicast delays | Retain working power-saving behaviour; test sleeping and battery-powered clients before considering a change |
| Channel width, channel selection, DFS, EDCCA, SCS, protection, basic rates and transmit power | Coverage loss, hidden-node problems, loss of older/IoT clients, channel-switch interruptions or interference with neighbours | Preserve regulatory and coexistence safeguards; do not raise minimum rates, remove legacy modes or force wide channels for a benchmark |
| 802.11k/v/r, steering, RSSI thresholds and background scans | Authentication failures, rejected associations, forced disconnects or roaming loops | Preserve working association policy; do not force roaming features or weak-client exclusion across all clients |
| Multicast conversion, IGMP snooping and broadcast handling | Broken discovery, casting, printing, IPv6 or delivery to sleeping clients | Verify multicast/broadcast delivery and representative applications, including after sleep and rejoin |
| WED/WARP/HNAT/RRO and flow offloading | SQM bypass, packet-path differences, stalls or CPU overload after disabling acceleration | Verify coupling and actual traffic paths in AP and router roles, with IPv4/IPv6 and both directions |
| CPU/IRQ/RPS/NAPI, firmware and build-time changes | Driver regressions, CPU starvation, heat, throttling or faults limited to one target | Require a measured bottleneck, target-specific evidence and a recovery path; retain thermal protections |

Do not introduce a blanket ban on legacy Wi-Fi modes, lower-rate clients, mixed client generations or client power saving to meet latency targets. Preserve the supported authentication modes and required protection settings; changing encryption, PMF or roaming authentication is not a latency optimisation.

Stop a candidate test and restore the recorded baseline when a new crash, radio reset, connectivity failure, service regression or material thermal/power regression appears. Verify recovery and repeat the baseline before further experiments. Require wired management access and a documented recovery method before changes that could disrupt wireless access; do not depend on the radio under test for recovery.

## Source code investigation

Follow the [source preparation and provenance guidance](../building.md#upstream-source). Pin the upstream commit, project revision, feeds, driver archives and firmware versions for the build under investigation; reuse the ignored local source trees. Investigate the actual source code, build configurations, Wi-Fi profile templates, firmware commands, private IOCTL interfaces and UCI-to-DAT conversion scripts.

Relevant repositories:

- [Chasey-dev](https://github.com/chasey-dev/immortalwrt-mt798x-rebase): authoritative firmware foundation.
- [SuperKali](https://github.com/SuperKali/immortalwrt-mt798x-rebase): comparative implementation.
- [Padavanonly](https://github.com/padavanonly/immortalwrt-mt798x-6.6): historical OpenWrt 24.10 reference.
- [MediaTek](https://github.com/mediatek/mtk-openwrt-feeds): vendor SDK and implementation reference.

For each configuration parameter:

- Verify that it exists in the target driver version.
- Locate its implementation in the source code.
- Determine whether it is a compile-time or runtime parameter.
- Identify its default value.
- Identify supported values, units and valid ranges.
- Determine whether it applies globally, per radio, per BSS or per station.
- Determine whether it can be modified through iwpriv, UCI, DAT profiles, debugfs or another interface.
- Identify whether a Wi-Fi restart or system reboot is required.
- Determine whether hardware acceleration affects its functionality.
- Identify whether the setting is overwritten by configuration generation scripts.
- Trace chipset and feature guards, negotiated client capabilities and the final runtime call path.
- Distinguish driver defaults, profile defaults, generated settings and observed effective values, separately for both targets and radios.
- Document compatibility risks, unsupported client combinations and an exact rollback procedure.
- Provide immutable source revisions, file references and relevant function names.

Do not assume that parameters present in configuration templates are necessarily implemented or functional in the target driver.

Do not invent configuration parameters or assign undocumented numeric values.

## 1. RED — Random Early Drop

Investigate MediaTek's firmware-level Wi-Fi congestion management implementation.

Relevant build option:

CONFIG_MTK_RED_SUPPORT=y

Candidate runtime activation setting to verify, not a recommendation to change it:

RED_Enable=1

Investigate:

- RED initialisation.
- RED activation conditions.
- Queue length thresholds.
- TX token thresholds.
- High and low watermarks.
- Packet dropping probability.
- Per-station queue management.
- Per-band queue management.
- Per-access-category queue management.
- Dynamic threshold adjustment.
- Interaction with PHY transmission rates.
- Interaction with airtime fairness.
- Interaction with WHNAT, WARP and WED.
- Whether RED operates on all traffic or only hardware-offloaded traffic.
- Whether RED can be tuned dynamically.
- Whether RED statistics can be retrieved.
- Whether RED thresholds can be reduced to favour latency over throughput.

Search for source identifiers including:

- RED_SUPPORT
- RED_Enable
- RED_ENABLE
- RedInit
- MtCmdCr4RedSet
- RED_BY_WA_ENABLE
- RED_DISABLE

Determine whether additional RED configuration options exist beyond RED_Enable.

Compare the implementation with mac80211 AQL and identify what functionality is missing.

## 2. VOW — MediaTek traffic scheduling and airtime fairness

Relevant build option:

CONFIG_MTK_VOW_SUPPORT=y

Candidate parameters to verify against the shipped configuration:

```text
VOW_Airtime_Fairness_En
VOW_RX_En
VOW_BW_Ctrl
```

Investigate the following additional configuration parameters:

```ini
VOW_Airtime_Ctrl_En=
VOW_Rate_Ctrl_En=
VOW_WATF_Enable=
BW_Enable=
PERCENTAGEenable=
```

Investigate advanced scheduler configuration parameters:

```ini
VOW_Sta_DWRR_Max_Wait_Time=
VOW_Group_DWRR_Max_Wait_Time=
VOW_Group_Max_Wait_Time=
VOW_Group_Backlog=
VOW_Sta_BE_DWRR_Quantum=
VOW_Sta_BK_DWRR_Quantum=
VOW_Sta_VI_DWRR_Quantum=
VOW_Sta_VO_DWRR_Quantum=
VOW_Refill_Period=
```

DWRR refers to Deficit Weighted Round Robin scheduling.

Determine:

- Default scheduling quantum.
- Units of scheduling quantum.
- Maximum queue waiting times.
- Units of waiting times.
- Default backlog limits.
- Station-level scheduling behaviour.
- Group-level scheduling behaviour.
- Weighted airtime fairness implementation.
- Whether queue backlog can be restricted.
- Whether transmission waiting times can be restricted.
- Whether the scheduler adapts to station PHY rates.
- Whether VOW operates with wireless hardware acceleration.
- Whether scheduling parameters can be tuned to achieve functionality comparable to AQL.
- Whether there are useful scheduler statistics or debug interfaces.

Search for undocumented VOW configuration parameters and private IOCTL commands.

Keep advanced VOW parameters unchanged unless their implementation, valid ranges, compatibility risks and a specific measured bottleneck justify a controlled test. Slow-client fairness and reliable service take precedence over reducing queue waiting time for faster clients.

## 3. WMM, DSCP and QoS

Candidate parameters; record working values before considering any changes:

```text
WmmCapable
DscpPriMapEnable
AckPolicy
APACM
BSSACM
```

Investigate:

```ini
QoSR1Enable=
ScsEnable=
```

In the investigated driver, `ScsEnable` belongs to QoS stream classification under `QOS_R2`; it is not the Smart Carrier Sensing control. Treat case-sensitive names as distinct interfaces and trace their handlers before proposing changes.

Determine:

- How DSCP values are mapped to IEEE 802.11 user priorities.
- How user priorities are mapped to WMM access categories.
- Whether the mapping complies with RFC 8325.
- Whether DSCP EF (46) maps to AC_VO or another access category.
- Whether the mapping can be customised.
- Whether DSCP markings are preserved through hardware acceleration.
- Whether forwarded and locally generated traffic are handled differently.
- Whether wireless client DSCP markings are trusted.
- Whether the configuration works correctly with the build's SQM/CAKE setup; do not introduce another QoS service just for this investigation.
- Whether traffic prioritisation is applied independently of RED and VOW.

Relevant WMM access categories:

- AC_BK — Background
- AC_BE — Best Effort
- AC_VI — Video
- AC_VO — Voice

Avoid configurations that allow untrusted bulk traffic to monopolise high-priority wireless queues.

## 4. EDCA contention parameters

Candidate profile identifiers; verify access-category order and numeric encoding in the target implementation:

```text
APAifsn
APCwmin
APCwmax
APTxop
BSSAifsn
BSSCwmin
BSSCwmax
BSSTxop
```

Verify the actual defaults for each target platform.

Investigate:

- AP-side contention parameters.
- Client-side advertised contention parameters.
- Arbitration Interframe Space (AIFS).
- Minimum and maximum contention windows.
- Transmission Opportunity (TXOP) limits.
- Whether limiting TXOP reduces latency under saturation.
- Whether EDCA parameters can be modified dynamically.
- Whether different settings can be applied per radio.
- Interaction with OFDMA, MU-MIMO and VOW scheduling.

Retain the shipped contention settings initially and compare them with documented defaults. Flag contention-window reductions and TXOP changes as potential collision, fairness and interoperability risks; a lower probe RTT alone does not justify recommending them.

## 5. Frame aggregation and transmission

Candidate configuration parameters:

```text
TxBurst
HT_BAWinSize
AMSDU_NUM
HT_AMSDU
HT_AutoBA
HT_BADecline
HT_MpduDensity
HT_RDG
HT_GI
VHT_SGI
HT_LDPC
VHT_LDPC
HT_STBC
VHT_STBC
HT_MCS
TxRate
```

Verify these values and their semantics for the target driver.

Investigate whether TX bursting or aggregation is a measured source of latency before proposing a change. Do not prescribe smaller Block ACK windows or A-MSDU limits without verifying their units, supported ranges, negotiated operation and effect on mixed clients. In the investigated driver, `read_amsdu_num()` maps `AMSDU_NUM` to maximum MPDU length categories; do not interpret its numeric value as a direct aggregation-count limit.

Investigate:

- MediaTek proprietary TX bursting.
- A-MPDU aggregation limits.
- A-MSDU aggregation limits.
- Aggregation waiting time.
- Maximum aggregate transmission duration.
- Block ACK window sizes.
- TX retry limits.
- Rate adaptation.
- Per-station aggregation limits.
- Per-access-category aggregation limits.
- Whether latency-sensitive packets bypass aggregation delays.
- Whether firmware implements adaptive aggregation.
- Whether aggregation parameters interact with RED thresholds.

Do not assume that reducing the Block ACK window directly reduces driver queue length.

Retain aggregation initially because it improves airtime efficiency. Benchmark each modification separately.

Search for additional configuration parameters governing aggregation size, aggregation timeout, maximum PPDU duration and TX queue depth.

## 6. Wi-Fi 6 features

Candidate identifiers, subject to driver, firmware and client capability verification:

```text
MuOfdmaDlEnable
MuOfdmaUlEnable
MuMimoDlEnable
MuMimoUlEnable
MUTxRxEnable
ETxBfEnCond
ITxBfEn
SREnable
SRMode
SRSDEnable
SRDPDEnable
BSSColorValue
TWTSupport
```

Investigate:

- Downlink OFDMA.
- Uplink OFDMA.
- Downlink MU-MIMO.
- Uplink MU-MIMO.
- OFDMA scheduling intervals.
- Resource unit allocation.
- Trigger frame scheduling.
- Whether small latency-sensitive packets benefit from OFDMA.
- Whether OFDMA introduces additional scheduling delays.
- Explicit beamforming.
- Spatial reuse.
- BSS colouring.
- Target Wake Time.

Determine whether OFDMA scheduling contributes to the measured problem before testing a change. Include mixed Wi-Fi generations and client chipsets; gains observed with one Wi-Fi 6 client do not establish interoperability with the rest of the client population.

Investigate additional firmware configuration options related to Wi-Fi 6 scheduling.

Verify the meaning of BSSColorValue=255 rather than assuming it represents a literal BSS colour.

## 7. Power-saving functionality

Candidate configuration parameters; preserve the working power-saving configuration for baseline measurements:

```text
GreenAP
TWTSupport
APSDCapable
PcieAspm
DtimPeriod
BeaconPeriod
```

Treat disabling U-APSD, TWT, GreenAP or ASPM, and changing DTIM or beacon intervals, as compatibility and power-management experiments rather than generic latency improvements. Do not recommend disabling client power saving to improve a continuously active benchmark.

Investigate:

- AP power-saving functionality.
- Client power-saving behaviour.
- U-APSD.
- Target Wake Time.
- PCIe Active State Power Management.
- DTIM intervals.
- Beacon intervals.
- Buffering of packets for sleeping stations.
- Whether broadcast and multicast buffering causes latency spikes.
- Whether power-saving features introduce periodic latency spikes.
- Whether low-latency configurations negatively impact battery-powered clients.

Retain actual baseline beacon and DTIM values initially. Check buffered traffic delivery, repeated sleep/wake cycles, reconnects, battery impact and AP temperature before considering a recommendation.

## 8. Radio configuration and interference management

Record the actual baseline country, channel, width, transmit power, coexistence and DFS behaviour before any radio changes. Compare with [this repository's wireless defaults](../configuration.md#wireless-and-dfs); do not replace them with a generic channel plan as part of establishing the baseline.

Evaluate channel and width choices separately as site-specific hypotheses. Consider 20 MHz on 2.4 GHz, narrower widths in congestion, or an available non-DFS channel only when measurements and local regulations justify them. Record throughput, coverage, interference, client compatibility and channel-switch trade-offs; no single channel plan is a universal latency improvement.

Use the regulatory country for the installation location. Preserve mandatory DFS/radar handling, energy detection and coexistence/protection mechanisms. Do not remove lower basic rates or impose RSSI cutoffs to make weak or older clients disappear from the measurements. Keep backhaul and topology constant during comparisons; document a separate wired-backhaul comparison if relevant.

Relevant configuration parameters:

```ini
HT_BW=
VHT_BW=
HT_BSSCoexistence=
EDCCAEnable=
SCSEnable=
HT_PROTECT=
RTSThreshold=2347
FragThreshold=2346
ShortSlot=1
TxPreamble=
BasicRate=
TxPower=
AssocReqRssiThres=0
KickStaRssiLow=0
DfsEnable=
DfsZeroWait=
```

Investigate the encoding of channel width parameters before changing them.

Establish whether Smart Carrier Sensing is supported and active through the `SCSEnable` handler and its firmware path, and assess hidden-node, neighbouring-network and weak-client risks before considering an on/off comparison. Do not infer its state from the unrelated DAT key `ScsEnable`. Do not recommend carrier-sensing or spatial-reuse threshold changes with unresolved interference or compatibility effects.

Investigate:

- Adaptive carrier sensing.
- Energy detection thresholds.
- Interference detection.
- OBSS packet detection.
- Spatial reuse thresholds.
- Automatic channel selection.
- Background channel scanning.
- RTS/CTS protection.
- Adaptive RTS/CTS.
- Minimum basic transmission rates.
- Weak-client handling.
- Hidden-node mitigation.
- Co-channel interference.
- Adjacent-channel interference.

Do not disable mandatory regulatory mechanisms such as DFS or required energy detection.

## 9. Hardware acceleration

Relevant build options:

```ini
CONFIG_MTK_WARP_V2=y
CONFIG_MTK_WHNAT_SUPPORT=m
CONFIG_WED_HW_RRO_SUPPORT=y
```

Relevant runtime parameters:

```ini
WHNAT=1
KernelRps=1
TxCmdMode=
```

Investigate:

- WHNAT — Wireless Hardware NAT.
- WARP — Wireless acceleration.
- WED — Wireless Ethernet Dispatch.
- WED hardware receive reordering.
- HNAT — Hardware NAT.
- Software flow offloading.
- Hardware flow offloading.
- TX token management.
- DMA ring sizes.
- Queue depths.
- Interrupt coalescing.
- NAPI polling.
- Hardware queue scheduling.
- CPU utilisation.
- Whether accelerated traffic bypasses Linux queue disciplines.
- Whether accelerated traffic bypasses RED.
- Whether accelerated traffic bypasses VOW.
- Whether accelerated traffic bypasses DSCP classification.
- Whether accelerated traffic bypasses airtime fairness.
- Whether accelerated traffic bypasses SQM.

Benchmark:

```ini
WHNAT=1
```

versus:

```ini
WHNAT=0
```

Distinguish between two deployment scenarios:

Scenario A: Device operates as a dedicated wireless access point behind a separate SQM router.

Scenario B: Device operates as both router and wireless access point with SQM enabled locally.

For both scenarios, record and measure the actual baseline acceleration state before changing it. Trace whether wireless acceleration and routing offload can be controlled independently in this implementation; do not assume there is a separate per-interface switch.

For Scenario B, follow the [existing SQM guidance](../configuration.md#sqm) and demonstrate that test traffic traverses the intended shaper in both directions. Check sustained flows, IPv4/IPv6, wired/wireless clients, shaping counters and achieved rates; a visible qdisc alone does not establish that accelerated traffic reaches it. Report any existing bypass as a baseline limitation.

Do not assume that disabling acceleration necessarily improves latency. Increased CPU load can negatively affect latency and throughput.

## 10. CPU and kernel optimisation

Investigate:

- CPU frequency governor.
- CPU frequency scaling latency.
- Interrupt affinity.
- Receive Packet Steering (RPS).
- Receive Flow Steering (RFS).
- Transmit Packet Steering (XPS).
- OpenWrt packet steering.
- IRQ balancing.
- Wi-Fi interrupt distribution.
- SoftIRQ processing.
- NAPI budget.
- Ethernet and Wi-Fi interrupt coalescing.
- CPU cache contention.
- Thermal throttling.

Consider a CPU governor comparison only if frequency scaling is a measured bottleneck. Retain thermal protections and evaluate sustained temperature, throttling and power alongside latency; do not select a performance governor merely because it exists.

Identify whether platform-specific CPU affinity optimisations already exist in the target repositories.

Do not apply generic kernel tuning without identifying the actual bottleneck.

## 11. Roaming and wireless network overhead

Investigate configuration parameters:

```ini
RRMEnable=
FtSupport=
MboSupport=
BandSteering=
IgmpSnEnable=
BgndScanSkipCh=
MapEnable=
```

Investigate:

- IEEE 802.11k radio resource management.
- IEEE 802.11v BSS transition management.
- IEEE 802.11r fast transition.
- Band steering.
- Minimum RSSI thresholds.
- Background scanning.
- Multi-AP functionality.
- Multicast-to-unicast conversion.
- IGMP snooping.
- Broadcast traffic handling.
- Multicast buffering.
- Number of advertised SSIDs.
- Beacon overhead.
- Wireless backhaul overhead.

Prioritise stable connectivity and minimise unnecessary scanning or forced roaming.

Do not enable 802.11r, steering, minimum-RSSI admission or client kicking as a universal low-latency profile. First establish a roaming problem and test the actual supported client population, including clients that do not support the proposed feature. Verify multicast discovery, printing/casting and IPv6 after any change to snooping or multicast handling.

## 12. Build-time configuration

Investigate the following build options and identify additional options relevant to low-latency wireless operation:

```ini
CONFIG_MTK_RED_SUPPORT=y
CONFIG_MTK_VOW_SUPPORT=y
CONFIG_MTK_WARP_V2=y
CONFIG_MTK_WHNAT_SUPPORT=m
CONFIG_WED_HW_RRO_SUPPORT=y
CONFIG_MTK_MUMIMO_SUPPORT=y
CONFIG_MTK_AMPDU_CONF_SUPPORT=y
CONFIG_MTK_QOS_R1_SUPPORT=y
CONFIG_MTK_SMART_CARRIER_SENSE_SUPPORT=y
```

Verify that these options are available and applicable to the selected chipset and driver version.

Determine whether functionality is missing because a corresponding build option is disabled.

Do not enable every discovered option or change driver/firmware versions as incidental tuning. Treat these as separate proposals with chipset guards, dependency checks, expanded build-configuration validation and a full regression plan for both devices and roles.

## 13. Recorded baseline

The baseline is the unchanged firmware and effective configuration on the device under test, not a proposed bundle of settings. Record separate baselines for MT7981 and MT7986, each radio, and router/AP roles where applicable.

Record:

- Build provenance, device, driver and firmware versions, uptime and existing faults.
- Configured values, effective runtime values and unavailable observations, without collecting secrets.
- Radio/channel/width, supported security and power-saving modes, client capabilities and negotiated features.
- Topology, bridge/routing path, acceleration, SQM state and competing services or traffic.
- Baseline connectivity, discovery, sleep/reconnect behaviour and repeated latency/throughput measurements.

Use an unmodified upstream build as a separate comparator only when needed and practical; never substitute it for the project baseline. Do not copy defaults between the targets or assume their firmware implements identical behaviour.

## 14. Candidate experiment selection

Do not prepare a combined low-latency profile before individual changes have passed the compatibility and stability gates. Select experiments from a demonstrated bottleneck, not from a checklist of available switches.

For each candidate, document:

- The measured problem, expected mechanism and evidence that this parameter controls it.
- The baseline and proposed value, verified encoding, scope and supported range.
- Possible stability, interoperability, fairness, power and thermal regressions from the risk review.
- The exact test scope, client coverage, success criteria, stop conditions and rollback.
- Required restarts and whether the experiment disrupts association, routing, SQM or management access.

Queue thresholds, scheduler waiting times, TX bursting, aggregation limits, OFDMA, power saving, SCS and acceleration remain hypotheses until evaluated. Do not assign arbitrary RED/VOW thresholds, halve aggregation limits by analogy with another driver, or disable power saving without evidence.

Prefer leaving a setting unchanged when its behaviour or compatibility cannot be established. Keep rejected or untested experiments clearly separate from recommendations; do not publish a copyable production profile containing unresolved candidates.

## 15. Persistent configuration

Determine how the firmware generates MediaTek DAT profiles.

Investigate:

- /etc/config/wireless
- /etc/wireless/
- Wi-Fi profile templates.
- UCI configuration handlers.
- UCI-to-DAT conversion scripts.
- Wireless initialisation scripts.
- Private IOCTL commands.
- Firmware build configuration.

Determine how to expose useful driver parameters through UCI where appropriate.

Configuration changes must survive:

- Wi-Fi restart.
- System reboot.
- Changes made through LuCI.
- Sysupgrade with configuration preservation.
- Attended sysupgrade where applicable.

Avoid manually modifying generated DAT files if those files are regenerated automatically.

Prefer a maintainable implementation integrated with the firmware's existing configuration mechanism.

Preserve existing configuration values unless a change is explicitly justified.

For this investigation, describe the integration and rollback proposal rather than implementing it. A later authorised defaults change must cover both targets, AP/router roles, role transitions and upgrades with preserved settings; a clean-install test alone is insufficient.

## 16. Diagnostic capabilities

Reuse the existing [diagnostic collector](../diagnostics.md) and [`tools/openwrt-diagnostics.ps1`](../../tools/openwrt-diagnostics.ps1). Identify missing observations and propose focused extensions rather than developing another collector as part of this investigation. Seek the following observations where safely available:

- Firmware version.
- Hardware platform.
- MediaTek Wi-Fi driver version.
- Loaded driver modules.
- Relevant build options where available.
- Active Wi-Fi profile locations.
- RED configuration.
- RED runtime activation status.
- RED statistics if available.
- VOW configuration.
- VOW runtime activation status.
- Airtime fairness statistics.
- Scheduler configuration.
- Queue depths.
- TX token utilisation.
- Packet drop counters.
- Aggregation settings.
- WMM and EDCA configuration.
- DSCP mapping.
- Hardware acceleration status.
- Queue disciplines.
- CPU governors.
- CPU frequency.
- Interrupt affinity.
- Per-core CPU utilisation.
- Wireless station statistics.
- Retry rates.
- Channel utilisation.
- Signal strength.
- PHY rates.

Capability-detect interfaces and distinguish unsupported, unavailable, disabled and active states. Verify that each query is actually read-only; a private IOCTL, firmware debug request or debugfs read must not be assumed harmless. Avoid counter resets, state changes, unbounded debug output and repeated polling that affects the measurement. Record counter units, scope and reset/wrap behaviour; use interval deltas rather than treating lifetime totals as rates.

Do not include wireless passwords, authentication secrets or unrestricted configuration dumps. Follow [diagnostic privacy guidance](../diagnostics.md#saved-data-and-privacy). Store captures, station identifiers, research notes, benchmark output and generated findings under ignored `logs/`; keep external sources under ignored `upstream/`. Only necessary sanitised procedures or implementation decisions belong in tracked documentation.

## 17. Benchmarking methodology

Use a wired iperf3 or netperf server connected to the LAN.

Use wireless clients to generate traffic.

Isolate Wi-Fi latency from WAN latency by performing local network tests first.

### Client compatibility coverage

Define the test matrix before selecting candidates. Cover both target devices and AP/router roles for any recommendation intended to apply to all builds. Record client chipset, OS/driver, supported and negotiated Wi-Fi modes, stream count and test coverage; use anonymised client labels in shareable summaries.

Include representative clients rather than only the newest high-performance laptop:

- 802.11n, 802.11ac and 802.11ax clients, plus legacy 802.11b/g clients where currently supported; 1x1 and 2x2 clients, with different chipsets and operating systems where available.
- 2.4 GHz-only and 20 MHz-only IoT devices, printers or cameras, and battery-powered phones/laptops with normal power saving enabled.
- Both bands, mixed-generation and mixed-rate clients, strong and weak signals, and near/far clients active together.
- The installation's supported security modes and protection requirements; test WPA2/WPA3 or roaming combinations only where supported and in scope, without weakening security to obtain a pass.
- First association, authentication, key renewal, repeated disconnect/reconnect, AP reboot and client sleep/wake. Include roaming only where the deployment uses it.
- Broadcast/multicast delivery, DHCP, IPv4/IPv6, DNS, discovery and representative printing/casting or other local services.

Record unavailable client classes, untested scenarios and remaining uncertainty. Do not claim universal compatibility from this matrix or silently narrow the supported client population. Without sufficient representative coverage, retain existing defaults and label the candidate unverified for everyday use.

### Load tests and measurement controls

Perform:

- Idle latency test.
- Single-client download saturation.
- Single-client upload saturation.
- Simultaneous upload and download saturation.
- Multiple-client saturation.
- One saturated client and one latency-sensitive client.
- Clients operating at different PHY rates.
- Strong-signal and weak-signal scenarios.
- Approved acceleration comparisons after packet-path and compatibility checks.
- Site-specific channel-width comparisons, separately from queue/scheduler changes.
- WAN tests with SQM enabled after completing local tests.

Use iperf3, ping, Flent RRUL and other appropriate tools.

Example 60-second load generators and a latency probe, for an agreed test window on the test LAN; these are smoke tests, not stability certification:

```sh
iperf3 -s

ping -i 0.1 SERVER_IP

iperf3 -c SERVER_IP -R -P 4 -t 60

iperf3 -c SERVER_IP -P 4 -t 60

iperf3 -c SERVER_IP --bidir -P 4 -t 60
```

Measure:

- Idle RTT.
- Average loaded RTT.
- Median loaded RTT.
- p95 loaded RTT.
- p99 loaded RTT.
- Maximum RTT.
- Jitter.
- Packet loss.
- Download throughput.
- Upload throughput.
- Airtime fairness.
- Wi-Fi retransmissions.
- CPU utilisation.
- Temperature.

Check that the wired server, link speed and client CPU are not bottlenecks. Keep client placement, security, power saving, backhaul, load generation and competing traffic consistent. Record negotiated rates, signal, channel utilisation, channel switches/DFS events, test duration, warm-up, sample count and environmental changes.

Change one parameter at a time and repeat baseline/candidate/baseline comparisons, varying run order where practical. Show run-to-run variation and per-client results; require a repeatable improvement beyond baseline variation. Test combinations only after individual candidates pass, then repeat compatibility checks for the combined configuration.

Measure RTT in both directions where possible and define the reported jitter metric. ICMP alone is insufficient: include representative interactive TCP/UDP traffic and verify DSCP/access-category treatment so the benchmark does not simply prioritise its own probes. Explain percentile sample sizes and packet loss; a short run with few samples does not establish a reliable p99 or absence of failures.

After short tests pass, perform repeated sustained and intermittent load, idle periods, sleep/wake and reconnect/rekey cycles. Define and report the soak duration and event counts; include multiple key-renewal cycles and normal daily-use observation where practical. Separate an initial benchmark result from longer-term stability evidence and report any unperformed checks. Monitor driver errors, resets, association failures, packet loss, CPU, temperature, throttling and power-related regressions throughout.

## 18. Performance targets

Stability and compatibility are acceptance gates, not metrics to trade for latency. Reject candidates with new crashes, hangs, radio resets, authentication/key-renewal failures, repeated disconnects, broken discovery/multicast, client starvation or material battery/thermal regressions. Confirm recovery after rollback and keep unresolved causes out of production recommendations.

Use the following as aspirational engineering targets for a strong 5 GHz connection, not guaranteed performance:

- Idle LAN RTT below 2 ms.
- Added RTT under saturation below 5 ms.
- Loaded p95 RTT below 10 ms.
- Loaded p99 RTT below 20 ms.
- No observed ping packet loss during the reported test interval; this is not a zero-loss guarantee.
- Retain at least 90% of baseline throughput where possible.

Prioritise predictable latency and low jitter over marginal improvements in maximum throughput.

Reject configurations that significantly reduce throughput without delivering measurable latency improvements. Also reject apparent gains obtained by excluding slow/older clients, weakening protection/security, disabling normal client power saving or preferentially marking only the latency probes. Report per-client fairness and coverage; averages must not hide a regression for a client class.

## 19. Investigation priorities

Prioritise work in the following order:

1. Establish provenance, unchanged baselines, existing faults and representative client coverage for both targets and roles.
2. Verify read-only observations, packet paths, acceleration/SQM interaction and repeatable measurements.
3. Verify RED and VOW implementation, activation, defaults and statistics without changing them.
4. Identify a measured bottleneck; inspect RED thresholds, VOW waiting/backlog limits and DWRR quantum only where relevant.
5. Verify WMM/DSCP behaviour and fairness across mixed clients.
6. Rank source-supported candidates by evidence, compatibility risk and expected benefit; retain existing settings when risk is unresolved.
7. Test only justified candidates individually with rollback, then representative compatibility and soak checks.
8. Defer aggregation, PHY scheduling, power saving, SCS/spatial reuse, roaming, CPU/IRQ and EDCA changes unless the measured problem specifically warrants them and the compatibility review passes.

A central research question is whether existing RED and VOW behaviour already constrains outstanding wireless data and queue waiting times adequately. Document the answer even if no safe improvement is found; reproducing AQL behaviour or producing a tuning profile is not a success criterion.

## 20. Expected deliverables

Produce:

- A detailed technical analysis of the proprietary MediaTek Wi-Fi queue management implementation.
- An inventory of investigated parameters, clearly distinguishing verified support from unsupported or unassessed candidates.
- Source code references for each parameter.
- Default values for MT7981 and MT7986.
- Supported values, units and ranges.
- An explanation of each parameter's functionality.
- An explanation of interactions between RED, VOW, WMM and hardware acceleration.
- A per-candidate risk assessment covering stability, client compatibility, security, regulatory behaviour, fairness and power/thermal effects.
- A baseline and compatibility matrix, test coverage, existing faults and unresolved validation gaps.
- Recommendations supported by measurements and compatibility checks, or an explicit recommendation to retain existing defaults.
- Separate rejected/unverified candidates with risks and exclusion reasons, without presenting them as an everyday-use profile.
- A proposal for persistent configuration and rollback only if a validated change warrants it.
- A gap assessment for the existing diagnostic collector, with extension proposals only where needed.
- A reproducible benchmarking procedure.
- Benchmark and soak results when performed, including duration, event counts, sample sizes, variability and client-specific regressions; explicitly identify unperformed hardware checks.
- Any necessary driver-patch proposals, kept separate from implementation.
- A list of unsupported or non-functional configuration parameters.
- A list of unresolved questions.

Classify findings as:

- Confirmed by source code.
- Confirmed by runtime observation.
- Confirmed by benchmarking.
- Inferred from implementation.
- Experimental.
- Unverified.
- Unsupported.

Evidence classifications describe what was verified, not whether a setting is safe. For each recommendation, separately state risk status, applicable targets/roles/client coverage, validation limits and unresolved issues. Source-confirmed implementation alone is insufficient for a stability or compatibility claim.

Completing the investigation does not approve firmware, defaults, tool or driver changes. Keep implementation proposals separate until explicitly authorised, and do not mark the investigation complete while its agreed acceptance criteria remain unfulfilled. Follow [task lifecycle and evidence conventions](README.md#lifecycle-and-evidence); keep raw reports under ignored `logs/` and publish only necessary sanitised decisions in the existing guides.

## Execution record — 2026-12-06

The source and saved-capture investigation phase was performed against pinned upstream `573c5cd287b2a27308f187903c288f0292b81946`, the project's effective source tree and checksum-verified driver/WARP archives with their package patches. Research outputs, parameter inventories, risk assessments, source provenance and the proposed benchmark procedure are stored under ignored `logs/research/20261206-wifi-low-latency/`; they are not commit candidates.

The user confirmed both targets are available and asked to arrange hardware tests later. No live-device access, configuration changes, load tests, firmware build, upgrade test or compatibility/soak validation was performed. A native converter reproduction fixture was prepared but could not be executed because this environment has no native ucode interpreter or WSL installation.

The task remains in progress with implementation unapproved. Remaining acceptance work includes current per-target effective-state capture, native converter validation, representative client coverage, repeatable latency/throughput measurements, SQM packet-path checks and stability/compatibility observation. No performance gain or production tuning profile is validated by the source phase.

## Additional references

Use the source hierarchy above. Branch URLs below are discovery links; record immutable revisions in the investigation. Locate the profiles actually selected by each target's package/build rules, including the Zyxel's MT7986 profile, rather than copying values from a different device.

- [MT7981 profile b0](https://github.com/chasey-dev/immortalwrt-mt798x-rebase/blob/25.12/package/mtk/drivers/wifi-profile/files/mt7981/mt7981.dbdc.b0.dat) and [profile b1](https://github.com/chasey-dev/immortalwrt-mt798x-rebase/blob/25.12/package/mtk/drivers/wifi-profile/files/mt7981/mt7981.dbdc.b1.dat): candidate source entry points; trace their selection and generated values.
- [Historical MT7986 AX4200 profile](https://github.com/ATang007ZH/immortalwrt-mt798x-6.6/blob/openwrt-24.10-6.6/package/mtk/drivers/wifi-profile/files/mt7986-ax4200/mt7986-ax4200.dbdc.b0.dat): a different device/build, not the Zyxel baseline.
- [Legacy MediaTek private IOCTL documentation](https://github.com/dt99/mt7615/blob/master/mt_wifi/embedded/doc/iwpriv_usage.txt): identifier discovery only; verify current implementation before use.
- [RFC 8325](https://www.rfc-editor.org/rfc/rfc8325.html): Diffserv/IEEE 802.11 mapping reference.
- [OpenWrt SQM documentation](https://openwrt.org/docs/guide-user/network/traffic-shaping/sqm) and [Flent](https://flent.org/): shaping and measurement references; verify applicability to the vendor packet path.
- [MilkFlint community discussion](https://www.reddit.com/r/GlInet/comments/1ybeveb/milkflint_performance_optimised_openwrt_for_the/): optional hypothesis discovery, not evidence that a setting is supported, stable or compatible here.
