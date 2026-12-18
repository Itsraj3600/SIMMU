Add-Type -AssemblyName System.Speech
$log = Join-Path $env:LOCALAPPDATA 'KIRXT\Simmu\mic-test.txt'
"START $(Get-Date -Format o)" | Set-Content -Encoding UTF8 $log
try {
  $culture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
  $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)
  $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  $engine.SetInputToDefaultAudioDevice()
  $handler = [System.EventHandler[System.Speech.Recognition.SpeechRecognizedEventArgs]]{
    param($sender,$e)
    Add-Content -Encoding UTF8 -Path $log -Value ("RECOGNIZED [{0}] confidence={1}" -f $e.Result.Text,$e.Result.Confidence)
  }
  $engine.add_SpeechRecognized($handler)
  $engine.add_AudioStateChanged([System.EventHandler[System.Speech.Recognition.AudioStateChangedEventArgs]]{
    param($sender,$e)
    Add-Content -Encoding UTF8 -Path $log -Value ("AUDIO_STATE " + $e.AudioState)
  })
  $engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  Start-Sleep -Seconds 25
  $engine.RecognizeAsyncCancel()
  $engine.Dispose()
  "END $(Get-Date -Format o)" | Add-Content -Encoding UTF8 $log
} catch {
  ("ERROR " + $_.Exception.GetType().FullName + " " + $_.Exception.Message) | Add-Content -Encoding UTF8 $log
}
