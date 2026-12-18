# dotateam

$env:DOTATEAM_DATABASE_URL = "postgresql://dotateam@localhost:5432/dotateam"
$env:DOTATEAM_JDBC_URL = "jdbc:postgresql://localhost:5432/dotateam"
$env:DOTATEAM_DB_USER = "dotateam"

$credential = Read-Host "Пароль PostgreSQL"
$env:DOTATEAM_DB_PASSWORD = [System.Net.NetworkCredential]::new('', $credential).Password
$env:PGPASSWORD = $env:DOTATEAM_DB_PASSWORD

$credential = Read-Host "Токен STRATZ"
$env:STRATZ_API_TOKEN = [System.Net.NetworkCredential]::new('', $credential).Password

$py = ".\.venv\Scripts\python.exe"
& $py python/main.py init-db
& $py python/main.py sync-dictionaries
& $py python/main.py sync-leaderboard
& $py python/main.py sync-matches --all

OR

& $py python/main.py run --all

javac -encoding UTF-8 -d java/out (Get-ChildItem java/src/dotateam -Filter *.java).FullName
$cp = "java/out;java/lib/*"
java -cp $cp dotateam.Main candidates --position 1 --max-rank 200 --min-matches 20 --min-winrate 55 --min-kda 3 --sort imp --limit 10
