$env:JAVA_HOME = 'D:\Softwares\Temurin-17.0.21\jdk-17.0.21+9'
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
Set-Location 'D:\Projects\Android-Studio\Simmu-Android'
& .\gradlew.bat --stop
