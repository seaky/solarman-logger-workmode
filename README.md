# LSW-3 logger SHWORKMODE tool

A small Python script that restores local Modbus access on port 8899 for
LSW-3 Wi-Fi data loggers after the **LSW3_15_MQTT_270A 1.22** firmware update.

> **Unofficial tool.** Not affiliated with, endorsed or supported by Solarman,
> IGEN Tech or High-Flying. All product names and trademarks belong to their
> respective owners and are used only to describe compatibility.

## Why this exists

Many people read their inverter locally (for example with the
[ha-solarman](https://github.com/davidrapan/ha-solarman) Home Assistant
integration) through the logger's TCP port 8899.

With logger firmware **1.10** this works as expected. After the update to
**1.22** the logger still accepts TCP connections on 8899 but never answers,
neither to Solarman V5, Modbus TCP nor Modbus RTU-over-TCP requests.

Analysis of the 1.22 firmware, done only to restore interoperability, showed:

- Port 8899 no longer handles Solarman V5 frames. It now works as a
  **Modbus TCP gateway** instead.
- That gateway is active only when a new setting, `SHWORKMODE`, is `1` or `2`.
- On loggers updated in the field `SHWORKMODE` is `255` (unset), so every
  request on port 8899 is silently dropped.
- `SHWORKMODE` can be read and changed through the logger's existing UDP AT
  command interface (port 48899) with `AT+SHWORKMODE=<device password>,<value>`.

This script automates reading and setting that value.

## Requirements

- Python 3.10 or newer (standard library only, no extra packages)
- The PC and the logger on the same network
- UDP port 48899 reachable on the logger

## Usage

Running the script without arguments prints the help:

```
python solarman_workmode.py
```

The logger's IP address is required. The UDP port is optional and defaults to 48899.

| Option | Description |
|---|---|
| `host` | Logger IP address (required) |
| `--port PORT` | UDP AT command port (default: 48899) |
| `--login CODE` | Login code used in `WIFIKIT-<CODE>-READ` (default: 214028, the factory value) |
| `--key PASSWORD` | Device password for `--set` (default: read automatically from `AT+KEY`) |
| `--status` | Show firmware version, NETP, SHWORKMODE and DATACHANNEL |
| `--read-key` | Read and print the device password (`AT+KEY`) |
| `--set VALUE` | Set `SHWORKMODE` to VALUE (0..255) and verify it |
| `--reboot` | Reboot the logger at the end (`AT+Z`) |

You need at least one command (`--status`, `--read-key`, `--set`, `--reboot`).
You can combine them.

### Examples

Show the current settings:

```
python solarman_workmode.py 192.168.1.50 --status
```

Enable Modbus TCP on port 8899 and reboot:

```
python solarman_workmode.py 192.168.1.50 --set 2 --reboot
```

Restore the factory value:

```
python solarman_workmode.py 192.168.1.50 --set 255 --reboot
```

### SHWORKMODE values

These come from firmware analysis. They are not officially documented and may
change in other firmware versions.

| Value | Meaning |
|---|---|
| `255` | Factory default: port 8899 ignores all requests |
| `1` | Modbus TCP on 8899, cloud upload probably disabled |
| `2` | Modbus TCP on 8899 (recommended) |

### After changing the setting

1. Wait 30–60 seconds after the reboot.
2. In your client (for example ha-solarman) use the **Modbus TCP** transport,
   port **8899**, slave/unit ID **1**. Solarman V5 (`tcp`) does not work on
   firmware 1.22.

## Scope and limitations

- Tested only on an LSW-3 logger with firmware `LSW3_15_MQTT_270A_1.22`.
  Other logger models or firmware versions may not have `SHWORKMODE` or may
  use it differently.
- The tool only changes a setting through the logger's own AT command
  interface. It does not modify, patch or contain any firmware.
- If the login code or device password was changed from the factory value,
  pass it with `--login` and/or `--key`.

## Disclaimer / No warranty

This software is provided **"as is", without warranty of any kind**, express or
implied. See [LICENSE.md](LICENSE.md).

By using it you accept that:

- **You use it at your own risk.** The authors are not liable for any damage,
  data loss, loss of monitoring or cloud data, device malfunction or other
  consequences.
- Changing device settings **may affect your warranty** or your support from
  the manufacturer or installer.
- Changing `SHWORKMODE` **may affect cloud upload** to the vendor's monitoring
  platform. Check this after the change, and restore the value with
  `--set 255` if needed.
- Use it **only on devices you own** or are authorized to manage.
- The behaviour described here comes from independent analysis and may be
  incomplete or wrong. Future firmware updates may change or remove it.

## License

MIT, see [LICENSE.md](LICENSE.md).
