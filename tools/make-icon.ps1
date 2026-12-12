# Draws the Music Capsule icon (the same glass pill and play triangle as the
# tray icon) at the sizes Windows uses, and writes src\app.ico.
#
#   powershell -ExecutionPolicy Bypass -File tools\make-icon.ps1
#
# Only needed if you change the icon's design; src\app.ico is committed.

Add-Type -AssemblyName System.Drawing
$out = Join-Path (Split-Path -Parent $PSScriptRoot) 'src\app.ico'
$sizes = 16, 20, 24, 32, 40, 48, 64, 128, 256

function New-IconPng([int]$size) {
    $bmp = New-Object System.Drawing.Bitmap $size, $size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.PixelOffsetMode = 'HighQuality'

    $h = $size * 0.56; $w = $size * 0.94
    $x = ($size - $w) / 2; $y = ($size - $h) / 2
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $path.AddArc($x, $y, $h, $h, 90, 180)
    $path.AddArc($x + $w - $h, $y, $h, $h, 270, 180)
    $path.CloseFigure()

    # Purple-to-pink glass body.
    $body = New-Object System.Drawing.RectangleF $x, $y, $w, $h
    $fill = New-Object System.Drawing.Drawing2D.LinearGradientBrush $body, ([System.Drawing.Color]::FromArgb(255, 126, 87, 255)), ([System.Drawing.Color]::FromArgb(255, 255, 93, 143)), 0.0
    $g.FillPath($fill, $path)

    # A soft highlight across the top half, like light on glass.
    $top = New-Object System.Drawing.RectangleF $x, ($y - 1), $w, ($h * 0.55 + 1)
    $shine = New-Object System.Drawing.Drawing2D.LinearGradientBrush $top, ([System.Drawing.Color]::FromArgb(110, 255, 255, 255)), ([System.Drawing.Color]::FromArgb(0, 255, 255, 255)), 90.0
    $g.SetClip($path)
    $g.FillRectangle($shine, $top)
    $g.ResetClip()

    $pen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(210, 255, 255, 255)), ([Math]::Max(1.0, $size / 16.0))
    $g.DrawPath($pen, $path)

    # Play triangle.
    $t = $h * 0.5; $cx = $size / 2 + $t * 0.12; $cy = $size / 2
    $tri = [System.Drawing.PointF[]]@(
        (New-Object System.Drawing.PointF ($cx - $t * 0.42), ($cy - $t * 0.5)),
        (New-Object System.Drawing.PointF ($cx - $t * 0.42), ($cy + $t * 0.5)),
        (New-Object System.Drawing.PointF ($cx + $t * 0.5), $cy))
    $g.FillPolygon([System.Drawing.Brushes]::White, $tri)

    $g.Dispose()
    if ($size -ge 256) {
        # The big size is stored as PNG, which Windows has read since Vista.
        $ms = New-Object System.IO.MemoryStream
        $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
        return ,$ms.ToArray()
    }
    # Smaller sizes are classic icon bitmaps, which every reader understands:
    # a header, the colour pixels bottom-up, then a 1-bit transparency mask.
    $rect = New-Object System.Drawing.Rectangle 0, 0, $size, $size
    $lock = $bmp.LockBits($rect, 'ReadOnly', ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb))
    $px = New-Object byte[] ($size * $size * 4)
    [System.Runtime.InteropServices.Marshal]::Copy($lock.Scan0, $px, 0, $px.Length)
    $bmp.UnlockBits($lock)
    $bmp.Dispose()
    $maskRow = [int]([Math]::Ceiling($size / 32.0) * 4)
    $ms = New-Object System.IO.MemoryStream
    $w = New-Object System.IO.BinaryWriter $ms
    $w.Write([UInt32]40); $w.Write([Int32]$size); $w.Write([Int32]($size * 2))
    $w.Write([UInt16]1); $w.Write([UInt16]32); $w.Write([UInt32]0)
    $w.Write([UInt32]($px.Length + $maskRow * $size))
    $w.Write([Int32]0); $w.Write([Int32]0); $w.Write([UInt32]0); $w.Write([UInt32]0)
    for ($row = $size - 1; $row -ge 0; $row--) { $w.Write($px, $row * $size * 4, $size * 4) }
    for ($row = $size - 1; $row -ge 0; $row--) {
        $mask = New-Object byte[] $maskRow
        for ($col = 0; $col -lt $size; $col++) {
            if ($px[($row * $size + $col) * 4 + 3] -eq 0) { $mask[[int][Math]::Floor($col / 8)] = $mask[[int][Math]::Floor($col / 8)] -bor (0x80 -shr ($col % 8)) }
        }
        $w.Write($mask)
    }
    $w.Flush()
    return ,$ms.ToArray()
}

# An .ico file is a small header, one 16-byte entry per size, then the images.
$images = @($sizes | ForEach-Object { ,(New-IconPng $_) })
$fs = [System.IO.File]::Create($out)
$bw = New-Object System.IO.BinaryWriter $fs
$bw.Write([UInt16]0); $bw.Write([UInt16]1); $bw.Write([UInt16]$sizes.Count)
$offset = 6 + 16 * $sizes.Count
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $s = $sizes[$i]; $data = $images[$i]
    $dim = if ($s -ge 256) { 0 } else { $s }
    $bw.Write([Byte]$dim); $bw.Write([Byte]$dim); $bw.Write([Byte]0); $bw.Write([Byte]0)
    $bw.Write([UInt16]1); $bw.Write([UInt16]32)
    $bw.Write([UInt32]$data.Length); $bw.Write([UInt32]$offset)
    $offset += $data.Length
}
foreach ($data in $images) { $bw.Write($data) }
$bw.Close()
"Wrote $out ($((Get-Item $out).Length) bytes, sizes $($sizes -join ', '))"
