param([Parameter(Mandatory=$true)][string]$BuildBase)
$ErrorActionPreference='Stop'
$receiptPath=$BuildBase+'.build.json'
if(-not (Test-Path -LiteralPath $receiptPath)){throw 'BUILD_RECEIPT_REQUIRED_REBUILD_TARGET'}
$receipt=Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
if($receipt.version -ne 1 -or -not $receipt.sources -or -not $receipt.compiled_inputs){throw 'INVALID_BUILD_RECEIPT'}
if((Get-FileHash -LiteralPath ($BuildBase+'.ex5')).Hash.ToLowerInvariant() -ne $receipt.binary_sha256){throw 'BUILT_BINARY_CHANGED'}
if((Get-FileHash -LiteralPath ($BuildBase+'.log')).Hash.ToLowerInvariant() -ne $receipt.log_sha256){throw 'BUILD_LOG_CHANGED'}
foreach($group in @($receipt.sources,$receipt.compiled_inputs)){
 foreach($file in $group.PSObject.Properties){
  if((Get-FileHash -LiteralPath $file.Name).Hash.ToLowerInvariant() -ne $file.Value){throw 'SOURCE_CHANGED_SINCE_TARGET_BUILD'}
 }
}
