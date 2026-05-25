# accessibility/hub/start.ps1
# 통합 허브(Flask)를 띄운다. 이미 떠 있으면 접속 주소만 알려준다.
#   - 전자종이 문서:  http://<PC-IP>:8080/screen
#   - 소리 리모컨:    http://<PC-IP>:8080/listen
param(
    [int]$Port = 8080
)
$ErrorActionPreference = "Stop"
$here = "D:/Coding/accessibility/hub"

$listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    # 백틱 줄바꿈은 끝 공백에 취약해 한 줄로 호출한다.
    Start-Process -FilePath "python" -ArgumentList @("`"$here/server.py`"") -WorkingDirectory $here -WindowStyle Minimized
    Start-Sleep -Milliseconds 900
}

# 기본 게이트웨이가 있는(=실제 LAN/WiFi) 어댑터의 IPv4 주소
$ip = (Get-NetIPConfiguration |
    Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } |
    Select-Object -First 1).IPv4Address.IPAddress
if (-not $ip) { $ip = "<PC-IP>" }

Write-Output "HUB UP"
Write-Output "  screen -> http://${ip}:${Port}/screen   (전자종이로 문서 보기)"
Write-Output "  listen -> http://${ip}:${Port}/listen   (폰/기기로 소리 리모컨)"
