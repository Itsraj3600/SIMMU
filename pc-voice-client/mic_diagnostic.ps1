Add-Type -AssemblyName System.Speech
$log = Join-Path $env:LOCALAPPDATA 'KIRXT\Simmu\mic-diagnostic.txt'
"START $(Get-Date -Format o)" | Set-Content -Encoding UTF8 $log
$e = $null
try {
  $c = [Globalization.CultureInfo]::GetCultureInfo('en-US')
  $e = New-Object System.Speech.Recognition.SpeechRecognitionEngine($c)
  "ENGINE_OK" | Add-Content $log
  $e.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  "GRAMMAR_OK" | Add-Content $log
  $e.SetInputToDefaultAudioDevice()
  "INPUT_OK" | Add-Content $log
  $e.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  "ASYNC_OK" | Add-Content $log
  for ($i=0; $i -lt 15; $i++) {
    ("STATE " + $e.AudioState) | Add-Content $log
    Start-Sleep -Seconds 1
  }
  $e.RecognizeAsyncCancel()
  "END_OK" | Add-Content $log
} catch {
  ("ERROR " + $_.Exception.ToString()) | Add-Content $log
} finally {
  if ($e) { $e.Dispose() }
}