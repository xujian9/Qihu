$ErrorActionPreference = 'Stop'
$loginPath = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/demo-login.dpapi'
if (!(Test-Path -LiteralPath $loginPath)) { throw 'No local test credentials are available for this account.' }
$protected = ConvertTo-SecureString (Get-Content -Raw -LiteralPath $loginPath).Trim()
$login = [System.Net.NetworkCredential]::new('', $protected).Password | ConvertFrom-Json
@(
    [PSCustomObject]@{ Role='Elder'; Username=$login.elder.username; TemporaryPassword=$login.elder.password }
    [PSCustomObject]@{ Role='Family'; Username=$login.family.username; TemporaryPassword=$login.family.password }
) | Format-List
