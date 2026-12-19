$ErrorActionPreference = 'Stop'
$cfg = Get-Content 'E:/ow/build/idf-env.json' -Raw | ConvertFrom-Json -AsHashtable
foreach ($pair in $cfg.GetEnumerator()) { [Environment]::SetEnvironmentVariable($pair.Key,[string]$pair.Value,'Process') }
$env:Path = 'C:/msys64/mingw64/bin;E:/ow/tools/shim;C:/Espressif/tools/git/cmd;' + $cfg.PATH + ';C:/msys64/usr/bin'
$env:IDF_CCACHE_ENABLE = '0'
$env:PYTHONUTF8 = '1'
$repo = 'E:/ow/src/pico-vision-micropython-sdk'
$port = "$repo/ports/esp32"
$build = 'E:/ow/build/nicemcu-s3'
$source = 'F:/esp32编程/projects/OmniWatch/port-nicemcu-s3'
$stage = 'E:/ow/nicemcu-port'
New-Item -ItemType Directory -Force $stage | Out-Null
Copy-Item "$source/src" $stage -Recurse -Force
Copy-Item "$source/package.ps1" $stage -Force
(Get-Content "$source/manifest.py" -Raw).Replace('"src"','"E:/ow/nicemcu-port/src"') | Set-Content "$stage/manifest.py" -Encoding utf8NoBOM
$python = Join-Path $cfg.IDF_PYTHON_ENV_PATH 'Scripts/python.exe'
Set-Location $port
& $python "$repo/esp-idf/tools/idf.py" -D MICROPY_BOARD=ESP32_GENERIC_S3 -D MICROPY_BOARD_VARIANT=N16R8 -D "USER_C_MODULES=$port/usermod/micropython.cmake" -D "MICROPY_FROZEN_MANIFEST=$stage/manifest.py" -D FN_CANVAS_BUILTIN_FONTS=ON -B $build reconfigure *> 'E:/ow/build/nicemcu-config.log'
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$ninja = Join-Path $build 'build.ninja'
$rules = Get-Content $ninja -Raw
$cross = "$repo/mpy-cross/build/mpy-cross.exe"
& $cross --version
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$rules = $rules -replace '(?m)(^  COMMAND = )[^
]*make -C [^
]*mpy-cross[^
]*', '$1cmd.exe /C ver'
Set-Content $ninja $rules -Encoding utf8NoBOM
& 'E:/ow/tools/espressif/tools/ninja/1.12.1/ninja.exe' -C $build -j 8 all *> 'E:/ow/build/nicemcu-build.log'
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& "$stage/package.ps1"
exit $LASTEXITCODE
