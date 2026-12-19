SnoserTg v1.0.0

Массовый репорт-бот для Telegram на Python + Telethon.

⚠️ Дисклеймер: проект создан в исследовательских/образовательных целях. Автор не несёт ответственности за любое использование третьими лицами. Инструмент опасен — см. раздел в конце.

---

Что это

SnoserTg — консольный инструмент для управления пулом Telegram-аккаунтов и массовой отправки жалоб (ReportPeerRequest) на выбранные цели: пользователей, каналы, чаты.

---

Возможности

· Пул аккаунтов Telegram с хранением сессий в SQLite
· Шифрование session_string через Fernet
· Массовая отправка жалоб на цель (до 50 000 за раз)
· Ротация аккаунтов между жалобами
· Обработка FloodWaitError с ожиданием и продолжением
· Автоматическое выбывание сгоревших аккаунтов (banned = TRUE)
· Рандомизация задержек
· Логирование каждой жалобы в attack_logs
· Интерактивное меню с дашбордом и статистикой
· Конфиг в JSON

---

Структура файлов

Файл Назначение
snoser.db SQLite: аккаунты, цели, логи жалоб
session_key.key Ключ Fernet для шифрования сессий
snoser_config.json Настройки
snoser.log Лог работы

---

Как работает

1. Инициализация

SnoserTgBot.__init__():

· создаёт/открывает snoser.db (таблицы accounts, targets, attack_logs);
· генерирует или загружает session_key.key (Fernet);
· загружает snoser_config.json (или дефолты).

2. Добавление аккаунтов

add_account(phone):

· создаёт TelegramClient(StringSession(), api_id, api_hash);
· client.start(phone=...) — ввод кода из Telegram (и 2FA-пароль, если включён);
· session_string шифруется и сохраняется в accounts через UPSERT.

3. Загрузка аккаунтов

load_accounts():

· читает все незабаненные аккаунты из БД;
· для каждого: расшифровывает сессию, подключается, проверяет is_user_authorized();
· если не авторизован — помечает banned = TRUE;
· живые складывает в self.active_clients.

4. Резолв цели

resolve_target(input):

· принимает @username, числовой ID или ссылку t.me/...;
· через get_entity() получает user_id, username, first_name.

5. Атака

destroy_target(target, num_complaints):

· цель UPSERT-ится в targets;
· цикл по пачкам (complaints_per_batch, по умолчанию 50);
· send_batch() → report_once() для каждой жалобы:
  · случайный аккаунт из пула;
  · случайная причина + случайный текст из REPORT_PROFILES;
  · ReportPeerRequest(peer, reason, message);
  · при FloodWaitError — ждёт и продолжает;
  · при PeerFloodError / UserAlreadyParticipantError — пропускает;
  · при RPCError — пропускает;
  · задержки рандомизируются (randomize_delays);
· прогресс и скорость (жалоб/с) выводятся в лог.

6. Кэш InputPeer

Для каждого аккаунта хранится свой peers: dict, чтобы не резолвить цель повторно.

7. Завершение

Обновляются targets.complaints_sent, status = 'destroyed'.

---

Причины жалоб

Используются профили InputReportReason*:

· Spam
· ChildAbuse
· Violence
· IllegalDrugs
· Fake
· Pornography
· PersonalDetails
· Other (в т.ч. терроризм)

К каждой причине привязан набор текстовых формулировок.

---

Конфиг по умолчанию

```json
{
  "max_complaints_per_user": 5000,
  "complaints_per_batch": 50,
  "delay_between_batches": 2.0,
  "delay_between_complaints": 0.15,
  "randomize_delays": true,
  "auto_rotate_accounts": true,
  "save_progress": true,
  "aggression_level": "extreme",
  "destroy_mode": true,
  "persistent_attack": true
}
```

---

Меню

1. Уничтожить цель
2. Управление аккаунтами
3. Показать цели
4. Настройки
5. Статистика
6. Выход

---

Установка и запуск

```bash
pip install telethon cryptography
python snoser.py
```

---

⚠️ Опасность

Инструмент опасен. Он предназначен для скоординированной массовой отправки жалоб и может использоваться для травли, блокировки аккаунтов и каналов, а также для заведомо ложных обвинений в тяжких преступлениях (CSAM, терроризм, наркотики).

Последствия использования:

· Нарушение ToS Telegram — блокировка всех задействованных аккаунтов.
· Клевета и ложный донос — ст. 128.1 и 306 УК РФ (и аналоги в других юрисдикциях).
· Неправомерный доступ к компьютерной информации (ст. 272 УК РФ) — при обходе технических ограничений.
· Преследование/кибербуллинг — в ряде стран отдельный состав.
· Логи в attack_logs — готовый набор доказательств для правоохранителей.

Использовать только в законных исследовательских целях и на собственных аккаунтах/целях. Любое применение против третьих лиц противоправно.
