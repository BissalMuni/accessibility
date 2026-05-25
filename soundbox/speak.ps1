# accessibility/soundbox/speak.ps1
# 정리된 구어체 문서를 "새 콘솔 창"에서 문장 단위 재생기로 띄운다.
# 재생기는 키보드 입력(반복/다음/이전)을 받아야 하므로 반드시 별도 창에서 실행한다.
param(
    [Parameter(Mandatory = $true)][string]$File
)
$ErrorActionPreference = "Stop"

$root = "D:/Coding/accessibility/soundbox"
if (-not (Test-Path $File)) { throw "파일이 없습니다: $File" }

# python 콘솔 앱은 Start-Process 시 자체 창을 얻는다 → 사용자가 키로 조작 가능
# 백틱 줄바꿈은 끝 공백에 취약해 한 줄로 호출한다.
Start-Process -FilePath "python" -ArgumentList @("`"$root/player.py`"", "`"$File`"") -WorkingDirectory $root

Write-Output "PLAYER LAUNCHED -> $File"
