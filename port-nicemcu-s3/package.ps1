$ErrorActionPreference = 'Stop'
$cfg = Get-Content 'E:/ow/build/idf-env.json' -Raw | ConvertFrom-Json -AsHashtable
$python = Join-Path $cfg.IDF_PYTHON_ENV_PATH 'Scripts/python.exe'
$repo = 'E:/ow/src/pico-vision-micropython-sdk'
$build = 'E:/ow/build/nicemcu-s3'
$out = 'F:/esp32编程/projects/OmniWatch/port-nicemcu-s3/out'
New-Item -ItemType Directory -Force $out | Out-Null
Set-Location $build
& $python "$repo/ports/esp32/makeimg.py" sdkconfig bootloader/bootloader.bin partition_table/partition-table.bin micropython.bin "$out/SpectraDeck-NiceMCU-S3-2.8IPS.bin" micropython.uf2
exit $LASTEXITCODE
