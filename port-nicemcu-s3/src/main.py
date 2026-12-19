"""启动入口：等 REPL 就绪后再启动应用主体。

背景：MicroPython 自动执行 main.py 时，sys.stdout 尚未进入交互式 REPL 状态，
此时 protocol 写帧调用的 flush() 会永久阻塞，应用会静默卡死。
在 REPL 里手动跑 main() 则一切正常。

对策：先让出 CPU 一小段时间，等内核把控制台切换到稳定状态再启动。
"""

import time

# 让控制台/REPL 完成初始化（实测 300ms 足够，这里给 800ms 余量）。
time.sleep_ms(800)

import gc

gc.collect()

import app_entry as _app

_app.main()
