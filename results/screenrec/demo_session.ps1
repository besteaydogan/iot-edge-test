$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$OutputEncoding = [Text.Encoding]::UTF8
$Host.UI.RawUI.WindowTitle = 'EDGEBUF-DEMO'
try { mode con cols=140 lines=36 | Out-Null } catch {}
$env:PYTHONPATH = 'src'; $env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUNBUFFERED = '1'
Set-Location 'D:\PROJECT\iot-edge-project'
$log = 'D:\PROJECT\iot-edge-project\results\screenrec\steps.log'
$rectfile = 'D:\PROJECT\iot-edge-project\results\screenrec\rect.txt'
function Mark($t) { $ts = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0; [IO.File]::AppendAllText($log, ($ts.ToString('F3', [Globalization.CultureInfo]::InvariantCulture) + "`t" + $t + "`n"), (New-Object Text.UTF8Encoding($false))) }
function Run($cmd) { Write-Host -NoNewline 'PS D:\PROJECT\iot-edge-project> ' -ForegroundColor Yellow; foreach ($c in $cmd.ToCharArray()) { Write-Host -NoNewline $c; Start-Sleep -Milliseconds 35 }; Write-Host ''; Invoke-Expression $cmd }
Start-Sleep -Seconds 4
$rect = (Get-Content $rectfile -TotalCount 1).Trim()
Clear-Host
Mark 'Düzeneği doğrula'
Run 'python -m pytest'
Start-Sleep -Seconds 3
Clear-Host
Mark 'Canlı deney: gateway çökmesi (RAM vs SQLite)'
Run 'python -m edgebuf.runner --profile demo --only-scenario crash --out results/screenrec_live'
Start-Sleep -Seconds 3
Clear-Host
Mark 'Canlı koşunun sonuçları'
Run 'python -m edgebuf.appvideo show results/screenrec_live/summary.csv'
Start-Sleep -Seconds 3
Clear-Host
Mark 'Görsel kontrol: zaman çizelgesi'
Run 'python -m edgebuf.screenrec view results/screenrec_live/figures/timeline_crash_ram.png --secs 4 --rect $rect'
Start-Sleep -Seconds 1
Run 'python -m edgebuf.screenrec view results/screenrec_live/figures/timeline_crash_sqlite.png --secs 4 --rect $rect'
Start-Sleep -Seconds 3
Clear-Host
Mark 'Tam deney (162 koşu) — istatistiksel sonuçlar'
Run 'python -m edgebuf.appvideo show results/full/summary_agg.csv --scenario crash --rate 500'
Start-Sleep -Seconds 1
Run 'python -m edgebuf.screenrec view results/full/figures/delivery_rate.png --secs 4 --rect $rect'
Start-Sleep -Seconds 1
Run 'python -m edgebuf.screenrec view results/full/figures/put_latency.png --secs 4 --rect $rect'
Start-Sleep -Seconds 1
Run 'python -m edgebuf.screenrec view results/full/figures/resources_vs_backlog.png --secs 4 --rect $rect'
Start-Sleep -Seconds 3
Mark 'DEMO_DONE'
Start-Sleep -Seconds 2
