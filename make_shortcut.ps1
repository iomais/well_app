# ============================================================
#  اختصار سطح المكتب: «آبار مؤسسة أمة واحدة»
#  بيشاور على run_local.bat في نفس المجلد اللي فيه الملف ده،
#  وبياخد الأيقونة wells.ico. لو الاختصار موجود وسليم مابيعملش تكرار.
#  بيتشغل من run_local.bat أو يدويًا.
# ============================================================
$ErrorActionPreference = 'Stop'
try {
    $folder = Split-Path -Parent $MyInvocation.MyCommand.Path
    $bat    = Join-Path $folder 'run_local.bat'
    $exe    = Join-Path $folder 'wells-launcher.exe'
    $icon   = Join-Path $folder 'wells.ico'
    if (-not (Test-Path $bat)) { exit 0 }
    # الاختصار بيفتح الـEXE لو موجود (أيقونته مدمجة)، وإلا البات
    $target = $bat
    if (Test-Path $exe) { $target = $exe }

    $desktop = [Environment]::GetFolderPath('Desktop')
    if (-not $desktop) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
    $lnkPath = Join-Path $desktop 'آبار مؤسسة أمة واحدة.lnk'

    $need = $true
    if (Test-Path $lnkPath) {
        try {
            $sh = New-Object -ComObject WScript.Shell
            $cur = $sh.CreateShortcut($lnkPath)
            if ($cur.TargetPath -eq $target -and $cur.WorkingDirectory -eq $folder -and $cur.IconLocation -like "$icon*") {
                $need = $false
            }
        } catch { $need = $true }
    }

    if ($need) {
        $sh = New-Object -ComObject WScript.Shell
        $lnk = $sh.CreateShortcut($lnkPath)
        $lnk.TargetPath = $target
        $lnk.WorkingDirectory = $folder
        if (Test-Path $icon) { $lnk.IconLocation = $icon }
        $lnk.Description = 'تشغيل موقع آبار مؤسسة أمة واحدة'
        $lnk.Save()
    }
} catch {
    # الاختصار رفاهية: لو فشل منوقفش تشغيل الموقع
}
exit 0
