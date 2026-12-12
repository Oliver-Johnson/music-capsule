# Takes the README screenshots.
#
# The capsule hides itself from screen capture, so ordinary screenshot tools
# can't see it. This script switches the capsule to its demo song (so your own
# music isn't in the pictures), puts a colourful backdrop behind it, asks the
# capsule for its own snapshot (collapsed and expanded, over a dark and a
# light backdrop) and saves the pictures in docs\images.
#
#   1. Start Music Capsule from File Explorer.
#   2. Keep the mouse away from the capsule, then run:
#        powershell -ExecutionPolicy Bypass -File tools\take-screenshots.ps1
#
# The backdrop appears at the top of the screen for about 20 seconds.

$ErrorActionPreference = 'Stop'
$outDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'docs\images'
New-Item -ItemType Directory -Force $outDir | Out-Null
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Namespace Shots -Name Dpi -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr ctx);
[DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(POINT p);
[DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr h, uint flags);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder s, int n);
[DllImport("user32.dll")] public static extern IntPtr GetThreadDpiAwarenessContext();
[DllImport("user32.dll")] public static extern int GetAwarenessFromDpiAwarenessContext(IntPtr ctx);
[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
[DllImport("user32.dll")] public static extern int GetWindowLong(IntPtr h, int index);
public delegate bool EnumProc(IntPtr h, IntPtr l);
[DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
public struct POINT { public int X, Y; public POINT(int x, int y) { X = x; Y = y; } }
public struct RECT { public int Left, Top, Right, Bottom; }
// The capsule's own window: the one of its windows that never takes focus.
public static IntPtr CapsuleWindow(int pid) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p);
        if (p == pid && (GetWindowLong(h, -20) & 0x08000000) != 0) { found = h; return false; } return true; }, IntPtr.Zero);
    return found;
}
// Brings the backdrop to the top of the always-on-top windows, then the
// capsule above it, without activating either.
public static void Stack(IntPtr backdrop, IntPtr capsule) {
    SetWindowPos(backdrop, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);
    SetWindowPos(capsule, new IntPtr(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010);
}
public static string Describe(int x, int y) {
    IntPtr root = GetAncestor(WindowFromPoint(new POINT(x, y)), 2);
    uint pid; GetWindowThreadProcessId(root, out pid);
    var cls = new System.Text.StringBuilder(128); GetClassName(root, cls, 128);
    string name = "?"; try { name = System.Diagnostics.Process.GetProcessById((int)pid).ProcessName; } catch { }
    return x + "," + y + " -> " + name + " (" + cls + ")";
}
'@
# Work in real pixels, like the capsule does.
[void][Shots.Dpi]::SetThreadDpiAwarenessContext([IntPtr](-4))

$snapPng = Join-Path $env:TEMP 'MusicCapsule-snapshot.png'
$snapTxt = Join-Path $env:TEMP 'MusicCapsule-snapshot.txt'

$script:backdropHwnd = [IntPtr]::Zero
$script:capsuleHwnd = [IntPtr]::Zero

# Waits while keeping the backdrop window responsive, with the capsule on top
# and the backdrop straight under it, above every other window (including
# always-on-top ones and ones you click on meanwhile).
function Wait-Pump([int]$ms) {
    $until = [DateTime]::UtcNow.AddMilliseconds($ms)
    while ([DateTime]::UtcNow -lt $until) {
        [System.Windows.Forms.Application]::DoEvents()
        if ($script:backdropHwnd -ne [IntPtr]::Zero -and $script:capsuleHwnd -ne [IntPtr]::Zero) {
            [Shots.Dpi]::Stack($script:backdropHwnd, $script:capsuleHwnd)
        }
        Start-Sleep -Milliseconds 15
    }
}

function Send-Capsule([string]$name) {
    try { [System.Threading.EventWaitHandle]::OpenExisting("Local\MusicCapsule.$name").Set() | Out-Null }
    catch { throw "Music Capsule isn't running. Start it from File Explorer first." }
}

# Asks the capsule for a snapshot and returns its text details.
function Get-Snapshot {
    $before = if (Test-Path $snapTxt) { (Get-Item $snapTxt).LastWriteTimeUtc } else { [DateTime]::MinValue }
    Send-Capsule 'Snapshot'
    for ($i = 0; $i -lt 60; $i++) {
        Wait-Pump 50
        if ((Test-Path $snapTxt) -and (Get-Item $snapTxt).LastWriteTimeUtc -gt $before) { break }
    }
    Wait-Pump 200
    $t = Get-Content $snapTxt -Raw
    $s = @{}
    if ($t -match 'window=(-?\d+),(-?\d+) (\d+)x(\d+)') { $s.WinX = [int]$matches[1]; $s.WinY = [int]$matches[2]; $s.WinW = [int]$matches[3]; $s.WinH = [int]$matches[4] }
    if ($t -match 'glass=(-?\d+),(-?\d+) (\d+)x(\d+)') { $s.GX = [int]$matches[1]; $s.GY = [int]$matches[2]; $s.GW = [int]$matches[3]; $s.GH = [int]$matches[4] }
    if ($t -match 'visible=(\w+)') { $s.Visible = $matches[1] -eq 'True' }
    if ($t -match 'overGlass=(\w+)') { $s.MouseOver = $matches[1] -eq 'True' }
    return $s
}

# Copies the latest snapshot, cropped to the glass plus room for its shadow.
# Refuses to save it unless its corners match the backdrop, so nothing else
# on your screen can end up in a picture.
function Save-Shot($s, [string]$name, $backdrop) {
    $src = [System.Drawing.Bitmap]::FromStream((New-Object IO.MemoryStream (,[IO.File]::ReadAllBytes($snapPng))))
    # (The window can poke above the top of the screen; those rows are blank.)
    $left = [Math]::Max(0, $s.GX - $s.WinX - 34); $top = [Math]::Max([Math]::Max(0, -$s.WinY), $s.GY - $s.WinY - 14)
    $right = [Math]::Min($src.Width, $s.GX - $s.WinX + $s.GW + 34); $bottom = [Math]::Min($src.Height, $s.GY - $s.WinY + $s.GH + 40)
    # Check points around the edges of the capsule's window, well clear of
    # the glass and its glow, where only the backdrop should show.
    $w = $src.Width; $h = $src.Height
    $firstRow = [Math]::Max(0, -$s.WinY) + 4
    $checks = @(@(4, ($h - 5)), @(($w - 5), ($h - 5)), @([int]($w / 2), ($h - 5)), @(4, [int]($h / 2)), @(($w - 5), [int]($h / 2)), @(4, $firstRow), @(($w - 5), $firstRow))
    $report = @(); $bad = $false
    foreach ($corner in $checks) {
        $a = $src.GetPixel($corner[0], $corner[1])
        $b = $backdrop.GetPixel($s.WinX + $corner[0] - $script:fx, $s.WinY + $corner[1] - $script:fy)
        $diff = [Math]::Abs($a.R - $b.R) + [Math]::Abs($a.G - $b.G) + [Math]::Abs($a.B - $b.B)
        $report += "  at $($corner[0]),$($corner[1]): picture $($a.R),$($a.G),$($a.B) backdrop $($b.R),$($b.G),$($b.B) diff $diff"
        if ($diff -gt 90) { $bad = $true }
    }
    if ($bad) {
        $src.Dispose()
        Remove-Item $snapPng -ErrorAction SilentlyContinue
        throw ("Something other than the backdrop was behind the capsule, so $name wasn't saved. Close or move windows near the top of the screen and try again.`n" + ($report -join "`n"))
    }
    $script:cropX = $s.WinX + $left; $script:cropY = $s.WinY + $top
    $crop = New-Object System.Drawing.Bitmap ($right - $left), ($bottom - $top)
    $g = [System.Drawing.Graphics]::FromImage($crop)
    $g.DrawImage($src, (New-Object System.Drawing.Rectangle 0, 0, $crop.Width, $crop.Height), (New-Object System.Drawing.Rectangle $left, $top, $crop.Width, $crop.Height), 'Pixel')
    $g.Dispose(); $src.Dispose()
    $path = Join-Path $outDir $name
    $crop.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $crop.Dispose()
    "Saved $path"
}

# GitHub's social preview (Settings > Social preview): the expanded capsule
# pasted back onto the backdrop it was photographed on, with the name below.
function Save-SocialPreview([string]$shotName, $backdrop) {
    $canvas = New-Object System.Drawing.Bitmap $backdrop
    $g = [System.Drawing.Graphics]::FromImage($canvas)
    $g.SmoothingMode = 'AntiAlias'; $g.TextRenderingHint = 'AntiAliasGridFit'
    $shot = [System.Drawing.Image]::FromFile((Join-Path $outDir $shotName))
    # Skip the shot's first rows: at the screen's top edge they carry a faint line.
    $skip = 3
    $g.DrawImage($shot, (New-Object System.Drawing.Rectangle ($script:cropX - $script:fx), ($script:cropY - $script:fy + $skip), $shot.Width, ($shot.Height - $skip)), (New-Object System.Drawing.Rectangle 0, $skip, $shot.Width, ($shot.Height - $skip)), 'Pixel')
    $textTop = $script:cropY - $script:fy + $shot.Height
    $shot.Dispose()
    $w = $canvas.Width; $h = [int]($w / 2)
    $center = New-Object System.Drawing.StringFormat; $center.Alignment = 'Center'
    $title = New-Object System.Drawing.Font 'Segoe UI Semibold', ([float]($w * 0.042)), ([System.Drawing.FontStyle]::Regular), ([System.Drawing.GraphicsUnit]::Pixel)
    $sub = New-Object System.Drawing.Font 'Segoe UI', ([float]($w * 0.019)), ([System.Drawing.FontStyle]::Regular), ([System.Drawing.GraphicsUnit]::Pixel)
    $shadow = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(110, 0, 0, 0))
    foreach ($pass in 0, 1) {
        $brush = if ($pass -eq 0) { $shadow } else { [System.Drawing.Brushes]::White }
        $o = if ($pass -eq 0) { 2 } else { 0 }
        $g.DrawString('Music Capsule', $title, $brush, (New-Object System.Drawing.RectangleF $o, ($textTop + $o), $w, ($w * 0.06)), $center)
        $g.DrawString('A liquid-glass music controller for Windows', $sub, $brush, (New-Object System.Drawing.RectangleF $o, ($textTop + $w * 0.056 + $o), $w, ($w * 0.03)), $center)
    }
    $g.Dispose()
    $out = New-Object System.Drawing.Bitmap 1280, 640
    $g = [System.Drawing.Graphics]::FromImage($out)
    $g.InterpolationMode = 'HighQualityBicubic'
    $g.DrawImage($canvas, (New-Object System.Drawing.Rectangle 0, 0, 1280, 640), (New-Object System.Drawing.Rectangle 0, 0, $w, $h), 'Pixel')
    $g.Dispose(); $canvas.Dispose()
    $path = Join-Path $outDir 'social-preview.png'
    $out.Save($path, [System.Drawing.Imaging.ImageFormat]::Png); $out.Dispose()
    "Saved $path"
}

# True if the backdrop is the window you'd see at a screen point.
function Test-BackdropOnTop([int]$x, [int]$y) {
    $h = [Shots.Dpi]::WindowFromPoint((New-Object Shots.Dpi+POINT $x, $y))
    return [Shots.Dpi]::GetAncestor($h, 2) -eq $form.Handle
}

# A soft abstract wallpaper: a gradient, glowing colour blobs and a few thin
# curves, which show off the glass bending at its edges.
function New-Backdrop([int]$w, [int]$h, [bool]$light) {
    $bmp = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $rect = New-Object System.Drawing.Rectangle 0, 0, $w, $h
    if ($light) { $c1 = [System.Drawing.Color]::FromArgb(255, 255, 236, 214); $c2 = [System.Drawing.Color]::FromArgb(255, 214, 224, 255) }
    else { $c1 = [System.Drawing.Color]::FromArgb(255, 18, 16, 48); $c2 = [System.Drawing.Color]::FromArgb(255, 48, 18, 72) }
    $bg = New-Object System.Drawing.Drawing2D.LinearGradientBrush $rect, $c1, $c2, 20.0
    $g.FillRectangle($bg, $rect)
    if ($light) { $blobs = @(@(0.30, 0.25, 0.32, 255, 170, 120), @(0.62, 0.15, 0.28, 255, 130, 190), @(0.75, 0.70, 0.35, 120, 190, 255), @(0.42, 0.85, 0.30, 170, 140, 255)) }
    else { $blobs = @(@(0.30, 0.30, 0.32, 255, 120, 40), @(0.60, 0.10, 0.30, 236, 40, 140), @(0.75, 0.75, 0.36, 30, 170, 255), @(0.45, 0.85, 0.30, 120, 60, 255)) }
    foreach ($b in $blobs) {
        $r = $b[2] * $w; $cx = $b[0] * $w; $cy = $b[1] * $h
        $path = New-Object System.Drawing.Drawing2D.GraphicsPath
        $path.AddEllipse([float]($cx - $r), [float]($cy - $r * 0.8), [float]($r * 2), [float]($r * 1.6))
        $pb = New-Object System.Drawing.Drawing2D.PathGradientBrush $path
        $pb.CenterColor = [System.Drawing.Color]::FromArgb(230, $b[3], $b[4], $b[5])
        $pb.SurroundColors = [System.Drawing.Color[]]@([System.Drawing.Color]::FromArgb(0, $b[3], $b[4], $b[5]))
        $g.FillPath($pb, $path)
    }
    $lineColor = if ($light) { [System.Drawing.Color]::FromArgb(150, 90, 70, 140) } else { [System.Drawing.Color]::FromArgb(140, 255, 255, 255) }
    $pen = New-Object System.Drawing.Pen $lineColor, 2.5
    for ($i = 0; $i -lt 4; $i++) {
        $y0 = $h * (0.12 + 0.22 * $i)
        $g.DrawBezier($pen, [float]0, [float]$y0, [float]($w * 0.3), [float]($y0 - $h * 0.25), [float]($w * 0.65), [float]($y0 + $h * 0.3), [float]$w, [float]($y0 - $h * 0.05))
    }
    $g.Dispose()
    return $bmp
}

Send-Capsule 'Demo'
try {
Wait-Pump 1500   # time for the demo song and its cover to appear
$s = Get-Snapshot
if (-not $s.Visible) { throw "The capsule is hidden. Show it with Win+Alt+S and try again." }
for ($i = 0; $s.MouseOver; $i++) {
    if ($i -eq 0) { "Move the mouse away from the capsule..." }
    if ($i -ge 30) { throw "The mouse stayed over the capsule, so no pictures were taken." }
    Wait-Pump 500
    $s = Get-Snapshot
}

# Cover the capsule's window, plus a margin, from the top of its display.
$screen = [System.Windows.Forms.Screen]::FromPoint((New-Object System.Drawing.Point ($s.WinX + [int]($s.WinW / 2)), ($s.WinY + 20)))
$fx = $s.WinX - 240; $fy = $screen.Bounds.Top
$fw = $s.WinW + 480
# Tall enough for the 2:1 social preview, with room for its title below the capsule.
$fh = [Math]::Max(($s.WinY + $s.WinH + 80) - $fy, [int][Math]::Ceiling($fw / 2))
$dark = New-Backdrop $fw $fh $false
$light = New-Backdrop $fw $fh $true

[void][Shots.Dpi]::SetThreadDpiAwarenessContext([IntPtr](-4))
$form = New-Object System.Windows.Forms.Form
$form.FormBorderStyle = 'None'; $form.StartPosition = 'Manual'; $form.ShowInTaskbar = $false
# Always on top, so no other window can sit between it and the capsule. The
# capsule re-asserts its own always-on-top place every two seconds.
$form.TopMost = $true
$form.Location = New-Object System.Drawing.Point $fx, $fy
$form.Size = New-Object System.Drawing.Size $fw, $fh
$form.BackgroundImage = $dark
try {
    $form.Show()
    $form.Bounds = New-Object System.Drawing.Rectangle $fx, $fy, $fw, $fh
    $script:backdropHwnd = $form.Handle
    $script:capsuleHwnd = [Shots.Dpi]::CapsuleWindow((Get-Process MusicCapsule | Select-Object -First 1).Id)
    if ($script:capsuleHwnd -eq [IntPtr]::Zero) { throw "Couldn't find the capsule's window." }
    Wait-Pump 2500   # let the capsule re-copy its background

    # Every shot first checks the backdrop really is in front.
    function Assert-Backdrop {
        if (-not (Test-BackdropOnTop ($fx + 10) ($fy + $fh - 10)) -or -not (Test-BackdropOnTop ($fx + $fw - 10) ($fy + 10))) {
            $r = New-Object Shots.Dpi+RECT; [void][Shots.Dpi]::GetWindowRect($form.Handle, [ref]$r)
            throw ("The backdrop wasn't in front, so no more pictures were taken.`n" +
                "  backdrop at $($r.Left),$($r.Top)-$($r.Right),$($r.Bottom)`n" +
                "  " + [Shots.Dpi]::Describe($fx + 10, $fy + $fh - 10) + "`n  " + [Shots.Dpi]::Describe($fx + $fw - 10, $fy + 10))
        }
    }

    Assert-Backdrop; $s = Get-Snapshot; Save-Shot $s 'collapsed-dark.png' $dark
    Send-Capsule 'Peek'; Wait-Pump 1200
    Assert-Backdrop; $s = Get-Snapshot; Save-Shot $s 'expanded-dark.png' $dark
    Save-SocialPreview 'expanded-dark.png' $dark

    Wait-Pump 6500   # the peek closes by itself
    $form.BackgroundImage = $light; $form.Refresh()
    Wait-Pump 2500   # time for the text to switch to dark
    Assert-Backdrop; $s = Get-Snapshot; Save-Shot $s 'collapsed-light.png' $light
    Send-Capsule 'Peek'; Wait-Pump 1200
    Assert-Backdrop; $s = Get-Snapshot; Save-Shot $s 'expanded-light.png' $light
}
finally {
    $form.Close(); $form.Dispose()
}
}
finally {
    Send-Capsule 'DemoEnd'   # back to your real music
}
