#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SnoserTg v1.0.0 - массовый репорт-бот для Telegram
by MrFalid

Репозиторий: https://github.com/MrFalid/SnosTgAccounts

Установка зависимостей:
    pip install telethon cryptography

Запуск:
    python snoser.py
"""

import asyncio
import base64
import json
import logging
import os
import random
import sqlite3
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken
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
    InputReportReasonPersonalDetails,
    InputReportReasonPornography,
    InputReportReasonSpam,
    InputReportReasonViolence,
)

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
    "auto_rotate_accounts": True,
    "save_progress": True,
    "aggression_level": "extreme",
    "destroy_mode": True,
    "persistent_attack": True,
}

BANNER = r"""
 __  __      _____ _____      _ _     _
|  \/  |    |  ___|  ___|    | (_)   | |
| \  / |_ __| |_  | |_ ______| |_  __| |
| |\/| | '__|  _| |  _|______| | |/ _` |
| |  | | |  | |   | |        | | | (_| |
|_|  |_|_|  |_|   |_|        |_|_|\__,_|
"""

# Причина жалобы + подходящий текст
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
        InputReportReasonPersonalDetails(),
        [
            "Публикация личных данных без согласия",
            "Слив переписок и персональной информации",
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


class SnoserTgBot:
    def __init__(self):
        self.active_clients = []
        self.current_client_index = 0
        self.is_running = False
        self.encryption_key = None
        self.config = dict(DEFAULT_CONFIG)

        self.init_database()
        self.init_encryption()
        self.load_config()

    # ------------------------------------------------------------ база

    def init_database(self):
        self.db_conn = sqlite3.connect(DB_FILE, check_same_thread=False)
        self.db_cursor = self.db_conn.cursor()

        self.db_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT UNIQUE,
                api_id INTEGER,
                api_hash TEXT,
                session_string TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_used TIMESTAMP,
                status TEXT DEFAULT 'active',
                complaints_count INTEGER DEFAULT 0,
                banned BOOLEAN DEFAULT FALSE
            )
            """
        )

        self.db_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                username TEXT,
                first_name TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                complaints_sent INTEGER DEFAULT 0,
                status TEXT DEFAULT 'active',
                last_attack TIMESTAMP
            )
            """
        )

        self.db_cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS attack_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_id INTEGER,
                account_id INTEGER,
                reason TEXT,
                message TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                success BOOLEAN DEFAULT TRUE
            )
            """
        )

        self.db_conn.commit()
        logger.info("База данных инициализирована")

    # ------------------------------------------------------------ шифрование

    def init_encryption(self):
        if os.path.exists(KEY_FILE):
            with open(KEY_FILE, "rb") as f:
                self.encryption_key = f.read()
        else:
            self.encryption_key = Fernet.generate_key()
            with open(KEY_FILE, "wb") as f:
                f.write(self.encryption_key)
            logger.info("Создан ключ шифрования сессий")

    def encrypt_data(self, data: str) -> str:
        return Fernet(self.encryption_key).encrypt(data.encode()).decode()

    def decrypt_data(self, token: str) -> str:
        fernet = Fernet(self.encryption_key)
        try:
            return fernet.decrypt(token.encode()).decode()
        except (InvalidToken, ValueError):
            # совместимость со старой двойной base64-упаковкой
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
                if key in loaded:
                    self.config[key] = loaded[key]
            logger.info("Конфигурация загружена")
        except (OSError, ValueError) as e:
            logger.warning(f"Не удалось загрузить конфигурацию: {e}")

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

    async def add_account(self, phone: str, api_id: int = None, api_hash: str = None) -> bool:
        api_id = api_id or DEFAULT_API_ID
        api_hash = api_hash or DEFAULT_API_HASH

        client = self._make_client("", api_id, api_hash)
        try:
            await client.start(phone=phone)
            me = await client.get_me()
            session_string = client.session.save()

            self.db_cursor.execute(
                """
                INSERT INTO accounts (phone, api_id, api_hash, session_string, last_used, banned)
                VALUES (?, ?, ?, ?, ?, FALSE)
                ON CONFLICT(phone) DO UPDATE SET
                    api_id = excluded.api_id,
                    api_hash = excluded.api_hash,
                    session_string = excluded.session_string,
                    last_used = excluded.last_used,
                    banned = FALSE
                """,
                (phone, api_id, api_hash, self.encrypt_data(session_string), datetime.now()),
            )
            self.db_conn.commit()
            logger.info(f"Аккаунт добавлен: {me.first_name} ({phone})")
            return True
        except Exception as e:
            logger.error(f"Ошибка добавления аккаунта {phone}: {e}")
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
            WHERE banned = FALSE
            """
        )
        rows = self.db_cursor.fetchall()

        for acc_id, phone, api_id, api_hash, enc_session, complaints in rows:
            client = None
            try:
                client = self._make_client(self.decrypt_data(enc_session), api_id, api_hash)
                await client.connect()

                if not await client.is_user_authorized():
                    await client.disconnect()
                    raise AuthKeyUnregisteredError(request=None)

                self.active_clients.append(
                    {
                        "id": acc_id,
                        "phone": phone,
                        "client": client,
                        "complaints_count": complaints,
                        "peers": {},
                    }
                )
                logger.info(f"Аккаунт загружен: {phone}")
            except Exception as e:
                logger.error(f"Аккаунт {phone} не загружен: {type(e).__name__}")
                if client is not None:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                self.db_cursor.execute("UPDATE accounts SET banned = TRUE WHERE id = ?", (acc_id,))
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
        """Возвращает (user_id, username, first_name) либо None."""
        if not self.active_clients:
            return None

        client = self.active_clients[0]["client"]
        ref = target_input.strip()

        try:
            if "t.me/" in ref:
                ref = "@" + ref.split("t.me/")[-1].strip("/").lstrip("@")

            if ref.startswith("@"):
                entity = await client.get_entity(ref)
            elif ref.lstrip("-").isdigit():
                entity = await client.get_entity(int(ref))
            else:
                entity = await client.get_entity(ref)

            return (
                entity.id,
                getattr(entity, "username", None),
                getattr(entity, "first_name", "Unknown"),
            )
        except Exception as e:
            logger.error(f"Цель не найдена: {e}")
            return None

    async def _get_peer(self, account, ref):
        """InputPeer с корректным access_hash, кэш на каждый аккаунт."""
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
        target_db_id = self.db_cursor.fetchone()[0]

        # по username работает на всех аккаунтах, по ID — только через кэш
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
                    logger.warning("Пачка не отправлена, пауза 10 сек")
                    await asyncio.sleep(10)

                if total_sent < num_complaints:
                    delay = self.config["delay_between_batches"]
                    if self.config["randomize_delays"]:
                        delay = random.uniform(delay * 0.5, delay * 1.5)
                    await asyncio.sleep(delay)
        except KeyboardInterrupt:
            logger.warning("Атака прервана пользователем")
        finally:
            self.is_running = False

        self.db_cursor.execute(
            """
            UPDATE targets SET
                complaints_sent = complaints_sent + ?,
                status = 'destroyed',
                last_attack = ?
            WHERE id = ?
            """,
            (total_sent, datetime.now(), target_db_id),
        )
        self.db_conn.commit()

        logger.info(f"Готово. Отправлено жалоб: {total_sent}")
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
                    "UPDATE accounts SET complaints_count = complaints_count + 1, last_used = ? WHERE id = ?",
                    (datetime.now(), account["id"]),
                )
                self.db_cursor.execute(
                    "INSERT INTO attack_logs (target_id, account_id, reason, message) VALUES (?, ?, ?, ?)",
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
                logger.debug(f"Ошибка жалобы: {e}")
                account["peers"].pop(str(peer_ref), None)
                if attempt == 2:
                    return False

        return False

    # ------------------------------------------------------------ интерфейс

    def show_dashboard(self):
        self.db_cursor.execute("SELECT COUNT(*) FROM targets WHERE status = ?", ("destroyed",))
        destroyed = self.db_cursor.fetchone()[0]

        self.db_cursor.execute("SELECT COUNT(*) FROM targets WHERE status = ?", ("active",))
        active_targets = self.db_cursor.fetchone()[0]

        self.db_cursor.execute("SELECT COALESCE(SUM(complaints_sent), 0) FROM targets")
        total_complaints = self.db_cursor.fetchone()[0]

        print("\n" + "=" * 58)
        print(f"             SnoserTg v{VERSION}  by {AUTHOR}")
        print("=" * 58)
        print(f" Уничтожено целей:        {destroyed}")
        print(f" Активных целей в базе:   {active_targets}")
        print(f" Всего отправлено жалоб:  {total_complaints}")
        print(f" Рабочих аккаунтов:       {len(self.active_clients)}")
        print(f" Уровень агрессии:        {self.config['aggression_level'].upper()}")
        print(f" Макс жалоб на цель:      {self.config['max_complaints_per_user']}")
        print("=" * 58)

    async def interactive_menu(self):
        await self.load_accounts()

        while True:
            self.show_dashboard()
            print("\n1. Уничтожить цель")
            print("2. Управление аккаунтами")
            print("3. Показать цели")
            print("4. Настройки")
            print("5. Статистика")
            print("6. Авторы")
            print("7. Выход")

            choice = input("\nВыбор (1-7): ").strip()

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
                await self.close_clients()
                self.db_conn.close()
                logger.info("Выход")
                break
            else:
                print("Неверный выбор")

    async def destroy_target_menu(self):
        print("\n--- УНИЧТОЖЕНИЕ ЦЕЛИ ---")

        if not self.active_clients:
            print("Нет активных аккаунтов. Добавьте их в меню 2.")
            return

        target = input("\n@username, ID или ссылка: ").strip()
        if not target:
            return

        print("\n1. Лёгкая (1-5 тыс)")
        print("2. Средняя (5-10 тыс)")
        print("3. Тяжёлая (10-20 тыс)")
        print("4. Своё число")

        power = input("Мощность (1-4): ").strip()
        if power == "1":
            complaints = random.randint(1000, 5000)
        elif power == "2":
            complaints = random.randint(5000, 10000)
        elif power == "3":
            complaints = random.randint(10000, 20000)
        elif power == "4":
            try:
                complaints = max(1, min(int(input("Количество: ").strip()), 50000))
            except ValueError:
                print("Неверное число")
                return
        else:
            print("Неверный выбор")
            return

        if input(f"\nОтправить {complaints} жалоб? (yes/no): ").strip().lower() != "yes":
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
            for acc_id, phone, count, banned in rows:
                state = "ЗАБАНЕН" if banned else "активен"
                print(f" {acc_id}. {phone} — {state} — {count} жалоб")

            print("\n1. Добавить аккаунт")
            print("2. Перезагрузить аккаунты")
            print("3. Удалить аккаунт")
            print("4. Назад")

            choice = input("\nВыбор (1-4): ").strip()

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

        phone = input("Телефон (+79991234567): ").strip().replace(" ", "")
        if not phone:
            return
        if not phone.startswith("+"):
            phone = "+" + phone

        api_id, api_hash = DEFAULT_API_ID, DEFAULT_API_HASH
        if input("Свои API ID/Hash? (yes/no): ").strip().lower() == "yes":
            try:
                api_id = int(input("API ID: ").strip())
                api_hash = input("API Hash: ").strip()
            except ValueError:
                print("Неверный API ID, беру стандартные")
                api_id, api_hash = DEFAULT_API_ID, DEFAULT_API_HASH

        print("Введите код из Telegram (и пароль 2FA, если включён)")
        if await self.add_account(phone, api_id, api_hash):
            await self.load_accounts()
            print("Аккаунт добавлен")
        else:
            print("Не удалось добавить аккаунт")

    async def delete_account_menu(self):
        try:
            acc_id = int(input("ID аккаунта: ").strip())
        except ValueError:
            print("Неверный ID")
            return

        self.db_cursor.execute("SELECT phone FROM accounts WHERE id = ?", (acc_id,))
        row = self.db_cursor.fetchone()
        if not row:
            print("Аккаунт не найден")
            return

        if input(f"Удалить {row[0]}? (yes/no): ").strip().lower() == "yes":
            await self.delete_account(acc_id)
            print("Удалён")

    def show_targets(self):
        print("\n--- ЦЕЛИ ---")
        self.db_cursor.execute(
            """
            SELECT username, user_id, status, complaints_sent, datetime(last_attack)
            FROM targets ORDER BY last_attack DESC LIMIT 30
            """
        )
        rows = self.db_cursor.fetchall()
        if not rows:
            print("Список пуст")
            return

        for username, user_id, status, count, last in rows:
            print(f" @{username or '-'} | ID {user_id} | {status} | {count} жалоб | {last or '-'}")

    def show_statistics(self):
        print("\n--- СТАТИСТИКА ---")

        self.db_cursor.execute(
            "SELECT reason, COUNT(*) FROM attack_logs GROUP BY reason ORDER BY 2 DESC"
        )
        rows = self.db_cursor.fetchall()
        if not rows:
            print("Жалоб ещё не было")
        for reason, count in rows:
            print(f" {reason}: {count}")

        self.db_cursor.execute(
            "SELECT phone, complaints_count FROM accounts ORDER BY complaints_count DESC LIMIT 10"
        )
        print("\nТоп аккаунтов:")
        for phone, count in self.db_cursor.fetchall():
            print(f" {phone}: {count}")

    async def settings_menu(self):
        while True:
            print("\n--- НАСТРОЙКИ ---")
            keys = [
                ("max_complaints_per_user", "Макс жалоб на цель"),
                ("complaints_per_batch", "Жалоб в пачке"),
                ("delay_between_batches", "Пауза между пачками, сек"),
                ("delay_between_complaints", "Пауза между жалобами, сек"),
                ("randomize_delays", "Случайные задержки"),
            ]

            for i, (key, title) in enumerate(keys, 1):
                value = self.config[key]
                if isinstance(value, bool):
                    value = "ВКЛ" if value else "ВЫКЛ"
                print(f" {i}. {title}: {value}")

            print("\n1. Изменить")
            print("2. Сохранить в файл")
            print("3. Назад")

            choice = input("\nВыбор (1-3): ").strip()

            if choice == "1":
                try:
                    num = int(input("Номер настройки: ").strip())
                    if not 1 <= num <= len(keys):
                        raise ValueError
                    key = keys[num - 1][0]

                    if isinstance(self.config[key], bool):
                        self.config[key] = not self.config[key]
                    else:
                        raw = input("Новое значение: ").strip()
                        self.config[key] = (
                            float(raw) if isinstance(self.config[key], float) else int(raw)
                        )
                    print("Изменено")
                except ValueError:
                    print("Неверный ввод")
            elif choice == "2":
                self.save_config()
                print("Сохранено")
            elif choice == "3":
                break


async def main():
    print_banner()
    bot = SnoserTgBot()
    try:
        await bot.interactive_menu()
    except KeyboardInterrupt:
        await bot.close_clients()
        logger.info("Прервано")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
