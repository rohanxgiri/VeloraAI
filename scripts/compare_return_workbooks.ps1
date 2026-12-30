param(
    [Parameter(Mandatory = $true)][string]$WorkbookDirectory,
    [Parameter(Mandatory = $true)][string]$SyntheticExportDirectory
)

$ErrorActionPreference = 'Stop'
$workbooks = (Resolve-Path -LiteralPath $WorkbookDirectory).Path
$exports = (Resolve-Path -LiteralPath $SyntheticExportDirectory).Path

function Get-SyntheticDraft($name) {
    $data = Get-Content -Raw -LiteralPath (Join-Path $exports "$name.json") | ConvertFrom-Json
    if ($data.format -ne 'VELORA_INTERNAL_RETURN' -or $data.draft.assessment_year -ne '2026-27' -or
        $data.draft.fields.pan.value -notin @('ZZZPZ1234Z', '****234Z') -or
        $data.draft.fields.self_verification_name.value -ne 'Mira Zadek' -or $data.draft.status -ne 'FINALIZED') {
        throw "Expected the finalized synthetic M4 fixture for $name."
    }
    return $data.draft
}

function Set-SyntheticInputs($sheet, $inputs) {
    foreach ($address in $inputs.Keys) {
        $cell = $sheet.Range([string]$address)
        if ($cell.Locked) { throw "Official workbook input is locked at $($sheet.Name)/$address." }
        $cell.Value2 = [double]$inputs[$address]
    }
}

function Compare-Result($name, $sheet, $address, $expected) {
    $actual = $sheet.Range($address).Value2
    return [ordered]@{
        scenario = $name
        sheet = $sheet.Name
        cell = $address
        expected = [decimal]$expected
        actual = $actual
        passed = $null -ne $actual -and $actual -is [double] -and [decimal]$actual -eq [decimal]$expected
    }
}

$excel = New-Object -ComObject Excel.Application
$rows = @()
try {
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.AutomationSecurity = 3

    $draft = Get-SyntheticDraft 'ITR-1'
    $book = $excel.Workbooks.Open((Join-Path $workbooks 'ITR1_AY_26-27_V1.2.xlsm'), 0, $true)
    try {
        $income = $book.Worksheets.Item('Income Details')
        Set-SyntheticInputs $income @{ AO55 = $draft.fields.gross_salary.value }
        $excel.Calculate()
        $rows += Compare-Result 'ITR-1' $income 'AO54' $draft.fields.gross_salary.value
        $rows += Compare-Result 'ITR-1' $income 'AO73' $draft.fields.salary_standard_deduction.value
        $rows += Compare-Result 'ITR-1' $income 'AO164' $draft.fields.taxable_income.value
    } finally { $book.Close($false) }

    foreach ($scheme in @('44AD', '44ADA')) {
        $draft = Get-SyntheticDraft $scheme
        $book = $excel.Workbooks.Open((Join-Path $workbooks 'ITR4_AY_26-27_V1.2.xlsm'), 0, $true)
        try {
            $income = $book.Worksheets.Item('Income Details')
            $schedule = $book.Worksheets.Item('BP')
            $status = $income.Range('AF36')
            if ($status.Locked) { throw 'Official workbook taxpayer status input is locked.' }
            $status.Formula = "'I - INDIVIDUAL"
            if ($scheme -eq '44AD') {
                Set-SyntheticInputs $schedule @{
                    I20 = $draft.fields.business_qualifying_receipts.value
                    I21 = $draft.fields.business_fy_cash.value
                    I22 = $draft.fields.business_remaining_receipts.value
                    I24 = $draft.fields.business_profit_6.value
                    I25 = $draft.fields.business_profit_8.value
                }
                $receiptCell = 'I19'
            } else {
                Set-SyntheticInputs $schedule @{
                    I38 = $draft.fields.business_qualifying_receipts.value
                    I39 = $draft.fields.business_fy_cash.value
                    I40 = $draft.fields.business_remaining_receipts.value
                    I41 = $draft.fields.presumptive_income.value
                }
                $receiptCell = 'I37'
            }
            $excel.Calculate()
            $rows += Compare-Result $scheme $schedule $receiptCell $draft.fields.business_receipts.value
            $rows += Compare-Result $scheme $income 'AO223' $draft.fields.taxable_income.value
            $rows += Compare-Result $scheme $income 'AO226' $draft.fields.slab_tax.value
            $rows += Compare-Result $scheme $income 'AO227' $draft.fields.section_87a_combined.value
            $rows += Compare-Result $scheme $income 'AO230' $draft.fields.cess.value
            $rows += Compare-Result $scheme $income 'AO231' $draft.fields.gross_tax_liability.value
        } finally { $book.Close($false) }
    }
} finally {
    $excel.Quit()
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)
}

$failed = @($rows | Where-Object { -not $_.passed })
[ordered]@{ assessment_year = '2026-27'; utility_version = 'Excel 1.2'; scope = 'FORMULA_COMPONENTS_ONLY';
             checked = $rows.Count; passed = $rows.Count - $failed.Count; comparisons = $rows } |
    ConvertTo-Json -Depth 6
if ($failed.Count) { exit 1 }
