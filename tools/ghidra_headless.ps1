# Runs Ghidra headless with the portable Java 25 and space-free (8.3) paths.
# Usage: .\ghidra_headless.ps1 <logfile> <analyzeHeadless args...>
param([string]$Log, [Parameter(ValueFromRemainingArguments = $true)] $Rest)
$root = Split-Path $PSScriptRoot -Parent
$env:JAVA_HOME = (Get-ChildItem "$PSScriptRoot" -Directory | Where-Object Name -like 'jdk-25*').FullName
$fso = New-Object -ComObject Scripting.FileSystemObject
$g = $fso.GetFolder("$PSScriptRoot\ghidra_12.2_PUBLIC").ShortPath
$proj = $fso.GetFolder("$root\work\ghidra").ShortPath
$scripts = $fso.GetFolder("$PSScriptRoot\ghidra_scripts").ShortPath
& "$g\support\analyzeHeadless.bat" $proj lsw2 -scriptPath $scripts @Rest *> $Log
"exit $LASTEXITCODE"
Get-Content $Log | Select-String -Pattern 'ERROR|REPORT' | Select-Object -First 15
