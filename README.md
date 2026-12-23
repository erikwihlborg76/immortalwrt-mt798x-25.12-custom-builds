# Custom ImmortalWrt builds for MT798x — 25.12

ImmortalWrt 25.12 firmware with MediaTek's vendor Wi-Fi driver, LuCI, DFS support, and SQM/CAKE. Both devices have router and dumb access point (AP) variants for the subnets below.

| Device | Profile | Sysupgrade image |
| --- | --- | --- |
| Zyxel EX5601-T0 with OpenWrt U-Boot layout | `zyxel_ex5601-t0-ubootmod` | `.itb` |
| GL.iNet GL-MT3000 / Beryl AX | `glinet_gl-mt3000` | `.bin` |

## Installation

These sysupgrade images require an existing compatible OpenWrt/ImmortalWrt installation. **The Zyxel requires the ubootmod/OpenWrt U-Boot partition layout.**

1. Choose and extract the ZIP matching your device, role, and management address.
2. [Verify the image checksum](docs/firmware-files.md#verify-checksums), then flash the sysupgrade image through LuCI's **System → Backup / Flash Firmware**.
3. After boot, connect a computer to a LAN port and open `http://<management-address>`.

| LAN subnet | Router address | AP address |
| --- | --- | --- |
| `10.0.0.0/24` | `10.0.0.1` | `10.0.0.9` |
| `10.0.1.0/24` | `10.0.1.1` | `10.0.1.9` |
| `10.0.2.0/24` | `10.0.2.1` | `10.0.2.9` |

For AP mode, connect the uplink to a **LAN port**, keep `.9` free on the existing subnet, and use an upstream router at `.1` for DHCP and internet access. Move the uplink to a LAN port if your AP previously used its WAN port.

**Defaults reapply after every flash, including upgrades that preserve settings. Wi-Fi AP security resets to WPA2-PSK with the key `password123`; change it after flashing.** The Wi-Fi country defaults to `SE` (Sweden); configure it for your location.

Automatic builds use the standard wireless stack. [Manual builds](docs/building.md#wireless-profiles) also offer two experimental TW641-inspired stacks and can target a single device, role, and subnet.

## Documentation

| Page | Contents |
| --- | --- |
| [Firmware files and checksums](docs/firmware-files.md) | Artifact names, archive contents, and image verification on Linux and Windows |
| [Configuration](docs/configuration.md) | AP/router defaults, WAN mapping, wireless/DFS, Wi-Fi security, and SQM |
| [Troubleshooting](docs/troubleshooting.md) | Failed defaults, management access, and boot retries |
| [Building and validation](docs/building.md) | Upstream sources, locked revisions, build matrix, tests, and failure artifacts |
