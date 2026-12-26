param(
    [Parameter(Mandatory)][string]$Directory,
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version,
    [switch]$Signed
)
$ErrorActionPreference = 'Stop'
$portable = Get-Item -LiteralPath (Join-Path $Directory 'FolioShift-PDF-Portable-x64.exe')
$installer = Get-Item -LiteralPath (Join-Path $Directory 'FolioShift-PDF-Setup-x64.msi')

function Confirm-FolioShiftFile([System.IO.FileInfo]$File) {
    if ($File.Extension -eq '.exe') {
        $info = $File.VersionInfo
        if ($info.ProductName -cne 'FolioShift PDF' -or $info.ProductVersion -cne $Version -or $info.FileVersion -cne $Version) {
            throw "Unexpected product or version in $($File.Name)"
        }
    }
    $signature = Get-AuthenticodeSignature -LiteralPath $File.FullName
    if ($Signed) {
        if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate -or
            $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -cne 'SignPath Foundation') {
            throw "Expected timestamped SignPath Foundation signature on $($File.Name), got $($signature.Status)"
        }
    } elseif ($signature.Status -ne 'NotSigned') {
        throw "Unexpected signature status on $($File.Name) before signing"
    }
    Write-Host "$($File.Name) - $($signature.Status)"
}

Confirm-FolioShiftFile $portable
Confirm-FolioShiftFile $installer
$engine = New-Object -ComObject WindowsInstaller.Installer
$database = $engine.OpenDatabase($installer.FullName, 0)
$properties = $database.OpenView('SELECT `Property`, `Value` FROM `Property`')
$properties.Execute()
$metadata = @{}
while ($record = $properties.Fetch()) {
    $metadata[$record.StringData(1)] = $record.StringData(2)
}
$properties.Close()
if ($metadata.ProductName -cne 'FolioShift PDF' -or $metadata.ProductVersion -cne $Version) {
    throw 'Unexpected MSI product name or version'
}

# Administrative extraction on a disposable runner does not register the product.
$target = Join-Path ([System.IO.Path]::GetTempPath()) ("FolioShift-" + [guid]::NewGuid())
$arguments = '/a "{0}" /qn /norestart TARGETDIR="{1}"' -f $installer.FullName, $target
$process = Start-Process msiexec.exe -WindowStyle Hidden -ArgumentList $arguments -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "MSI extraction failed with code $($process.ExitCode)" }
$apps = @(Get-ChildItem -LiteralPath $target -Recurse -File -Filter 'FolioShift PDF.exe')
if ($apps.Count -ne 1) { throw 'Expected one installed executable' }
Confirm-FolioShiftFile $apps[0]
if ($env:GITHUB_OUTPUT) { "executable=$($apps[0].FullName)" >> $env:GITHUB_OUTPUT }

foreach ($file in @($portable, $installer)) {
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash
    $line = "$($file.Name) SHA-256 $hash"
    Write-Host $line
    if ($env:GITHUB_STEP_SUMMARY) { "- $line" >> $env:GITHUB_STEP_SUMMARY }
}
