Add-Type -AssemblyName System.Speech
$culture = [Globalization.CultureInfo]::GetCultureInfo('en-US')
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)
$choices = New-Object System.Speech.Recognition.Choices
@('Hi Simmu','Simmu','Simmu gall sunni','Simmu gal sunni','Simmu gall suni','Simmu gal suni','Simmu sun le') | ForEach-Object { [void]$choices.Add($_) }
$builder = New-Object System.Speech.Recognition.GrammarBuilder
$builder.Culture = $culture
$builder.Append($choices)
$wakeGrammar = New-Object System.Speech.Recognition.Grammar($builder)
$dictation = New-Object System.Speech.Recognition.DictationGrammar
$engine.LoadGrammar($wakeGrammar)
$engine.LoadGrammar($dictation)
$queue = [System.Collections.Concurrent.ConcurrentQueue[string]]::new()
$handler = [System.EventHandler[System.Speech.Recognition.SpeechRecognizedEventArgs]] {
    param($sender,$eventArgs)
    $queue.Enqueue($eventArgs.Result.Text)
}
$engine.add_SpeechRecognized($handler)
try {
    $engine.SetInputToDefaultAudioDevice()
    $engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
    while ($true) {
        $phrase = $null
        if ($queue.TryDequeue([ref]$phrase)) {
            $normalized = ($phrase.ToLowerInvariant() -replace '[^a-z ]','' -replace '\s+',' ').Trim()
            if ($normalized -eq 'simmu' -or $normalized -match '^(hi )?simmu( (gall|gal) (sunni|suni)| sun le)?$') {
                [Console]::Out.WriteLine('WAKE')
            } elseif ($phrase.Trim().Length -ge 2) {
                [Console]::Out.WriteLine('SPEECH:' + $phrase.Trim())
            }
            [Console]::Out.Flush()
        } else { Start-Sleep -Milliseconds 80 }
    }
} finally {
    try { $engine.RecognizeAsyncCancel() } catch {}
    $engine.Dispose()
}
