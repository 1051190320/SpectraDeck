"""把 port-cyd28 的合并镜像烧到 0x1000。

CYD 的 CH340 只把 RTS 接到 EN，DTR 不控 IO0，所以：
  * --before default_reset 一定停在 boot:0x13（IO0 高）
  * 必须物理按住 BOOT，本脚本持续脉冲 EN 并检测，按住了就自动接手
  * 全程 115200：change_baud 会打断会话

用法：
  python flash.py --port COM76            # 一直等，按住 BOOT 即开始
  python flash.py --port COM76 --timeout 60
  python flash.py --port COM76 --already-in-download   # 已手动进下载模式
"""

import argparse
import os
import re
import sys
import time

import esptool
from serial import SerialException

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_IMAGE = os.path.join(HERE, "out", "bin",
                             "micropython-ESP32_GENERIC-4MB-cyd28-merged.bin")
BAUD = 115200
OFFSET = 0x1000
BOOT_RE = re.compile(rb"boot:(0x[0-9a-fA-F]+)")


class Port:
    """能自我修复的串口：CH340 抖动或 esptool 关闭句柄后自动重开。"""

    def __init__(self, name):
        self.name = name
        self.conn = None

    def open(self):
        import serial
        conn = serial.serial_for_url(self.name, exclusive=True, do_not_open=True)
        conn.rts = False
        conn.dtr = False
        conn.open()
        conn.baudrate = BAUD
        conn.timeout = 0.2
        self.conn = conn
        return conn

    def renew(self):
        self.close()
        time.sleep(0.4)
        return self.open()

    def close(self):
        if self.conn is not None:
            try:
                self.conn.rts = False
                self.conn.close()
            except Exception:
                pass
            self.conn = None

    def drain(self, seconds):
        deadline = time.time() + seconds
        data = b""
        while time.time() < deadline:
            try:
                if self.conn is None:
                    self.open()
                pending = self.conn.in_waiting
                if pending:
                    data += self.conn.read(pending)
                    continue
            except SerialException:
                self.renew()
            time.sleep(0.02)
        return data

    def pulse(self):
        try:
            if self.conn is None:
                self.open()
            self.conn.rts = True
            time.sleep(0.15)
            self.conn.rts = False
        except SerialException:
            self.renew()


def wait_download_mode(link, timeout=0.0):
    print("[1/4] 请按住 BOOT 键不放；脚本每秒脉冲一次复位，按住了自动继续", flush=True)
    started = time.time()
    shown = {}
    while timeout <= 0 or time.time() - started < timeout:
        link.pulse()
        log = link.drain(1.0)
        if b"waiting for download" in log:
            print("      已进入下载模式（waiting for download）—— 可以松手", flush=True)
            return True
        for match in BOOT_RE.finditer(log):
            value = match.group(1).decode()
            if value in ("0x0", "0x3"):
                print(f"      已进入下载模式（boot:{value}）—— 可以松手", flush=True)
                return True
            now = time.time()
            if shown.get(value, 0) < now - 15:
                print(f"      boot:{value} —— IO0 仍为高，BOOT 未按下（已等 {int(now - started)}s）",
                      flush=True)
                shown[value] = now
    print("      超时，未写入任何内容")
    return False


def connect(link, attempts, already=False):
    for round_index in (1, 2):
        conn = link.conn if (round_index == 1 and link.conn) else link.renew()
        rom = esptool.ESP32ROM(conn, baud=BAUD)
        print(f"[2/4] connect(no_reset) 第 {round_index} 轮 ...", flush=True)
        try:
            rom.connect(mode="no_reset", attempts=attempts, warnings=False)
        except Exception as error:
            print(f"      连不上：{type(error).__name__}", flush=True)
            continue
        print(f"      chip = {rom.get_chip_description()}", flush=True)
        return rom
    return None


def flash(rom, data, offset):
    """用 esptool 官方 write_flash 写整片镜像。

    不要手写 flash_begin/flash_block：ROM loader 直连时 flash_begin 会在
    115200 下超时（"Serial data stream stopped"），必须让 esptool 先加载
    stub flasher 再走 stub 的高速写路径。
    """
    print(f"[3/4] 擦除并写入 {len(data)} B @ 0x{offset:x} ...", flush=True)
    from esptool.cmds import write_flash

    write_flash(
        rom,
        [(offset, data)],
        flash_mode="dio",
        flash_size="4MB",
        flash_freq="40m",
        compress=True,
        force=True,
    )
    print("[4/4] 写入完成，硬复位", flush=True)
    try:
        rom.hard_reset()
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="COM76")
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--offset", default=hex(OFFSET))
    parser.add_argument("--timeout", type=float, default=0.0,
                        help="等待下载模式秒数；0=一直等")
    parser.add_argument("--already-in-download", action="store_true")
    args = parser.parse_args()

    offset = int(args.offset, 0)
    if not os.path.isfile(args.image):
        sys.exit(f"镜像不存在：{args.image}")
    with open(args.image, "rb") as handle:
        data = handle.read()
    if data[0] != 0xE9:
        sys.exit(f"镜像头不是 0xE9：{data[:4].hex()}")
    print(f"目标 {args.port} @ {BAUD}，0x{offset:x} <- {os.path.basename(args.image)} {len(data)} B",
          flush=True)

    link = Port(args.port)
    try:
        if not args.already_in_download and not wait_download_mode(link, args.timeout):
            return 2
        rom = connect(link, 2 if args.already_in_download else 40, args.already_in_download)
        if rom is None:
            print("未连接成功，未写入")
            return 3
        flash(rom, data, offset)
        sys.stdout.write(link.drain(6.0).decode("utf-8", "replace"))
        print()
    finally:
        link.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
