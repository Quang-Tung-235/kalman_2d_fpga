#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$QuartusBin = 'C:\altera\13.0sp1\quartus\bin64',
    [switch]$Jtag
)

$ErrorActionPreference = 'Stop'
# Bố cục: fpga\de2i150\{uart_top,jtag_selftest}\ ; kết quả ghi vào <repo>\results\v2\
$uartTop = Join-Path $PSScriptRoot 'uart_top'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$quartusSh = (Resolve-Path -LiteralPath (Join-Path $QuartusBin 'quartus_sh.exe')).Path
$missing = 'không tìm thấy'
$invariant = [System.Globalization.CultureInfo]::InvariantCulture
$number = '[+-]?\d+(?:\.\d+)?'

function Invoke-Quartus {
    param([string]$Directory, [string[]]$QuartusArgs)

    Push-Location -LiteralPath $Directory
    try {
        & $quartusSh @QuartusArgs
        if ($LASTEXITCODE -ne 0) {
            throw "quartus_sh $($QuartusArgs -join ' ') ($Directory), exit $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }
}

function Read-Report {
    param([string]$Path)

    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        return (Get-Content -LiteralPath $Path -Raw)
    }
    return ''
}

function Get-FitCount {
    param([string]$Report, [string]$Field)

    if ($Report -match "(?im)^\s*(?:$Field)\s*:\s*([0-9][0-9,.]*)") {
        return $Matches[1]
    }
    return $missing
}

function Get-Fmax {
    param([string]$Report)

    # Bỏ qua mục lục và dừng trước tiêu đề bảng tiếp theo.
    $heading = '(?im)^\s*;\s*Slow\s+1200\s*mV\s+85\s*C\s+(?:Model\s+)?Fmax\s+Summary\s*;[^\r\n]*'
    $section = [regex]::Match($Report, $heading)
    if ($section.Success) {
        $tail = $Report.Substring($section.Index + $section.Length)
        $row = "(?im)^\s*;\s*($number)\s*MHz\s*;[^;\r\n]*;\s*CLOCK_50\s*;"
        foreach ($line in ($tail -split '\r?\n')) {
            if ($line -match '^\s*;\s*[^;]+(?:Summary|Recommendations)\s*;\s*$') {
                break
            }
            if ($line -match $row) {
                return "$($Matches[1]) MHz"
            }
        }
    }
    return $missing
}

function Get-WorstSlack {
    param([string]$Summary, [string]$Report, [string]$Mode)

    $clock = '[\x27\x22]?CLOCK_50[\x27\x22]?'
    $summaryPattern = "(?im)^[ \t]*Type\s*:[^\r\n]*\b$Mode\s+${clock}[ \t]*\r?\n\s*Slack\s*:\s*($number)"
    $values = @(
        foreach ($hit in [regex]::Matches($Summary, $summaryPattern)) {
            [double]::Parse($hit.Groups[1].Value, $invariant)
        }
    )

    # TimeQuest cũng ghi các bảng tóm tắt theo từng corner trong báo cáo đầy đủ.
    $panel = '\A\s*[^;\r\n]+\b' + $Mode + '\s+Summary\s*;'
    $row = "(?im)^\s*;\s*${clock}\s*;\s*($number)\s*(?:ns\s*)?;"
    $values += @(
        foreach ($block in ($Report -split '(?m)^\s*;(?=[^;\r\n]+;[ \t]*\r?$)')) {
            if ($block -match $panel -and $block -match $row) {
                [double]::Parse($Matches[1], $invariant)
            }
        }
    )
    if ($values.Count -eq 0) {
        return $missing
    }
    $worst = ($values | Measure-Object -Minimum).Minimum
    return ($worst.ToString('+0.000;-0.000;0.000', $invariant) + ' ns')
}

function Format-ProjectSummary {
    param([string]$Directory, [string]$Project, [hashtable]$Baseline)

    $prefix = Join-Path (Join-Path $Directory 'output_files') $Project
    $fit = Read-Report "$prefix.fit.summary"
    $sta = Read-Report "$prefix.sta.rpt"
    $summary = Read-Report "$prefix.sta.summary"
    $current = [ordered]@{
        'Total logic elements' = Get-FitCount $fit 'Total\s+logic\s+elements'
        'Registers' = Get-FitCount $fit 'Total\s+registers'
        'Total memory bits' = Get-FitCount $fit 'Total\s+memory\s+bits'
        'Embedded Multiplier 9-bit' = Get-FitCount $fit 'Embedded\s+Multiplier\s+9\s*-\s*bit(?:\s+elements)?'
        'Fmax CLOCK_50 (Slow 1200mV 85C)' = Get-Fmax $sta
        'Setup slack CLOCK_50 nhỏ nhất' = Get-WorstSlack $summary $sta 'Setup'
        'Hold slack CLOCK_50 nhỏ nhất' = Get-WorstSlack $summary $sta 'Hold'
    }
    if ($current['Registers'] -eq $missing) {
        $current['Registers'] = Get-FitCount $fit 'Dedicated\s+logic\s+registers'
    }

    "[$Project]"
    "Báo cáo nguồn: $prefix.{fit.summary,sta.summary,sta.rpt}"
    '{0,-37} | {1,-16} | {2}' -f 'Chỉ số', 'v1', 'v2'
    foreach ($key in $current.Keys) {
        '{0,-37} | {1,-16} | {2}' -f $key, $Baseline[$key], $current[$key]
    }
    ''
}

Invoke-Quartus -Directory $uartTop -QuartusArgs @('-t', 'create_project.tcl')
Invoke-Quartus -Directory $uartTop -QuartusArgs @('--flow', 'compile', 'kalman_de2i_150')
$lines = @(
    'Quartus II 13.0sp1 / DE2i-150 — so sánh v1 và v2'
    'Setup và hold là slack nhỏ nhất của CLOCK_50 qua các corner TimeQuest.'
    ''
    Format-ProjectSummary -Directory $uartTop -Project 'kalman_de2i_150' -Baseline @{
        'Total logic elements' = '33,586'
        'Registers' = '10,004'
        'Total memory bits' = '462'
        'Embedded Multiplier 9-bit' = '56'
        'Fmax CLOCK_50 (Slow 1200mV 85C)' = '59.0 MHz'
        'Setup slack CLOCK_50 nhỏ nhất' = '+3.052 ns'
        'Hold slack CLOCK_50 nhỏ nhất' = '+0.097 ns'
    }
)

if ($Jtag) {
    $kfProject = Join-Path $PSScriptRoot 'jtag_selftest'
    foreach ($rom in @('rom_meas.hex', 'rom_exp.hex')) {
        if (-not (Test-Path -LiteralPath (Join-Path $kfProject $rom) -PathType Leaf)) {
            throw "Thiếu $rom trong $kfProject. Chạy host\jtag\gen_rom.py."
        }
    }
    Invoke-Quartus -Directory $kfProject -QuartusArgs @('-t', 'create_project.tcl')
    Invoke-Quartus -Directory $kfProject -QuartusArgs @('--flow', 'compile', 'kf_jtag')
    $lines += @(Format-ProjectSummary -Directory $kfProject -Project 'kf_jtag' -Baseline @{
        'Total logic elements' = '34,341'
        'Registers' = '10,138'
        'Total memory bits' = '107,982'
        'Embedded Multiplier 9-bit' = '56'
        'Fmax CLOCK_50 (Slow 1200mV 85C)' = '53.33 MHz'
        'Setup slack CLOCK_50 nhỏ nhất' = '+1.248 ns'
        'Hold slack CLOCK_50 nhỏ nhất' = '+0.144 ns'
    })
}

$results = Join-Path $repo 'results\v2'
New-Item -ItemType Directory -Force -Path $results | Out-Null
$output = Join-Path $results 'quartus_v2_summary.txt'
Set-Content -LiteralPath $output -Value $lines -Encoding UTF8
Write-Host "Báo cáo: $output"
