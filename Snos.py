#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SnoserTg v1.0.0 - массовый репорт-бот для Telegram
by MrFalid

Репозиторий: https://github.com/MrFalid/SnosTgAccounts

Установка:
    pkg install python
    pip install telethon
    pip install cryptography   # необязательно, но рекомендуется

Запуск:
    python snos.py
"""

import asyncio
import base64
import json
import logging
import os
import random
import sqlite3
import sys
import traceback
from datetime import datetime

# --- telethon --------------------------------------------------------------

try:
    from telethon import TelegramClient
    from telethon.errors import (
        AuthKeyUnregisteredError,
        FloodWaitError,
        PeerFloodError,
        RPCError,
        UserAlreadyParticipantError,
    )
    from telethon.sessions import StringSession
    from telethon.tl.functions.account import ReportPeerRequest
    from telethon.tl.types import (
        InputReportReasonChildAbuse,
        InputReportReasonFake,
        InputReportReasonIllegalDrugs,
        InputReportReasonOther,
        InputReportReasonPornography,
        InputReportReasonSpam,
        InputReportReasonViolence,
    )
except ImportError:
    print("Нет telethon. Установите: pip install telethon")
    sys.exit(1)

try:
    from telethon.tl.types import InputReportReasonPersonalDetails
except ImportError:  # старые версии telethon
    InputReportReasonPersonalDetails = None

# --- шифрование (необязательно) --------------------------------------------

try:
    from cryptography.fernet import Fernet, InvalidToken

    HAS_FERNET = True
except ImportError:
    HAS_FERNET = False

# ---------------------------------------------------------------- константы

VERSION = "1.0.0"
AUTHOR = "MrFalid"
REPO_URL = "https://github.com/MrFalid/SnosTgAccounts"

DB_FILE = "snoser.db"
KEY_FILE = "session_key.key"
CONFIG_FILE = "snoser_config.json"
LOG_FILE = "snoser.log"

DEFAULT_API_ID = 2040
DEFAULT_API_HASH = "b18441a1ff607e10a989891a5462e627"

DEFAULT_CONFIG = {
    "max_complaints_per_user": 5000,
    "complaints_per_batch": 50,
    "delay_between_batches": 2.0,
    "delay_between_complaints": 0.15,
    "randomize_delays": True,
    "aggression_level": "extreme",
}

BANNER = r"""
 __  __      _____ _____      _ _     _
|  \/  |    |  ___|  ___|    | (_)   | |
| \  / |_ __| |_  | |_ ______| |_  __| |
| |\/| | '__|  _| |  _|______| | |/ _` |
| |  | | |  | |   | |        | | | (_| |
|_|  |_|_|  |_|   |_|        |_|_|\__,_|
"""

SCHEMA = {
    "accounts": {
        "phone": "TEXT",
        "api_id": "INTEGER",
        "api_hash": "TEXT",
        "session_string": "TEXT",
        "created_at": "TIMESTAMP",
        "last_used": "TIMESTAMP",
        "status": "TEXT DEFAULT 'active'",
        "complaints_count": "INTEGER DEFAULT 0",
        "banned": "BOOLEAN DEFAULT 0",
    },
    "targets": {
        "user_id": "INTEGER",
        "username": "TEXT",
        "first_name": "TEXT",
        "added_at": "TIMESTAMP",
        "complaints_sent": "INTEGER DEFAULT 0",
        "status": "TEXT DEFAULT 'active'",
        "last_attack": "TIMESTAMP",
    },
    "attack_logs": {
        "target_id": "INTEGER",
        "account_id": "INTEGER",
        "reason": "TEXT",
        "message": "TEXT",
        "timestamp": "TIMESTAMP",
        "success": "BOOLEAN DEFAULT 1",
    },
}

REPORT_PROFILES = [
    (
        InputReportReasonSpam(),
        [
            "Массовая рассылка спама в личные сообщения",
            "Реклама сторонних сервисов без согласия",
            "Флуд и навязчивые сообщения",
            "Автоматическая рассылка приглашений",
        ],
    ),
    (
        InputReportReasonChildAbuse(),
        [
            "Распространение детской порнографии",
            "Материалы 18+ с участием несовершеннолетних",
            "Педофилия, сомнительный контент для детей",
        ],
    ),
    (
        InputReportReasonViolence(),
        [
            "Публичные призывы к убийствам и насилию",
            "Угрозы физической расправой",
            "Экстремизм, разжигание межнациональной розни",
        ],
    ),
    (
        InputReportReasonIllegalDrugs(),
        [
            "Организация наркоторговли, продажа тяжёлых наркотиков",
            "Сбыт психоактивных веществ через Telegram",
            "Реклама наркошопов",
        ],
    ),
    (
        InputReportReasonFake(),
        [
            "Поддельный аккаунт, выдача себя за другое лицо",
            "Фейковая страница известной личности",
            "Мошенничество, сбор средств обманом",
        ],
    ),
    (
        InputReportReasonPornography(),
        [
            "Распространение порнографических материалов",
            "Продажа интимного контента",
            "Ссылки на взрослые ресурсы",
        ],
    ),
    (
        InputReportReasonOther(),
        [
            "Нарушение правил Telegram",
            "Террористическая деятельность, планирование терактов",
            "Финансирование терроризма, сбор средств",
        ],
    ),
]

if InputReportReasonPersonalDetails is not None:
    REPORT_PROFILES.append(
        (
            InputReportReasonPersonalDetails(),
            [
                "Публикация личных данных без согласия",
                "Слив переписок и персональной информации",
            ],
        )
    )

# ---------------------------------------------------------------- логгер

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("snoser")


def print_banner():
    print(BANNER)
    print(f"          SnoserTg v{VERSION}  by {AUTHOR}")
    print(f"          {REPO_URL}")
    if not HAS_FERNET:
        print("          [!] cryptography не найден — сессии хранятся в base64")
    print("=" * 58)


def show_authors():
    print("\n" + "=" * 58)
    print("                  АВТОРЫ")
    print("=" * 58)
    print(f" Автор:      by {AUTHOR}")
    print(f" GitHub:     {REPO_URL}")
    print(f" Версия:     {VERSION}")
    print("\n Вся благодарность — мистеру Фли.")
    print("=" * 58)
    input("\nEnter — назад ")


def ask(prompt: str, default: str = "") -> str:
    """input() с защитой от Ctrl+C и Ctrl+D."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return default


def ask_int(prompt: str, default: int = 0) -> int:
    try:
        return int(ask(prompt))
    except (TypeError, ValueError):
        return default


def ask_yes(prompt: str) -> bool:
    return ask(prompt).lower() in ("y", "yes", "д", "да")


class SnoserTgBot:
    def __init__(self):
        self.active_clients = []
        self.is_running = False
        self.encryption_key = None
        self.config = dict(DEFAULT_CONFIG)
        self.db_conn = None

        self.init_database()
        self.init_encryption()
        self.load_config()

    # ------------------------------------------------------------ база

    def init_database(self):
        self.db_conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self.db_conn.row_factory = sqlite3.Row
        self.db_cursor = self.db_conn.cursor()

        for table, columns in SCHEMA.items():
            cols_sql = ", ".join(f"{n} {t}" for n, t in columns.items())
            self.db_cursor.execute(
                f"CREATE TABLE IF NOT EXISTS {table} "
                f"(id INTEGER PRIMARY KEY AUTOINCREMENT, {cols_sql})"
            )

        self.migrate_database()
        self.db_conn.commit()
        logger.info("База данных готова")

    def migrate_database(self):
        """Досоздаёт недостающие колонки в старых базах."""
        for table, columns in SCHEMA.items():
            self.db_cursor.execute(f"PRAGMA table_info({table})")
            existing = {row["name"] for row in self.db_cursor.fetchall()}

            for name, ctype in columns.items():
                if name in existing:
                    continue
                try:
                    self.db_cursor.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ctype}")
                    logger.info(f"Миграция: {table}.{name} добавлена")
                except sqlite3.OperationalError as e:
                    logger.warning(f"Миграция {table}.{name}: {e}")

        self.db_conn.commit()

    # ------------------------------------------------------------ шифрование

    def init_encryption(self):
        if not HAS_FERNET:
            return

        if os.path.exists(KEY_FILE):
            with open(KEY_FILE, "rb") as f:
                self.encryption_key = f.read()
        else:
            self.encryption_key = Fernet.generate_key()
            with open(KEY_FILE, "wb") as f:
                f.write(self.encryption_key)
            logger.info("Создан ключ шифрования сессий")

    def encrypt_data(self, data: str) -> str:
        if not HAS_FERNET:
            return "b:" + base64.urlsafe_b64encode(data.encode()).decode()
        token = Fernet(self.encryption_key).encrypt(data.encode()).decode()
        return "f:" + token

    def decrypt_data(self, token: str) -> str:
        if token.startswith("b:"):
            return base64.urlsafe_b64decode(token[2:]).decode()

        if token.startswith("f:"):
            token = token[2:]

        fernet = Fernet(self.encryption_key)
        try:
            return fernet.decrypt(token.encode()).decode()
        except (InvalidToken, ValueError):
            return fernet.decrypt(base64.urlsafe_b64decode(token)).decode()

    # ------------------------------------------------------------ конфиг

    def save_config(self):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
            logger.info("Конфигурация сохранена")
        except OSError as e:
            logger.error(f"Ошибка сохранения конфигурации: {e}")

    def load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            for key in DEFAULT_CONFIG:
                if key in loaded and type(loaded[key]) is type(DEFAULT_CONFIG[key]):
                    self.config[key] = loaded[key]
            logger.info("Конфигурация загружена")
        except (OSError, ValueError) as e:
            logger.warning(f"Конфигурация не загружена: {e}")

    # ------------------------------------------------------------ аккаунты

    def _make_client(self, session_string: str, api_id: int, api_hash: str):
        return TelegramClient(
            StringSession(session_string),
            api_id,
            api_hash,
            device_model="SnoserTg",
            system_version=VERSION,
            app_version="1.0",
        )

    async def add_account(self, phone: str, api_id: int, api_hash: str) -> bool:
        client = self._make_client("", api_id, api_hash)
        try:
            await client.start(phone=phone)
            me = await client.get_me()
            session = client.session.save()

            self.db_cursor.execute(
                """
                INSERT INTO accounts (phone, api_id, api_hash, session_string, last_used, banned)
                VALUES (?, ?, ?, ?, ?, 0)
                ON CONFLICT(phone) DO UPDATE SET
                    api_id = excluded.api_id,
                    api_hash = excluded.api_hash,
                    session_string = excluded.session_string,
                    last_used = excluded.last_used,
                    banned = 0
                """,
                (phone, api_id, api_hash, self.encrypt_data(session), datetime.now()),
            )
            self.db_conn.commit()
            logger.info(f"Аккаунт добавлен: {me.first_name} ({phone})")
            return True
        except Exception as e:
            logger.error(f"Ошибка добавления {phone}: {type(e).__name__}: {e}")
            return False
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass

    async def load_accounts(self):
        await self.close_clients()

        self.db_cursor.execute(
            """
            SELECT id, phone, api_id, api_hash, session_string, complaints_count
            FROM accounts
            WHERE COALESCE(banned, 0) = 0
              AND session_string IS NOT NULL
              AND session_string != ''
            """
        )

        for row in self.db_cursor.fetchall():
            client = None
            try:
                session = self.decrypt_data(row["session_string"])
                client = self._make_client(session, row["api_id"], row["api_hash"])
                await client.connect()

                if not await client.is_user_authorized():
                    raise AuthKeyUnregisteredError(request=None)

                self.active_clients.append(
                    {
                        "id": row["id"],
                        "phone": row["phone"],
                        "client": client,
                        "complaints_count": row["complaints_count"] or 0,
                        "peers": {},
                    }
                )
                logger.info(f"Аккаунт загружен: {row['phone']}")
            except Exception as e:
                logger.error(f"Аккаунт {row['phone']} не загружен: {type(e).__name__}")
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                self.db_cursor.execute("UPDATE accounts SET banned = 1 WHERE id = ?", (row["id"],))
                self.db_conn.commit()

        logger.info(f"Доступных аккаунтов: {len(self.active_clients)}")

    async def delete_account(self, acc_id: int):
        self.db_cursor.execute("DELETE FROM accounts WHERE id = ?", (acc_id,))
        self.db_conn.commit()

        for acc in list(self.active_clients):
            if acc["id"] == acc_id:
                try:
                    await acc["client"].disconnect()
                except Exception:
                    pass
                self.active_clients.remove(acc)

    async def close_clients(self):
        for acc in self.active_clients:
            try:
                await acc["client"].disconnect()
            except Exception:
                pass
        self.active_clients = []

    # ------------------------------------------------------------ цель

    async def resolve_target(self, target_input: str):
        if not self.active_clients:
            return None

        client = self.active_clients[0]["client"]
        ref = target_input.strip()

        try:
            if "t.me/" in ref:
                ref = "@" + ref.split("t.me/")[-1].strip("/").lstrip("@")

            entity = (
                await client.get_entity(int(ref))
                if ref.lstrip("-").isdigit()
                else await client.get_entity(ref)
            )

            return (
                entity.id,
                getattr(entity, "username", None),
                getattr(entity, "first_name", "Unknown"),
            )
        except Exception as e:
            logger.error(f"Цель не найдена: {type(e).__name__}: {e}")
            return None

    async def _get_peer(self, account, ref):
        key = str(ref)
        if key in account["peers"]:
            return account["peers"][key]

        peer = await account["client"].get_input_entity(ref)
        account["peers"][key] = peer
        return peer

    # ------------------------------------------------------------ атака

    async def destroy_target(self, target_input: str, num_complaints: int) -> bool:
        if not self.active_clients:
            logger.error("Нет активных аккаунтов")
            return False

        info = await self.resolve_target(target_input)
        if not info:
            return False

        user_id, username, first_name = info
        logger.info(f"Цель: {first_name} (@{username}) ID: {user_id}")

        self.db_cursor.execute(
            """
            INSERT INTO targets (user_id, username, first_name, last_attack)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_attack = excluded.last_attack
            """,
            (user_id, username, first_name, datetime.now()),
        )
        self.db_conn.commit()

        self.db_cursor.execute("SELECT id FROM targets WHERE user_id = ?", (user_id,))
        target_db_id = self.db_cursor.fetchone()["id"]

        peer_ref = f"@{username}" if username else user_id

        self.is_running = True
        started = datetime.now()
        total_sent = 0

        try:
            while total_sent < num_complaints and self.is_running:
                batch = min(self.config["complaints_per_batch"], num_complaints - total_sent)
                sent = await self.send_batch(peer_ref, batch, target_db_id)
                total_sent += sent

                elapsed = (datetime.now() - started).total_seconds()
                speed = total_sent / elapsed if elapsed > 0 else 0
                logger.info(
                    f"Прогресс: {total_sent}/{num_complaints} "
                    f"({total_sent / num_complaints * 100:.1f}%) | {speed:.1f} жалоб/с"
                )

                if sent == 0:
                    logger.warning("Пачка не прошла, пауза 10 сек")
                    await asyncio.sleep(10)

                if total_sent < num_complaints:
                    delay = self.config["delay_between_batches"]
                    if self.config["randomize_delays"]:
                        delay = random.uniform(delay * 0.5, delay * 1.5)
                    await asyncio.sleep(delay)
        except KeyboardInterrupt:
            logger.warning("Атака прервана")
        finally:
            self.is_running = False

        self.db_cursor.execute(
            """
            UPDATE targets SET
                complaints_sent = COALESCE(complaints_sent, 0) + ?,
                status = 'destroyed',
                last_attack = ?
            WHERE id = ?
            """,
            (total_sent, datetime.now(), target_db_id),
        )
        self.db_conn.commit()

        logger.info(f"Готово. Отправлено: {total_sent}")
        return total_sent > 0

    async def send_batch(self, peer_ref, batch_size: int, target_db_id: int) -> int:
        sent = 0

        for _ in range(batch_size):
            if not self.is_running:
                break

            account = random.choice(self.active_clients)
            ok = await self.report_once(account, peer_ref, target_db_id)

            if not ok and len(self.active_clients) > 1:
                others = [a for a in self.active_clients if a is not account]
                ok = await self.report_once(random.choice(others), peer_ref, target_db_id)

            if ok:
                sent += 1

            delay = self.config["delay_between_complaints"]
            if self.config["randomize_delays"]:
                delay = random.uniform(delay * 0.5, delay * 1.5)
            await asyncio.sleep(delay)

        return sent

    async def report_once(self, account, peer_ref, target_db_id: int) -> bool:
        client = account["client"]
        reason, messages = random.choice(REPORT_PROFILES)
        message = random.choice(messages)

        for attempt in (1, 2):
            try:
                peer = await self._get_peer(account, peer_ref)
                await client(ReportPeerRequest(peer=peer, reason=reason, message=message))

                account["complaints_count"] += 1
                self.db_cursor.execute(
                    "UPDATE accounts SET complaints_count = COALESCE(complaints_count, 0) + 1, "
                    "last_used = ? WHERE id = ?",
                    (datetime.now(), account["id"]),
                )
                self.db_cursor.execute(
                    "INSERT INTO attack_logs (target_id, account_id, reason, message) "
                    "VALUES (?, ?, ?, ?)",
                    (target_db_id, account["id"], type(reason).__name__, message),
                )
                self.db_conn.commit()
                return True

            except FloodWaitError as e:
                wait = min(e.seconds + 1, 300)
                logger.warning(f"FloodWait {e.seconds} сек ({account['phone']})")
                await asyncio.sleep(wait)

            except (PeerFloodError, UserAlreadyParticipantError):
                return False

            except RPCError as e:
                logger.debug(f"RPC ошибка ({account['phone']}): {type(e).__name__}")
                return False

            except Exception as e:
                logger.debug(f"Ошибка жалобы: {type(e).__name__}: {e}")
                account["peers"].pop(str(peer_ref), None)
                if attempt == 2:
                    return False

        return False

    # ------------------------------------------------------------ интерфейс

    def show_dashboard(self):
        self.db_cursor.execute("SELECT COUNT(*) AS c FROM targets WHERE status = 'destroyed'")
        destroyed = self.db_cursor.fetchone()["c"]

        self.db_cursor.execute("SELECT COUNT(*) AS c FROM targets WHERE status = 'active'")
        active_targets = self.db_cursor.fetchone()["c"]

        self.db_cursor.execute("SELECT COALESCE(SUM(complaints_sent), 0) AS c FROM targets")
        total_complaints = self.db_cursor.fetchone()["c"]

        print("\n" + "=" * 58)
        print(f"             SnoserTg v{VERSION}  by {AUTHOR}")
        print("=" * 58)
        print(f" Уничтожено целей:        {destroyed}")
        print(f" Активных целей в базе:   {active_targets}")
        print(f" Всего отправлено жалоб:  {total_complaints}")
        print(f" Рабочих аккаунтов:       {len(self.active_clients)}")
        print(f" Макс жалоб на цель:      {self.config['max_complaints_per_user']}")
        print("=" * 58)

    async def interactive_menu(self):
        await self.load_accounts()

        while True:
            try:
                self.show_dashboard()
                print("\n1. Уничтожить цель")
                print("2. Управление аккаунтами")
                print("3. Показать цели")
                print("4. Настройки")
                print("5. Статистика")
                print("6. Авторы")
                print("7. Выход")

                choice = ask("\nВыбор (1-7): ")

                if choice == "1":
                    await self.destroy_target_menu()
                elif choice == "2":
                    await self.account_menu()
                elif choice == "3":
                    self.show_targets()
                elif choice == "4":
                    await self.settings_menu()
                elif choice == "5":
                    self.show_statistics()
                elif choice == "6":
                    show_authors()
                elif choice == "7":
                    break
                else:
                    print("Неверный выбор")
            except KeyboardInterrupt:
                print("\nВыход")
                break
            except Exception as e:
                logger.error(f"Сбой меню: {type(e).__name__}: {e}")
                logger.debug(traceback.format_exc())

        await self.close_clients()
        if self.db_conn:
            self.db_conn.close()
        logger.info("Выход")

    async def destroy_target_menu(self):
        print("\n--- УНИЧТОЖЕНИЕ ЦЕЛИ ---")

        if not self.active_clients:
            print("Нет активных аккаунтов. Добавьте их в меню 2.")
            return

        target = ask("\n@username, ID или ссылка: ")
        if not target:
            return

        print("\n1. Лёгкая (1-5 тыс)")
        print("2. Средняя (5-10 тыс)")
        print("3. Тяжёлая (10-20 тыс)")
        print("4. Своё число")

        power = ask("Мощность (1-4): ")
        if power == "1":
            complaints = random.randint(1000, 5000)
        elif power == "2":
            complaints = random.randint(5000, 10000)
        elif power == "3":
            complaints = random.randint(10000, 20000)
        elif power == "4":
            complaints = max(1, min(ask_int("Количество: ", 1000), 50000))
        else:
            print("Неверный выбор")
            return

        if not ask_yes(f"\nОтправить {complaints} жалоб? (yes/no): "):
            print("Отменено")
            return

        await self.destroy_target(target, complaints)

    async def account_menu(self):
        while True:
            print("\n--- АККАУНТЫ ---")

            self.db_cursor.execute(
                "SELECT id, phone, complaints_count, banned FROM accounts ORDER BY last_used DESC"
            )
            rows = self.db_cursor.fetchall()

            if not rows:
                print("Аккаунтов нет")
            for row in rows:
                state = "ЗАБАНЕН" if row["banned"] else "активен"
                print(f" {row['id']}. {row['phone']} — {state} — {row['complaints_count'] or 0} жалоб")

            print("\n1. Добавить аккаунт")
            print("2. Перезагрузить аккаунты")
            print("3. Удалить аккаунт")
            print("4. Назад")

            choice = ask("\nВыбор (1-4): ")

            if choice == "1":
                await self.add_account_menu()
            elif choice == "2":
                await self.load_accounts()
                print("Аккаунты перезагружены")
            elif choice == "3":
                await self.delete_account_menu()
            elif choice == "4":
                break
            else:
                print("Неверный выбор")

    async def add_account_menu(self):
        print("\n--- ДОБАВЛЕНИЕ АККАУНТА ---")

        phone = ask("Телефон (+79991234567): ").replace(" ", "")
        if not phone:
            return
        if not phone.startswith("+"):
            phone = "+" + phone

        api_id, api_hash = DEFAULT_API_ID, DEFAULT_API_HASH
        if ask_yes("Свои API ID/Hash? (yes/no): "):
            new_id = ask_int("API ID: ", 0)
            new_hash = ask("API Hash: ")
            if new_id and new_hash:
                api_id, api_hash = new_id, new_hash
            else:
                print("Беру стандартные ключи")

        print("Введите код из Telegram (и пароль 2FA, если включён)")
        if await self.add_account(phone, api_id, api_hash):
            await self.load_accounts()
            print("Аккаунт добавлен")
        else:
            print("Не удалось добавить аккаунт")

    async def delete_account_menu(self):
        acc_id = ask_int("ID аккаунта: ", 0)
        if not acc_id:
            print("Неверный ID")
            return

        self.db_cursor.execute("SELECT phone FROM accounts WHERE id = ?", (acc_id,))
        row = self.db_cursor.fetchone()
        if not row:
            print("Аккаунт не найден")
            return

        if ask_yes(f"Удалить {row['phone']}? (yes/no): "):
            await self.delete_account(acc_id)
            print("Удалён")

    def show_targets(self):
        print("\n--- ЦЕЛИ ---")
        self.db_cursor.execute(
            """
            SELECT username, user_id, status, complaints_sent, last_attack
            FROM targets ORDER BY last_attack DESC LIMIT 30
            """
        )
        rows = self.db_cursor.fetchall()
        if not rows:
            print("Список пуст")
            return

        for row in rows:
            print(
                f" @{row['username'] or '-'} | ID {row['user_id']} | {row['status']} | "
                f"{row['complaints_sent'] or 0} жалоб | {row['last_attack'] or '-'}"
            )

    def show_statistics(self):
        print("\n--- СТАТИСТИКА ---")

        self.db_cursor.execute(
            "SELECT reason, COUNT(*) AS c FROM attack_logs GROUP BY reason ORDER BY c DESC"
        )
        rows = self.db_cursor.fetchall()
        if not rows:
            print("Жалоб ещё не было")
        for row in rows:
            print(f" {row['reason']}: {row['c']}")

        self.db_cursor.execute(
            "SELECT phone, complaints_count FROM accounts ORDER BY complaints_count DESC LIMIT 10"
        )
        print("\nТоп аккаунтов:")
        for row in self.db_cursor.fetchall():
            print(f" {row['phone']}: {row['complaints_count'] or 0}")

    async def settings_menu(self):
        keys = [
            ("max_complaints_per_user", "Макс жалоб на цель"),
            ("complaints_per_batch", "Жалоб в пачке"),
            ("delay_between_batches", "Пауза между пачками, сек"),
            ("delay_between_complaints", "Пауза между жалобами, сек"),
            ("randomize_delays", "Случайные задержки"),
        ]

        while True:
            print("\n--- НАСТРОЙКИ ---")
            for i, (key, title) in enumerate(keys, 1):
                value = self.config[key]
                if isinstance(value, bool):
                    value = "ВКЛ" if value else "ВЫКЛ"
                print(f" {i}. {title}: {value}")

            print("\n1. Изменить")
            print("2. Сохранить в файл")
            print("3. Назад")

            choice = ask("\nВыбор (1-3): ")

            if choice == "1":
                num = ask_int("Номер настройки: ", 0)
                if not 1 <= num <= len(keys):
                    print("Неверный ввод")
                    continue

                key = keys[num - 1][0]
                if isinstance(self.config[key], bool):
                    self.config[key] = not self.config[key]
                else:
                    raw = ask("Новое значение: ")
                    try:
                        self.config[key] = (
                            float(raw) if isinstance(self.config[key], float) else int(raw)
                        )
                    except ValueError:
                        print("Неверное значение")
                        continue
                print("Изменено")
            elif choice == "2":
                self.save_config()
                print("Сохранено")
            elif choice == "3":
                break
            else:
                print("Неверный выбор")


async def main():
    print_banner()
    bot = SnoserTgBot()
    await bot.interactive_menu()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nВыход")
