param([string]$BaseUrl = 'https://127.0.0.1:5443')
$ErrorActionPreference = 'Stop'
$PSNativeCommandArgumentPassing = 'Standard'

function Invoke-Check {
    param([string]$Label, [int]$Expected, [string[]]$CurlArgs, [switch]$ShowHeaders)
    $body = [IO.Path]::GetTempFileName()
    $headers = [IO.Path]::GetTempFileName()
    try {
        $status = & curl.exe -ksS -o $body -D $headers -w '%{http_code}' @CurlArgs
        if ($LASTEXITCODE -ne 0 -or "$status" -ne "$Expected") {
            throw "$Label expected HTTP $Expected but got $status"
        }
        Write-Host "$Label -> HTTP $status"
        if ($ShowHeaders) {
            $protection = Get-Content $headers | Where-Object {
                $_ -match '^(Strict-Transport-Security|Content-Security-Policy|X-Content-Type-Options):'
            }
            if ($protection.Count -ne 3) { throw 'Missing security headers' }
            $protection | ForEach-Object { Write-Host $_ }
        }
        $response = Get-Content $body -Raw
        if ($response) { return $response | ConvertFrom-Json }
    } finally {
        Remove-Item -LiteralPath $body, $headers -ErrorAction SilentlyContinue
    }
}

if (!$env:LAB_PASSWORD) { throw 'Set LAB_PASSWORD to the same demo value as the server' }
$login = @{email='student@example.test'; password=$env:LAB_PASSWORD} | ConvertTo-Json -Compress
$fixtures = @{}
try {
    $payloads = @{
        login = $login
        invalid = '{"content":" "}'
        create = '{"content":"First post"}'
        update = '{"content":"Updated post"}'
    }
    foreach ($key in $payloads.Keys) {
        $fixtures[$key] = [IO.Path]::GetTempFileName()
        [IO.File]::WriteAllText($fixtures[$key], $payloads[$key])
    }
    $json = @('-H', 'Content-Type: application/json')
    $null = Invoke-Check 'JWT without token' 401 @("$BaseUrl/posts") -ShowHeaders
    $tokens = Invoke-Check 'Login' 200 (@("$BaseUrl/auth/login") + $json + @('--data-binary', "@$($fixtures.login)"))
    $fixtures.refresh = [IO.Path]::GetTempFileName()
    $refresh = @{refreshToken=$tokens.refreshToken} | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($fixtures.refresh, $refresh)
    $refreshArgs = @("$BaseUrl/auth/refresh") + $json + @('--data-binary', "@$($fixtures.refresh)")
    $tokens = Invoke-Check 'Rotate refresh token' 200 $refreshArgs
    $null = Invoke-Check 'Reject used refresh token' 401 $refreshArgs
    $auth = @('-H', "Authorization: Bearer $($tokens.accessToken)")
    $null = Invoke-Check 'Reject blank content' 400 (@("$BaseUrl/posts") + $auth + $json + @('--data-binary', "@$($fixtures.invalid)"))
    $post = Invoke-Check 'Create' 201 (@("$BaseUrl/posts") + $auth + $json + @('--data-binary', "@$($fixtures.create)"))
    $url = "$BaseUrl/posts/$($post.id)"
    $null = Invoke-Check 'List' 200 (@("$BaseUrl/posts") + $auth)
    $null = Invoke-Check 'Read' 200 (@($url) + $auth)
    $updated = Invoke-Check 'Update' 200 (@($url, '-X', 'PUT') + $auth + $json + @('--data-binary', "@$($fixtures.update)"))
    if ($updated.content -ne 'Updated post') { throw 'Update did not change content' }
    $null = Invoke-Check 'Delete' 204 (@($url, '-X', 'DELETE') + $auth)
    $null = Invoke-Check 'Read deleted post' 404 (@($url) + $auth)
    1..5 | ForEach-Object {
        $expected = if ($_ -eq 5) { 429 } else { 200 }
        $null = Invoke-Check "Login limit attempt $($_ + 1)" $expected (@("$BaseUrl/auth/login") + $json + @('--data-binary', "@$($fixtures.login)"))
    }
} finally {
    foreach ($path in $fixtures.Values) { Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue }
}
