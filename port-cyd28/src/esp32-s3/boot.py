# 空的 boot.py（保持 MicroPython 默认行为）。
#
# 应用启动放在 main.py：boot.py 阶段的 sys.stdout.buffer.flush() 会永久阻塞，
# 而 protocol 每次写帧后都要 flush，放在 boot 里会导致应用卡死。
