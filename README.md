# Doc Number Telegram Bot (fixed onboarding)

Бот теперь:
- всегда показывает меню
- всегда позволяет получить user_id
- а доступ к выдаче/списку/отмене ограничивает отдельно

## Быстрый запуск локально
```bash
pip install -r requirements.txt
```
Создай .env:
```
BOT_TOKEN=...
DATABASE_PATH=./bot.db
ALLOWED_USERS=
ADMIN_USERS=
```
```bash
python bot.py
```

## Как добавлять пользователей
1. Пользователь жмет "Мой ID"
2. Ты копируешь его ID
3. В ALLOWED_USERS добавляешь через запятую
4. Перезапускаешь бота

## Bothost
Переменные окружения:
- BOT_TOKEN = токен
- DATABASE_PATH = /data/bot.db
- ALLOWED_USERS = 111,222
- ADMIN_USERS = 111
