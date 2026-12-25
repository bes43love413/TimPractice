# Демонстрационное развёртывание TimPractice

Отдельный контур проекта: **React (статическая сборка) → HTTPS Caddy → Waitress WSGI → Django → SQLite `demo.sqlite3`**. Caddy обслуживает HTML, JS/CSS и собранную статику Django Admin, запросы `/api/` и `/admin/` направляются на тот же серверный origin. Не используется сервер разработки Django, Vite dev/HMR или исходная `backend/db.sqlite3`. Приложение остаётся закрытым на локальном компьютере. Подключение публичного домена или удалённого сервера отдельно согласовывается с владельцем.

## 1. Конфигурация и секреты

Python 3.12; Node.js ≥22.12; Caddy v2.10.2; Waitress 3.0.2. Для контейнерного варианта нужны Docker Engine и Docker Compose V2. Пример `deploy/demo.env.example` не содержит секретов. Один раз в корне проекта выполните:

```powershell
python -c "from pathlib import Path; import secrets; p=Path('deploy/.env'); f=p.open('x',encoding='utf-8'); f.write('SECRET_KEY='+secrets.token_urlsafe(64)+'\nDJANGO_ALLOWED_HOSTS=localhost\nDJANGO_CSRF_TRUSTED_ORIGINS=https://localhost:8443\n'); f.close()"
```

Команда откажется перезаписывать существующий файл. Не отправляйте `deploy/.env` в GitHub, не передавайте пароль в командной строке, не публикуйте SQLite и хранилище ключей Caddy. Сохраняйте один и тот же SECRET_KEY между перезапусками (в защищённом отдельном хранилище), иначе ранее выданные сеансы перестанут действовать. Настройки `config.settings_demo` требуют секрет от процесса, даже если локальная `backend/.env` содержит другой ключ; DEBUG всегда False. Требуются явные allowed hosts и HTTPS CSRF origins, отдельные абсолютные пути данных и статики. Сеансовая и CSRF cookie имеют Secure, HttpOnly, SameSite=Lax и отдельные от dev-сайта имена. Не доверяем заголовкам X-Forwarded-Proto от внешних клиентов: WSGI настроен на HTTPS за единственным контролируемым прокси. Внешне доступна только TLS-сторона Caddy; прямой порт Waitress не публикуется. HSTS действует на текущий хост; includeSubDomains/preload не включаются для локального имени.

## 2. Docker Compose

Из корня проекта:

```powershell
docker compose -f deploy/compose.yaml up -d --build
docker compose -f deploy/compose.yaml ps
docker compose -f deploy/compose.yaml exec backend python backend/manage.py seed_demo
docker compose -f deploy/compose.yaml exec backend python backend/manage.py load_partner_catalog
```

Миграции и collectstatic выполняются при старте. seed_demo — сознательно отдельная однократная команда: только учебные записи, учётные данные создаются случайно и показываются при первом создании. Справочный каталог загружается идемпотентно; производственные данные в этот контур не импортируются. Для создания/смены отдельного демонстрационного пароля используйте интерактивную команду `python backend/manage.py changepassword demo_student` через compose exec.

Адрес: **https://localhost:8443/**. На хосте открыт только 127.0.0.1:8443; backend находится внутри private_backend. У БД отдельный именованный том demo_data; ключи TLS в caddy_data, админская статика в demo_static. Для проверки сертификата без установки центра сертификации в ОС:

```powershell
New-Item -ItemType Directory -Force deploy/.runtime | Out-Null
docker compose -f deploy/compose.yaml cp proxy:/data/timpractice/pki/authorities/local/root.crt deploy/.runtime/demo-ca.crt
curl.exe --cacert deploy/.runtime/demo-ca.crt https://localhost:8443/api/auth/session/
```

Перед копированием создайте каталог `deploy/.runtime`. TLS внутренний: CA Caddy не входит в общедоверенные корневые сертификаты браузеров. Не устанавливайте CA глобально и не отключайте проверку TLS для реальных данных; для удалённого показа потребуется согласованный HTTPS-хост с доверенным сертификатом и доступом нужной аудитории. Не открывайте порт на 0.0.0.0 на хосте и не публикуйте внутренний порт 8000.

```powershell
docker compose -f deploy/compose.yaml restart
docker compose -f deploy/compose.yaml down
```

Обычные restart/down сохраняют тома; **не используйте down -v**. Контейнерный сценарий предназначен для отдельного демонстрационного хоста. На проверенном Windows-компьютере Docker отсутствует, WSL без дистрибутива, поэтому контейнерный запуск не был проверен; проверка HTTPS выполнялась с теми же конфигами и WSGI-сервером без Docker.

## 3. Нативное HTTPS-демо без Docker (Windows)

Это воспроизводит тот же контур и отдельную БД. Получите Caddy с официального [релиза](https://github.com/caddyserver/caddy/releases/tag/v2.10.2), проверьте SHA512 по файлу caddy_2.10.2_checksums.txt, распакуйте в отдельную папку (например, deploy/.runtime/tools). Используйте свой путь к caddy.exe. Сервер не собирается и не устанавливается глобально, сертификаты не добавляются в trust store системы.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r deploy/requirements.txt
npm ci --prefix frontend
npm run build --prefix frontend
$run = Join-Path (Get-Location).Path 'deploy\.runtime\local-demo'
New-Item -ItemType Directory -Force "$run\data","$run\static","$run\certs","$run\config" | Out-Null
$env:SECRET_KEY = ((Get-Content deploy/.env | Where-Object { $_ -match '^SECRET_KEY=' }) -replace '^SECRET_KEY=', '')
$env:DJANGO_SETTINGS_MODULE = 'config.settings_demo'
$env:DJANGO_ALLOWED_HOSTS = 'localhost'
$env:DJANGO_CSRF_TRUSTED_ORIGINS = 'https://localhost:8443'
$env:DEMO_DATA_DIR = "$run\data"
$env:DEMO_STATIC_ROOT = "$run\static"
$env:DEMO_CADDY_STORAGE = "$run\certs"
$env:DEMO_FRONTEND_DIR = (Resolve-Path frontend/dist).Path
$env:DEMO_BIND = '127.0.0.1'
$env:DEMO_UPSTREAM = '127.0.0.1:18080'
$env:DEMO_LISTEN_HOST = '127.0.0.1'
$env:DEMO_LISTEN_PORT = '18080'
$env:XDG_DATA_HOME = "$run\config"
$env:XDG_CONFIG_HOME = "$run\config"
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$caddy = (Resolve-Path deploy/.runtime/tools/caddy.exe).Path
& $python backend/manage.py check --deploy --fail-level ERROR
& $python backend/manage.py migrate --noinput
& $python backend/manage.py collectstatic --noinput
& $python backend/manage.py seed_demo
& $python backend/manage.py load_partner_catalog
& $caddy validate --adapter caddyfile --config deploy/Caddyfile
# If any preceding command failed, correct it before starting.
$backend = Start-Process -FilePath $python -ArgumentList 'deploy/serve_demo.py' -WindowStyle Hidden -PassThru
$proxy = Start-Process -FilePath $caddy -ArgumentList 'run','--adapter','caddyfile','--config','deploy/Caddyfile' -WindowStyle Hidden -PassThru
```

Если 8443 или 18080 занят, не останавливайте чужие процессы: проверьте `Get-NetTCPConnection -LocalPort 8443,18080 -State Listen` заранее. Запускать только в отдельной копии проекта, не вместе с другим экземпляром demo на этих портах. После запуска дождитесь появления `$run\certs\pki\authorities\local\root.crt` и проверьте TLS:

```powershell
curl.exe --cacert "$run\certs\pki\authorities\local\root.crt" https://localhost:8443/
curl.exe --cacert "$run\certs\pki\authorities\local\root.crt" https://localhost:8443/api/placements/
```

Остановка — только созданные команды процесса:

```powershell
$proxy,$backend | Where-Object { -not $_.HasExited } | Stop-Process
```

Проверенный CA и БД сохранены в runtime каталоге; при повторном запуске используйте те же пути и секрет. Не складывайте материалы с реальными персональными данными в демо. Для гарантированной воспроизводимости проверки запустите в отдельной копии:

```powershell
& $python deploy/check_demo.py --caddy $caddy
# Для проверки реального рендера в изолированном тестовом браузере дополнительно:
& $python -m pip install playwright
& $python deploy/check_demo.py --caddy $caddy --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe'
```

Скрипт создаёт временную БД, отдельно генерирует ключ и синтетического студента, запускает Caddy/Waitress, проверяет сертификат с временным CA, затем API и при наличии браузера отрисовку, перезапускает обе службы и восстанавливает снимок в другую БД. Тестовый браузер использует собственный временный профиль; доверие к ОС не меняется. Скрипт останавливает только свои процессы и уничтожает только созданный временный каталог.

## 4. Резервное копирование и восстановление

Резервная копия — согласованный SQLite snapshot через штатный API sqlite3.Connection.backup, **а не простое копирование файла, когда сервер пишет данные**. Утилита проверяет целостность исходной и новой базы и отказывается перезаписывать существующий файл. Для локального запуска:

```powershell
& $python deploy/sqlite_backup.py backup --data-dir "$run\data" --output "$run\backup-001.sqlite3"
# Сохраните backup и deploy/.env отдельно в защищённом каталоге.
# Остановите обе службы; восстанавливайте в НОВЫЙ каталог, а не поверх работающей базы.
& $python deploy/sqlite_backup.py restore --input "$run\backup-001.sqlite3" --data-dir "$run\restored-001"
$env:DEMO_DATA_DIR = "$run\restored-001"
# Повторите migrate и запуск из раздела 3, без seed_demo: снимок уже содержит данные.
```

Исходная база остаётся на месте до подтверждения результата. Чтобы вернуться к ней, остановите сервер и верните прежний DEMO_DATA_DIR. Для Compose:

```powershell
docker compose -f deploy/compose.yaml exec backend python deploy/sqlite_backup.py backup --data-dir /var/timpractice/demo --output /var/timpractice/demo/backup-001.sqlite3
docker compose -f deploy/compose.yaml cp backend:/var/timpractice/demo/backup-001.sqlite3 deploy/.runtime/backup-001.sqlite3
docker compose -f deploy/compose.yaml stop
$backup = (Resolve-Path deploy/.runtime/backup-001.sqlite3).Path
# Новое имя проекта = новые именованные тома; старые сохранены.
docker compose -p timpractice-demo-restored -f deploy/compose.yaml run --rm --no-deps --volume "${backup}:/backup.sqlite3:ro" backend python deploy/sqlite_backup.py restore --input /backup.sqlite3 --data-dir /var/timpractice/demo
docker compose -p timpractice-demo-restored -f deploy/compose.yaml up -d
```

В контейнерном варианте файл backup должен быть доступен на чтение только владельцу и процессу восстановления (UID 10001); права файлов не расширяйте для всех пользователей. Сначала проверьте целостность и сценарии после восстановления, не удаляйте прежние тома. Сохраняйте тот же SECRET_KEY, иначе сессии из снимка потребуется создать заново. Новый Caddy volume имеет новый внутренний CA; для проверки используйте его root.crt.

## 5. Проверка перед показом

- Отсутствие SECRET_KEY, wildcard-хост и HTTP CSRF-origin отклоняются; DEBUG=False независимо от переменной DEBUG.
- HTTPS с проверкой локального CA; React собран, API и статика администратора на том же origin.
- Посетитель видит каталог/карточку и подбор; закрытые запросы без роли запрещены, без CSRF POST отклоняется.
- Студент регистрируется, подаёт заявку. Куратор возвращает, студент исправляет, куратор одобряет и завершает. Отзыв публикуется и попадает в публичную статистику.
- После перезапуска сохраняются сеанс и заявка; после восстановления в отдельную базу — сеанс, заявка и опубликованный отзыв.
- Django check --deploy для приватного контура не требует режим preload или включения HSTS для всех субдоменов; ожидаемые диагностические предупреждения W005/W021 осознанно документированы.

Документация: [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/), [Waitress за прокси](https://docs.pylonsproject.org/projects/waitress/en/stable/reverse-proxy.html), [Caddy HTTPS](https://caddyserver.com/docs/automatic-https), [Python SQLite backup](https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.backup).

**Внешнее размещение:** эта конфигурация не означает публикацию сайта в интернете. Нужны подтверждённая среда с постоянным диском, доступ к ней для установки Python/Node/Caddy (или Docker), приватный доступ/ограничение аудитории и доверенный HTTPS. Если потребуется внешний VPS, домен, оплата или новый доступ, это отдельно согласовывается до размещения.
