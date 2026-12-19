"""Validate and flash a SpectraDeck merged image with esptool 5.x."""
import argparse
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BOARDS = {
    0: ("CYD ESP32-2432S028", "esp32", 0x1000, 4, "port-cyd28/src/esp32-s3/main.py"),
    9: ("NiceMCU-S3-2.8IPS V1.0", "esp32s3", 0, 16, "port-nicemcu-s3/src/main.py"),
}
CHUNK_SIZE = 256 * 1024


def inspect(data):
    if len(data) < 24 or data[0] != 0xE9:
        raise ValueError("镜像缺少 ESP32 引导头，请选择合并 .bin 文件。")
    chip_id = struct.unpack_from("<H", data, 12)[0]
    if chip_id not in BOARDS:
        raise ValueError(f"不支持的 ESP32 镜像芯片编号：{chip_id}")
    board = BOARDS[chip_id]
    _, _, base, flash_mb, _ = board
    table_at, app_at = 0x8000 - base, 0x10000 - base
    if len(data) < app_at + 24 or data[app_at] != 0xE9:
        raise ValueError("镜像缺少 0x10000 处的应用程序。")
    if struct.unpack_from("<H", data, app_at + 12)[0] != chip_id:
        raise ValueError("引导程序与应用程序的芯片编号不一致。")
    for offset in range(table_at, table_at + 0xC00, 32):
        magic, kind, subtype, address, size = struct.unpack_from("<HBBII", data, offset)
        if magic != 0x50AA:
            break
        if kind == 0 and subtype == 0 and address == 0x10000:
            if address + size > flash_mb * 1024 * 1024 or len(data) - app_at > size:
                raise ValueError("应用程序超出 Flash 分区。")
            return board
    raise ValueError("镜像缺少有效的 factory 分区。")


def command(module, args, *, timeout=90):
    result = subprocess.run([sys.executable, "-m", module, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                            timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stdout.strip())
    return result.stdout


def choose_port():
    from serial.tools.list_ports import comports
    ports = sorted(comports())
    if not ports:
        raise ValueError("未找到串口，请检查 USB 数据线和驱动。")
    for index, item in enumerate(ports, 1):
        print(f"{index}. {item.device}  {item.description}")
    index = int(input("选择串口编号："))
    if not 1 <= index <= len(ports):
        raise ValueError("串口编号无效。")
    return ports[index - 1].device


def detect_board(port, manual):
    output = command("esptool", ["--chip", "auto", "--port", port,
                     "--baud", "115200", "--before", "no-reset" if manual else "default-reset",
                     "--after", "no-reset", "--connect-attempts", "5", "flash-id"])
    chip = re.search(r"Chip type:\s*(ESP32(?:-S3)?)(?=[\s(]|$)", output)
    size = re.search(r"Detected flash size:\s*(\d+)\s*MB", output, re.IGNORECASE)
    if chip and size:
        for board in BOARDS.values():
            if board[1] == chip[1].lower().replace("-", "") and board[3] == int(size[1]):
                return board
    raise ValueError("未识别为受支持的 ESP32 4MB 或 ESP32-S3 16MB 设备。")


def choose_image(root, board):
    # Only search explicitly board-scoped locations: chip type alone cannot identify panel wiring.
    if board[1] == "esp32":
        locations = [(root / "firmware", "SpectraDeck-CYD28*.bin"),
                     (root / "port-cyd28/out/bin", "*cyd28-merged.bin")]
    else:
        locations = [(root / "firmware", "SpectraDeck-NiceMCU-S3-2.8IPS*.bin"),
                     (root / "port-nicemcu-s3/out", "SpectraDeck-NiceMCU-S3-2.8IPS*.bin")]
    matches = []
    for folder, pattern in locations:
        for path in sorted(folder.glob(pattern)):
            try:
                if inspect(path.read_bytes()) == board:
                    matches.append(path)
            except (OSError, ValueError, struct.error):
                continue
    if not matches:
        raise ValueError("未找到匹配固件。请将对应板型的合并镜像放入仓库 firmware 目录，或直接拖入 BIN。")
    if len(matches) == 1:
        return matches[0]
    for index, path in enumerate(matches, 1):
        print(f"{index}. {path}")
    index = int(input("发现多份匹配固件，请选择编号："))
    if not 1 <= index <= len(matches):
        raise ValueError("固件编号无效。")
    return matches[index - 1]


def flash(data, port, board, manual):
    _, chip, base, flash_mb, _ = board
    common = ["--chip", chip, "--port", port, "--baud", "115200", "--after", "no-reset"]
    before = "no-reset" if manual or chip == "esp32" else "default-reset"
    info = command("esptool", common + ["--before", before, "--connect-attempts", "5", "flash-id"])
    detected = re.search(r"Detected flash size:\s*(\d+)\s*MB", info, re.IGNORECASE)
    if not detected or int(detected[1]) != flash_mb:
        raise ValueError(f"设备 Flash 容量与镜像不一致，镜像要求 {flash_mb} MB。")
    with tempfile.TemporaryDirectory(prefix="spectradeck-flash-") as work:
        chunk = str(Path(work) / "chunk.bin")
        count = (len(data) + CHUNK_SIZE - 1) // CHUNK_SIZE
        for index, start in enumerate(range(0, len(data), CHUNK_SIZE), 1):
            Path(chunk).write_bytes(data[start:start + CHUNK_SIZE])
            args = common + ["--before", "no-reset", "write-flash", "--flash-mode", "keep",
                             "--flash-size", "keep", hex(base + start), chunk]
            for attempt in range(2):
                try:
                    output = command("esptool", args)
                    if "Hash of data verified" not in output:
                        raise RuntimeError(output.strip() or "没有收到分段校验结果。")
                    break
                except (RuntimeError, subprocess.TimeoutExpired):
                    if attempt:
                        raise
                    print(f"第 {index} 段未完成，重试当前段。", flush=True)
            print(f"[{index}/{count}] {base + start:#08x} 写入并校验通过", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="合并 BIN 文件")
    parser.add_argument("--port", help="目标串口，例如 COM7")
    parser.add_argument("--manual", action="store_true", help="设备已手动进入下载模式")
    parser.add_argument("--inspect", action="store_true", help="仅校验镜像，不打开串口")
    args = parser.parse_args()
    try:
        port = args.port
        if args.inspect and not args.image:
            raise ValueError("--inspect 需要指定 BIN 文件，不会连接设备自动选择。")
        if args.image:
            image = Path(args.image).expanduser()
            data = image.read_bytes()
            board = inspect(data)
        else:
            port = port or choose_port()
            print("正在识别芯片和 Flash；CYD 如连接失败，请用 BOOT/RST 进下载模式并加 --manual。")
            board = detect_board(port, args.manual)
            image = choose_image(Path(__file__).resolve().parents[1], board)
            data = image.read_bytes()
            if inspect(data) != board:
                raise ValueError("固件已发生变化，请重新运行。")
        print(f"固件：{image}")
        print(f"板型：{board[0]}，写入地址：{board[2]:#x}，镜像：{len(data):,} 字节")
        if args.inspect:
            return 0
        port = port or choose_port()
        print("请核对物理板型和串口，并关闭正在占用该串口的上位机。")
        if args.manual or board[1] == "esp32":
            print("请按住 BOOT，按一下 RST，松开 RST 后再松开 BOOT。")
        if input(f"输入 {port} 确认覆盖目标固件：").strip().casefold() != port.casefold():
            print("已取消，未写入设备。")
            return 1
        flash(data, port, board, args.manual)
        print("所有分段已通过校验。松开 BOOT 后按一下 RST 启动。")
        print(f"若设备首次启动后只进入 REPL，请用 mpremote 写入 {board[4]} 到设备根目录的 main.py。")
        return 0
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.TimeoutExpired, EOFError) as exc:
        print(f"未完成：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
