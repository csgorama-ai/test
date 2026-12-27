param(
    [Parameter(Mandatory = $true)]
    [string]$LogPath
)

Set-Location -LiteralPath $PSScriptRoot
$ErrorActionPreference = "Continue"

$py = "python"
if (Get-Command py -ErrorAction SilentlyContinue) {
    $py = "py"
    $pyArgs = @("-3", "-u", "send_college_emails.py")
} else {
    $pyArgs = @("-u", "send_college_emails.py")
}

& $py @pyArgs 2>&1 | Tee-Object -FilePath $LogPath -Append
exit $LASTEXITCODE
