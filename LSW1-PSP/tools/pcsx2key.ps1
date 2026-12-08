param([string]$Seq, [string]$Proc = "pcsx2-qt")
# Send a key sequence to the PCSX2 window (scancode SendInput). Seq items: key:ms (hold), wait:s, shot:path
# keys: K=cross L=circle J=square I=triangle Return=start, W/A/S/D left stick, Up/Down/Left/Right dpad
Add-Type @"
using System; using System.Runtime.InteropServices;
public class K {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern uint MapVirtualKey(uint c, uint t);
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte sc, uint f, UIntPtr e);
  public static void Down(byte vk){ uint sc=MapVirtualKey(vk,0); uint f=8; if(vk>=0x25&&vk<=0x28) f|=1; keybd_event(vk,(byte)sc,f,UIntPtr.Zero); }
  public static void Up(byte vk){ uint sc=MapVirtualKey(vk,0); uint f=8|2; if(vk>=0x25&&vk<=0x28) f|=1; keybd_event(vk,(byte)sc,f,UIntPtr.Zero); }
}
"@
$vk = @{ K=0x4B; L=0x4C; J=0x4A; I=0x49; Return=0x0D; W=0x57; A=0x41; S=0x53; D=0x44; Up=0x26; Down=0x28; Left=0x25; Right=0x27; Q=0x51; E=0x45; T=0x54; F=0x46; G=0x47; H=0x48; Backspace=0x08 }
$p = Get-Process $Proc | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
[K]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; Start-Sleep -Milliseconds 300
foreach ($it in $Seq.Split(' ', [StringSplitOptions]::RemoveEmptyEntries)) {
  $a, $b = $it.Split(':', 2)
  if ($a -eq 'wait') { Start-Sleep -Milliseconds ([double]$b * 1000); continue }
  if ($a -eq 'shot') { & "$PSScriptRoot\winshot.ps1" -Proc $Proc -Out $b | Out-Null; continue }
  $keys = $a.Split('+'); $ms = if ($b) { [int]$b } else { 120 }
  foreach ($k in $keys) { [K]::Down([byte]$vk[$k]) }
  Start-Sleep -Milliseconds $ms
  foreach ($k in $keys) { [K]::Up([byte]$vk[$k]) }
  Start-Sleep -Milliseconds 150
}
