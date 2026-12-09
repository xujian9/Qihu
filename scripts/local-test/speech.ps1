$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$audio = [IO.MemoryStream]::new()
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq $request.language
    } | Select-Object -First 1
    if (!$voice) { throw 'No matching local speech voice.' }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.Rate = [int]$request.rate
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(24000, 16, 1)
    $speaker.SetOutputToAudioStream($audio, $format)
    $speaker.Speak([string]$request.text)
    $speaker.SetOutputToNull()
    $pcm = $audio.ToArray()
    $wav = [IO.MemoryStream]::new()
    $writer = [IO.BinaryWriter]::new($wav)
    try {
        $writer.Write([Text.Encoding]::ASCII.GetBytes('RIFF'))
        $writer.Write([uint32](36 + $pcm.Length))
        $writer.Write([Text.Encoding]::ASCII.GetBytes('WAVEfmt '))
        $writer.Write([uint32]16)
        $writer.Write([uint16]1)
        $writer.Write([uint16]1)
        $writer.Write([uint32]24000)
        $writer.Write([uint32]48000)
        $writer.Write([uint16]2)
        $writer.Write([uint16]16)
        $writer.Write([Text.Encoding]::ASCII.GetBytes('data'))
        $writer.Write([uint32]$pcm.Length)
        $writer.Write($pcm)
        [Console]::Write([Convert]::ToBase64String($wav.ToArray()))
    } finally {
        $writer.Dispose()
    }
} finally {
    $speaker.Dispose()
    $audio.Dispose()
}
