# RudeTectonics local preview server for Windows PowerShell 5.1 (built into Windows 10/11).
#
# Serves the "site" folder that sits next to the "tools" folder holding this script:
#
#   RudeTectonics-preview\
#     START_RUDETECTONICS.bat
#     README.txt
#     tools\serve.ps1      <- this file
#     site\index.html ...
#
# Listens on the loopback interface only (127.0.0.1 and ::1), so it needs no administrator rights,
# no URL reservation and no firewall exception. Nothing on the network can reach it.
# Keep this file pure ASCII: Windows PowerShell 5.1 reads BOM-less scripts in the ANSI code page.

param(
    [switch]$LogAll,   # print every request, not only errors
    [switch]$NoBrowser # do not open the browser
)

Set-StrictMode -Off
$ErrorActionPreference = 'Stop'

$PortFirst = 8740
$PortLast = 8760
$Workers = 10

function Fail([string]$msg) {
    Write-Host ''
    Write-Host $msg -ForegroundColor Red
    Write-Host ''
    exit 1
}

# ---------------------------------------------------------------- site folder
$siteRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($PSScriptRoot, '..', 'site'))
if (-not [System.IO.File]::Exists([System.IO.Path]::Combine($siteRoot, 'index.html'))) {
    Fail ("Could not find the website files in:`r`n  $siteRoot`r`n`r`n" +
          "Please extract the whole ZIP first (right-click the ZIP, Extract All...), then double-click " +
          "START_RUDETECTONICS.bat inside the extracted folder.")
}

# ---------------------------------------------------------------- content types
$mime = @{
    '.html' = 'text/html; charset=utf-8'
    '.htm' = 'text/html; charset=utf-8'
    '.js' = 'text/javascript; charset=utf-8'
    '.mjs' = 'text/javascript; charset=utf-8'
    '.css' = 'text/css; charset=utf-8'
    '.json' = 'application/json; charset=utf-8'
    '.map' = 'application/json; charset=utf-8'
    '.webmanifest' = 'application/manifest+json; charset=utf-8'
    '.xml' = 'application/xml; charset=utf-8'
    '.txt' = 'text/plain; charset=utf-8'
    '.glb' = 'model/gltf-binary'
    '.gltf' = 'model/gltf+json'
    '.bin' = 'application/octet-stream'
    '.wasm' = 'application/wasm'
    '.ktx2' = 'image/ktx2'
    '.hdr' = 'application/octet-stream'
    '.png' = 'image/png'
    '.jpg' = 'image/jpeg'
    '.jpeg' = 'image/jpeg'
    '.webp' = 'image/webp'
    '.avif' = 'image/avif'
    '.gif' = 'image/gif'
    '.svg' = 'image/svg+xml'
    '.ico' = 'image/x-icon'
    '.woff' = 'font/woff'
    '.woff2' = 'font/woff2'
    '.ttf' = 'font/ttf'
    '.otf' = 'font/otf'
    '.mp3' = 'audio/mpeg'
    '.ogg' = 'audio/ogg'
    '.wav' = 'audio/wav'
    '.mp4' = 'video/mp4'
    '.webm' = 'video/webm'
}

# ---------------------------------------------------------------- request handler (runs in a pool runspace)
$handler = @'
param($client, $siteRoot, $mime, $logAll)
$ErrorActionPreference = 'Stop'
$stream = $null
$st = @{ sent = $false; status = 0 }   # mutated by the functions below (hashtable = shared reference)
$target = '?'
$reasons = @{
    200 = 'OK'; 206 = 'Partial Content'; 301 = 'Moved Permanently'; 400 = 'Bad Request'; 403 = 'Forbidden'
    404 = 'Not Found'; 405 = 'Method Not Allowed'; 416 = 'Range Not Satisfiable'
    431 = 'Request Header Fields Too Large'; 500 = 'Internal Server Error'
}

function Send-Head([int]$code, [string]$type, [long]$length, [string[]]$extra) {
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('HTTP/1.1 ' + $code + ' ' + $reasons[$code] + "`r`n")
    [void]$sb.Append('Content-Type: ' + $type + "`r`n")
    [void]$sb.Append('Content-Length: ' + $length + "`r`n")
    [void]$sb.Append("Cache-Control: no-cache`r`n")
    [void]$sb.Append("Connection: close`r`n")
    [void]$sb.Append("X-Content-Type-Options: nosniff`r`n")
    if ($extra) { foreach ($h in $extra) { [void]$sb.Append($h + "`r`n") } }
    [void]$sb.Append("`r`n")
    $bytes = [System.Text.Encoding]::ASCII.GetBytes($sb.ToString())
    $st.sent = $true
    $st.status = $code
    $stream.Write($bytes, 0, $bytes.Length)
}

function Send-Text([int]$code, [string]$text, [bool]$isHead, [string[]]$extra) {
    $body = [System.Text.Encoding]::UTF8.GetBytes($text + "`n")
    Send-Head $code 'text/plain; charset=utf-8' $body.Length $extra
    if (-not $isHead) { $stream.Write($body, 0, $body.Length) }
}

try {
    $client.NoDelay = $true
    $client.ReceiveTimeout = 15000
    $client.SendTimeout = 60000
    $stream = $client.GetStream()

    # ---- read the request head (request line + headers), at most 16 KB
    $buf = New-Object byte[] 16384
    $total = 0
    $headEnd = -1
    while ($headEnd -lt 0) {
        if ($total -ge $buf.Length) { Send-Text 431 'Request headers too large.' $false $null; return }
        $n = $stream.Read($buf, $total, $buf.Length - $total)
        if ($n -le 0) { return }   # client opened a connection and closed it without a request
        $total += $n
        $headEnd = [System.Text.Encoding]::ASCII.GetString($buf, 0, $total).IndexOf("`r`n`r`n")
    }
    $head = [System.Text.Encoding]::ASCII.GetString($buf, 0, $headEnd)
    $lines = $head -split "`r`n"
    $parts = $lines[0].Split(' ')
    if ($parts.Length -ne 3 -or -not $parts[2].StartsWith('HTTP/')) { Send-Text 400 'Bad request.' $false $null; return }
    $method = $parts[0]
    $target = $parts[1]
    $headers = @{}
    for ($i = 1; $i -lt $lines.Length; $i++) {
        $c = $lines[$i].IndexOf(':')
        if ($c -gt 0) { $headers[$lines[$i].Substring(0, $c).Trim()] = $lines[$i].Substring($c + 1).Trim() }
    }
    $isHead = ($method -ceq 'HEAD')
    if (-not ($isHead -or $method -ceq 'GET')) {
        Send-Text 405 'Only GET and HEAD are supported.' $false @('Allow: GET, HEAD'); return
    }

    # ---- map the URL path to a file under the site root
    $rawPath = $target -replace '^[A-Za-z][A-Za-z0-9+.-]*://[^/]*', ''   # absolute-form request target
    $q = $rawPath.IndexOfAny([char[]]@('?', '#'))
    if ($q -ge 0) { $rawPath = $rawPath.Substring(0, $q) }
    if (-not $rawPath.StartsWith('/')) { Send-Text 400 'Bad request path.' $isHead $null; return }
    $path = [System.Uri]::UnescapeDataString($rawPath)
    $badChars = [char[]]@([char]0, ':', '\', '*', '?', '"', '<', '>', '|')
    if ($path.IndexOfAny($badChars) -ge 0 -or $path.IndexOfAny([System.IO.Path]::GetInvalidPathChars()) -ge 0) {
        Send-Text 400 'Bad request path.' $isHead $null; return
    }
    foreach ($seg in $path.Split('/')) {
        if ($seg.Trim().TrimEnd('.') -eq '' -and $seg.Contains('..')) { Send-Text 403 'Forbidden.' $isHead $null; return }
    }
    $rel = $path.TrimStart('/')
    if ($rel -eq '' -or $rel.EndsWith('/')) { $rel = $rel + 'index.html' }
    $rel = $rel.Replace('/', '\')
    $rootPrefix = $siteRoot.TrimEnd('\') + '\'
    $full = [System.IO.Path]::GetFullPath([System.IO.Path]::Combine($rootPrefix, $rel))
    if (-not $full.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        Send-Text 403 'Forbidden.' $isHead $null; return
    }
    if ([System.IO.Directory]::Exists($full)) {
        Send-Text 301 'Moved.' $isHead @('Location: ' + $rawPath + '/'); return
    }
    if (-not [System.IO.File]::Exists($full)) { Send-Text 404 ('Not found: ' + $path) $isHead $null; return }

    $ext = [System.IO.Path]::GetExtension($full).ToLowerInvariant()
    $type = $mime[$ext]
    if (-not $type) { $type = 'application/octet-stream' }

    $fs = New-Object System.IO.FileStream -ArgumentList @($full, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite, 65536)
    try {
        $size = $fs.Length
        $start = [long]0
        $end = $size - 1
        $code = 200
        $extra = @('Accept-Ranges: bytes')

        # ---- single "Range: bytes=a-b" / "bytes=a-" / "bytes=-n"; anything else is ignored (full 200 reply)
        $range = $headers['Range']
        if ($range -and $range -match '^\s*bytes\s*=\s*(\d{0,18})\s*-\s*(\d{0,18})\s*$') {
            $a = $Matches[1]
            $b = $Matches[2]
            if ($a -eq '' -and $b -eq '') {
                $code = 0
            } elseif ($a -eq '') {
                $suffix = [long]$b
                if ($suffix -le 0 -or $size -eq 0) { $code = 416 } else {
                    $start = [Math]::Max([long]0, $size - $suffix)
                    $code = 206
                }
            } else {
                $start = [long]$a
                if ($b -ne '') { $end = [Math]::Min([long]$b, $size - 1) }
                if ($start -ge $size -or $end -lt $start) { $code = 416 } else { $code = 206 }
            }
            if ($code -eq 0) { $code = 200; $start = [long]0; $end = $size - 1 }
            if ($code -eq 416) {
                Send-Text 416 'Range not satisfiable.' $isHead @('Content-Range: bytes */' + $size); return
            }
            if ($code -eq 206) { $extra += ('Content-Range: bytes ' + $start + '-' + $end + '/' + $size) }
        }

        $length = $end - $start + 1
        if ($length -lt 0) { $length = 0 }
        Send-Head $code $type $length $extra
        if (-not $isHead -and $length -gt 0) {
            [void]$fs.Seek($start, [System.IO.SeekOrigin]::Begin)
            $chunk = New-Object byte[] 65536
            $left = $length
            while ($left -gt 0) {
                $want = [int][Math]::Min([long]$chunk.Length, $left)
                $got = $fs.Read($chunk, 0, $want)
                if ($got -le 0) { break }
                $stream.Write($chunk, 0, $got)
                $left -= $got
            }
        }
        $stream.Flush()
    } finally {
        $fs.Dispose()
    }
} catch {
    # A failing request must never take the server down.
    if ($target -ne '?') {
        if ($st.sent) {
            # Usually the browser cancelled a download (page reload or navigation): not worth reporting.
            if ($logAll) { try { [Console]::WriteLine('  aborted  ' + $target) } catch { } }
        } else {
            if ($null -ne $stream) { try { Send-Text 500 'Internal server error.' $false $null } catch { } }
            $st.status = 500
            try { [Console]::WriteLine('  error  ' + $target + '  ' + $_.Exception.GetBaseException().Message) } catch { }
        }
    }
    # $target -eq '?': the connection closed or timed out before a request arrived (browser pre-connect).
} finally {
    if ($st.status -ne 0 -and ($logAll -or $st.status -ge 400)) {
        try { [Console]::WriteLine('  ' + $st.status + '  ' + $target) } catch { }
    }
    try { $client.Client.Shutdown([System.Net.Sockets.SocketShutdown]::Send) } catch { }
    try { $client.Close() } catch { }
}
'@

# ---------------------------------------------------------------- pick a free port and listen on loopback only
$listeners = $null
$port = 0
for ($p = $PortFirst; $p -le $PortLast; $p++) {
    $l4 = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $p)
    try { $l4.Start() } catch { continue }
    $list = @($l4)
    # Browsers usually try http://localhost on ::1 first, so also listen on the IPv6 loopback (same port) when
    # IPv6 is available. If ::1 on this port is taken by some other program, move on to the next port.
    if ([System.Net.Sockets.Socket]::OSSupportsIPv6) {
        $taken = $false
        try {
            $l6 = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::IPv6Loopback, $p)
            $l6.Start()
            $list += $l6
        } catch {
            $se = $_.Exception.GetBaseException()
            if ($se -is [System.Net.Sockets.SocketException]) {
                $code = $se.SocketErrorCode
                if ($code -eq [System.Net.Sockets.SocketError]::AddressAlreadyInUse) { $taken = $true }
                if ($code -eq [System.Net.Sockets.SocketError]::AccessDenied) { $taken = $true }
            }
            # any other IPv6 problem (e.g. IPv6 disabled): carry on with IPv4 only
        }
        if ($taken) {
            $l4.Stop()
            continue
        }
    }
    $listeners = $list
    $port = $p
    break
}
if ($null -eq $listeners) {
    Fail "No free port between $PortFirst and $PortLast. Close other preview windows and try again."
}

# ---------------------------------------------------------------- worker pool
$iss = [System.Management.Automation.Runspaces.InitialSessionState]::CreateDefault()
$pool = [System.Management.Automation.Runspaces.RunspaceFactory]::CreateRunspacePool(2, $Workers, $iss, $Host)
$pool.Open()
$jobs = New-Object System.Collections.Generic.List[object]

$url = "http://localhost:$port/"
try { $Host.UI.RawUI.WindowTitle = "RudeTectonics preview - $url" } catch { }
Write-Host ''
Write-Host '  RudeTectonics preview is running at:' -ForegroundColor Cyan
Write-Host ''
Write-Host "      $url" -ForegroundColor White
Write-Host "      (also http://127.0.0.1:$port/)" -ForegroundColor DarkGray
Write-Host ''
Write-Host '  Open it in Chrome or Edge. Close this window to stop the preview.' -ForegroundColor Cyan
Write-Host ''

if (-not $NoBrowser) {
    try { Start-Process $url } catch {
        Write-Host "  Could not open the browser automatically. Open $url yourself." -ForegroundColor Yellow
    }
}

# ---------------------------------------------------------------- accept loop
$accepts = New-Object 'System.Threading.Tasks.Task[]' $listeners.Count
for ($i = 0; $i -lt $listeners.Count; $i++) { $accepts[$i] = $listeners[$i].AcceptTcpClientAsync() }

try {
    while ($true) {
        # Wait up to 250 ms so Ctrl+C is noticed; returns at once when a browser connects.
        $idx = [System.Threading.Tasks.Task]::WaitAny($accepts, 250)
        if ($idx -ge 0) {
            $task = $accepts[$idx]
            $client = $null
            try { $client = $task.Result } catch {
                Write-Host ('  accept failed: ' + $_.Exception.Message) -ForegroundColor Yellow
                Start-Sleep -Milliseconds 100
            }
            $accepts[$idx] = $listeners[$idx].AcceptTcpClientAsync()
            if ($null -ne $client) {
                try {
                    $ps = [System.Management.Automation.PowerShell]::Create()
                    $ps.RunspacePool = $pool
                    [void]$ps.AddScript($handler, $true).AddArgument($client).AddArgument($siteRoot).AddArgument($mime).AddArgument([bool]$LogAll)
                    $jobs.Add(@{ PS = $ps; Handle = $ps.BeginInvoke() })
                } catch {
                    Write-Host ('  could not dispatch request: ' + $_.Exception.Message) -ForegroundColor Yellow
                    try { $client.Close() } catch { }
                }
            }
        }
        # Reap finished requests.
        for ($j = $jobs.Count - 1; $j -ge 0; $j--) {
            $job = $jobs[$j]
            if ($job.Handle.IsCompleted) {
                try { [void]$job.PS.EndInvoke($job.Handle) } catch { }
                try { $job.PS.Dispose() } catch { }
                $jobs.RemoveAt($j)
            }
        }
    }
} finally {
    foreach ($l in $listeners) { try { $l.Stop() } catch { } }
    try { $pool.Close(); $pool.Dispose() } catch { }
    Write-Host '  Preview stopped.'
}
