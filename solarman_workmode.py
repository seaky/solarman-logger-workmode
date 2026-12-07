#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 https://github.com/seaky
#
# Independent, unofficial tool. Not affiliated with, endorsed or supported by
# Solarman, IGEN Tech or High-Flying. All trademarks belong to their owners.
# Provided "as is", without warranty of any kind; use at your own risk.
# See LICENSE.md and README.md.
"""
LSW-3 data logger AT command tool (firmware LSW3_15_MQTT_270A 1.22+).

Firmware 1.22 no longer handles Solarman V5 frames on TCP port 8899. Instead the
port acts as a Modbus TCP gateway, but only when SHWORKMODE is set to 1 or 2.
Factory value is 255, in which case every request on port 8899 is silently
dropped. This tool reads and sets SHWORKMODE over the logger's UDP AT command
interface (default port 48899).
"""
import argparse
import socket
import sys
import time

DEFAULT_PORT = 48899
DEFAULT_LOGIN = "214028"

EPILOG = """\
examples:
  %(prog)s 192.168.30.28 --status                 show current settings
  %(prog)s 192.168.30.28 --read-key               read the device password (AT+KEY)
  %(prog)s 192.168.30.28 --set 2 --reboot         enable Modbus TCP on 8899 and reboot
  %(prog)s 192.168.30.28 --set 255 --reboot       restore factory value and reboot
  %(prog)s 192.168.30.28 --reboot                 reboot only
  %(prog)s 192.168.30.28 --port 48899 --status    use an explicit UDP port

SHWORKMODE values (from firmware analysis, not officially documented):
  255   factory default: port 8899 ignores all requests
  1     Modbus TCP on 8899, cloud upload probably disabled
  2     Modbus TCP on 8899 (recommended)

After changing SHWORKMODE use Modbus TCP transport in Home Assistant
(port 8899, slave 1); Solarman V5 is not supported on 8899 by firmware 1.22.
"""


class Logger:
    """Minimal client for the logger's UDP AT command interface."""

    def __init__(self, host: str, port: int, timeout: float = 3.0):
        self.addr = (host, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.settimeout(timeout)

    def _send(self, data: str, wait: bool = True) -> str | None:
        """Send a datagram and optionally wait for the reply."""
        self.sock.sendto(data.encode("ascii"), self.addr)
        if not wait:
            return None
        try:
            return self.sock.recvfrom(1024)[0].decode("ascii", "replace").strip()
        except socket.timeout:
            raise TimeoutError(f"no reply to: {data.strip()}")

    def login(self, code: str) -> str:
        """Enter AT command mode. Returns 'IP,MAC,serial'."""
        hello = self._send(f"WIFIKIT-{code}-READ")
        self._send("+ok", wait=False)
        time.sleep(0.2)
        return hello

    def at(self, cmd: str, quiet: bool = False) -> str:
        """Run an AT command and return the raw reply."""
        res = self._send(cmd + "\n")
        if not quiet:
            print(f"{cmd:<32} -> {res}")
        return res

    def value(self, cmd: str) -> str:
        """Run a query AT command and return the value after '+ok='."""
        res = self.at(cmd, quiet=True)
        if not res.startswith("+ok="):
            raise RuntimeError(f"unexpected reply to {cmd}: {res}")
        return res[4:].strip()

    def at_nowait(self, cmd: str):
        """Send an AT command without waiting for a reply (e.g. AT+Z, AT+Q)."""
        self._send(cmd + "\n", wait=False)

    def close(self):
        self.sock.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Read or set SHWORKMODE on an LSW-3 data logger (firmware 1.22+) "
                    "via its UDP AT command interface.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("host", help="logger IP address (required)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT,
                   help=f"UDP AT command port (default: {DEFAULT_PORT})")
    p.add_argument("--login", default=DEFAULT_LOGIN, metavar="CODE",
                   help=f"login code used in WIFIKIT-<CODE>-READ (default: {DEFAULT_LOGIN})")
    p.add_argument("--key", metavar="PASSWORD",
                   help="device password for --set (default: read from AT+KEY)")

    cmds = p.add_argument_group("commands (at least one is required)")
    cmds.add_argument("--status", action="store_true",
                      help="show firmware version, NETP, SHWORKMODE and DATACHANNEL")
    cmds.add_argument("--read-key", action="store_true",
                      help="read and print the device password (AT+KEY)")
    cmds.add_argument("--set", type=int, metavar="VALUE",
                      help="set SHWORKMODE to VALUE (0..255), then verify it")
    cmds.add_argument("--reboot", action="store_true",
                      help="reboot the logger at the end (AT+Z)")
    return p


def main() -> int:
    parser = build_parser()

    # No arguments at all: show help instead of an error.
    if len(sys.argv) == 1:
        parser.print_help()
        return 0

    args = parser.parse_args()

    # Host given but no command: show help as well.
    if not (args.status or args.read_key or args.set is not None or args.reboot):
        parser.print_help()
        return 0

    if args.set is not None and not 0 <= args.set <= 255:
        parser.error("--set VALUE must be between 0 and 255")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    lg = Logger(args.host, args.port)
    try:
        try:
            hello = lg.login(args.login)
        except TimeoutError:
            print(f"Error: no reply to WIFIKIT-{args.login}-READ on {args.host}:{args.port} "
                  "(wrong IP, port or login code).", file=sys.stderr)
            return 1
        print("Logger (IP,MAC,serial):", hello)

        if args.status or args.set is not None:
            lg.at("AT+VER")
            lg.at("AT+NETP")
            lg.at("AT+SHWORKMODE")
            lg.at("AT+DATACHANNEL")

        key = args.key
        if args.read_key or (args.set is not None and key is None):
            key = lg.value("AT+KEY")
            print(f"{'AT+KEY':<32} -> {key}")

        if args.set is not None:
            res = lg.at(f"AT+SHWORKMODE={key},{args.set}")
            if not res.startswith("+ok"):
                print("Error: setting failed "
                      "(+ERR=-1: wrong password, +ERR=-4: wrong number of parameters).",
                      file=sys.stderr)
                return 1
            now = lg.value("AT+SHWORKMODE")
            print(f"Verify: SHWORKMODE = {now}")
            if now != str(args.set):
                print("Error: read-back value differs!", file=sys.stderr)
                return 1

        if args.reboot:
            print("Rebooting (AT+Z)... the logger will be back in about 30-60 s.")
            lg.at_nowait("AT+Z")
        else:
            if args.set is not None:
                print("Done. Reboot the logger to apply (--reboot).")
            lg.at_nowait("AT+Q")  # leave AT command mode
        return 0
    except (TimeoutError, RuntimeError) as e:
        print("Error:", e, file=sys.stderr)
        return 1
    finally:
        time.sleep(0.2)
        lg.close()


if __name__ == "__main__":
    sys.exit(main())
