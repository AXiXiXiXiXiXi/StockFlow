param(
    [Parameter(Mandatory)] [string] $RuntimeRoot,
    [Parameter(Mandatory)] [string] $PythonExe,
    [Parameter(Mandatory)] [string] $LanAddress,
    [Parameter(Mandatory)] [string] $InterfaceAlias,
    [Parameter(Mandatory)] [string[]] $LanClients,
    [Parameter(Mandatory)] [string[]] $BlockedClients
)

$ErrorActionPreference = 'Stop'
$runtime = (Resolve-Path -LiteralPath $RuntimeRoot).Path
$python = (Resolve-Path -LiteralPath $PythonExe).Path
$caddy = Join-Path $runtime 'bin\caddy.exe'
$caddyConfig = Join-Path $runtime 'config\Caddyfile'
$active = Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias $InterfaceAlias -ErrorAction Stop |
    Where-Object IPAddress -eq $LanAddress
if (-not $active) { throw 'The configured IPv4 address is not assigned to the selected interface.' }

& $caddy validate --config $caddyConfig --adapter caddyfile
if ($LASTEXITCODE -ne 0) { throw 'Caddy configuration validation failed.' }

function Set-StockFlowFirewallRule {
    param([string] $Name, [string] $DisplayName, [string] $Action, [string[]] $RemoteAddress)

    $settings = @{
        Name = $Name
        Direction = 'Inbound'
        Action = $Action
        Enabled = 'True'
        Profile = 'Any'
        Protocol = 'TCP'
        LocalPort = 443
        LocalAddress = $LanAddress
        RemoteAddress = $RemoteAddress
        InterfaceAlias = $InterfaceAlias
        Program = $caddy
        EdgeTraversalPolicy = 'Block'
    }
    if (Get-NetFirewallRule -Name $Name -ErrorAction SilentlyContinue) {
        Set-NetFirewallRule @settings -NewDisplayName $DisplayName | Out-Null
    } else {
        New-NetFirewallRule @settings -DisplayName $DisplayName | Out-Null
    }
}

$block = @{
    Name = 'StockFlow-LAN-HTTPS-BlockOtherClients'
    DisplayName = 'StockFlow HTTPS block non-store sources'
    Action = 'Block'
    RemoteAddress = $BlockedClients
}
$allow = @{
    Name = 'StockFlow-LAN-HTTPS-AllowStore'
    DisplayName = 'StockFlow HTTPS store subnet only'
    Action = 'Allow'
    RemoteAddress = $LanClients
}
Set-StockFlowFirewallRule @block
Set-StockFlowFirewallRule @allow

$identity = ([System.Security.Principal.SecurityIdentifier]::new('S-1-5-19')).Translate(
    [System.Security.Principal.NTAccount]
).Value
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType ServiceAccount -RunLevel Limited
$startup = New-ScheduledTaskTrigger -AtStartup
$startupOptions = @{
    ExecutionTimeLimit = [TimeSpan]::Zero
    AllowStartIfOnBatteries = $true
    DontStopIfGoingOnBatteries = $true
    StartWhenAvailable = $true
    MultipleInstances = 'IgnoreNew'
    RestartCount = 3
    RestartInterval = New-TimeSpan -Minutes 1
}
$startupSettings = New-ScheduledTaskSettingsSet @startupOptions

$apiAction = New-ScheduledTaskAction -Execute $python -WorkingDirectory $runtime -Argument """$runtime\bin\run_api.py"" ""$runtime\config\active-api.json"""
$gatewayAction = New-ScheduledTaskAction -Execute $caddy -WorkingDirectory $runtime -Argument "run --config ""$caddyConfig"" --adapter caddyfile"
$apiTask = @{
    TaskName = 'StockFlow-LAN-API'; Trigger = $startup; Action = $apiAction; Principal = $principal
    Settings = $startupSettings; Description = 'StockFlow loopback API'; Force = $true
}
$gatewayTask = @{
    TaskName = 'StockFlow-LAN-HTTPS'; Trigger = $startup; Action = $gatewayAction; Principal = $principal
    Settings = $startupSettings; Description = 'StockFlow LAN HTTPS gateway'; Force = $true
}
Register-ScheduledTask @apiTask | Out-Null
Register-ScheduledTask @gatewayTask | Out-Null

$backupAction = New-ScheduledTaskAction -Execute $python -WorkingDirectory $runtime -Argument """$runtime\bin\backup.py"" ""$runtime\config\production-backup.json"""
$dailyOptions = @{
    ExecutionTimeLimit = New-TimeSpan -Minutes 30
    AllowStartIfOnBatteries = $true
    DontStopIfGoingOnBatteries = $true
    StartWhenAvailable = $true
    MultipleInstances = 'IgnoreNew'
}
$backupTask = @{
    TaskName = 'StockFlow-LAN-Backup'; Trigger = New-ScheduledTaskTrigger -Daily -At '03:00'; Action = $backupAction
    Principal = $principal; Settings = New-ScheduledTaskSettingsSet @dailyOptions
    Description = 'Daily encrypted StockFlow backup'; Force = $true
}
Register-ScheduledTask @backupTask | Out-Null

Start-ScheduledTask -TaskName 'StockFlow-LAN-API'
Start-ScheduledTask -TaskName 'StockFlow-LAN-HTTPS'
