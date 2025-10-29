import discord
from discord.ext import commands
from discord import app_commands
import os
import aiohttp
import random
import string
import json
import asyncio
import time
import re
from datetime import datetime, timedelta
import io

# Environment variables
DISCORD_TOKEN = "DISCORD TOKEN"
ROBLOX_USERNAME = "РОБЛОКС НИКНЕЙМ"
ROBLOX_PASSWORD = "ПАРОЛЬ"
ROBLOSECURITY = "КУКИ"

intents = discord.Intents.all()
bot = commands.Bot(command_prefix=[';', '!'], intents=intents, help_command=None)

VERIFIED_USERS_FILE = 'verified_users.json'
CONNECTED_GROUPS_FILE = 'connected_groups.json'
AUTOROLES_FILE = 'autoroles.json'
REMINDERS_FILE = 'reminders.json'
OFPOINTS_FILE = 'ofpoints.json'

USERNAME_CACHE_TTL = 3600
username_cache = {}
user_id_cache = {}
session = None

# Настройки логирования
VERBOSE_LOGGING = False  # Установите в True для подробного логирования

def log_error(message, verbose_only=False):
    """Логирует ошибку с учетом настроек"""
    if not verbose_only or VERBOSE_LOGGING:
        print(message)

# Предустановленные группы
PREDEFINED_GROUPS = {
    "709898371": {"name": "пг", "id": 709898371},
    "35524446": {"name": "ивк", "id": 35524446},
    "17379499": {"name": "дб", "id": 17379499},
    "35719413": {"name": "ри", "id": 35719413},
    "35787883": {"name": "кк", "id": 35787883}
}

LEGACY_RP_GAMEPASSES = {
    1056227199: {"name": "456", "price": 0},
    1056275208: {"name": "230", "price": 0},
    1054543507: {"name": "V-I-P", "price": 0},
    1071121842: {"name": "Геймпасс #4", "price": 0},
    1079342692: {"name": "Геймпасс #5", "price": 0},
    1080572119: {"name": "Геймпасс #6", "price": 0},
    1099330105: {"name": "Геймпасс #7", "price": 0},
    1109780319: {"name": "Геймпасс #8", "price": 0},
    1111049151: {"name": "Геймпасс #9", "price": 0},
    1110551365: {"name": "Геймпасс #10", "price": 0},
    1109381290: {"name": "Геймпасс #11", "price": 0},
    1170091381: {"name": "Геймпасс #12", "price": 0},
    1173774700: {"name": "Геймпасс #13", "price": 0},
    1225741217: {"name": "Геймпасс #14", "price": 0},
    1298559331: {"name": "246", "price": 0},
    1391650309: {"name": "Flamethrower", "price": 0},
    1401660558: {"name": "BETA", "price": 0},
}

def initialize_database():
    files = {
        VERIFIED_USERS_FILE: {},
        CONNECTED_GROUPS_FILE: {},
        AUTOROLES_FILE: {},
        REMINDERS_FILE: [],
        OFPOINTS_FILE: {}
    }
    
    for file, default_data in files.items():
        if not os.path.exists(file):
            with open(file, 'w') as f:
                json.dump(default_data, f)

initialize_database()

def load_data(file_path):
    try:
        with open(file_path, 'r') as f:
            return json.load(f)
    except:
        return {} if file_path != REMINDERS_FILE else []

def save_data(file_path, data):
    with open(file_path, 'w') as f:
        json.dump(data, f, indent=4)

def parse_time(time_str):
    """Парсит строку времени и возвращает количество секунд"""
    time_regex = re.compile(r'(\d+)([wdms])')
    matches = time_regex.findall(time_str.lower())
    
    if not matches:
        return None
    
    total_seconds = 0
    for amount, unit in matches:
        amount = int(amount)
        if unit == 'w':  # weeks
            total_seconds += amount * 7 * 24 * 60 * 60
        elif unit == 'd':  # days
            total_seconds += amount * 24 * 60 * 60
        elif unit == 'm':  # minutes
            total_seconds += amount * 60
        elif unit == 's':  # seconds
            total_seconds += amount
    
    return total_seconds

async def check_reminders():
    """Проверяет напоминания и отправляет их"""
    while True:
        try:
            reminders = load_data(REMINDERS_FILE)
            current_time = time.time()
            
            reminders_to_remove = []
            
            for i, reminder in enumerate(reminders):
                if current_time >= reminder['remind_time']:
                    user = bot.get_user(reminder['user_id'])
                    if user:
                        try:
                            guild = bot.get_guild(reminder['guild_id'])
                            guild_name = guild.name if guild else "Личные сообщения"
                            message = f"**{guild_name}:** Вам было установлено напоминание\n**Причина:** {reminder['message']}"
                            await user.send(message)
                        except discord.Forbidden:
                            print(f"Не удалось отправить напоминание пользователю {reminder['user_id']} - заблокированы ЛС")
                        except Exception as e:
                            print(f"Ошибка при отправке напоминания: {e}")
                    
                    reminders_to_remove.append(i)
            
            # Удаляем отправленные напоминания (в обратном порядке, чтобы не сбить индексы)
            for i in reversed(reminders_to_remove):
                reminders.pop(i)
            
            if reminders_to_remove:
                save_data(REMINDERS_FILE, reminders)
            
        except Exception as e:
            print(f"Ошибка в check_reminders: {e}")
        
        await asyncio.sleep(10)  # Проверяем каждые 10 секунд

async def get_session():
    global session
    if session is None or session.closed:
        session = aiohttp.ClientSession()
    return session

def truncate_text(text, max_length=1024):
    if len(text) <= max_length:
        return text
    return text[:max_length-3] + "..."

async def get_roblox_user_headshot(user_id, size="150x150"):
    """
    Получает URL headshot изображения пользователя Roblox
    Доступные размеры: 48x48, 50x50, 60x60, 75x75, 100x100, 110x110, 150x150, 180x180, 352x352, 420x420
    """
    try:
        headshot_data = await fetch_with_aiohttp(f'https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size={size}&format=Png&isCircular=false')
        if headshot_data and 'data' in headshot_data and headshot_data['data']:
            return headshot_data['data'][0].get('imageUrl')
        return None
    except Exception as e:
        print(f"Error in get_roblox_user_headshot: {e}")
        return None

async def get_roblox_user_by_username(username):
    global username_cache

    try:
        encoded_username = username.strip()
        cache_key = encoded_username.lower()
        
        current_time = time.time()
        if cache_key in username_cache and current_time - username_cache[cache_key]['timestamp'] < USERNAME_CACHE_TTL:
            return username_cache[cache_key]['data']
        
        # Убираем проблемный старый API endpoint и сразу переходим к новому
        await asyncio.sleep(0.2)
        
        try:
            user_data = await fetch_with_aiohttp(f'https://users.roblox.com/v1/users/search?keyword={encoded_username}&limit=10')
            
            if user_data and 'data' in user_data and user_data['data']:
                for user in user_data['data']:
                    if user['name'].lower() == encoded_username.lower():
                        result = {"Id": user['id'], "Username": user['name']}
                        username_cache[cache_key] = {
                            'data': result,
                            'timestamp': current_time
                        }
                        return result
                
                # Если точного совпадения нет, возвращаем первый результат
                result = {"Id": user_data['data'][0]['id'], "Username": user_data['data'][0]['name']}
                username_cache[cache_key] = {
                    'data': result,
                    'timestamp': current_time
                }
                return result
        except Exception as e:
            print(f"Error in search lookup: {e}")
        
        await asyncio.sleep(0.2)
        
        try:
            result = await fetch_with_aiohttp(
                'https://users.roblox.com/v1/usernames/users',
                method='post',
                json_data={"usernames": [encoded_username], "excludeBannedUsers": False}
            )
            
            if result and 'data' in result and result['data']:
                user_data = result['data'][0]
                result = {"Id": user_data['id'], "Username": user_data['name']}
                username_cache[cache_key] = {
                    'data': result,
                    'timestamp': current_time
                }
                return result
        except Exception as e:
            print(f"Error in batch lookup: {e}")
        
        return None
    except Exception as e:
        print(f"Unexpected error in get_roblox_user_by_username: {e}")
        return None

async def fetch_with_aiohttp(url, method='get', json_data=None, retries=3, delay=1):
    try:
        session = await get_session()
        for attempt in range(retries):
            try:
                if method.lower() == 'get':
                    async with session.get(url, timeout=20) as response:
                        if response.status == 200:
                            return await response.json()
                        elif response.status == 429:  # Rate limit
                            retry_after = int(response.headers.get('Retry-After', delay * 2))
                            log_error(f"Rate limited for {url}, waiting {retry_after} seconds")
                            await asyncio.sleep(retry_after)
                            continue
                        elif response.status in [500, 502, 503, 504]:  # Server errors
                            if attempt < retries - 1:
                                await asyncio.sleep(delay * (attempt + 1))
                                continue
                elif method.lower() == 'post':
                    async with session.post(url, json=json_data, timeout=20) as response:
                        if response.status == 200:
                            return await response.json()
                        elif response.status == 429:  # Rate limit
                            retry_after = int(response.headers.get('Retry-After', delay * 2))
                            log_error(f"Rate limited for {url}, waiting {retry_after} seconds")
                            await asyncio.sleep(retry_after)
                            continue
                        elif response.status in [500, 502, 503, 504]:  # Server errors
                            if attempt < retries - 1:
                                await asyncio.sleep(delay * (attempt + 1))
                                continue
                
                if attempt < retries - 1:
                    await asyncio.sleep(delay * (attempt + 1))
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                if attempt < retries - 1:
                    await asyncio.sleep(delay * (attempt + 1))
                else:
                    # Не выводим финальную ошибку для старого API и некоторых известных проблем
                    if ("api.roblox.com/users/get-by-username" not in url and 
                        "Connection pool is closed" not in str(e) and
                        "Cannot connect to host" not in str(e)):
                        log_error(f"Error fetching {url}: {e}", verbose_only=True)
        return None
    except Exception as e:
        if ("api.roblox.com/users/get-by-username" not in url and 
            "Connection pool is closed" not in str(e)):
            log_error(f"Unexpected error fetching {url}: {e}", verbose_only=True)
        return None

async def get_roblox_user_by_id(user_id):
    global user_id_cache
    
    try:
        user_id = str(user_id)
        current_time = time.time()
        
        if user_id in user_id_cache and current_time - user_id_cache[user_id]['timestamp'] < USERNAME_CACHE_TTL:
            return user_id_cache[user_id]['data']
        
        # Проверяем, что user_id является валидным числом
        try:
            int(user_id)
        except ValueError:
            log_error(f"Invalid user_id format: {user_id}", verbose_only=True)
            return None
        
        user_data = await fetch_with_aiohttp(f'https://users.roblox.com/v1/users/{user_id}')
        
        if user_data and 'id' in user_data:
            user_id_cache[user_id] = {
                'data': user_data,
                'timestamp': current_time
            }
            return user_data
        
        return None
    except Exception as e:
        log_error(f"Error in get_roblox_user_by_id for user {user_id}: {e}", verbose_only=True)
        return None

async def get_roblox_user_groups(user_id):
    try:
        groups_data = await fetch_with_aiohttp(f'https://groups.roblox.com/v2/users/{user_id}/groups/roles')
        if groups_data and 'data' in groups_data:
            return groups_data['data']
        return []
    except Exception as e:
        log_error(f"Error in get_roblox_user_groups for {user_id}: {e}", verbose_only=True)
        return []

async def get_roblox_user_friends_count(user_id):
    try:
        friends_data = await fetch_with_aiohttp(f'https://friends.roblox.com/v1/users/{user_id}/friends/count')
        if friends_data and 'count' in friends_data:
            return friends_data['count']
        return 0
    except Exception as e:
        print(f"Error in get_roblox_user_friends_count: {e}")
        return 0

async def get_roblox_user_followers_count(user_id):
    try:
        followers_data = await fetch_with_aiohttp(f'https://friends.roblox.com/v1/users/{user_id}/followers/count')
        if followers_data and 'count' in followers_data:
            return followers_data['count']
        return 0
    except Exception as e:
        print(f"Error in get_roblox_user_followers_count: {e}")
        return 0

async def get_roblox_user_premium_status(user_id):
    try:
        premium_data = await fetch_with_aiohttp(f'https://premiumfeatures.roblox.com/v1/users/{user_id}/validate-membership')
        if premium_data and 'isPremium' in premium_data:
            return premium_data['isPremium']
        return False
    except Exception as e:
        print(f"Error in get_roblox_user_premium_status: {e}")
        return False

async def get_roblox_user_past_names(user_id):
    try:
        names_data = await fetch_with_aiohttp(f'https://users.roblox.com/v1/users/{user_id}/username-history?limit=10&sortOrder=Desc')
        if names_data and 'data' in names_data:
            return [entry['name'] for entry in names_data['data']]
        return []
    except Exception as e:
        print(f"Error in get_roblox_user_past_names: {e}")
        return []

async def get_roblox_group_info(group_id):
    try:
        group_data = await fetch_with_aiohttp(f'https://groups.roblox.com/v1/groups/{group_id}')
        return group_data
    except Exception as e:
        print(f"Error in get_roblox_group_info: {e}")
        return None

async def get_roblox_user_from_input(input_value):
    user = await get_roblox_user_by_username(input_value)
    if user:
        return user
    
    try:
        user_id = int(input_value)
        user = await get_roblox_user_by_id(user_id)
        if user:
            return {"Id": user_id, "Username": user.get("name")}
    except ValueError:
        pass
    
    if "roblox.com/users/" in input_value:
        try:
            user_id = int(input_value.split("users/")[1].split("/")[0])
            user = await get_roblox_user_by_id(user_id)
            if user:
                return {"Id": user_id, "Username": user.get("name")}
        except (ValueError, IndexError):
            pass
    
    return None

async def verify_roblox_code(username, code):
    user = await get_roblox_user_by_username(username)
    if not user:
        return False
    
    user_id = user.get('Id')
    
    try:
        user_data = await get_roblox_user_by_id(user_id)
        if user_data and 'description' in user_data:
            description = user_data['description']
            return code in description
        return False
    except Exception as e:
        print(f"Error in verify_roblox_code: {e}")
        return False

async def get_user_creation_date(user_id):
    user = await get_roblox_user_by_id(user_id)
    if user and 'created' in user:
        return user['created']
    return None

async def check_roblox_ban_status(user_id):
    try:
        user_data = await get_roblox_user_by_id(user_id)
        if user_data and 'isBanned' in user_data:
            return user_data['isBanned']
        return False
    except Exception as e:
        print(f"Error in check_roblox_ban_status: {e}")
        return False

async def check_roblox_community_ban_status(user_id):
    try:
        user_data = await get_roblox_user_by_id(user_id)
        if user_data and 'isBanned' in user_data:
            return user_data.get('isBanned', False)
        return False
    except Exception as e:
        print(f"Error in check_roblox_community_ban_status: {e}")
        return False

async def get_roblox_user_primary_group(user_id):
    try:
        user_data = await get_roblox_user_by_id(user_id)
        if user_data and 'primaryGroup' in user_data:
            return user_data.get('primaryGroup', {}).get('id')
        return None
    except Exception as e:
        print(f"Error in get_roblox_user_primary_group: {e}")
        return None

async def check_roblox_user_has_asset(user_id, asset_id):
    try:
        asset_data = await fetch_with_aiohttp(f'https://inventory.roblox.com/v1/users/{user_id}/items/Asset/{asset_id}')
        if asset_data and 'data' in asset_data:
            return len(asset_data['data']) > 0
        return False
    except Exception as e:
        print(f"Error in check_roblox_user_has_asset: {e}")
        return False

async def check_roblox_user_has_gamepass(user_id, gamepass_id):
    try:
        gamepass_data = await fetch_with_aiohttp(f'https://inventory.roblox.com/v1/users/{user_id}/items/GamePass/{gamepass_id}')
        if gamepass_data and 'data' in gamepass_data:
            return len(gamepass_data['data']) > 0
        return False
    except Exception as e:
        print(f"Error in check_roblox_user_has_gamepass: {e}")
        return False

async def check_roblox_user_has_badge(user_id, badge_id):
    try:
        badge_data = await fetch_with_aiohttp(f'https://badges.roblox.com/v1/users/{user_id}/badges/{badge_id}')
        if badge_data and 'id' in badge_data:
            return True
        return False
    except Exception as e:
        print(f"Error in check_roblox_user_has_badge: {e}")
        return False

async def check_roblox_user_is_friend(user_id, friend_id):
    try:
        friend_data = await fetch_with_aiohttp(f'https://friends.roblox.com/v1/users/{user_id}/friends')
        if friend_data and 'data' in friend_data:
            for friend in friend_data['data']:
                if str(friend.get('id')) == str(friend_id):
                    return True
        return False
    except Exception as e:
        print(f"Error in check_roblox_user_is_friend: {e}")
        return False

async def check_roblox_group_relations(group_id, other_group_id, relation_type):
    try:
        relations_data = await fetch_with_aiohttp(f'https://groups.roblox.com/v1/groups/{group_id}/relationships/{relation_type}')
        if relations_data and 'relatedGroups' in relations_data:
            for group in relations_data['relatedGroups']:
                if str(group.get('id')) == str(other_group_id):
                    return True
        return False
    except Exception as e:
        print(f"Error in check_roblox_group_relations: {e}")
        return False

async def get_group_by_prefix(prefix, ctx):
    """Находит группу по первым 3 буквам названия среди предустановленных групп"""
    for group_id, group_data in PREDEFINED_GROUPS.items():
        group_name = group_data.get("name", "").lower()
        if group_name.startswith(prefix.lower()):
            return {"id": int(group_id), "name": group_data["name"]}
    return None

async def get_group_roles(group_id):
    """Получает список ролей в группе"""
    try:
        roles_data = await fetch_with_aiohttp(f'https://groups.roblox.com/v1/groups/{group_id}/roles')
        if roles_data and 'roles' in roles_data:
            return roles_data['roles']
        return []
    except Exception as e:
        print(f"Error getting group roles: {e}")
        return []

async def get_user_rank_in_group(user_id, group_id):
    """Получает ранг пользователя в группе"""
    try:
        user_groups = await get_roblox_user_groups(user_id)
        for group in user_groups:
            if group['group']['id'] == group_id:
                return group['role']['rank']
        return 0
    except Exception as e:
        print(f"Error getting user rank: {e}")
        return 0

async def roblox_group_request(method, url, data=None):
    """Выполняет запрос к Roblox API с аутентификацией и диагностикой"""
    try:
        session = await get_session()
        
        headers = {
            'Cookie': f'.ROBLOSECURITY={ROBLOSECURITY}',
            'Content-Type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        # Получаем X-CSRF-TOKEN
        try:
            async with session.post('https://auth.roblox.com/v2/logout', headers=headers) as response:
                if 'x-csrf-token' in response.headers:
                    headers['X-CSRF-TOKEN'] = response.headers['x-csrf-token']
                    print(f"CSRF токен получен: {headers['X-CSRF-TOKEN'][:20]}...")
                else:
                    print("CSRF токен не получен")
        except Exception as e:
            print(f"Ошибка получения CSRF токена: {e}")
        
        print(f"Выполняем {method} запрос к {url}")
        if data:
            print(f"Данные: {data}")
        
        if method.upper() == 'POST':
            async with session.post(url, headers=headers, json=data, timeout=30) as response:
                response_text = await response.text()
                print(f"Статус ответа: {response.status}")
                print(f"Текст ответа: {response_text[:500]}...")
                
                if response.status == 200:
                    try:
                        return await response.json() if response_text else True
                    except:
                        return True
                elif response.status == 400:
                    try:
                        error_data = await response.json()
                        if error_data.get('errors') and error_data['errors'][0].get('code') == 3:
                            log_error("Ошибка 400: Пользователь не существует или не находится в группе.", verbose_only=True)
                        else:
                            log_error(f"Ошибка 400: {error_data}", verbose_only=True)
                    except:
                        log_error("Ошибка 400: Неверный запрос.", verbose_only=True)
                    return {"error": "bad_request", "status": 400}
                elif response.status == 401:
                    print("Ошибка 401: Неавторизован. Проверьте ROBLOSECURITY токен.")
                    return None
                elif response.status == 403:
                    print("Ошибка 403: Недостаточно прав или неверный CSRF токен.")
                    return None
                else:
                    print(f"Неожиданный статус: {response.status}")
                    return None
                    
        elif method.upper() == 'PATCH':
            async with session.patch(url, headers=headers, json=data, timeout=30) as response:
                response_text = await response.text()
                print(f"Статус ответа: {response.status}")
                print(f"Текст ответа: {response_text[:500]}...")
                
                if response.status == 200:
                    try:
                        return await response.json() if response_text else True
                    except:
                        return True
                elif response.status == 400:
                    try:
                        error_data = await response.json()
                        if error_data.get('errors') and error_data['errors'][0].get('code') == 3:
                            log_error("Ошибка 400: Пользователь не существует или не находится в группе.", verbose_only=True)
                        else:
                            log_error(f"Ошибка 400: {error_data}", verbose_only=True)
                    except:
                        log_error("Ошибка 400: Неверный запрос.", verbose_only=True)
                    return {"error": "bad_request", "status": 400}
                elif response.status == 401:
                    print("Ошибка 401: Неавторизован. Проверьте ROBLOSECURITY токен.")
                    return None
                elif response.status == 403:
                    print("Ошибка 403: Недостаточно прав.")
                    return None
                else:
                    print(f"Неожиданный статус: {response.status}")
                    return None
                    
        elif method.upper() == 'DELETE':
            async with session.delete(url, headers=headers, timeout=30) as response:
                response_text = await response.text()
                print(f"Статус ответа: {response.status}")
                print(f"Текст ответа: {response_text[:500]}...")
                
                if response.status == 200:
                    return True
                elif response.status == 400:
                    try:
                        error_data = await response.json()
                        if error_data.get('errors') and error_data['errors'][0].get('code') == 3:
                            log_error("Ошибка 400: Пользователь не существует или не находится в группе.", verbose_only=True)
                        else:
                            log_error(f"Ошибка 400: {error_data}", verbose_only=True)
                    except:
                        log_error("Ошибка 400: Неверный запрос.", verbose_only=True)
                    return {"error": "bad_request", "status": 400}
                elif response.status == 401:
                    print("Ошибка 401: Неавторизован. Проверьте ROBLOSECURITY токен.")
                    return None
                elif response.status == 403:
                    print("Ошибка 403: Недостаточно прав.")
                    return None
                else:
                    print(f"Неожиданный статус: {response.status}")
                    return None
                    
    except Exception as e:
        print(f"Исключение в roblox_group_request: {e}")
        return None

async def accept_join_request(group_id, user_id):
    """Принимает заявку на вступление в группу"""
    url = f'https://groups.roblox.com/v1/groups/{group_id}/join-requests/users/{user_id}'
    result = await roblox_group_request('POST', url)
    
    # Если результат не None или это пустой объект, считаем успехом
    return result is not None

async def change_user_rank(group_id, user_id, role_id):
    """Изменяет ранг пользователя в группе с проверкой текущего ранга"""
    try:
        # Сначала получаем текущий ранг пользователя
        current_groups = await get_roblox_user_groups(user_id)
        current_role_id = None
        
        for group in current_groups:
            if group['group']['id'] == group_id:
                current_role_id = group['role']['id']
                break
        
        # Проверяем, не пытаемся ли мы назначить тот же ранг
        if current_role_id == role_id:
            print(f"User {user_id} already has role {role_id} in group {group_id}")
            return {"error": "same_role", "message": "Пользователь уже имеет этот ранг"}
        
        url = f'https://groups.roblox.com/v1/groups/{group_id}/users/{user_id}'
        data = {'roleId': role_id}
        result = await roblox_group_request('PATCH', url, data)
        
        # Возвращаем результат как есть
        return result
        
    except Exception as e:
        print(f"Error in change_user_rank: {e}")
        return {"error": "exception", "message": str(e)}

async def kick_user_from_group(group_id, user_id):
    """Исключает пользователя из группы"""
    url = f'https://groups.roblox.com/v1/groups/{group_id}/users/{user_id}'
    return await roblox_group_request('DELETE', url)

async def get_join_requests(group_id):
    """Получает список заявок на вступление в группу"""
    try:
        session = await get_session()
        headers = {
            'Cookie': f'.ROBLOSECURITY={ROBLOSECURITY}',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        url = f'https://groups.roblox.com/v1/groups/{group_id}/join-requests'
        async with session.get(url, headers=headers, timeout=30) as response:
            if response.status == 200:
                data = await response.json()
                return data.get('data', [])
            return []
    except Exception as e:
        print(f"Error getting join requests: {e}")
        return []

def generate_verification_code(length=8):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

def format_timestamp(timestamp_str):
    try:
        timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        return timestamp.strftime('%d %B %Y г.')
    except:
        return "Неизвестно"

def calculate_account_age_days(timestamp_str):
    try:
        timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        delta = datetime.now(timestamp.tzinfo) - timestamp
        return delta.days
    except:
        return 0

def datetime_to_timestamp(timestamp_str):
    try:
        timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        return int(timestamp.timestamp())
    except:
        return None
    
async def get_gamepass_ownership(user_id, gamepass_id):
    """Проверяет, владеет ли пользователь геймпассом"""
    try:
        ownership_data = await fetch_with_aiohttp(f'https://inventory.roblox.com/v1/users/{user_id}/items/GamePass/{gamepass_id}')
        if ownership_data and 'data' in ownership_data:
            return len(ownership_data['data']) > 0
        return False
    except Exception as e:
        print(f"Error checking gamepass ownership: {e}")
        return False

async def get_gamepass_info(gamepass_id):
    """Получает информацию о геймпассе"""
    try:
        gamepass_data = await fetch_with_aiohttp(f'https://economy.roblox.com/v1/game-pass/{gamepass_id}/game-pass-product-info')
        if gamepass_data:
            return {
                "name": gamepass_data.get('Name', f'Геймпасс {gamepass_id}'),
                "price": gamepass_data.get('PriceInRobux', 0)
            }
        return None
    except Exception as e:
        print(f"Error getting gamepass info: {e}")
        return None

async def check_inventory_privacy(user_id):
    """Проверяет доступность инвентаря пользователя"""
    try:
        privacy_data = await fetch_with_aiohttp(f'https://accountinformation.roblox.com/v1/users/{user_id}/inventory-privacy')
        if privacy_data and 'inventoryPrivacy' in privacy_data:
            return privacy_data['inventoryPrivacy'] != "NoOne"
        return True
    except Exception as e:
        print(f"Error checking inventory privacy: {e}")
        return True

async def get_user_punishment_status(user_id, guild=None):
    """Получает текущий статус наказания пользователя"""
    status_info = "-"
    
    if not guild:
        return status_info
    
    try:
        member = guild.get_member(user_id)
        
        if member:
            # Проверяем мут (тайм-аут)
            if member.timed_out_until:
                # Проверяем, что тайм-аут еще активен
                if member.timed_out_until > discord.utils.utcnow():
                    mute_until_timestamp = int(member.timed_out_until.timestamp())
                    status_info = f"В муте до <t:{mute_until_timestamp}:F>"
                    return status_info
        
        # Проверяем бан
        try:
            banned_users = [entry async for entry in guild.bans()]
            for ban_entry in banned_users:
                if ban_entry.user.id == user_id:
                    ban_reason = ban_entry.reason or "Не указана"
                    status_info = f"Забанен модератором по причине `{ban_reason}`)"
                    return status_info
        except discord.Forbidden:
            # Если нет прав на просмотр банов, просто пропускаем
            pass
        except Exception as e:
            print(f"Error checking bans: {e}")
    
    except Exception as e:
        print(f"Error in get_user_punishment_status: {e}")
    
    return status_info

@bot.command(name='gamepasses')
async def gamepasses(ctx, *, user_input=None):
    """Показывает информацию о геймпассах Legacy RP для пользователя"""
    
    target_discord_id = None
    roblox_user = None
    
    # Определяем целевого пользователя
    if not user_input:
        verified_users = load_data(VERIFIED_USERS_FILE)
        if str(ctx.author.id) not in verified_users:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Вы не верифицированы. Используйте `;verify` для верификации.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | gamepasses")
            await ctx.reply(embed=embed)
            return
        
        target_discord_id = ctx.author.id
        user_data = verified_users[str(ctx.author.id)]
        roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
    else:
        # Поиск пользователя по различным критериям
        verified_users = load_data(VERIFIED_USERS_FILE)
        
        try:
            # Проверка на упоминание Discord пользователя
            if user_input.startswith('<@') and user_input.endswith('>'):
                discord_id = int(user_input[2:-1].replace('!', ''))
                if str(discord_id) in verified_users:
                    target_discord_id = discord_id
                    user_data = verified_users[str(discord_id)]
                    roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
            # Проверка на Discord ID
            elif user_input.isdigit():
                discord_id = int(user_input)
                member = ctx.guild.get_member(discord_id) if ctx.guild else None
                if member and str(discord_id) in verified_users:
                    target_discord_id = discord_id
                    user_data = verified_users[str(discord_id)]
                    roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
                else:
                    # Возможно это Roblox ID
                    roblox_data = await get_roblox_user_by_id(int(user_input))
                    if roblox_data:
                        roblox_user = {"id": int(user_input), "name": roblox_data.get("name")}
                        # Ищем соответствующий Discord аккаунт
                        for discord_id, data in verified_users.items():
                            if data.get("roblox_id") == int(user_input):
                                target_discord_id = int(discord_id)
                                break
            else:
                # Поиск по Roblox имени пользователя
                roblox_data = await get_roblox_user_by_username(user_input)
                if roblox_data:
                    roblox_user = {"id": roblox_data.get("Id"), "name": roblox_data.get("Username")}
                    # Ищем соответствующий Discord аккаунт
                    for discord_id, data in verified_users.items():
                        if data.get("roblox_username", "").lower() == user_input.lower():
                            target_discord_id = int(discord_id)
                            break
                else:
                    # Поиск по Discord имени
                    member = discord.utils.get(ctx.guild.members, name=user_input) if ctx.guild else None
                    if member and str(member.id) in verified_users:
                        target_discord_id = member.id
                        user_data = verified_users[str(member.id)]
                        roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
        except Exception as e:
            print(f"Error in gamepasses command: {e}")
    
    if not roblox_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден или не верифицирован.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | gamepasses")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем сообщение о загрузке
    loading_embed = discord.Embed(
        title="🎮 Поиск игровых пропусков",
        description=f"Загрузка данных для **{roblox_user['name']}**...\nЭто может занять некоторое время.",
        color=0x3498db
    )
    loading_embed.set_footer(text="ИВК Бот | gamepasses")
    message_response = await ctx.reply(embed=loading_embed)
    
    try:
        roblox_id = roblox_user["id"]
        roblox_username = roblox_user["name"]
        
        # Проверяем доступность профиля и инвентаря
        user_details = await get_roblox_user_by_id(roblox_id)
        if not user_details:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Не удалось получить информацию о пользователе.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | gamepasses")
            await message_response.edit(embed=embed)
            return
        
        is_banned = user_details.get('isBanned', False)
        inventory_accessible = not is_banned and await check_inventory_privacy(roblox_id)
        
        # Получаем информацию о геймпассах
        gamepass_data = []
        for gamepass_id, default_info in LEGACY_RP_GAMEPASSES.items():
            # Получаем актуальную информацию о геймпассе
            gamepass_info = await get_gamepass_info(gamepass_id)
            if not gamepass_info:
                gamepass_info = default_info
            
            # Проверяем владение геймпассом, если профиль доступен
            is_owned = False
            if inventory_accessible:
                is_owned = await get_gamepass_ownership(roblox_id, gamepass_id)
            
            gamepass_data.append({
                'id': gamepass_id,
                'name': gamepass_info['name'],
                'price': gamepass_info['price'],
                'is_owned': is_owned
            })
        
        # Получаем аватар пользователя
        avatar_url = await get_roblox_user_headshot(roblox_id, "150x150")
        
        # Настройка пагинации
        items_per_page = 8
        total_pages = (len(gamepass_data) + items_per_page - 1) // items_per_page
        current_page = 1
        
        def create_embed(page):
            start_idx = (page - 1) * items_per_page
            end_idx = min(start_idx + items_per_page, len(gamepass_data))
            
            embed = discord.Embed(
                title="🎮 Legacy RP - Игровые пропуски",
                description=f"Информация о геймпассах пользователя **[{roblox_username}](https://www.roblox.com/users/{roblox_id}/profile)**",
                color=0x3498db
            )
            
            if avatar_url:
                embed.set_thumbnail(url=avatar_url)
            
            # Добавляем информацию о Discord пользователе
            if target_discord_id:
                member = ctx.guild.get_member(target_discord_id) if ctx.guild else None
                if member:
                    embed.add_field(name="Discord", value=f"{member.mention} ({member.name})", inline=False)
            
            # Предупреждение о закрытом профиле
            if not inventory_accessible:
                status = "заблокирован" if is_banned else "закрыт (настройки приватности)"
                embed.add_field(
                    name="⚠️ Внимание",
                    value=f"Профиль пользователя **{status}**. Невозможно определить владение геймпассами.",
                    inline=False
                )
            
            # Статистика
            if inventory_accessible:
                total_owned = len([gp for gp in gamepass_data if gp['is_owned']])
                total_passes = len(gamepass_data)
                percentage = (total_owned / total_passes * 100) if total_passes > 0 else 0
                
                embed.add_field(
                    name="📊 Статистика",
                    value=f"**Приобретено:** {total_owned}/{total_passes} ({percentage:.1f}%)",
                    inline=False
                )
            
            # Добавляем геймпассы
            for i in range(start_idx, end_idx):
                gamepass = gamepass_data[i]
                price_text = f"{gamepass['price']:,} R$" if gamepass['price'] > 0 else "Бесплатно"
                
                ownership_status = "❓ Неизвестно" if not inventory_accessible else ("✅ Есть" if gamepass['is_owned'] else "❌ Нет")
                
                embed.add_field(
                    name=f"{gamepass['name']}",
                    value=f"**Цена:** {price_text}\n**Владение:** {ownership_status}\n**ID:** {gamepass['id']}",
                    inline=True
                )
            
            # Выравнивание полей
            fields_on_page = end_idx - start_idx
            if fields_on_page % 3 == 1:
                embed.add_field(name="\u200b", value="\u200b", inline=True)
                embed.add_field(name="\u200b", value="\u200b", inline=True)
            elif fields_on_page % 3 == 2:
                embed.add_field(name="\u200b", value="\u200b", inline=True)
            
            embed.set_footer(text=f"Страница {page}/{total_pages} • ID: {roblox_id} • ИВК Бот")
            
            return embed
        
        def create_view(page):
            """Создает view с обновленными кнопками"""
            view = discord.ui.View(timeout=300)
            
            previous_button = discord.ui.Button(
                label="◀️ Назад", 
                style=discord.ButtonStyle.secondary, 
                disabled=(page == 1)
            )
            next_button = discord.ui.Button(
                label="Вперед ▶️", 
                style=discord.ButtonStyle.secondary, 
                disabled=(page == total_pages)
            )
            
            async def previous_callback(interaction):
                nonlocal current_page
                if interaction.user.id != ctx.author.id:
                    await interaction.response.send_message("Вы не можете использовать эти кнопки.", ephemeral=True)
                    return
                
                current_page = max(1, current_page - 1)
                new_view = create_view(current_page)
                await interaction.response.edit_message(embed=create_embed(current_page), view=new_view)
            
            async def next_callback(interaction):
                nonlocal current_page
                if interaction.user.id != ctx.author.id:
                    await interaction.response.send_message("Вы не можете использовать эти кнопки.", ephemeral=True)
                    return
                
                current_page = min(total_pages, current_page + 1)
                new_view = create_view(current_page)
                await interaction.response.edit_message(embed=create_embed(current_page), view=new_view)
            
            previous_button.callback = previous_callback
            next_button.callback = next_callback
            
            view.add_item(previous_button)
            view.add_item(next_button)
            
            return view
        
        embed = create_embed(current_page)
        
        # Добавляем кнопки пагинации, если больше одной страницы
        if total_pages > 1:
            view = create_view(current_page)
            await message_response.edit(embed=embed, view=view)
        else:
            await message_response.edit(embed=embed)
            
    except Exception as e:
        error_embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Произошла ошибка при получении информации о геймпассах: {str(e)}",
            color=0xe74c3c
        )
        error_embed.set_footer(text="ИВК Бот | gamepasses")
        await message_response.edit(embed=error_embed)
        print(f"Error in gamepasses command: {e}")
    
@bot.event
async def on_message(message):
    # Проверяем, что сообщение не от бота
    if message.author.bot:
        return
    
    # Проверяем, что сообщение в нужном канале и на нужном сервере
    if (message.guild and 
        message.guild.name == "[БРП] Министерство Внутренних Дел" and 
        message.channel.id == 1370750305783906325):
        
        # Проверяем формат сообщения
        content = message.content.strip()
        lines = content.split('\n')
        
        if len(lines) >= 3:
            nickname_line = lines[0].strip()
            type_line = lines[1].strip()
            ping_line = lines[2].strip()
            
            # Проверяем, что это сообщение о принятии в группу МВД
            if (nickname_line.startswith("Никнейм:") and 
                "Принятие в Группу МВД" in type_line and
                "<@&1370672426446356501>" in ping_line):  # Изменено на пинг роли
                
                # Извлекаем никнейм
                roblox_nickname = nickname_line.replace("Никнейм:", "").strip()
                
                if roblox_nickname:
                    # Ищем пользователя среди верифицированных
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    target_discord_id = None
                    
                    for discord_id, user_data in verified_users.items():
                        if user_data.get("roblox_username", "").lower() == roblox_nickname.lower():
                            target_discord_id = int(discord_id)
                            break
                    
                    if target_discord_id:
                        # Получаем участника сервера
                        member = message.guild.get_member(target_discord_id)
                        
                        if member:
                            # ID ролей для выдачи
                            role_ids = [1378643020517478420, 1370490465995984909]
                            roles_to_add = []
                            
                            for role_id in role_ids:
                                role = message.guild.get_role(role_id)
                                if role and role not in member.roles:
                                    roles_to_add.append(role)
                            
                            if roles_to_add:
                                try:
                                    await member.add_roles(*roles_to_add)
                                    print(f"Роли выданы пользователю {member.name} ({roblox_nickname})")
                                except Exception as e:
                                    print(f"Ошибка при выдаче ролей: {e}")
                            else:
                                print(f"Пользователь {member.name} уже имеет все роли")
                        else:
                            print(f"Участник с ID {target_discord_id} не найден на сервере")
                    else:
                        print(f"Пользователь с никнеймом {roblox_nickname} не найден среди верифицированных")
    
    # Обрабатываем команды
    await bot.process_commands(message)

@bot.event
async def on_ready():
    print(f'Бот {bot.user.name} готов к работе!')
    await bot.change_presence(activity=discord.Game(name="ИВК Бот"))
    # Запускаем проверку напоминаний
    bot.loop.create_task(check_reminders())
    # Синхронизируем слеш-команды
    try:
        synced = await bot.tree.sync()
        print(f"Синхронизировано {len(synced)} слеш-команд")
    except Exception as e:
        print(f"Ошибка синхронизации команд: {e}")

@bot.event
async def on_close():
    global session
    if session and not session.closed:
        await session.close()

@bot.event
async def on_error(event, *args, **kwargs):
    """Глобальный обработчик ошибок для Discord событий"""
    import traceback
    log_error(f"Ошибка в событии {event}:")
    traceback.print_exc()

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    """Обработчик ошибок для slash команд"""
    if isinstance(error, app_commands.CommandInvokeError):
        original_error = error.original
        
        if isinstance(original_error, discord.DiscordServerError):
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(
                        "❌ Произошла временная ошибка Discord. Попробуйте еще раз через несколько секунд.", 
                        ephemeral=True
                    )
                else:
                    await interaction.followup.send(
                        "❌ Произошла временная ошибка Discord. Попробуйте еще раз через несколько секунд.", 
                        ephemeral=True
                    )
            except:
                pass
            log_error(f"Discord server error in command {interaction.command.name if interaction.command else 'unknown'}: {original_error}")
        
        elif isinstance(original_error, discord.HTTPException):
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(
                        "❌ Ошибка при отправке сообщения. Попробуйте еще раз.", 
                        ephemeral=True
                    )
                else:
                    await interaction.followup.send(
                        "❌ Ошибка при отправке сообщения. Попробуйте еще раз.", 
                        ephemeral=True
                    )
            except:
                pass
            log_error(f"Discord HTTP error in command {interaction.command.name if interaction.command else 'unknown'}: {original_error}")
        
        else:
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(
                        "❌ Произошла неожиданная ошибка. Попробуйте еще раз.", 
                        ephemeral=True
                    )
                else:
                    await interaction.followup.send(
                        "❌ Произошла неожиданная ошибка. Попробуйте еще раз.", 
                        ephemeral=True
                    )
            except:
                pass
            log_error(f"Unexpected error in command {interaction.command.name if interaction.command else 'unknown'}: {original_error}")
            import traceback
            traceback.print_exc()
    else:
        log_error(f"App command error: {error}")

# Удалите дублирующееся определение команды remindme
# Оставьте только одно определение команды

class EventLogModal(discord.ui.Modal, title='Лог Ивента'):
    def __init__(self, event_type: str):
        super().__init__()
        self.event_type = event_type
        
        # Если кастомный ивент, добавляем поле для времени
        if event_type == "Кастомный Ивент":
            self.minutes = discord.ui.TextInput(
                label='Количество Минут',
                placeholder='Введите время ивента в минутах',
                required=True,
                max_length=10
            )
            self.add_item(self.minutes)
        
        # Поле для участников
        self.attendees = discord.ui.TextInput(
            label='Участники',
            placeholder='Число участников на Ивенте',
            required=True,
            max_length=10
        )
        self.add_item(self.attendees)

    async def on_submit(self, interaction: discord.Interaction):
        # Проверяем права доступа
        required_role_id = 1334958035684294686
        if not any(role.id == required_role_id for role in interaction.user.roles):
            await interaction.response.send_message("❌ У вас нет прав для использования этой команды!", ephemeral=True)
            return

        try:
            attendees_count = int(self.attendees.value)
            if attendees_count <= 0:
                await interaction.response.send_message("❌ Количество участников должно быть положительным числом!", ephemeral=True)
                return
        except ValueError:
            await interaction.response.send_message("❌ Количество участников должно быть числом!", ephemeral=True)
            return

        # Проверяем минуты для кастомного ивента
        minutes = 0
        if self.event_type == "Кастомный Ивент":
            try:
                minutes = int(self.minutes.value)
                if minutes <= 0:
                    await interaction.response.send_message("❌ Количество минут должно быть положительным числом!", ephemeral=True)
                    return
            except ValueError:
                await interaction.response.send_message("❌ Количество минут должно быть числом!", ephemeral=True)
                return

        # Запрашиваем скриншот
        await interaction.response.send_message("Теперь прикрепите скриншот ивента:", ephemeral=True)
        
        # Ждем сообщение со скриншотом
        def check(message):
            return (message.author.id == interaction.user.id and 
                   message.channel.id == interaction.channel.id and 
                   len(message.attachments) > 0)
        
        try:
            screenshot_message = await interaction.client.wait_for('message', check=check, timeout=60.0)
            screenshot = screenshot_message.attachments[0]
            
            # Проверяем, что это изображение
            if not any(screenshot.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
                await screenshot_message.reply("❌ Пожалуйста, прикрепите изображение!")
                return
            
            # Удаляем сообщение пользователя со скриншотом
            try:
                await screenshot_message.delete()
            except:
                pass
            
            # Рассчитываем ОФПоинты
            points_to_add = 0
            if self.event_type == "Игра в Кальмара":
                points_to_add = 1
            elif self.event_type == "Красный свет, зелёный свет":
                points_to_add = 1
            elif self.event_type == "Кастомный Ивент":
                points_to_add = max(1, minutes // 15)  # 1 поинт за каждые 15 минут
            elif self.event_type == "Отбор на Рабочих":
                points_to_add = 3
            elif self.event_type == "Отбор на Солдат":
                points_to_add = 2
            
            # Добавляем ОФПоинты пользователю
            verified_users = load_data(VERIFIED_USERS_FILE)
            if str(interaction.user.id) in verified_users:
                user_data = verified_users[str(interaction.user.id)]
                roblox_id = str(user_data["roblox_id"])
                
                ofpoints_data = load_data(OFPOINTS_FILE)
                current_points = ofpoints_data.get(roblox_id, 0)
                ofpoints_data[roblox_id] = current_points + points_to_add
                save_data(OFPOINTS_FILE, ofpoints_data)

            verified_users = load_data(VERIFIED_USERS_FILE)
            roblox_username = "Неизвестный пользователь"
            if str(interaction.user.id) in verified_users:
                roblox_username = verified_users[str(interaction.user.id)]["roblox_username"]
            
            # Создаем embed
            embed = discord.Embed(
                title=f"Логнут ивент {roblox_username}'а!",
                color=0xFFFFFF  # Белый цвет
            )
            
            embed.add_field(name="Тип Ивента", value=self.event_type, inline=False)
            embed.add_field(name="Число Участников", value=str(attendees_count), inline=False)
            
            # Добавляем информацию о минутах для кастомного ивента
            if self.event_type == "Кастомный Ивент":
                embed.add_field(name="Продолжительность", value=f"{minutes} минут", inline=False)
            
            embed.add_field(name="Получено ОФПоинтов", value=f"+{points_to_add}", inline=False)
            embed.set_image(url=screenshot.url)
            embed.set_footer(text="ИВК Бот | Logging System")
            
            # Отправляем embed в канал
            await interaction.followup.send(embed=embed)
            
        except asyncio.TimeoutError:
            await interaction.followup.send("❌ Время ожидания скриншота истекло!", ephemeral=True)

# Слеш-команда для логирования ивентов
@bot.tree.command(name="log-event", description="Оставь лог ивента с помощью этой команды!")
@app_commands.describe(
    event_type="Выберите Ивент из списка",
    attendees="Число участников на Ивенте",
    screenshot="Скриншот ивента, который вы провели",
    minutes="Введите время ивента в минутах (только для кастомного ивента)"
)
@app_commands.choices(event_type=[
    app_commands.Choice(name="Игра в Кальмара", value="Игра в Кальмара"),
    app_commands.Choice(name="Красный свет, зелёный свет", value="Красный свет, зелёный свет"),
    app_commands.Choice(name="Кастомный Ивент", value="Кастомный Ивент"),
    app_commands.Choice(name="Отбор на Рабочих", value="Отбор на Рабочих"),
    app_commands.Choice(name="Отбор на Солдат", value="Отбор на Солдат")
])
async def log_event(
    interaction: discord.Interaction, 
    event_type: app_commands.Choice[str], 
    attendees: int, 
    screenshot: discord.Attachment,
    minutes: int = None
):
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in interaction.user.roles):
        await interaction.response.send_message("❌ У вас нет прав для использования этой команды!", ephemeral=True)
        return
    
    # Проверяем количество участников
    if attendees <= 0:
        await interaction.response.send_message("❌ Количество участников должно быть положительным числом!", ephemeral=True)
        return
    
    # Проверяем минуты для кастомного ивента
    if event_type.value == "Кастомный Ивент":
        if minutes is None or minutes <= 0:
            await interaction.response.send_message("❌ Для кастомного ивента необходимо указать положительное количество минут!", ephemeral=True)
            return
    
    # Проверяем, что прикреплен скриншот-изображение
    if not any(screenshot.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
        await interaction.response.send_message("❌ Пожалуйста, прикрепите изображение (PNG, JPG, JPEG, GIF, WEBP)!", ephemeral=True)
        return
    
    # Рассчитываем ОФПоинты
    points_to_add = 0
    if event_type.value == "Игра в Кальмара":
        points_to_add = 1
    elif event_type.value == "Красный свет, зелёный свет":
        points_to_add = 1
    elif event_type.value == "Кастомный Ивент":
        points_to_add = max(1, minutes // 15)  # 1 поинт за каждые 15 минут
    elif event_type.value == "Отбор на Рабочих":
        points_to_add = 3
    elif event_type.value == "Отбор на Солдат":
        points_to_add = 2
    
    # Добавляем ОФПоинты пользователю
    verified_users = load_data(VERIFIED_USERS_FILE)
    if str(interaction.user.id) in verified_users:
        user_data = verified_users[str(interaction.user.id)]
        roblox_id = str(user_data["roblox_id"])
        
        ofpoints_data = load_data(OFPOINTS_FILE)
        current_points = ofpoints_data.get(roblox_id, 0)
        ofpoints_data[roblox_id] = current_points + points_to_add
        save_data(OFPOINTS_FILE, ofpoints_data)
    
    # Создаем embed
    embed = discord.Embed(
        title=f"Логнут ивент {interaction.user.display_name}'а!",
        color=0xFFFFFF  # Белый цвет
    )
    
    embed.add_field(name="Тип Ивента", value=event_type.value, inline=False)
    embed.add_field(name="Число Участников", value=str(attendees), inline=False)
    
    # Добавляем информацию о минутах для кастомного ивента
    if event_type.value == "Кастомный Ивент":
        embed.add_field(name="Продолжительность", value=f"{minutes} минут", inline=False)
    
    embed.set_image(url=screenshot.url)
    embed.set_footer(text="ИВК Бот | Logging System")
    
    # Отправляем embed с обработкой ошибок
    try:
        await interaction.response.send_message(embed=embed)
    except discord.DiscordServerError as e:
        log_error(f"Discord server error in log_event: {e}")
        try:
            await interaction.followup.send("❌ Произошла временная ошибка Discord. Попробуйте еще раз через несколько секунд.", ephemeral=True)
        except:
            pass  # Если и followup не работает, просто игнорируем
    except discord.HTTPException as e:
        log_error(f"Discord HTTP error in log_event: {e}")
        try:
            await interaction.followup.send("❌ Ошибка при отправке сообщения. Проверьте размер изображения и попробуйте снова.", ephemeral=True)
        except:
            pass
    except Exception as e:
        log_error(f"Unexpected error in log_event: {e}")
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message("❌ Произошла неожиданная ошибка. Попробуйте еще раз.", ephemeral=True)
            else:
                await interaction.followup.send("❌ Произошла неожиданная ошибка. Попробуйте еще раз.", ephemeral=True)
        except:
            pass

@bot.command(name='remindme')
async def remindme(ctx, time_str: str, *, message: str):
    """Создает напоминание. Формат: !remindme 1d5m Сообщение"""
    
    # Парсим время
    total_seconds = parse_time(time_str)
    
    if total_seconds is None or total_seconds <= 0:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Неверный формат времени. Используйте: w (недели), d (дни), h (часы), m (минуты), s (секунды)\nПример: `!remindme 1d30m Покормить кота`",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | remindme")
        await ctx.reply(embed=embed)
        return
    
    if total_seconds > 31536000:  # Больше года
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Максимальное время напоминания - 1 год.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | remindme")
        await ctx.reply(embed=embed)
        return
    
    if len(message) > 500:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Сообщение слишком длинное (максимум 500 символов).",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | remindme")
        await ctx.reply(embed=embed)
        return
    
    # Создаем напоминание
    current_time = time.time()
    remind_time = current_time + total_seconds
    
    reminder = {
        'user_id': ctx.author.id,
        'message': message,
        'created_time': current_time,
        'remind_time': remind_time,
        'channel_id': ctx.channel.id,
        'guild_id': ctx.guild.id if ctx.guild else None,
        'guild_name': ctx.guild.name if ctx.guild else "Личные сообщения"
    }
    
    # Сохраняем напоминание
    reminders = load_data(REMINDERS_FILE)
    reminders.append(reminder)
    save_data(REMINDERS_FILE, reminders)
    
    # Форматируем время для отображения
    remind_timestamp = int(remind_time)
    
    embed = discord.Embed(
        title="⏰ Напоминание установлено",
        description=f"Я напомню вам в личных сообщениях <t:{remind_timestamp}:R>",
        color=0x2ecc71
    )
    embed.add_field(name="Сообщение", value=message, inline=False)
    embed.add_field(name="Время напоминания", value=f"<t:{remind_timestamp}:F>", inline=False)
    embed.set_footer(text="ИВК Бот | remindme")
    
    await ctx.reply(embed=embed)

async def check_reminders():
    """Проверяет напоминания и отправляет их"""
    while True:
        try:
            reminders = load_data(REMINDERS_FILE)
            current_time = time.time()
            
            reminders_to_remove = []
            
            for i, reminder in enumerate(reminders):
                if current_time >= reminder['remind_time']:
                    user = bot.get_user(reminder['user_id'])
                    if user:
                        try:
                            guild_name = reminder.get('guild_name', "Личные сообщения")
                            
                            # Создаем embed для напоминания
                            reminder_embed = discord.Embed(
                                title=f"{guild_name}: Вам было установлено ⏰ Напоминание",
                                description=f"**Напоминание:** {reminder['message']}",
                                color=0x3498db
                            )
                            reminder_embed.set_footer(text="ИВК Бот | Reminders")
                            
                            await user.send(embed=reminder_embed)
                        except discord.Forbidden:
                            print(f"Не удалось отправить напоминание пользователю {reminder['user_id']} - заблокированы ЛС")
                        except Exception as e:
                            print(f"Ошибка при отправке напоминания: {e}")
                    
                    reminders_to_remove.append(i)
            
            # Удаляем отправленные напоминания (в обратном порядке, чтобы не сбить индексы)
            for i in reversed(reminders_to_remove):
                reminders.pop(i)
            
            if reminders_to_remove:
                save_data(REMINDERS_FILE, reminders)
            
        except Exception as e:
            print(f"Ошибка в check_reminders: {e}")
        
        await asyncio.sleep(10)  # Проверяем каждые 10 секунд

@bot.command(name='reminders')
async def reminders_list(ctx):
    """Показывает список напоминаний пользователя"""
    
    reminders = load_data(REMINDERS_FILE)
    user_reminders = [r for r in reminders if r['user_id'] == ctx.author.id]
    
    if not user_reminders:
        embed = discord.Embed(
            title="⏰ Ваши напоминания",
            description="У вас нет активных напоминаний.",
            color=0x95a5a6
        )
        embed.set_footer(text="ИВК Бот | reminders")
        await ctx.reply(embed=embed)
        return
    
    # Сортируем по времени напоминания
    user_reminders.sort(key=lambda x: x['remind_time'])
    
    embed = discord.Embed(
        title=f"⏰ Ваши напоминания ({len(user_reminders)})",
        color=0x3498db
    )
    
    for i, reminder in enumerate(user_reminders[:10], 1):  # Показываем только первые 10
        remind_timestamp = int(reminder['remind_time'])
        guild_name = reminder.get('guild_name', "Личные сообщения")
        
        # Обрезаем длинные сообщения
        message = reminder['message']
        if len(message) > 100:
            message = message[:97] + "..."
        
        embed.add_field(
            name=f"{i}. {guild_name}",
            value=f"**Время:** <t:{remind_timestamp}:F>\n**Сообщение:** {message}",
            inline=False
        )
    
    if len(user_reminders) > 10:
        embed.add_field(
            name="ℹ️ Информация",
            value=f"Показаны первые 10 из {len(user_reminders)} напоминаний.",
            inline=False
        )
    
    embed.set_footer(text="ИВК Бот | reminders")
    await ctx.reply(embed=embed)

@bot.command(name='opoints')
async def opoints(ctx, action=None, *, user_input=None):
    """Показывает или управляет ОФПоинтами пользователей"""
    
    # Если нет действия, показываем поинты
    if not action or action.lower() not in ['add', 'remove', 'reset']:
        # ... existing code for showing points stays the same ...
        # Показываем поинты пользователя
        target_discord_id = None
        roblox_user = None
        
        # Определяем целевого пользователя
        if not action:  # Никто не указан, показываем свои поинты
            verified_users = load_data(VERIFIED_USERS_FILE)
            if str(ctx.author.id) not in verified_users:
                embed = discord.Embed(
                    title="❌ Ошибка",
                    description="Вы не верифицированы. Используйте `;verify` для верификации.",
                    color=0xe74c3c
                )
                embed.set_footer(text="ИВК Бот | opoints")
                await ctx.reply(embed=embed)
                return
            
            target_discord_id = ctx.author.id
            user_data = verified_users[str(ctx.author.id)]
            roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
        else:
            # Ищем пользователя
            user_input = action  # action содержит имя пользователя
            verified_users = load_data(VERIFIED_USERS_FILE)
            
            try:
                # Проверка на упоминание Discord пользователя
                if user_input.startswith('<@') and user_input.endswith('>'):
                    discord_id = int(user_input[2:-1].replace('!', ''))
                    if str(discord_id) in verified_users:
                        target_discord_id = discord_id
                        user_data = verified_users[str(discord_id)]
                        roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
                # Проверка на Discord ID
                elif user_input.isdigit():
                    discord_id = int(user_input)
                    member = ctx.guild.get_member(discord_id) if ctx.guild else None
                    if member and str(discord_id) in verified_users:
                        target_discord_id = discord_id
                        user_data = verified_users[str(discord_id)]
                        roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
                    else:
                        # Возможно это Roblox ID
                        roblox_data = await get_roblox_user_by_id(int(user_input))
                        if roblox_data:
                            roblox_user = {"id": int(user_input), "name": roblox_data.get("name")}
                            # Ищем соответствующий Discord аккаунт
                            for discord_id, data in verified_users.items():
                                if data.get("roblox_id") == int(user_input):
                                    target_discord_id = int(discord_id)
                                    break
                else:
                    # Поиск по Roblox имени пользователя
                    roblox_data = await get_roblox_user_by_username(user_input)
                    if roblox_data:
                        roblox_user = {"id": roblox_data.get("Id"), "name": roblox_data.get("Username")}
                        # Ищем соответствующий Discord аккаунт
                        for discord_id, data in verified_users.items():
                            if data.get("roblox_username", "").lower() == user_input.lower():
                                target_discord_id = int(discord_id)
                                break
                    else:
                        # Поиск по Discord имени
                        member = discord.utils.get(ctx.guild.members, name=user_input) if ctx.guild else None
                        if member and str(member.id) in verified_users:
                            target_discord_id = member.id
                            user_data = verified_users[str(member.id)]
                            roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
            except Exception as e:
                print(f"Error in opoints command: {e}")
        
        if not roblox_user:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Пользователь не найден или не верифицирован.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Получаем поинты пользователя
        ofpoints_data = load_data(OFPOINTS_FILE)
        roblox_id = str(roblox_user["id"])
        points = ofpoints_data.get(roblox_id, 0)
        
        # Минималистичный дизайн как в ;update
        embed = discord.Embed(
            title=f"ОФПоинты {roblox_user['name']}'а",
            color=0x32cd32  # Тот же цвет что и в ;update
        )
        
        embed.add_field(name="Игрок", value=roblox_user['name'], inline=True)
        embed.add_field(name="ОФПоинты", value=str(points), inline=True)
        embed.set_footer(text="ИВК Бот | opoints")
        
        await ctx.reply(embed=embed)
        return
    
    # Сброс всех поинтов (только ранг 9+)
    if action.lower() == 'reset':
        # Проверяем права доступа
        verified_users = load_data(VERIFIED_USERS_FILE)
        if str(ctx.author.id) not in verified_users:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description="Вы не верифицированы.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        author_data = verified_users[str(ctx.author.id)]
        author_roblox_id = author_data["roblox_id"]
        
        # Получаем группы пользователя
        author_groups = await get_roblox_user_groups(author_roblox_id)
        has_permission = False
        author_rank = 0
        
        for group in author_groups:
            if group['group']['id'] == 35524446:  # ИВК группа
                author_rank = group['role']['rank']
                if author_rank >= 9:
                    has_permission = True
                break
        
        if not has_permission:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description=f"Для использования этой команды требуется ранг 9 или выше в группе ИВК.\nВаш текущий ранг: {author_rank}",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Подтверждение сброса
        confirm_embed = discord.Embed(
            title="⚠️ Подтверждение сброса",
            description="Вы действительно хотите сбросить **ВСЕ** ОФПоинты у **ВСЕХ** пользователей?\n\nЭто действие **необратимо**!",
            color=0xff6b35
        )
        confirm_embed.set_footer(text="ИВК Бот | opoints reset")
        
        # Создаем кнопки подтверждения
        confirm_button = discord.ui.Button(
            label="✅ Да, сбросить",
            style=discord.ButtonStyle.danger
        )
        cancel_button = discord.ui.Button(
            label="❌ Отмена",
            style=discord.ButtonStyle.secondary
        )
        
        async def confirm_callback(interaction):
            if interaction.user.id != ctx.author.id:
                await interaction.response.send_message("Только автор команды может подтвердить действие.", ephemeral=True)
                return
            
            # Получаем текущие данные перед сбросом для статистики
            ofpoints_data = load_data(OFPOINTS_FILE)
            users_count = len([uid for uid, points in ofpoints_data.items() if points > 0])
            total_points = sum(points for points in ofpoints_data.values())
            
            # Сбрасываем все поинты
            save_data(OFPOINTS_FILE, {})
            
            # Успешное подтверждение
            success_embed = discord.Embed(
                title="🗑️ ОФпоинты сброшены",
                description="Все ОФПоинты успешно сброшены.",
                color=0x2ecc71
            )
            
            success_embed.add_field(name="Затронуто пользователей", value=str(users_count), inline=True)
            success_embed.add_field(name="Всего сброшено поинтов", value=f"{total_points:,}", inline=True)
            
            executor_member = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
            executor_name = executor_member.display_name if executor_member else str(ctx.author)
            
            success_embed.add_field(name="Выполнил", value=f"{executor_name} ({ctx.author.mention})", inline=False)
            success_embed.set_footer(text="ИВК Бот | opoints reset")
            
            await interaction.response.edit_message(embed=success_embed, view=None)
        
        async def cancel_callback(interaction):
            if interaction.user.id != ctx.author.id:
                await interaction.response.send_message("Только автор команды может отменить действие.", ephemeral=True)
                return
            
            cancel_embed = discord.Embed(
                title="❌ Сброс отменен",
                description="Операция сброса ОФПоинтов отменена.",
                color=0x95a5a6
            )
            cancel_embed.set_footer(text="ИВК Бот | opoints reset")
            
            await interaction.response.edit_message(embed=cancel_embed, view=None)
        
        confirm_button.callback = confirm_callback
        cancel_button.callback = cancel_callback
        
        view = discord.ui.View(timeout=30.0)
        view.add_item(confirm_button)
        view.add_item(cancel_button)
        
        # Таймаут обработчик
        async def on_timeout():
            timeout_embed = discord.Embed(
                title="⏰ Время истекло",
                description="Время ожидания подтверждения истекло. Сброс отменен.",
                color=0x95a5a6
            )
            timeout_embed.set_footer(text="ИВК Бот | opoints reset")
            
            try:
                await ctx.edit_last_response(embed=timeout_embed, view=None)
            except:
                pass
        
        view.on_timeout = on_timeout
        
        await ctx.reply(embed=confirm_embed, view=view)
        return
    
    # Управление поинтами (add/remove) - existing code stays the same
    if action.lower() in ['add', 'remove']:
        # ... existing add/remove code stays exactly the same ...
        if not user_input:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Укажите пользователя и количество поинтов.\nПример: `;opoints add @пользователь 50`",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Проверяем права доступа
        verified_users = load_data(VERIFIED_USERS_FILE)
        if str(ctx.author.id) not in verified_users:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description="Вы не верифицированы.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        author_data = verified_users[str(ctx.author.id)]
        author_roblox_id = author_data["roblox_id"]
        
        # Получаем группы пользователя
        author_groups = await get_roblox_user_groups(author_roblox_id)
        has_permission = False
        author_rank = 0
        
        for group in author_groups:
            if group['group']['id'] == 35524446:  # ИВК группа
                author_rank = group['role']['rank']
                if author_rank >= 8:
                    has_permission = True
                break
        
        if not has_permission:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description=f"Для использования этой команды требуется ранг 8 или выше в группе ИВК.\nВаш текущий ранг: {author_rank}",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Парсим аргументы
        parts = user_input.split()
        if len(parts) < 2:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Укажите пользователя и количество поинтов.\nПример: `;opoints add @пользователь 50`",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Извлекаем количество поинтов (последний аргумент)
        try:
            points_amount = int(parts[-1])
        except ValueError:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Количество поинтов должно быть числом.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        if points_amount <= 0:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Количество поинтов должно быть положительным числом.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Объединяем все части кроме последней как имя пользователя
        target_user_input = ' '.join(parts[:-1])
        
        # Ищем целевого пользователя
        target_discord_id = None
        target_roblox_user = None
        
        try:
            # Проверка на упоминание Discord пользователя
            if target_user_input.startswith('<@') and target_user_input.endswith('>'):
                discord_id = int(target_user_input[2:-1].replace('!', ''))
                if str(discord_id) in verified_users:
                    target_discord_id = discord_id
                    user_data = verified_users[str(discord_id)]
                    target_roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
            # Проверка на Discord ID
            elif target_user_input.isdigit():
                discord_id = int(target_user_input)
                member = ctx.guild.get_member(discord_id) if ctx.guild else None
                if member and str(discord_id) in verified_users:
                    target_discord_id = discord_id
                    user_data = verified_users[str(discord_id)]
                    target_roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
                else:
                    # Возможно это Roblox ID
                    roblox_data = await get_roblox_user_by_id(int(target_user_input))
                    if roblox_data:
                        target_roblox_user = {"id": int(target_user_input), "name": roblox_data.get("name")}
                        # Ищем соответствующий Discord аккаунт
                        for discord_id, data in verified_users.items():
                            if data.get("roblox_id") == int(target_user_input):
                                target_discord_id = int(discord_id)
                                break
            else:
                # Поиск по Roblox имени пользователя
                roblox_data = await get_roblox_user_by_username(target_user_input)
                if roblox_data:
                    target_roblox_user = {"id": roblox_data.get("Id"), "name": roblox_data.get("Username")}
                    # Ищем соответствующий Discord аккаунт
                    for discord_id, data in verified_users.items():
                        if data.get("roblox_username", "").lower() == target_user_input.lower():
                            target_discord_id = int(discord_id)
                            break
                else:
                    # Поиск по Discord имени
                    member = discord.utils.get(ctx.guild.members, name=target_user_input) if ctx.guild else None
                    if member and str(member.id) in verified_users:
                        target_discord_id = member.id
                        user_data = verified_users[str(member.id)]
                        target_roblox_user = {"id": user_data["roblox_id"], "name": user_data["roblox_username"]}
        except Exception as e:
            print(f"Error finding target user: {e}")
        
        if not target_roblox_user:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Пользователь не найден или не верифицирован.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | opoints")
            await ctx.reply(embed=embed)
            return
        
        # Обновляем поинты
        ofpoints_data = load_data(OFPOINTS_FILE)
        target_roblox_id = str(target_roblox_user["id"])
        current_points = ofpoints_data.get(target_roblox_id, 0)
        
        if action.lower() == 'add':
            new_points = current_points + points_amount
            action_text = "добавлено"
            action_emoji = "➕"
            color = 0x2ecc71
        else:  # remove
            new_points = max(0, current_points - points_amount)
            action_text = "удалено"
            action_emoji = "➖"
            color = 0xe74c3c
        
        ofpoints_data[target_roblox_id] = new_points
        save_data(OFPOINTS_FILE, ofpoints_data)
        
        # Создаем embed с результатом
        embed = discord.Embed(
            title=f"{action_emoji} ОФПоинты обновлены",
            description=f"Пользователю **{target_roblox_user['name']}** {action_text} **{points_amount:,}** ОФПоинтов",
            color=color
        )
        
        # Добавляем информацию о Discord пользователе
        if target_discord_id:
            member = ctx.guild.get_member(target_discord_id) if ctx.guild else None
            if member:
                embed.add_field(name="Discord", value=f"{member.mention}", inline=True)
        
        embed.add_field(name="Было", value=f"{current_points:,}", inline=True)
        embed.add_field(name="Стало", value=f"{new_points:,}", inline=True)
        
        executor_member = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
        executor_name = executor_member.display_name if executor_member else str(ctx.author)
        
        embed.add_field(name="Выполнил", value=f"{executor_name} ({ctx.author.mention})", inline=False)
        embed.set_footer(text="ИВК Бот | opoints")
        
        await ctx.reply(embed=embed)

@bot.command(name='warn')
async def warn(ctx, user_input: str, *, reason: str):
    """Отправляет предупреждение пользователю"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | warn")
        await ctx.reply(embed=embed)
        return
    
    # Ищем целевого пользователя
    target_user = None
    
    try:
        # Проверка на упоминание Discord пользователя
        if user_input.startswith('<@') and user_input.endswith('>'):
            user_id = int(user_input[2:-1].replace('!', ''))
            target_user = ctx.guild.get_member(user_id)
        # Проверка на Discord ID
        elif user_input.isdigit():
            target_user = ctx.guild.get_member(int(user_input))
        else:
            # Поиск по имени пользователя (Discord или Roblox)
            target_user = discord.utils.get(ctx.guild.members, name=user_input)
            
            if not target_user:
                # Поиск среди верифицированных пользователей по Roblox имени
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        target_user = ctx.guild.get_member(int(discord_id))
                        break
    except Exception as e:
        print(f"Error finding target user in warn command: {e}")
    
    if not target_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден на этом сервере.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | warn")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем предупреждение пользователю в ЛС
    guild_name = ctx.guild.name
    
    try:
        warn_embed = discord.Embed(
            title=f"{guild_name}: Вы получили ⚠️ Предупреждение",
            description=f"**Причина:** {reason}",
            color=0xff6b35
        )
        warn_embed.set_footer(text="ИВК Бот | Warning System")
        
        await target_user.send(embed=warn_embed)
        dm_sent = True
    except discord.Forbidden:
        dm_sent = False
    except Exception as e:
        print(f"Error sending warning DM: {e}")
        dm_sent = False
    
    # Отправляем подтверждение модератору
    dm_status = "✅ Отправлено" if dm_sent else "❌ Не удалось отправить (ЛС закрыты)"
    
    confirmation_message = f"""**Предупреждение отправлено!**

👤 **Нарушитель:** {target_user.mention} ({target_user.name})
📝 **Причина:** {reason}
📨 **Уведомление Нарушителя:** {dm_status}
🏛️ **Сервер:** {guild_name}

**Теперь отправьте доказательство в ответ на это сообщение в течение 30 минут.**
Если доказательство не будет предоставлено, лог будет выделен для проверки."""
    
    confirmation_msg = await ctx.author.send(confirmation_message)
    
    # Функция для ожидания доказательства
    def check_proof(message):
        return (message.author == ctx.author and 
                message.channel == confirmation_msg.channel and
                message.reference and 
                message.reference.message_id == confirmation_msg.id)
    
    # Функция для проверки обычных сообщений от модератора (без ответа)
    def check_regular_message(message):
        return (message.author == ctx.author and 
                message.channel == confirmation_msg.channel and
                not message.reference)
    
    proof_provided = False
    proof_content = None
    proof_files = []
    
    # Ожидаем доказательство с обработкой сообщений без ответа
    start_time = time.time()
    timeout_seconds = 1800  # 30 минут
    
    while time.time() - start_time < timeout_seconds:
        try:
            # Ждем любое сообщение от модератора
            message = await bot.wait_for('message', 
                                       check=lambda m: m.author == ctx.author and m.channel == confirmation_msg.channel,
                                       timeout=60)  # Проверяем каждую минуту
            
            # Если это ответ на наше сообщение - обрабатываем как доказательство
            if message.reference and message.reference.message_id == confirmation_msg.id:
                proof_provided = True
                
                # Собираем доказательство
                proof_parts = []
                if message.content:
                    proof_parts.append(message.content)
                
                # Обрабатываем вложения
                if message.attachments:
                    for attachment in message.attachments:
                        # Проверяем, является ли файл изображением
                        if any(attachment.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
                            try:
                                # Скачиваем файл для отправки в лог
                                file_data = await attachment.read()
                                discord_file = discord.File(
                                    fp=io.BytesIO(file_data), 
                                    filename=attachment.filename
                                )
                                proof_files.append(discord_file)
                                proof_parts.append(f"📎 Изображение: {attachment.filename}")
                            except Exception as e:
                                print(f"Error downloading attachment: {e}")
                                proof_parts.append(f"❌ Не удалось загрузить: {attachment.filename}")
                        else:
                            # Для неизображений просто добавляем ссылку
                            proof_parts.append(f"📎 Файл: [{attachment.filename}]({attachment.url})")
                
                proof_content = "\n".join(proof_parts) if proof_parts else "Доказательство получено"
                
                await ctx.author.send("✅ **Доказательство получено!** Лог будет отправлен в канал модерации.")
                break
            
            # Если это обычное сообщение (не ответ) - просим использовать функцию ответа
            else:
                await ctx.author.send("❗ Пожалуйста, используйте функцию **Ответить** в Discord для отправки доказательства. Нажмите правой кнопкой мыши на мое сообщение выше и выберите «Ответить».")
                
        except asyncio.TimeoutError:
            # Продолжаем ожидание, если общее время не истекло
            continue
    
    # Если время истекло и доказательство не предоставлено
    if not proof_provided:
        await ctx.author.send("⏰ **Время истекло!** Доказательство не было предоставлено в течение 30 минут.")
    
    # Отправляем лог в канал модерации
    log_channel = bot.get_channel(1409045472345329805)
    if log_channel:
        log_embed = discord.Embed(
            title="⚠️ Варн Лог",
            color=0xff6b35 if proof_provided else 0xe74c3c
        )
        
        log_embed.add_field(name="Нарушитель", value=f"{target_user.mention} ({target_user.name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=guild_name, inline=True)
        
        log_embed.add_field(name="Причина", value=reason, inline=False)
        
        if proof_provided and proof_content:
            log_embed.add_field(name="Доказательство", value=proof_content[:1024], inline=False)
        
        log_embed.add_field(name="Уведомление Нарушителя", value="Отправлено" if dm_sent else "Не удалось отправить", inline=True)
        log_embed.add_field(name="Доказательство", value="Предоставлено" if proof_provided else "❌ НЕ ПРЕДОСТАВЛЕНО", inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Warn Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        # Если есть изображения в доказательствах, устанавливаем первое как основное изображение
        if proof_files:
            # Для первого изображения используем attachment:// URL
            first_image = proof_files[0]
            log_embed.set_image(url=f"attachment://{first_image.filename}")
        
        try:
            # Если доказательство не предоставлено, упоминаем роль
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Высшее Командование'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed, files=proof_files)
            else:
                await log_channel.send(embed=log_embed, files=proof_files)
        except Exception as e:
            print(f"Error sending log with files: {e}")
            # Если не удалось отправить с файлами, отправляем без них
            log_embed.set_image(url=None)  # Убираем ссылку на изображение
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Высшее Командование'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed)
            else:
                await log_channel.send(embed=log_embed)
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="⚠️ Предупреждение выдано",
        description=f"Предупреждение отправлено пользователю {target_user.mention}",
        color=0xff6b35
    )
    status_embed.add_field(name="Причина", value=reason, inline=False)
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="Уведомление Нарушителя", value=dm_status, inline=True)
    status_embed.set_footer(text="ИВК Бот | warn")
    
    await ctx.reply(embed=status_embed)

@bot.command(name='kick')
async def kick(ctx, user_input: str, *, reason: str):
    """Исключает пользователя с сервера"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    # Ищем целевого пользователя
    target_user = None
    
    try:
        # Проверка на упоминание Discord пользователя
        if user_input.startswith('<@') and user_input.endswith('>'):
            user_id = int(user_input[2:-1].replace('!', ''))
            target_user = ctx.guild.get_member(user_id)
        # Проверка на Discord ID
        elif user_input.isdigit():
            target_user = ctx.guild.get_member(int(user_input))
        else:
            # Поиск по имени пользователя (Discord или Roblox)
            target_user = discord.utils.get(ctx.guild.members, name=user_input)
            
            if not target_user:
                # Поиск среди верифицированных пользователей по Roblox имени
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        target_user = ctx.guild.get_member(int(discord_id))
                        break
    except Exception as e:
        print(f"Error finding target user in kick command: {e}")
    
    if not target_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден на этом сервере.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем, что нельзя кикнуть самого себя или бота
    if target_user.id == ctx.author.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Вы не можете исключить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    if target_user.id == bot.user.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Я не могу исключить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем иерархию ролей
    if target_user.top_role >= ctx.author.top_role:
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="Вы не можете исключить пользователя с равной или более высокой ролью.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем уведомление пользователю в ЛС
    guild_name = ctx.guild.name
    
    try:
        kick_embed = discord.Embed(
            title=f"{guild_name}: Вы были 🦶 Исключены",
            description=f"**Причина:** {reason}",
            color=0xff6b35
        )
        kick_embed.set_footer(text="ИВК Бот | Kick System")
        
        await target_user.send(embed=kick_embed)
        dm_sent = True
    except discord.Forbidden:
        dm_sent = False
    except Exception as e:
        print(f"Error sending kick DM: {e}")
        dm_sent = False
    
    # Отправляем подтверждение модератору
    dm_status = "✅ Отправлено" if dm_sent else "❌ Не удалось отправить (ЛС закрыты)"
    
    confirmation_message = f"""**Исключение выполнено!**

👤 **Нарушитель:** {target_user.mention} ({target_user.name})
📝 **Причина:** {reason}
📨 **Уведомление Нарушителя:** {dm_status}
🏛️ **Сервер:** {guild_name}

**Теперь отправьте доказательство в ответ на это сообщение в течение 30 минут.**
Если доказательство не будет предоставлено, лог будет выделен для проверки."""
    
    confirmation_msg = await ctx.author.send(confirmation_message)
    
    # Исключаем пользователя
    kick_successful = False
    try:
        await target_user.kick(reason=f"Кик от {ctx.author.name}: {reason}")
        kick_successful = True
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У меня недостаточно прав для исключения этого пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    except Exception as e:
        print(f"Error kicking user: {e}")
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Произошла ошибка при исключении пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | kick")
        await ctx.reply(embed=embed)
        return
    
    # Функция для ожидания доказательства
    def check_proof(message):
        return (message.author == ctx.author and 
                message.channel == confirmation_msg.channel and
                message.reference and 
                message.reference.message_id == confirmation_msg.id)
    
    proof_provided = False
    proof_content = None
    proof_files = []
    
    # Ожидаем доказательство
    start_time = time.time()
    timeout_seconds = 1800  # 30 минут
    
    while time.time() - start_time < timeout_seconds:
        try:
            message = await bot.wait_for('message', 
                                       check=lambda m: m.author == ctx.author and m.channel == confirmation_msg.channel,
                                       timeout=60)
            
            if message.reference and message.reference.message_id == confirmation_msg.id:
                proof_provided = True
                
                proof_parts = []
                if message.content:
                    proof_parts.append(message.content)
                
                if message.attachments:
                    for attachment in message.attachments:
                        if any(attachment.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
                            try:
                                file_data = await attachment.read()
                                discord_file = discord.File(
                                    fp=io.BytesIO(file_data), 
                                    filename=attachment.filename
                                )
                                proof_files.append(discord_file)
                                proof_parts.append(f"📎 Изображение: {attachment.filename}")
                            except Exception as e:
                                print(f"Error downloading attachment: {e}")
                                proof_parts.append(f"❌ Не удалось загрузить: {attachment.filename}")
                        else:
                            proof_parts.append(f"📎 Файл: [{attachment.filename}]({attachment.url})")
                
                proof_content = "\n".join(proof_parts) if proof_parts else "Доказательство получено"
                
                await ctx.author.send("✅ **Доказательство получено!** Лог будет отправлен в канал модерации.")
                break
            else:
                await ctx.author.send("❗ Пожалуйста, используйте функцию **Ответить** в Discord для отправки доказательства. Нажмите правой кнопкой мыши на мое сообщение выше и выберите «Ответить».")
                
        except asyncio.TimeoutError:
            continue
    
    if not proof_provided:
        await ctx.author.send("⏰ **Время истекло!** Доказательство не было предоставлено в течение 30 минут.")
    
    # Отправляем лог в канал модерации (канал для киков)
    log_channel = bot.get_channel(1409045530415468654)
    if log_channel:
        log_embed = discord.Embed(
            title="🦶 Кик Лог",
            color=0xff6b35 if proof_provided else 0xe74c3c
        )
        
        log_embed.add_field(name="Нарушитель", value=f"{target_user.mention} ({target_user.name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=guild_name, inline=True)
        
        log_embed.add_field(name="Причина", value=reason, inline=False)
        
        if proof_provided and proof_content:
            log_embed.add_field(name="Доказательство", value=proof_content[:1024], inline=False)
        
        log_embed.add_field(name="Уведомление Нарушителя", value="Отправлено" if dm_sent else "Не удалось отправить", inline=True)
        log_embed.add_field(name="Доказательство", value="Предоставлено" if proof_provided else "❌ НЕ ПРЕДОСТАВЛЕНО", inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Kick Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        if proof_files:
            first_image = proof_files[0]
            log_embed.set_image(url=f"attachment://{first_image.filename}")
        
        try:
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed, files=proof_files)
            else:
                await log_channel.send(embed=log_embed, files=proof_files)
        except Exception as e:
            print(f"Error sending log with files: {e}")
            log_embed.set_image(url=None)
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed)
            else:
                await log_channel.send(embed=log_embed)
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="🦶 Пользователь исключён",
        description=f"Пользователь {target_user.mention} исключён с сервера",
        color=0xff6b35
    )
    status_embed.add_field(name="Причина", value=reason, inline=False)
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="Уведомление Нарушителя", value=dm_status, inline=True)
    status_embed.set_footer(text="ИВК Бот | kick")
    
    await ctx.reply(embed=status_embed)

@bot.command(name='mute')
async def mute(ctx, user_input: str, duration: str, *, reason: str):
    """Выдаёт тайм-аут пользователю"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Парсим длительность
    try:
        duration_minutes = int(duration)
        if duration_minutes <= 0 or duration_minutes > 40320:  # 28 дней максимум в Discord
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Длительность должна быть от 1 до 40320 минут (28 дней).",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | mute")
            await ctx.reply(embed=embed)
            return
    except ValueError:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Неверный формат времени. Укажите количество минут числом.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Ищем целевого пользователя
    target_user = None
    
    try:
        if user_input.startswith('<@') and user_input.endswith('>'):
            user_id = int(user_input[2:-1].replace('!', ''))
            target_user = ctx.guild.get_member(user_id)
        elif user_input.isdigit():
            target_user = ctx.guild.get_member(int(user_input))
        else:
            target_user = discord.utils.get(ctx.guild.members, name=user_input)
            
            if not target_user:
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        target_user = ctx.guild.get_member(int(discord_id))
                        break
    except Exception as e:
        print(f"Error finding target user in mute command: {e}")
    
    if not target_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден на этом сервере.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем, что нельзя замутить самого себя или бота
    if target_user.id == ctx.author.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Вы не можете заглушить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    if target_user.id == bot.user.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Я не могу заглушить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем иерархию ролей
    if target_user.top_role >= ctx.author.top_role:
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="Вы не можете заглушить пользователя с равной или более высокой ролью.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Вычисляем время окончания мута
    mute_until = discord.utils.utcnow() + timedelta(minutes=duration_minutes)
    
    # Форматируем длительность для отображения
    if duration_minutes < 60:
        duration_display = f"{duration_minutes} минут"
    elif duration_minutes < 1440:
        hours = duration_minutes // 60
        minutes = duration_minutes % 60
        duration_display = f"{hours} часов" + (f" {minutes} минут" if minutes > 0 else "")
    else:
        days = duration_minutes // 1440
        remaining_minutes = duration_minutes % 1440
        hours = remaining_minutes // 60
        minutes = remaining_minutes % 60
        duration_display = f"{days} дней"
        if hours > 0:
            duration_display += f" {hours} часов"
        if minutes > 0:
            duration_display += f" {minutes} минут"
    
    # Отправляем уведомление пользователю в ЛС
    guild_name = ctx.guild.name
    
    try:
        mute_embed = discord.Embed(
            title=f"{guild_name}: Вы получили 🔇 Мут",
            description=f"**Причина:** {reason}\n**Длительность:** {duration_display}\n**Истекает:** <t:{int(mute_until.timestamp())}:F>",
            color=0xff6b35
        )
        mute_embed.set_footer(text="ИВК Бот | Mute System")
        
        await target_user.send(embed=mute_embed)
        dm_sent = True
    except discord.Forbidden:
        dm_sent = False
    except Exception as e:
        print(f"Error sending mute DM: {e}")
        dm_sent = False
    
    # Отправляем подтверждение модератору
    dm_status = "✅ Отправлено" if dm_sent else "❌ Не удалось отправить (ЛС закрыты)"
    
    confirmation_message = f"""**Мут выдан!**

👤 **Нарушитель:** {target_user.mention} ({target_user.name})
📝 **Причина:** {reason}
⏰ **Длительность:** {duration_display}
📨 **Уведомление Нарушителя:** {dm_status}
🏛️ **Сервер:** {guild_name}

**Теперь отправьте доказательство в ответ на это сообщение в течение 30 минут.**
Если доказательство не будет предоставлено, лог будет выделен для проверки."""
    
    confirmation_msg = await ctx.author.send(confirmation_message)
    
    # Выдаём тайм-аут пользователю
    mute_successful = False
    try:
        await target_user.timeout(mute_until, reason=f"Мут от {ctx.author.name}: {reason}")
        mute_successful = True
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У меня недостаточно прав для выдачи тайм-аута этому пользователю.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    except Exception as e:
        print(f"Error muting user: {e}")
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Произошла ошибка при выдаче тайм-аута пользователю.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | mute")
        await ctx.reply(embed=embed)
        return
    
    # Ожидание доказательств (аналогично warn и kick)
    proof_provided = False
    proof_content = None
    proof_files = []
    
    start_time = time.time()
    timeout_seconds = 1800  # 30 минут
    
    while time.time() - start_time < timeout_seconds:
        try:
            message = await bot.wait_for('message', 
                                       check=lambda m: m.author == ctx.author and m.channel == confirmation_msg.channel,
                                       timeout=60)
            
            if message.reference and message.reference.message_id == confirmation_msg.id:
                proof_provided = True
                
                proof_parts = []
                if message.content:
                    proof_parts.append(message.content)
                
                if message.attachments:
                    for attachment in message.attachments:
                        if any(attachment.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
                            try:
                                file_data = await attachment.read()
                                discord_file = discord.File(
                                    fp=io.BytesIO(file_data), 
                                    filename=attachment.filename
                                )
                                proof_files.append(discord_file)
                                proof_parts.append(f"📎 Изображение: {attachment.filename}")
                            except Exception as e:
                                print(f"Error downloading attachment: {e}")
                                proof_parts.append(f"❌ Не удалось загрузить: {attachment.filename}")
                        else:
                            proof_parts.append(f"📎 Файл: [{attachment.filename}]({attachment.url})")
                
                proof_content = "\n".join(proof_parts) if proof_parts else "Доказательство получено"
                
                await ctx.author.send("✅ **Доказательство получено!** Лог будет отправлен в канал модерации.")
                break
            else:
                await ctx.author.send("❗ Пожалуйста, используйте функцию **Ответить** в Discord для отправки доказательства. Нажмите правой кнопкой мыши на мое сообщение выше и выберите «Ответить».")
                
        except asyncio.TimeoutError:
            continue
    
    if not proof_provided:
        await ctx.author.send("⏰ **Время истекло!** Доказательство не было предоставлено в течение 30 минут.")
    
    # Отправляем лог в канал модерации (канал для мутов)
    log_channel = bot.get_channel(1409052419165524038)
    if log_channel:
        log_embed = discord.Embed(
            title="🔇 Мут Лог",
            color=0xff6b35 if proof_provided else 0xe74c3c
        )
        
        log_embed.add_field(name="Нарушитель", value=f"{target_user.mention} ({target_user.name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=guild_name, inline=True)
        
        log_embed.add_field(name="Причина", value=reason, inline=False)
        log_embed.add_field(name="Длительность", value=duration_display, inline=True)
        log_embed.add_field(name="Истекает", value=f"<t:{int(mute_until.timestamp())}:F>", inline=True)
        
        if proof_provided and proof_content:
            log_embed.add_field(name="Доказательство", value=proof_content[:1024], inline=False)
        
        log_embed.add_field(name="Уведомление Нарушителя", value="Отправлено" if dm_sent else "Не удалось отправить", inline=True)
        log_embed.add_field(name="Доказательство", value="Предоставлено" if proof_provided else "❌ НЕ ПРЕДОСТАВЛЕНО", inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Mute Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        if proof_files:
            first_image = proof_files[0]
            log_embed.set_image(url=f"attachment://{first_image.filename}")
        
        try:
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed, files=proof_files)
            else:
                await log_channel.send(embed=log_embed, files=proof_files)
        except Exception as e:
            print(f"Error sending log with files: {e}")
            log_embed.set_image(url=None)
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed)
            else:
                await log_channel.send(embed=log_embed)
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="🔇 Тайм-аут выдан",
        description=f"Пользователю {target_user.mention} выдан тайм-аут",
        color=0xff6b35
    )
    status_embed.add_field(name="Причина", value=reason, inline=False)
    status_embed.add_field(name="Длительность", value=duration_display, inline=True)
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="Уведомление Нарушителя", value=dm_status, inline=True)
    status_embed.set_footer(text="ИВК Бот | mute")
    
    await ctx.reply(embed=status_embed)

@bot.command(name='ban')
async def ban(ctx, user_input: str, duration: str, *, reason: str):
    """Банит пользователя на сервере"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    # Парсим длительность
    is_permanent = False
    duration_display = ""
    ban_until = None
    
    if duration.lower() in ['inf', 'infinite', 'permanent', 'навсегда', 'бессрочно']:
        is_permanent = True
        duration_display = "Навсегда"
    else:
        try:
            duration_minutes = int(duration)
            if duration_minutes <= 0:
                embed = discord.Embed(
                    title="❌ Ошибка",
                    description="Длительность должна быть положительным числом или 'inf' для постоянного бана.",
                    color=0xe74c3c
                )
                embed.set_footer(text="ИВК Бот | ban")
                await ctx.reply(embed=embed)
                return
            
            ban_until = discord.utils.utcnow() + timedelta(minutes=duration_minutes)
            
# Форматируем длительность для отображения
            if duration_minutes < 60:
                duration_display = f"{duration_minutes} минут"
            elif duration_minutes < 1440:
                hours = duration_minutes // 60
                minutes = duration_minutes % 60
                duration_display = f"{hours} часов" + (f" {minutes} минут" if minutes > 0 else "")
            else:
                days = duration_minutes // 1440
                remaining_minutes = duration_minutes % 1440
                hours = remaining_minutes // 60
                minutes = remaining_minutes % 60
                duration_display = f"{days} дней"
                if hours > 0:
                    duration_display += f" {hours} часов"
                if minutes > 0:
                    duration_display += f" {minutes} минут"
                    
        except ValueError:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Неверный формат времени. Укажите количество минут числом или 'inf' для постоянного бана.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | ban")
            await ctx.reply(embed=embed)
            return
    
    # Ищем целевого пользователя
    target_user = None
    target_user_id = None
    
    try:
        if user_input.startswith('<@') and user_input.endswith('>'):
            user_id = int(user_input[2:-1].replace('!', ''))
            target_user = ctx.guild.get_member(user_id)
            target_user_id = user_id
        elif user_input.isdigit():
            user_id = int(user_input)
            target_user = ctx.guild.get_member(user_id)
            target_user_id = user_id
        else:
            target_user = discord.utils.get(ctx.guild.members, name=user_input)
            if target_user:
                target_user_id = target_user.id
            else:
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        target_user = ctx.guild.get_member(int(discord_id))
                        target_user_id = int(discord_id)
                        break
    except Exception as e:
        print(f"Error finding target user in ban command: {e}")
    
    # Если пользователь не найден на сервере, пробуем получить по ID для бана
    if not target_user and target_user_id:
        try:
            target_user = await bot.fetch_user(target_user_id)
        except:
            pass
    
    if not target_user and not target_user_id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    final_user_id = target_user_id or target_user.id
    
    # Проверяем, что нельзя забанить самого себя или бота
    if final_user_id == ctx.author.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Вы не можете забанить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    if final_user_id == bot.user.id:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Я не могу забанить самого себя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем иерархию ролей (если пользователь на сервере)
    if target_user and hasattr(target_user, 'top_role') and target_user.top_role >= ctx.author.top_role:
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="Вы не можете забанить пользователя с равной или более высокой ролью.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем уведомление пользователю в ЛС
    guild_name = ctx.guild.name
    
    dm_sent = False
    if target_user:
        try:
            ban_embed = discord.Embed(
                title=f"{guild_name}: Вы были 🔨 Заблокированы",
                color=0xe74c3c
            )
            
            if is_permanent:
                ban_embed.description = f"**Причина:** {reason}\n**Длительность:** {duration_display}\n**Форум Жалоб и Апелляций:** https://discord.gg/49zRmZNgJJ"
            else:
                ban_embed.description = f"**Причина:** {reason}\n**Длительность:** {duration_display}\n**Истекает:** <t:{int(ban_until.timestamp())}:F>\n**Форум Жалоб и Апелляций:** https://discord.gg/49zRmZNgJJ"
            
            ban_embed.set_footer(text="ИВК Бот | Ban System")
            
            await target_user.send(embed=ban_embed)
            dm_sent = True
        except (discord.Forbidden, discord.HTTPException):
            dm_sent = False
        except Exception as e:
            print(f"Error sending ban DM: {e}")
            dm_sent = False
    
    # Отправляем подтверждение модератору
    dm_status = "✅ Отправлено" if dm_sent else "❌ Не удалось отправить (ЛС закрыты или пользователь не найден)"
    
    user_mention = target_user.mention if target_user and hasattr(target_user, 'mention') else f"<@{final_user_id}>"
    user_name = target_user.name if target_user and hasattr(target_user, 'name') else f"ID: {final_user_id}"
    
    confirmation_message = f"""**Бан выдан!**

👤 **Нарушитель:** {user_mention} ({user_name})
📝 **Причина:** {reason}
⏰ **Длительность:** {duration_display}
📨 **Уведомление Нарушителя:** {dm_status}
🏛️ **Сервер:** {guild_name}

**Теперь отправьте доказательство в ответ на это сообщение в течение 30 минут.**
Если доказательство не будет предоставлено, лог будет выделен для проверки."""
    
    confirmation_msg = await ctx.author.send(confirmation_message)
    
    # Баним пользователя
    ban_successful = False
    try:
        await ctx.guild.ban(discord.Object(id=final_user_id), reason=f"Бан от {ctx.author.name}: {reason}")
        ban_successful = True
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У меня недостаточно прав для блокировки этого пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    except Exception as e:
        print(f"Error banning user: {e}")
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Произошла ошибка при блокировке пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | ban")
        await ctx.reply(embed=embed)
        return
    
    # Ожидание доказательств (аналогично warn, kick и mute)
    proof_provided = False
    proof_content = None
    proof_files = []
    
    start_time = time.time()
    timeout_seconds = 1800  # 30 минут
    
    while time.time() - start_time < timeout_seconds:
        try:
            message = await bot.wait_for('message', 
                                       check=lambda m: m.author == ctx.author and m.channel == confirmation_msg.channel,
                                       timeout=60)
            
            if message.reference and message.reference.message_id == confirmation_msg.id:
                proof_provided = True
                
                proof_parts = []
                if message.content:
                    proof_parts.append(message.content)
                
                if message.attachments:
                    for attachment in message.attachments:
                        if any(attachment.filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
                            try:
                                file_data = await attachment.read()
                                discord_file = discord.File(
                                    fp=io.BytesIO(file_data), 
                                    filename=attachment.filename
                                )
                                proof_files.append(discord_file)
                                proof_parts.append(f"📎 Изображение: {attachment.filename}")
                            except Exception as e:
                                print(f"Error downloading attachment: {e}")
                                proof_parts.append(f"❌ Не удалось загрузить: {attachment.filename}")
                        else:
                            proof_parts.append(f"📎 Файл: [{attachment.filename}]({attachment.url})")
                
                proof_content = "\n".join(proof_parts) if proof_parts else "Доказательство получено"
                
                await ctx.author.send("✅ **Доказательство получено!** Лог будет отправлен в канал модерации.")
                break
            else:
                await ctx.author.send("❗ Пожалуйста, используйте функцию **Ответить** в Discord для отправки доказательства. Нажмите правой кнопкой мыши на мое сообщение выше и выберите «Ответить».")
                
        except asyncio.TimeoutError:
            continue
    
    if not proof_provided:
        await ctx.author.send("⏰ **Время истекло!** Доказательство не было предоставлено в течение 30 минут.")
    
    # Отправляем лог в канал модерации (канал для банов)
    log_channel = bot.get_channel(1409045500530790510)
    if log_channel:
        log_embed = discord.Embed(
            title="🔨 Бан Лог",
            color=0xe74c3c if proof_provided else 0x95a5a6
        )
        
        log_embed.add_field(name="Нарушитель", value=f"{user_mention} ({user_name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=guild_name, inline=True)
        
        log_embed.add_field(name="Причина", value=reason, inline=False)
        log_embed.add_field(name="Длительность", value=duration_display, inline=True)
        
        if not is_permanent:
            log_embed.add_field(name="Истекает", value=f"<t:{int(ban_until.timestamp())}:F>", inline=True)
        else:
            log_embed.add_field(name="Тип бана", value="Постоянный", inline=True)
        
        if proof_provided and proof_content:
            log_embed.add_field(name="Доказательство", value=proof_content[:1024], inline=False)
        
        log_embed.add_field(name="Уведомление Нарушителя", value="Отправлено" if dm_sent else "Не удалось отправить", inline=True)
        log_embed.add_field(name="Доказательство", value="Предоставлено" if proof_provided else "❌ НЕ ПРЕДОСТАВЛЕНО", inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Ban Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        if proof_files:
            first_image = proof_files[0]
            log_embed.set_image(url=f"attachment://{first_image.filename}")
        
        try:
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed, files=proof_files)
            else:
                await log_channel.send(embed=log_embed, files=proof_files)
        except Exception as e:
            print(f"Error sending log with files: {e}")
            log_embed.set_image(url=None)
            if not proof_provided:
                supervisor_role = ctx.guild.get_role(1334957235704561736)
                mention_text = f"{supervisor_role.mention if supervisor_role else '@Supervisor'} - Требуется проверка лога без доказательств"
                await log_channel.send(content=mention_text, embed=log_embed)
            else:
                await log_channel.send(embed=log_embed)
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="🔨 Пользователь заблокирован",
        description=f"Пользователь {user_mention} заблокирован на сервере",
        color=0xe74c3c
    )
    status_embed.add_field(name="Причина", value=reason, inline=False)
    status_embed.add_field(name="Длительность", value=duration_display, inline=True)
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="Уведомление Нарушителя", value=dm_status, inline=True)
    status_embed.set_footer(text="ИВК Бот | ban")
    
    await ctx.reply(embed=status_embed)

@bot.command(name='unban')
async def unban(ctx, *, user_input: str):
    """Снимает бан с пользователя"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unban")
        await ctx.reply(embed=embed)
        return
    
    # Ищем забаненного пользователя
    target_user = None
    target_user_id = None
    
    try:
        # Получаем список забаненных пользователей
        banned_users = [entry async for entry in ctx.guild.bans()]
        
        if user_input.startswith('<@') and user_input.endswith('>'):
            # Пинг пользователя
            user_id = int(user_input[2:-1].replace('!', ''))
            for ban_entry in banned_users:
                if ban_entry.user.id == user_id:
                    target_user = ban_entry.user
                    target_user_id = user_id
                    break
        elif user_input.isdigit():
            # ID пользователя
            user_id = int(user_input)
            for ban_entry in banned_users:
                if ban_entry.user.id == user_id:
                    target_user = ban_entry.user
                    target_user_id = user_id
                    break
        else:
            # Никнейм пользователя
            for ban_entry in banned_users:
                if ban_entry.user.name.lower() == user_input.lower():
                    target_user = ban_entry.user
                    target_user_id = ban_entry.user.id
                    break
            
            # Если не найден по точному совпадению, ищем по частичному
            if not target_user:
                for ban_entry in banned_users:
                    if user_input.lower() in ban_entry.user.name.lower():
                        target_user = ban_entry.user
                        target_user_id = ban_entry.user.id
                        break
                        
            # Поиск среди верифицированных пользователей по Roblox имени
            if not target_user:
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        discord_id_int = int(discord_id)
                        for ban_entry in banned_users:
                            if ban_entry.user.id == discord_id_int:
                                target_user = ban_entry.user
                                target_user_id = discord_id_int
                                break
                        break
    except Exception as e:
        print(f"Error finding banned user in unban command: {e}")
    
    if not target_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Забаненный пользователь не найден. Проверьте правильность написания никнейма или ID.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unban")
        await ctx.reply(embed=embed)
        return
    
    # Снимаем бан
    try:
        await ctx.guild.unban(target_user, reason=f"Разбан от {ctx.author.name}")
        unban_successful = True
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У меня недостаточно прав для разблокировки пользователей.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unban")
        await ctx.reply(embed=embed)
        return
    except Exception as e:
        print(f"Error unbanning user: {e}")
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Произошла ошибка при разблокировке пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unban")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем лог в канал банов
    log_channel = bot.get_channel(1409045500530790510)
    if log_channel:
        log_embed = discord.Embed(
            title="🔓 Разбан Лог",
            color=0x2ecc71
        )
        
        log_embed.add_field(name="Пользователь", value=f"{target_user.mention} ({target_user.name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=ctx.guild.name, inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Unban Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        try:
            await log_channel.send(embed=log_embed)
        except Exception as e:
            print(f"Error sending unban log: {e}")
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="🔓 Пользователь разблокирован",
        description=f"Пользователь **{target_user.name}** ({target_user.mention}) успешно разблокирован",
        color=0x2ecc71
    )
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="ID пользователя", value=str(target_user_id), inline=True)
    status_embed.set_footer(text="ИВК Бот | unban")
    
    await ctx.reply(embed=status_embed)

@bot.command(name='unmute')
async def unmute(ctx, *, user_input: str):
    """Снимает тайм-аут с пользователя"""
    
    # Проверяем права доступа
    required_role_id = 1334958035684294686
    if not any(role.id == required_role_id for role in ctx.author.roles):
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description="У вас нет прав для использования этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unmute")
        await ctx.reply(embed=embed)
        return
    
    # Ищем целевого пользователя
    target_user = None
    
    try:
        if user_input.startswith('<@') and user_input.endswith('>'):
            # Пинг пользователя
            user_id = int(user_input[2:-1].replace('!', ''))
            target_user = ctx.guild.get_member(user_id)
        elif user_input.isdigit():
            # ID пользователя
            target_user = ctx.guild.get_member(int(user_input))
        else:
            # Никнейм пользователя
            target_user = discord.utils.get(ctx.guild.members, name=user_input)
            
            # Если не найден по точному совпадению, ищем по частичному
            if not target_user:
                for member in ctx.guild.members:
                    if user_input.lower() in member.name.lower():
                        target_user = member
                        break
                        
            # Поиск среди верифицированных пользователей по Roblox имени
            if not target_user:
                verified_users = load_data(VERIFIED_USERS_FILE)
                for discord_id, data in verified_users.items():
                    if data.get("roblox_username", "").lower() == user_input.lower():
                        target_user = ctx.guild.get_member(int(discord_id))
                        break
    except Exception as e:
        print(f"Error finding target user in unmute command: {e}")
    
    if not target_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден на этом сервере.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unmute")
        await ctx.reply(embed=embed)
        return
    
    # Проверяем, есть ли у пользователя тайм-аут
    if not target_user.timed_out_until:
        embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Пользователь {target_user.mention} не находится в тайм-ауте.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unmute")
        await ctx.reply(embed=embed)
        return
    
    # Снимаем тайм-аут
    try:
        await target_user.timeout(None, reason=f"Размут от {ctx.author.name}")
        unmute_successful = True
    except discord.Forbidden:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У меня недостаточно прав для снятия тайм-аута с этого пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unmute")
        await ctx.reply(embed=embed)
        return
    except Exception as e:
        print(f"Error unmuting user: {e}")
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Произошла ошибка при снятии тайм-аута с пользователя.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unmute")
        await ctx.reply(embed=embed)
        return
    
    # Отправляем лог в канал мутов
    log_channel = bot.get_channel(1409052419165524038)
    if log_channel:
        log_embed = discord.Embed(
            title="🔊 Размут Лог",
            color=0x2ecc71
        )
        
        log_embed.add_field(name="Пользователь", value=f"{target_user.mention} ({target_user.name})", inline=True)
        log_embed.add_field(name="Модератор", value=f"{ctx.author.mention} ({ctx.author.name})", inline=True)
        log_embed.add_field(name="Сервер", value=ctx.guild.name, inline=True)
        
        log_embed.set_footer(text=f"ИВК Бот | Unmute Log • {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        try:
            await log_channel.send(embed=log_embed)
        except Exception as e:
            print(f"Error sending unmute log: {e}")
    
    # Подтверждение в канале команды
    status_embed = discord.Embed(
        title="🔊 Тайм-аут снят",
        description=f"Тайм-аут с пользователя {target_user.mention} успешно снят",
        color=0x2ecc71
    )
    status_embed.add_field(name="Модератор", value=ctx.author.mention, inline=True)
    status_embed.add_field(name="ID пользователя", value=str(target_user.id), inline=True)
    status_embed.set_footer(text="ИВК Бот | unmute")
    
    await ctx.reply(embed=status_embed)
                          
@bot.command(name='topopoints')
async def top_opoints(ctx):
    """Показывает топ пользователей по ОФПоинтам (только с рангом 5+ в группе ИВК)"""
    
    # Отправляем сообщение о загрузке
    loading_embed = discord.Embed(
        title="🏆 Загрузка топа по ОФПоинтам",
        description="Собираем данные и проверяем ранги пользователей...\nЭто может занять некоторое время.",
        color=0x3498db
    )
    loading_embed.set_footer(text="ИВК Бот | topopoints")
    message_response = await ctx.reply(embed=loading_embed)
    
    try:
        ofpoints_data = load_data(OFPOINTS_FILE)
        verified_users = load_data(VERIFIED_USERS_FILE)
        
        if not ofpoints_data:
            embed = discord.Embed(
                title="❌ Пусто",
                description="Нет данных по ОФПоинтам.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | topopoints")
            await message_response.edit(embed=embed)
            return
        
        # Фильтруем пользователей с рангом 5+ в группе ИВК
        eligible_users = []
        
        for roblox_id_str, points in ofpoints_data.items():
            if points <= 0:
                continue
                
            roblox_id = int(roblox_id_str)
            
            # Получаем информацию о пользователе
            roblox_user = await get_roblox_user_by_id(roblox_id)
            if not roblox_user:
                continue
            
            # Проверяем ранг в группе ИВК
            user_groups = await get_roblox_user_groups(roblox_id)
            user_rank = 0
            
            for group in user_groups:
                if group['group']['id'] == 35524446:  # ИВК группа
                    user_rank = group['role']['rank']
                    break
            
            if user_rank >= 5:  # Только ранг 5 и выше
                eligible_users.append({
                    'roblox_id': roblox_id,
                    'roblox_name': roblox_user.get('name'),
                    'points': points
                })
        
        if not eligible_users:
            embed = discord.Embed(
                title="❌ Пусто",
                description="Нет пользователей с рангом 5+ в группе ИВК, имеющих ОФПоинты.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | topopoints")
            await message_response.edit(embed=embed)
            return
        
        # Сортируем по убыванию поинтов
        eligible_users.sort(key=lambda x: x['points'], reverse=True)
        
        # Создаем простой список как в примере
        leaderboard_text = ""
        for user in eligible_users:
            leaderboard_text += f"**{user['roblox_name']}** ({user['roblox_id']})\n{user['points']} ОФПоинтов\n"
        
        # Минималистичный дизайн
        embed = discord.Embed(
            title="Лидерборд ОФПоинтов",
            description=leaderboard_text,
            color=0x32cd32  # Тот же цвет что и в ;update
        )
        
        embed.set_footer(text="ИВК Бот | topopoints")
        
        await message_response.edit(embed=embed)
            
    except Exception as e:
        error_embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Произошла ошибка при получении топа: {str(e)}",
            color=0xe74c3c
        )
        error_embed.set_footer(text="ИВК Бот | topopoints")
        await message_response.edit(embed=error_embed)
        print(f"Error in topopoints command: {e}")

@bot.command(name='verify')
async def verify(ctx):
    verified_users = load_data(VERIFIED_USERS_FILE)
    
    # Check if user is already verified
    if str(ctx.author.id) in verified_users:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Вы уже верифицированы. Используйте `;unverify` если хотите отвязать аккаунт.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | verify")
        await ctx.reply(embed=embed)
        return
    
    embed = discord.Embed(
        title="🏥 Верификация",
        description="Для связывания вашего Discord аккаунта с Roblox, пожалуйста, укажите ваше имя пользователя Roblox в **следующем сообщении**.",
        color=0x3498db
    )
    embed.set_footer(text="ИВК Бот | verify")
    
    await ctx.reply(embed=embed)
    
    def check(message):
        return message.author == ctx.author and message.channel == ctx.channel
    
    try:
        response = await bot.wait_for('message', check=check, timeout=60.0)
        username = response.content.strip()
        
        user = await get_roblox_user_by_username(username)
        if not user:
            embed = discord.Embed(
                title="❌ Ошибка",
                description=f"Пользователь Roblox с именем **{username}** не найден.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | verify")
            await ctx.reply(embed=embed)
            return
        
        verification_code = generate_verification_code()
        
        embed = discord.Embed(
            title="🔐 Верификация аккаунта Roblox",
            description=f"Для верификации аккаунта **{username}** выполните следующие шаги:",
            color=0x3498db
        )
        
        embed.add_field(name="1️⃣ Обновите описание профиля", value=f"Добавьте следующий код в описание вашего профиля Roblox:\n```{verification_code}```", inline=False)
        embed.add_field(name="2️⃣ Сохраните изменения", value="Убедитесь, что вы сохранили изменения в профиле", inline=False)
        embed.add_field(name="3️⃣ Подтвердите верификацию", value="После обновления профиля нажмите кнопку 'Готово к проверке' ниже", inline=False)
        embed.add_field(name="ℹ️ Информация", value="Вы можете удалить код из профиля после успешной верификации", inline=False)
        
        embed.set_footer(text="ИВК Бот | verify")
        
        verify_button = discord.ui.Button(style=discord.ButtonStyle.success, label="Готово к проверке", emoji="✅")
        
        async def verify_button_callback(interaction):
            if interaction.user != ctx.author:
                await interaction.response.send_message("Это не ваша верификация!", ephemeral=True)
                return
            
            await interaction.response.defer(ephemeral=True)
            
            is_verified = await verify_roblox_code(username, verification_code)
            
            if is_verified:
                verified_users = load_data(VERIFIED_USERS_FILE)
                verified_users[str(ctx.author.id)] = {
                    "roblox_username": username,
                    "roblox_id": user['Id'],
                    "verified_at": datetime.now().isoformat()
                }
                save_data(VERIFIED_USERS_FILE, verified_users)
                
                success_embed = discord.Embed(
                    title="✅ Успешная верификация",
                    description="Вы успешно верифицированы. Введите `;update` для получения ролей.",
                    color=0x2ecc71
                )
                success_embed.set_footer(text="ИВК Бот | verify")
                await interaction.followup.send(embed=success_embed, ephemeral=True)
            else:
                error_embed = discord.Embed(
                    title="❌ Ошибка верификации",
                    description="Код не найден в описании вашего профиля. Пожалуйста, убедитесь, что вы добавили код и сохранили изменения.",
                    color=0xe74c3c
                )
                error_embed.set_footer(text="ИВК Бот | verify")
                await interaction.followup.send(embed=error_embed, ephemeral=True)
        
        verify_button.callback = verify_button_callback
        view = discord.ui.View()
        view.add_item(verify_button)
        
        await ctx.reply(embed=embed, view=view)
        
    except asyncio.TimeoutError:
        embed = discord.Embed(
            title="❌ Время истекло",
            description="Время ожидания истекло. Пожалуйста, попробуйте снова.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | verify")
        await ctx.reply(embed=embed)

@bot.command(name='unverify')
async def unverify(ctx):
    verified_users = load_data(VERIFIED_USERS_FILE)
    
    if str(ctx.author.id) not in verified_users:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Вы не верифицированы.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | unverify")
        await ctx.reply(embed=embed)
        return
    
    del verified_users[str(ctx.author.id)]
    save_data(VERIFIED_USERS_FILE, verified_users)
    
    embed = discord.Embed(
        title="✅ Отвязка аккаунта",
        description="Ваш Discord аккаунт успешно отвязан от Roblox.",
        color=0x2ecc71
    )
    embed.set_footer(text="ИВК Бот | unverify")
    
    await ctx.reply(embed=embed)

@bot.command(name='managegroup')
async def manage_group(ctx, group_prefix: str, action: str, username: str, rank_name: str = None):
    """
    Управление группой Roblox
    Использование:
    ;managegroup legacy accept username - принять заявку
    ;managegroup legacy rank username "Название ранга" - изменить ранг
    ;managegroup legacy kick username - исключить из группы
    """
    
    # Проверяем, что пользователь верифицирован
    verified_users = load_data(VERIFIED_USERS_FILE)
    if str(ctx.author.id) not in verified_users:
        embed = discord.Embed(
            title="❌ Ошибка доступа",
            description="Вы не верифицированы. Используйте `;verify` для верификации.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)
        return
    
    user_data = verified_users[str(ctx.author.id)]
    user_roblox_id = user_data["roblox_id"]
    
    # Определяем группы и их требования к рангам
    GROUP_PERMISSIONS = {
        35524446: {"min_rank": 6, "name": "ивк"},  # Игра в Кальмара Main
        35719413: {"min_rank": 5, "name": "ри"},    # РИ
        35787883: {"min_rank": 2, "name": "кк"},   # Контент Креаторы
        709898371: {"min_rank": 252, "name": "пг"},
        17379499: {"min_rank": 44, "name": "дб"}
    }
    
    # Получаем группы пользователя
    user_groups = await get_roblox_user_groups(user_roblox_id)
    user_group_ranks = {group['group']['id']: group['role']['rank'] for group in user_groups}
    
    # Находим целевую группу по префиксу
    target_group = None
    for group_id, group_info in GROUP_PERMISSIONS.items():
        if group_info["name"].lower().startswith(group_prefix.lower()[:3]):
            target_group = {"id": group_id, "name": group_info["name"]}
            break
    
    if not target_group:
        embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Группа с префиксом '{group_prefix}' не найдена среди доступных групп.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)
        return
    
    target_group_id = target_group['id']
    
    # Проверяем, состоит ли пользователь в целевой группе
    if target_group_id not in user_group_ranks:
        embed = discord.Embed(
            title="❌ Нет в группе",
            description=f"Вы не состоите в группе {target_group['name']}.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)
        return
    
    user_rank_in_target_group = user_group_ranks[target_group_id]
    required_min_rank = GROUP_PERMISSIONS[target_group_id]["min_rank"]
    
    # Проверяем права доступа
    if user_rank_in_target_group < required_min_rank:
        # Получаем название ранга пользователя
        user_role_name = "Неизвестно"
        for group in user_groups:
            if group['group']['id'] == target_group_id:
                user_role_name = group['role']['name']
                break
        
        embed = discord.Embed(
            title="❌ Недостаточно прав",
            description=f"Ваш ранг в группе {target_group['name']}, {user_role_name} ({user_rank_in_target_group}), не имеет прав на управление группой.\n\nТребуется ранг {required_min_rank} или выше.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)
        return
    
    # Получаем информацию о пользователе Roblox
    roblox_user = await get_roblox_user_by_username(username)
    if not roblox_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Пользователь Roblox '{username}' не найден.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)
        return
    
    user_id = roblox_user['Id']
    group_id = target_group['id']
    
    if action.lower() == 'accept':
        group_info = await get_roblox_group_info(group_id)
        full_group_name = group_info.get('name', target_group['name']) if group_info else target_group['name']
        
        target_user_groups = await get_roblox_user_groups(user_id)
        is_already_member = any(group['group']['id'] == group_id for group in target_user_groups)
    
        if is_already_member:
            embed = discord.Embed(
                title="ℹ️ Информация",
                description=f"Пользователь **{username}** уже состоит в группе **{full_group_name}**.",
                color=0x3498db
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
    
        join_requests = await get_join_requests(group_id)
        has_pending_request = any(request.get('requester', {}).get('userId') == user_id for request in join_requests)
    
        if not has_pending_request:
            embed = discord.Embed(
                title="❌ Заявка не найдена",
                description=f"У пользователя **{username}** нет заявки на вступление в группу **{full_group_name}**.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
    
        result = await accept_join_request(group_id, user_id)
    
        if result:
            embed = discord.Embed(
                title="✅ Успешно",
                description=f"Заявка пользователя **{username}** на вступление в группу **{full_group_name}** принята.",
                color=0x2ecc71
            )
        
            log_channel = bot.get_channel(1409122257300623370)
            if log_channel:
                log_embed = discord.Embed(
                    title="Здесь произошло принятие",
                    description=f"{username} был принят в группу",
                    color=0x2ecc71
                )
            
                log_embed.add_field(name="Никнейм", value=f"[{username}](https://www.roblox.com/users/{user_id}/profile)", inline=True)
                log_embed.add_field(name="Группа", value=f"[{full_group_name}](https://www.roblox.com/groups/{group_id})", inline=True)
                log_embed.add_field(name="\u200b", value="\u200b", inline=True)  # Пустое поле для выравнивания
            
                executor_member = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
                executor_name = executor_member.display_name if executor_member else str(ctx.author)
            
                log_embed.add_field(name="Выполнил", value=f"{executor_name} ({ctx.author.mention})", inline=False)
                log_embed.set_footer(text=f"ИВК Бот | Группа Логи")
            
                try:
                    await log_channel.send(embed=log_embed)
                except Exception as e:
                    print(f"Ошибка при отправке лога: {e}")
        else:
            embed = discord.Embed(
                title="❌ Ошибка",
                description=f"Не удалось принять заявку пользователя **{username}**. Возможно, у бота недостаточно прав.",
                color=0xe74c3c
            )
    
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)

    elif action.lower() == 'rank':
        group_info = await get_roblox_group_info(group_id)
        full_group_name = group_info.get('name', target_group['name']) if group_info else target_group['name']
        if not rank_name:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Укажите название ранга.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
        
        # Получаем текущий ранг целевого пользователя
        target_user_groups = await get_roblox_user_groups(user_id)
        target_user_current_rank = 0
        target_user_current_role_name = "Guest"
        
        for group in target_user_groups:
            if group['group']['id'] == group_id:
                target_user_current_rank = group['role']['rank']
                target_user_current_role_name = group['role']['name']
                break
        
        # Получаем роли группы
        group_roles = await get_group_roles(group_id)
        target_role = None
        
        # Функция для очистки названия ранга (оставляем только кириллицу и латиницу)
        def clean_rank_name(name):
            import re
            # Оставляем только кириллицу, латиницу и пробелы
            cleaned = re.sub(r'[^\u0400-\u04FF\u0041-\u005A\u0061-\u007A\s]', '', name)
            return cleaned.strip().lower()
        
        # Ищем роль по очищенному названию
        input_rank_clean = clean_rank_name(rank_name)
        
        for role in group_roles:
            role_name_clean = clean_rank_name(role['name'])
            if role_name_clean == input_rank_clean:
                target_role = role
                break
        
        # Если точное совпадение не найдено, ищем частичное совпадение
        if not target_role:
            for role in group_roles:
                role_name_clean = clean_rank_name(role['name'])
                if input_rank_clean in role_name_clean or role_name_clean in input_rank_clean:
                    target_role = role
                    break
        
        if not target_role:
            # Показываем доступные ранги для помощи пользователю
            available_ranks = []
            for role in group_roles:
                clean_name = clean_rank_name(role['name'])
                if clean_name:  # Только если есть кириллица/латиница
                    available_ranks.append(f"**{clean_name}** (Полное: {role['name']})")
            
            ranks_text = "\n".join(available_ranks[:10])  # Показываем первые 10
            if len(available_ranks) > 10:
                ranks_text += f"\n... и еще {len(available_ranks) - 10} рангов"
            
            embed = discord.Embed(
                title="❌ Ранг не найден",
                description=f"Ранг '{rank_name}' не найден в группе **{full_group_name}**.\n\n**Доступные ранги:**\n{ranks_text}",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
        
        # Проверяем, что новый ранг меньше ранга пользователя, выполняющего команду
        if target_role['rank'] >= user_rank_in_target_group:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description=f"Вы не можете назначить ранг '{target_role['name']}' ({target_role['rank']}), так как он равен или выше вашего ранга ({user_rank_in_target_group}).",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
        
        # Проверяем, что текущий ранг целевого пользователя меньше ранга пользователя, выполняющего команду
        if target_user_current_rank >= user_rank_in_target_group:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description=f"Вы не можете изменить ранг пользователя '{username}', так как его текущий ранг ({target_user_current_rank}) равен или выше вашего ранга ({user_rank_in_target_group}).",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
        
        # Изменяем ранг пользователя
        result = await change_user_rank(group_id, user_id, target_role['id'])
        
        # Проверяем результат
        if result is True or (isinstance(result, dict) and not result.get('error')):
            # Успешное изменение ранга
            # Определяем тип изменения ранга
            if target_role['rank'] > target_user_current_rank:
                change_type = "повышение"
                change_verb = "повышен до"
                embed_color = 0x2ecc71  # Зеленый для повышения
            elif target_role['rank'] < target_user_current_rank:
                change_type = "понижение"
                change_verb = "понижен до"
                embed_color = 0xe74c3c  # Красный для понижения
            else:
                change_type = "изменение"
                change_verb = "изменен на"
                embed_color = 0x3498db  # Синий для изменения
            
            # Отправляем подтверждение в канал команды (БЕЗ обновления ролей Discord)
            success_embed = discord.Embed(
                title="✅ Успешно",
                description=f"Ранг пользователя **{username}** в группе **{full_group_name}** изменен на ``{target_role['name']}``.",
                color=0x2ecc71
            )
            success_embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=success_embed)
            
            # Отправляем лог в канал логов
            log_channel = bot.get_channel(1409122257300623370)
            if log_channel:
                # Получаем полную информацию о группе
                group_info = await get_roblox_group_info(group_id)
                full_group_name = group_info.get('name', target_group['name']) if group_info else target_group['name']
                
                log_embed = discord.Embed(
                    title=f"Здесь произошло {change_type}",
                    description=f"{username} был {change_verb} ``{target_role['name']}``",
                    color=embed_color
                )
                
                # Первый ряд
                log_embed.add_field(name="Никнейм", value=f"[{username}](https://www.roblox.com/users/{user_id}/profile)", inline=True)
                log_embed.add_field(name="Группа", value=f"[{full_group_name}](https://www.roblox.com/groups/{group_id})", inline=True)
                log_embed.add_field(name="\u200b", value="\u200b", inline=True)  # Пустое поле для выравнивания
                
                # Второй ряд
                log_embed.add_field(name="Старый ранг", value=f"{target_user_current_role_name}", inline=True)
                log_embed.add_field(name="Новый ранг", value=f"{target_role['name']}", inline=True)
                log_embed.add_field(name="\u200b", value="\u200b", inline=True)  # Пустое поле для выравнивания
                
                # Получаем информацию о пользователе, выполнившем команду
                executor_member = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
                executor_name = executor_member.display_name if executor_member else str(ctx.author)
                
                log_embed.add_field(name="Выполнил", value=f"{executor_name} ({ctx.author.mention})", inline=False)
                log_embed.set_footer(text=f"ИВК Бот | Ранг Логи")
                
                try:
                    await log_channel.send(embed=log_embed)
                except Exception as e:
                    print(f"Ошибка при отправке лога: {e}")
                    
        elif isinstance(result, dict) and result.get('error'):
            # Обработка ошибок (без изменений)
            error_type = result.get('error')
            error_message = result.get('message', 'Неизвестная ошибка')
            
            if error_type == 'same_role':
                embed = discord.Embed(
                    title="ℹ️ Информация",
                    description=f"Пользователь **{username}** уже имеет ранг **{target_role['name']}** в группе **{target_group['name']}**.",
                    color=0x3498db
                )
            elif error_type == 'not_in_group':
                embed = discord.Embed(
                    title="❌ Ошибка",
                    description=f"Пользователь **{username}** не состоит в группе **{target_group['name']}**.",
                    color=0xe74c3c
                )
            elif error_type == 'forbidden':
                embed = discord.Embed(
                    title="❌ Недостаточно прав",
                    description=f"У бота недостаточно прав для изменения ранга пользователя **{username}** в группе **{full_group_name}**.",
                    color=0xe74c3c
                )
            elif error_type == 'unauthorized':
                embed = discord.Embed(
                    title="❌ Ошибка аутентификации",
                    description="Проблема с аутентификацией бота. Обратитесь к администратору.",
                    color=0xe74c3c
                )
            else:
                embed = discord.Embed(
                    title="❌ Ошибка",
                    description=f"Не удалось изменить ранг: {error_message}",
                    color=0xe74c3c
                )
            
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            
        else:
            # Остальные случаи ошибок (без изменений)
            embed = discord.Embed(
                title="❌ Ошибка",
                description=f"Не удалось изменить ранг пользователя **{username}**.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
    
    elif action.lower() == 'kick':
    # Получаем полную информацию о группе
        group_info = await get_roblox_group_info(group_id)
        full_group_name = group_info.get('name', target_group['name']) if group_info else target_group['name']
    
    # Получаем текущий ранг целевого пользователя для проверки прав
        target_user_groups = await get_roblox_user_groups(user_id)
        target_user_current_rank = 0
        is_member = False
    
        for group in target_user_groups:
            if group['group']['id'] == group_id:
                target_user_current_rank = group['role']['rank']
                is_member = True
                break
    
    # Проверяем, состоит ли пользователь в группе
        if not is_member:
            embed = discord.Embed(
                title="ℹ️ Информация",
                description=f"Пользователь **{username}** не состоит в группе **{full_group_name}**.",
                color=0x3498db
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
    
    # Проверяем, что текущий ранг целевого пользователя меньше ранга пользователя, выполняющего команду
        if target_user_current_rank >= user_rank_in_target_group:
            embed = discord.Embed(
                title="❌ Недостаточно прав",
                description=f"Вы не можете исключить пользователя '{username}', так как его ранг ({target_user_current_rank}) равен или выше вашего ранга ({user_rank_in_target_group}).",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | managegroup")
            await ctx.reply(embed=embed)
            return
    
    # Исключаем пользователя из группы
        result = await kick_user_from_group(group_id, user_id)
    
        if result:
            embed = discord.Embed(
                title="✅ Успешно",
                description=f"Пользователь **{username}** исключен из группы **{full_group_name}**.",
                color=0x2ecc71
            )
        
        # Отправляем лог в канал логов
            log_channel = bot.get_channel(1409122257300623370)
            if log_channel:
                log_embed = discord.Embed(
                    title="Здесь произошло исключение",
                    description=f"{username} был исключен из группы",
                    color=0xe74c3c
                )
            
            # Первый ряд
                log_embed.add_field(name="Никнейм", value=f"[{username}](https://www.roblox.com/users/{user_id}/profile)", inline=True)
                log_embed.add_field(name="Группа", value=f"[{full_group_name}](https://www.roblox.com/groups/{group_id})", inline=True)
                log_embed.add_field(name="\u200b", value="\u200b", inline=True)  # Пустое поле для выравнивания
            
            # Получаем информацию о пользователе, выполнившем команду
                executor_member = ctx.guild.get_member(ctx.author.id) if ctx.guild else None
                executor_name = executor_member.display_name if executor_member else str(ctx.author)
            
                log_embed.add_field(name="Выполнил", value=f"{executor_name} ({ctx.author.mention})", inline=False)
                log_embed.set_footer(text=f"ИВК Бот | Группа Логи")
            
                try:
                    await log_channel.send(embed=log_embed)
                except Exception as e:
                    print(f"Ошибка при отправке лога: {e}")
        else:
            embed = discord.Embed(
                title="❌ Ошибка",
                description=f"Не удалось исключить пользователя **{username}** из группы. Возможно, у бота недостаточно прав.",
                color=0xe74c3c
            )
    
        embed.set_footer(text="ИВК Бот | managegroup")
        await ctx.reply(embed=embed)


@bot.command(name='autorole')
@commands.has_permissions(administrator=True)
async def autorole(ctx, box_id: str):  # Только box_id
    # Используем предустановленные группы вместо подключенных
    if not PREDEFINED_GROUPS:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Нет доступных групп для настройки автоматических ролей.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | autorole")
        await ctx.reply(embed=embed)
        return
    
    embed = discord.Embed(
        title="✅ Success!",
        description=f"Вы настраиваете автороль для бокса {box_id}. Теперь введите название роли или упомяните её.",
        color=0x2ecc71
    )
    embed.set_footer(text="ИВК Бот | autorole")
    await ctx.reply(embed=embed)
    
    def check(message):
        return message.author == ctx.author and message.channel == ctx.channel
    
    try:
        response = await bot.wait_for('message', check=check, timeout=60.0)
        role_input = response.content.strip()
        
        role = None
        if role_input.startswith('<@&') and role_input.endswith('>'):
            role_id = int(role_input[3:-1])
            role = ctx.guild.get_role(role_id)
        else:
            role = discord.utils.get(ctx.guild.roles, name=role_input)
        
        if not role:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Роль не найдена.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | autorole")
            await ctx.reply(embed=embed)
            return
        
        # Split patterns into multiple embeds to avoid the 25 field limit
        patterns = [
            ("%RobloxVerified%", "Возвращает, если пользователь верифицирован."),
            ("%RobloxID%", "Возвращает Roblox ID пользователя."),
            ("%RobloxPremium%", "Возвращает статус Roblox Premium пользователя."),
            ("%RobloxGroup|<ID>%", "Возвращает, если пользователь состоит в группе."),
            ("%RobloxGroupRank|<ID>|><RANK>%", "Ранг больше указанного. Пример: %RobloxGroupRank|35524446|>5%"),
            ("%RobloxGroupRank|<ID>|<<RANK>%", "Ранг меньше указанного. Пример: %RobloxGroupRank|35524446|<10%"),
            ("%RobloxGroupRank|<ID>|=<RANK>%", "Точный ранг. Пример: %RobloxGroupRank|35524446|=7%"),
            ("%RobloxGroupRank|<ID>|<RANK>%", "Минимальный ранг. Пример: %RobloxGroupRank|35524446|5%"),
            ("%RobloxGroupRank|<ID>|><MIN><MAX%", "Ранг между двумя значениями. Пример: %RobloxGroupRank|35524446|>7<15%"),
            ("%RobloxPrimaryGroup%", "Возвращает ID основной группы пользователя."),
            ("%RobloxHasAsset|<ID>%", "Возвращает, если у пользователя есть Roblox ассет."),
            ("%RobloxHasGamepass|<ID>%", "Возвращает, если у пользователя есть Roblox gamepass."),
            ("%RobloxHasBadge|<ID>%", "Возвращает, если у пользователя есть Roblox значок."),
            ("%RobloxJoinDate%", "Возвращает дату регистрации пользователя в Roblox."),
            ("%RobloxAge%", "Возвращает возраст аккаунта Roblox пользователя."),
            ("%RobloxFriend|<ID>%", "Возвращает, если пользователь дружит с другим человеком."),
            ("%RobloxEnemy|<ID>%", "Возвращает, если пользователь состоит во вражеской группе."),
            ("%RobloxAlly|<ID>%", "Возвращает, если пользователь состоит в союзной группе."),
            ("%RobloxBanned%", "Возвращает статус бана пользователя."),
            ("%RobloxCommunityBanned%", "Возвращает статус бана пользователя в сообществе."),
            ("%Faction%", "Возвращает, если пользователь является членом фракции."),
            ("%FactionOwner%", "Возвращает, если пользователь является владельцем фракции."),
            ("%DocsVerified%", "Возвращает, если у пользователя есть документы."),
            ("%Spendings%", "Возвращает расходы пользователя."),
            ("%DevForumTrustLevel%", "Возвращает уровень доверия пользователя на DevForum."),
            ("%DevForumHasGroup|<GROUP NAME>%", "Возвращает, если у пользователя есть группа на DevForum."),
            ("%DevForumLastSeen%", "Возвращает, когда пользователь последний раз был на DevForum."),
            ("%DevForumLastPosted%", "Возвращает, когда пользователь последний раз публиковал на DevForum."),
            ("%DevForumProfileViewCount%", "Возвращает количество просмотров профиля пользователя на DevForum."),
            ("%DevForumReadTime%", "Возвращает время чтения пользователя на DevForum."),
            ("%DevForumRecentReadTime%", "Возвращает недавнее время чтения пользователя на DevForum."),
            ("%DiscordHasRole|<ID>%", "Возвращает, если у пользователя есть роль на сервере."),
            ("%DiscordPremium%", "Возвращает время, в течение которого человек бустит сервер."),
            ("%DiscordRoleId%", "Возвращает ID самой важной роли пользователя на сервере."),
            ("%DiscordRoleOrderId%", "Возвращает порядковый ID самой важной роли пользователя на сервере."),
            ("%GuildRoleOrderId|<ID>%", "Возвращает порядковый ID роли сервера для сравнения с DiscordRole."),
            ("%DiscordHasPermission|<PERMISSION>%", "Возвращает, если у участника есть разрешение Discord."),
            ("%DiscordIsOwner%", "Возвращает, если участник владеет сервером."),
            ("%DiscordHasRoleBetweenIn|<ID>|<ID>%", "Возвращает, если у участника есть роль между указанными (включая указанные)."),
            ("%DiscordHasRoleBetweenEx|<ID>|<ID>%", "Возвращает, если у участника есть роль между указанными (исключая указанные)."),
            ("%DiscordId%", "Возвращает Discord ID пользователя.")
        ]
        
        # Split patterns into chunks of 20 or fewer
        pattern_chunks = [patterns[i:i+20] for i in range(0, len(patterns), 20)]
        
        for i, chunk in enumerate(pattern_chunks):
            pattern_embed = discord.Embed(
                title=f"Шаблоны автоматического назначения ролей (Часть {i+1}/{len(pattern_chunks)})",
                description=f"Пожалуйста, установите шаблон автоматического назначения ролей для роли @{role.name} в боксе {box_id} (максимум 300 символов). Возможные форматы:",
                color=0x3498db
            )
            
            for pattern, description in chunk:
                pattern_embed.add_field(name=pattern, value=description, inline=False)
            
            pattern_embed.set_footer(text="ИВК Бот | autorole")
            await ctx.reply(embed=pattern_embed)
        
        response = await bot.wait_for('message', check=check, timeout=120.0)
        pattern = response.content.strip()
        
        if len(pattern) > 300:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Шаблон слишком длинный (максимум 300 символов).",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | autorole")
            await ctx.reply(embed=embed)
            return
        
        autoroles = load_data(AUTOROLES_FILE)
        
        if str(ctx.guild.id) not in autoroles:
            autoroles[str(ctx.guild.id)] = {}
        
        autoroles[str(ctx.guild.id)][str(role.id)] = {
            "box_id": box_id,
            "pattern": pattern,
            "created_at": datetime.now().isoformat()
        }
        
        save_data(AUTOROLES_FILE, autoroles)
        
        embed = discord.Embed(
            title="✅ Успешно!",
            description=f"Автоматическое назначение роли @{role.name} (ID: {role.id}) в боксе {box_id} настроено с шаблоном: {pattern}",
            color=0x2ecc71
        )
        embed.set_footer(text="ИВК Бот | autorole")
        await ctx.reply(embed=embed)
        
    except asyncio.TimeoutError:
        embed = discord.Embed(
            title="❌ Время истекло",
            description="Время ожидания истекло. Пожалуйста, попробуйте снова.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | autorole")
        await ctx.reply(embed=embed)

async def evaluate_pattern(pattern, roblox_id, user_group_ids, member=None):
    """Оценивает паттерн и возвращает True/False"""
    try:
        # Используем регулярное выражение для извлечения всех паттернов вида %...%
        import re
        conditions = re.findall(r'%[^%]+%', pattern)
        
        if not conditions:
            return False
        
        for condition in conditions:
            condition_result = False
            
            # Проверка на верификацию
            if condition == "%RobloxVerified%":
                condition_result = True
            
            # Проверка на группу (без ранга)
            elif condition.startswith("%RobloxGroup|") and "RobloxGroupRank" not in condition:
                try:
                    group_part = condition.split("|")[1].split("%")[0]
                    group_id_str = ''.join(c for c in group_part if c.isdigit())
                    group_id = int(group_id_str)
                    condition_result = group_id in user_group_ids
                except Exception as e:
                    print(f"Error checking group pattern: {e}")
                    condition_result = False
            
            # Проверка на конкретный ранг в группе
            elif condition.startswith("%RobloxGroupRank|"):
                try:
                    # Убираем угловые скобки если есть
                    clean_condition = condition.replace("<", "").replace(">", "")
                    parts = clean_condition.split("|")
                    
                    group_part = parts[1]
                    group_id_str = ''.join(c for c in group_part if c.isdigit())
                    group_id = int(group_id_str)
                    
                    rank_check = parts[2].split("%")[0]
                    
                    if group_id in user_group_ids:
                        user_rank = user_group_ids[group_id]
                        
                        if ">" in rank_check and "<" in rank_check:
                            # Ранг между двумя значениями
                            if rank_check.startswith(">"):
                                min_rank = int(rank_check.split(">")[1].split("<")[0])
                                max_rank = int(rank_check.split("<")[1])
                            else:  # rank_check.startswith("<")
                                max_rank = int(rank_check.split("<")[1].split(">")[0])
                                min_rank = int(rank_check.split(">")[1])
                            
                            condition_result = min_rank < user_rank < max_rank
                        elif rank_check.startswith(">"):
                            min_rank = int(rank_check.split(">")[1].strip())
                            condition_result = user_rank > min_rank
                        elif rank_check.startswith("<"):
                            max_rank = int(rank_check.split("<")[1].strip())
                            condition_result = user_rank < max_rank
                        elif rank_check.startswith("="):
                            required_rank = int(rank_check.split("=")[1].strip())
                            condition_result = user_rank == required_rank
                        else:
                            # Минимальный ранг
                            min_rank = int(rank_check.strip())
                            condition_result = user_rank >= min_rank
                    else:
                        condition_result = False
                except Exception as e:
                    print(f"Error checking group rank pattern: {e}")
                    condition_result = False
            
            # Проверка на владение геймпассом
            elif condition.startswith("%RobloxHasGamepass|"):
                try:
                    # Извлекаем ID геймпасса из шаблона %RobloxHasGamepass|123456%
                    gamepass_part = condition.split("|")[1].split("%")[0].strip()
                    gamepass_id = int(gamepass_part)
                    
                    # Проверяем, владеет ли пользователь геймпассом
                    condition_result = await get_gamepass_ownership(roblox_id, gamepass_id)
                    
                except Exception as e:
                    print(f"Error checking gamepass pattern: {e}")
                    condition_result = False
            
            # Проверка на наличие Discord роли
            elif condition.startswith("%DiscordHasRole|"):
                try:
                    if member:
                        role_id_str = condition.split("|")[1].split("%")[0].strip()
                        role_id = int(role_id_str)
                        role = member.guild.get_role(role_id)
                        condition_result = role is not None and role in member.roles
                    else:
                        condition_result = False
                except Exception as e:
                    print(f"Error checking Discord role pattern: {e}")
                    condition_result = False
            
            # Если хотя бы одно условие не выполнено, возвращаем False
            if not condition_result:
                return False
        
        # Все условия выполнены
        return True
        
    except Exception as e:
        print(f"Error evaluating pattern '{pattern}': {e}")
        return False

@bot.command(name='update')
async def update(ctx, *, user_input=None):
    target_user = ctx.author
    
    if user_input:
        # Ищем пользователя без проверки прав
        try:
            if user_input.startswith('<@') and user_input.endswith('>'):
                user_id = int(user_input[2:-1].replace('!', ''))
                target_user = ctx.guild.get_member(user_id)
            elif user_input.isdigit():
                target_user = ctx.guild.get_member(int(user_input))
            else:
                target_user = discord.utils.get(ctx.guild.members, name=user_input)
                
            if not target_user:
                roblox_user = await get_roblox_user_from_input(user_input)
                if roblox_user:
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    for discord_id, data in verified_users.items():
                        if data.get("roblox_id") == roblox_user.get("Id") or data.get("roblox_username").lower() == roblox_user.get("Username").lower():
                            target_user = ctx.guild.get_member(int(discord_id))
                            break
        except:
            pass
        
        if not target_user:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Пользователь не найден.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | update")
            await ctx.reply(embed=embed)
            return
    
    verified_users = load_data(VERIFIED_USERS_FILE)
    
    if str(target_user.id) not in verified_users:
        embed = discord.Embed(
            title="❌ Ошибка",
            description=f"Пользователь {target_user.mention} не верифицирован.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | update")
        await ctx.reply(embed=embed)
        return
    
    user_data = verified_users[str(target_user.id)]
    roblox_id = user_data["roblox_id"]
    
    # Получаем текущий никнейм пользователя из Roblox
    current_roblox_user = await get_roblox_user_by_id(roblox_id)
    if not current_roblox_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Не удалось получить информацию о пользователе Roblox.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | update")
        await ctx.reply(embed=embed)
        return
    
    current_roblox_username = current_roblox_user.get("name")
    
    # Обновляем никнейм в базе данных
    verified_users[str(target_user.id)]["roblox_username"] = current_roblox_username
    save_data(VERIFIED_USERS_FILE, verified_users)
    
    # Получаем информацию о группах пользователя один раз
    user_groups = await get_roblox_user_groups(roblox_id)
    user_group_ids = {group['group']['id']: group['role']['rank'] for group in user_groups}
    
    total_guilds_updated = 0
    total_nickname_updates = 0
    total_role_updates = 0
    
    # Обновляем пользователя на всех серверах, где есть бот
    for guild in bot.guilds:
        member = guild.get_member(target_user.id)
        if not member:
            continue
            
        guild_updated = False
        
        # Обновляем никнейм в зависимости от сервера
        nickname_success = False
        if guild.id == 1329008300972314655:
            # Специальный сервер - используем формат Ранг | Никнейм
            clean_rank = None
            for group in user_groups:
                if group['group']['id'] == 35524446:  # ID группы ИвК
                    role_name = group['role']['name']
                    
                    # Убираем символы в квадратных скобках вначале
                    import re
                    # Ищем паттерн [ЛЮБЫЕ_СИМВОЛЫ] в начале строки и убираем его
                    clean_role_name = re.sub(r'^\[.*?\]\s*', '', role_name)
                    
                    # Дополнительная очистка - убираем оставшиеся специальные символы, оставляем только кириллицу, латиницу и пробелы
                    clean_rank = re.sub(r'[^\u0400-\u04FFA-Za-z\s]', '', clean_role_name).strip()
                    break
            
            if clean_rank:
                new_nickname = f"{clean_rank} | {current_roblox_username}"
            else:
                new_nickname = current_roblox_username
            
            # Обрезаем никнейм до 32 символов (лимит Discord)
            if len(new_nickname) > 32:
                if clean_rank:
                    available_length = 32 - len(clean_rank) - 3  # 3 символа для " | "
                    if available_length > 0:
                        truncated_username = current_roblox_username[:available_length]
                        new_nickname = f"{clean_rank} | {truncated_username}"
                    else:
                        new_nickname = current_roblox_username[:32]
                else:
                    new_nickname = current_roblox_username[:32]
        else:
            # Остальные серверы - только Roblox никнейм
            new_nickname = current_roblox_username[:32]
        
        try:
            if guild.me.guild_permissions.manage_nicknames and member.top_role < guild.me.top_role:
                if member.nick != new_nickname:
                    await member.edit(nick=new_nickname)
                    nickname_success = True
                    guild_updated = True
        except Exception as e:
            print(f"Error updating nickname in {guild.name}: {e}")
        
        if nickname_success:
            total_nickname_updates += 1
        
        # Обновляем роли
        roles_success = False
        autoroles = load_data(AUTOROLES_FILE)
        
        if str(guild.id) in autoroles:
            guild_autoroles = autoroles[str(guild.id)]
            
            roles_to_add = []
            roles_to_remove = []
            
            # Создаем словарь для отслеживания ролей по боксам
            boxes_user_should_have = {}  # box_id -> [role_ids]
            boxes_user_has = {}  # box_id -> [role_ids]
            
            # Определяем какие роли пользователь должен иметь в каждом боксе
            for role_id, role_data in guild_autoroles.items():
                role = guild.get_role(int(role_id))
                if not role:
                    continue
                
                box_id = role_data.get("box_id", "default")
                pattern = role_data.get("pattern", "")
                
                should_have_role = await evaluate_pattern(pattern, roblox_id, user_group_ids, member)
                
                # Добавляем роль в соответствующий бокс
                if box_id not in boxes_user_should_have:
                    boxes_user_should_have[box_id] = []
                if box_id not in boxes_user_has:
                    boxes_user_has[box_id] = []
                
                # Проверяем, есть ли у пользователя эта роль
                if role in member.roles:
                    boxes_user_has[box_id].append(role)
                
                if should_have_role:
                    boxes_user_should_have[box_id].append(role)
            
            # Обрабатываем каждый бокс
            for box_id in set(list(boxes_user_should_have.keys()) + list(boxes_user_has.keys())):
                should_have_roles = boxes_user_should_have.get(box_id, [])
                has_roles = boxes_user_has.get(box_id, [])
                
                if should_have_roles:
                    # Пользователь должен иметь роли из этого бокса
                    # Удаляем все роли из других боксов
                    for other_box_id, other_roles in boxes_user_has.items():
                        if other_box_id != box_id:
                            for role in other_roles:
                                if role not in roles_to_remove:
                                    roles_to_remove.append(role)
                    
                    # Добавляем нужные роли из текущего бокса
                    for role in should_have_roles:
                        if role not in member.roles and role not in roles_to_add:
                            roles_to_add.append(role)
                    
                    # Удаляем ненужные роли из текущего бокса
                    for role in has_roles:
                        if role not in should_have_roles and role not in roles_to_remove:
                            roles_to_remove.append(role)
                else:
                    # Пользователь не должен иметь роли из этого бокса
                    for role in has_roles:
                        if role not in roles_to_remove:
                            roles_to_remove.append(role)
            
            try:
                if roles_to_add:
                    await member.add_roles(*roles_to_add)
                    roles_success = True
                    guild_updated = True
                if roles_to_remove:
                    await member.remove_roles(*roles_to_remove)
                    roles_success = True
                    guild_updated = True
            except Exception as e:
                print(f"Error updating roles in {guild.name}: {e}")
        
        if roles_success:
            total_role_updates += 1
        
        if guild_updated:
            total_guilds_updated += 1
    
    embed = discord.Embed(
        title="🔄 Обновление профиля",
        description=f"Обновление профиля для {target_user.mention}",
        color=0x32cd32
    )
    
    nickname_status = "✅ Обновлен" if total_nickname_updates > 0 else "❌ Не обновлен"
    roles_status = "✅ Обновлены" if total_role_updates > 0 else "❌ Не обновлены"
    
    embed.add_field(name="Никнейм", value=nickname_status, inline=True)
    embed.add_field(name="Роли", value=roles_status, inline=True)
    
    embed.set_footer(text="ИВК Бот | update")
    
    await ctx.reply(embed=embed)

@bot.command(name='check')
async def check(ctx, *, user_input=None):
    target_discord_id = None
    roblox_user = None
    
    if not user_input:
        verified_users = load_data(VERIFIED_USERS_FILE)
        if str(ctx.author.id) in verified_users:
            target_discord_id = ctx.author.id
            roblox_id = verified_users[str(ctx.author.id)]["roblox_id"]
            roblox_user = await get_roblox_user_by_id(roblox_id)
            if roblox_user:
                roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
        else:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Вы не верифицированы. Используйте `;verify` сначала.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | check")
            await ctx.reply(embed=embed)
            return
    else:
        try:
            if user_input.startswith('<@') and user_input.endswith('>'):
                discord_id = int(user_input[2:-1].replace('!', ''))
                target_discord_id = discord_id
                verified_users = load_data(VERIFIED_USERS_FILE)
                if str(discord_id) in verified_users:
                    roblox_id = verified_users[str(discord_id)]["roblox_id"]
                    roblox_user = await get_roblox_user_by_id(roblox_id)
                    if roblox_user:
                        roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
            elif user_input.isdigit():
                discord_id = int(user_input)
                member = ctx.guild.get_member(discord_id)
                if member:
                    target_discord_id = discord_id
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    if str(discord_id) in verified_users:
                        roblox_id = verified_users[str(discord_id)]["roblox_id"]
                        roblox_user = await get_roblox_user_by_id(roblox_id)
                        if roblox_user:
                            roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
                else:
                    roblox_user = await get_roblox_user_by_id(int(user_input))
                    if roblox_user:
                        roblox_user = {"id": int(user_input), "name": roblox_user.get("name")}
                        verified_users = load_data(VERIFIED_USERS_FILE)
                        for discord_id, data in verified_users.items():
                            if str(data.get("roblox_id")) == user_input:
                                target_discord_id = int(discord_id)
                                break
            else:
                roblox_data = await get_roblox_user_by_username(user_input)
                if roblox_data:
                    roblox_user = {"id": roblox_data.get("Id"), "name": roblox_data.get("Username")}
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    for discord_id, data in verified_users.items():
                        if data.get("roblox_username", "").lower() == user_input.lower():
                            target_discord_id = int(discord_id)
                            break
                else:
                    member = discord.utils.get(ctx.guild.members, name=user_input)
                    if member:
                        target_discord_id = member.id
                        verified_users = load_data(VERIFIED_USERS_FILE)
                        if str(member.id) in verified_users:
                            roblox_id = verified_users[str(member.id)]["roblox_id"]
                            roblox_user = await get_roblox_user_by_id(roblox_id)
                            if roblox_user:
                                roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
        except Exception as e:
            print(f"Error in check command: {e}")
    
    if not roblox_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден или не верифицирован.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | check")
        await ctx.reply(embed=embed)
        return
    
    user_groups = await get_roblox_user_groups(roblox_user["id"])
    
    # Определяем порядок групп
    GROUP_ORDER = [35524446, 17379499, 35719413, 709898371, 35787883]
    
    # Создаем словарь групп пользователя для быстрого поиска
    user_groups_dict = {group["group"]["id"]: group for group in user_groups}
    
    # Сортируем группы в нужном порядке
    connected_user_groups = []
    for group_id in GROUP_ORDER:
        if group_id in user_groups_dict and str(group_id) in PREDEFINED_GROUPS:
            connected_user_groups.append(user_groups_dict[group_id])
    
    embed = discord.Embed(
        title=f"{roblox_user['name']}'а Информация",
        color=0x3498db
    )
    
    # Получаем headshot изображение
    headshot_url = await get_roblox_user_headshot(roblox_user["id"], "150x150")
    if headshot_url:
        embed.set_thumbnail(url=headshot_url)
    
    embed.add_field(name="Игрок", value=f"[{roblox_user['name']}](https://www.roblox.com/users/{roblox_user['id']}/profile) ({roblox_user['id']})", inline=False)
    
    if target_discord_id:
        member = ctx.guild.get_member(target_discord_id)
        if member:
            embed.add_field(name="Discord", value=f"{member.mention} ({target_discord_id})", inline=False)
        else:
            embed.add_field(name="Discord", value=f"<@{target_discord_id}> ({target_discord_id})", inline=False)
    
    # Получаем актуальный статус наказаний
    status_info = await get_user_punishment_status(target_discord_id, ctx.guild)
    embed.add_field(name="Статус", value=status_info, inline=False)

    embed.add_field(name="\u200b", value="\u200b", inline=False)
    
    if connected_user_groups:
        # Добавляем заголовок без пустого значения
        embed.add_field(name="Участие в Группах Коммьюнити", value="", inline=False)
        
        # Добавляем группы как inline поля в строгом порядке
        for group in connected_user_groups:
            group_id = group["group"]["id"]
            group_name = group["group"]["name"]
            role_name = group["role"]["name"]
            role_rank = group["role"]["rank"]
            
            embed.add_field(
                name=f"{group_name} ({group_id})", 
                value=f"{role_name} ({role_rank})", 
                inline=True
            )
        
        # Если количество групп нечетное, добавляем пустое поле для выравнивания
        if len(connected_user_groups) % 3 == 1:
            embed.add_field(name="\u200b", value="\u200b", inline=True)
            embed.add_field(name="\u200b", value="\u200b", inline=True)
        elif len(connected_user_groups) % 3 == 2:
            embed.add_field(name="\u200b", value="\u200b", inline=True)
            
    else:
        embed.add_field(name="Участие в Группах Коммьюнити", value="Не состоит ни в одной подключенной группе", inline=False)
    
    embed.set_footer(text="ИВК Бот | check")
    
    await ctx.reply(embed=embed)
    
@bot.command(name='bgcheck')
async def bgcheck(ctx, *, user_input=None):
    target_discord_id = None
    roblox_user = None
    
    if not user_input:
        verified_users = load_data(VERIFIED_USERS_FILE)
        if str(ctx.author.id) in verified_users:
            target_discord_id = ctx.author.id
            roblox_id = verified_users[str(ctx.author.id)]["roblox_id"]
            roblox_user = await get_roblox_user_by_id(roblox_id)
            if roblox_user:
                roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
        else:
            embed = discord.Embed(
                title="❌ Ошибка",
                description="Вы не верифицированы. Используйте `;verify` сначала.",
                color=0xe74c3c
            )
            embed.set_footer(text="ИВК Бот | bgcheck")
            await ctx.reply(embed=embed)
            return
    else:
        try:
            if user_input.startswith('<@') and user_input.endswith('>'):
                discord_id = int(user_input[2:-1].replace('!', ''))
                target_discord_id = discord_id
                verified_users = load_data(VERIFIED_USERS_FILE)
                if str(discord_id) in verified_users:
                    roblox_id = verified_users[str(discord_id)]["roblox_id"]
                    roblox_user = await get_roblox_user_by_id(roblox_id)
                    if roblox_user:
                        roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
            elif user_input.isdigit():
                discord_id = int(user_input)
                member = ctx.guild.get_member(discord_id)
                if member:
                    target_discord_id = discord_id
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    if str(discord_id) in verified_users:
                        roblox_id = verified_users[str(discord_id)]["roblox_id"]
                        roblox_user = await get_roblox_user_by_id(roblox_id)
                        if roblox_user:
                            roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
                else:
                    roblox_user = await get_roblox_user_by_id(int(user_input))
                    if roblox_user:
                        roblox_user = {"id": int(user_input), "name": roblox_user.get("name")}
                        verified_users = load_data(VERIFIED_USERS_FILE)
                        for discord_id, data in verified_users.items():
                            if str(data.get("roblox_id")) == user_input:
                                target_discord_id = int(discord_id)
                                break
            else:
                roblox_data = await get_roblox_user_by_username(user_input)
                if roblox_data:
                    roblox_user = {"id": roblox_data.get("Id"), "name": roblox_data.get("Username")}
                    verified_users = load_data(VERIFIED_USERS_FILE)
                    for discord_id, data in verified_users.items():
                        if data.get("roblox_username", "").lower() == user_input.lower():
                            target_discord_id = int(discord_id)
                            break
                else:
                    member = discord.utils.get(ctx.guild.members, name=user_input)
                    if member:
                        target_discord_id = member.id
                        verified_users = load_data(VERIFIED_USERS_FILE)
                        if str(member.id) in verified_users:
                            roblox_id = verified_users[str(member.id)]["roblox_id"]
                            roblox_user = await get_roblox_user_by_id(roblox_id)
                            if roblox_user:
                                roblox_user = {"id": roblox_id, "name": roblox_user.get("name")}
        except Exception as e:
            print(f"Error in bgcheck command: {e}")
    
    if not roblox_user:
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Пользователь не найден или не верифицирован.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | bgcheck")
        await ctx.reply(embed=embed)
        return
    
    roblox_id = roblox_user["id"]
    past_names = await get_roblox_user_past_names(roblox_id)
    friends_count = await get_roblox_user_friends_count(roblox_id)
    followers_count = await get_roblox_user_followers_count(roblox_id)
    is_premium = await get_roblox_user_premium_status(roblox_id)
    creation_date = await get_user_creation_date(roblox_id)
    account_age_days = calculate_account_age_days(creation_date) if creation_date else 0
    
    user_groups = await get_roblox_user_groups(roblox_id)
    
    # Определяем порядок групп
    GROUP_ORDER = [35524446, 17379499, 35719413, 709898371, 35787883]
    
    # Создаем словарь групп пользователя для быстрого поиска
    user_groups_dict = {group["group"]["id"]: group for group in user_groups}
    
    # Сортируем группы в нужном порядке
    connected_user_groups = []
    for group_id in GROUP_ORDER:
        if group_id in user_groups_dict and str(group_id) in PREDEFINED_GROUPS:
            connected_user_groups.append(user_groups_dict[group_id])
    
    embed = discord.Embed(
        title=f"Расширенная Проверка | {roblox_user['name']}",
        color=0x32cd32
    )
    
    embed.add_field(name="Никнейм", value=roblox_user['name'], inline=True)
    embed.add_field(name="Прошлые Имена", value=", ".join(past_names[:5]) if past_names else "Нет", inline=True)
    embed.add_field(name="ID", value=str(roblox_id), inline=True)
    
    embed.add_field(name="Premium", value="ДА" if is_premium else "НЕТ", inline=True)
    embed.add_field(name="Ссылка на Roblox Profile", value=f"[Нажми Сюда](https://www.roblox.com/users/{roblox_id}/profile)", inline=True)
    
    if target_discord_id:
        member = ctx.guild.get_member(target_discord_id)
        if member:
            embed.add_field(name="Verified Discord", value=f"ДА ({member.mention} - {target_discord_id})", inline=True)
        else:
            embed.add_field(name="Verified Discord", value=f"ДА (<@{target_discord_id}> - {target_discord_id})", inline=True)
    else:
        embed.add_field(name="Verified Discord", value="НЕТ", inline=True)

    # Форматируем возраст аккаунта
    age_display = "Неизвестно"
    if creation_date:
        try:
            timestamp = int(datetime.fromisoformat(creation_date.replace('Z', '+00:00')).timestamp())
            age_display = f"{account_age_days} (<t:{timestamp}:F>)"
        except:
            age_display = f"{account_age_days} дней"
    
    embed.add_field(name="Статистика", value=f"**•** Друзья: {friends_count}\n**•** Подписчики: {followers_count}\n**•** Возраст: {age_display}", inline=False)

    # Получаем актуальный статус наказаний
    status_info = await get_user_punishment_status(target_discord_id, ctx.guild)
    embed.add_field(name="Статус", value=status_info, inline=False)

    # Добавляем проверку черных списков
    trello_board_url = "https://trello.com/b/IV6uztIu/%D0%B8%D0%B3%D1%80%D0%B0-%D0%B2-%D0%BA%D0%B0%D0%BB%D1%8C%D0%BC%D0%B0%D1%80%D0%B0-%D0%B4%D0%BE%D1%81%D0%BA%D0%B0-%D1%87%D1%91%D1%80%D0%BD%D1%8B%D1%85-%D1%81%D0%BF%D0%B8%D1%81%D0%BA%D0%BE%D0%B2-trello"
    board_id = trello_board_url.split('/')[-2]
    roblox_username = roblox_user["name"]
    
    try:
        trello_data = await fetch_with_aiohttp(f"https://api.trello.com/1/boards/{board_id}/cards?fields=name,url,labels,idList")
        lists_data = await fetch_with_aiohttp(f"https://api.trello.com/1/boards/{board_id}/lists?fields=name,id")
        
        lists_map = {list_data['id']: list_data['name'] for list_data in lists_data}
        
        blacklist_entries = []
        if trello_data and lists_data:
            for card in trello_data:
                if roblox_username.lower() in card['name'].lower():
                    list_name = lists_map.get(card['idList'], "Неизвестный список")
                    labels = ", ".join([label['name'] for label in card['labels'] if label.get('name')]) if card.get('labels') else "Нет меток"
                    blacklist_entries.append(f"[{list_name} | {labels}]({card['url']})")
        
        if blacklist_entries:
            embed.add_field(
                name="Чёрные Списки",
                value="\n".join(blacklist_entries),
                inline=False
            )
        else:
            embed.add_field(
                name="Чёрные Списки",
                value="-",
                inline=False
            )
    except Exception:
        embed.add_field(
            name="Чёрные Списки",
            value="-",
            inline=False
        )

    embed.add_field(name="\u200b", value="\u200b", inline=False)

    if connected_user_groups:
        # Добавляем заголовок без пустого значения
        embed.add_field(name="Участие в Группах Коммьюнити", value="", inline=False)
        
        # Добавляем группы как inline поля в строгом порядке
        for group in connected_user_groups:
            group_id = group["group"]["id"]
            group_name = group["group"]["name"]
            role_name = group["role"]["name"]
            role_rank = group["role"]["rank"]
            
            embed.add_field(
                name=f"{group_name} ({group_id})", 
                value=f"{role_name} ({role_rank})", 
                inline=True
            )
        
        # Если количество групп нечетное, добавляем пустое поле для выравнивания
        if len(connected_user_groups) % 3 == 1:
            embed.add_field(name="\u200b", value="\u200b", inline=True)
            embed.add_field(name="\u200b", value="\u200b", inline=True)
        elif len(connected_user_groups) % 3 == 2:
            embed.add_field(name="\u200b", value="\u200b", inline=True)
            
    else:
        embed.add_field(name="Участие в Группах Коммьюнити", value="Не состоит ни в одной подключенной группе", inline=False)
    
    embed.set_footer(text="ИВК Бот | bgcheck")
    
    await ctx.reply(embed=embed)

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    
    if isinstance(error, commands.MissingPermissions):
        embed = discord.Embed(
            title="❌ Ошибка",
            description="У вас недостаточно прав для выполнения этой команды.",
            color=0xe74c3c
        )
        embed.set_footer(text="ИВК Бот | error")
        await ctx.reply(embed=embed)
        return
    
    embed = discord.Embed(
        title="❌ Ошибка",
        description=f"Произошла ошибка при выполнении команды: {str(error)}",
        color=0xe74c3c
    )
    embed.set_footer(text="ИВК Бот | error")
    await ctx.reply(embed=embed)
    
    print(f"Command error: {error}")

bot.run(DISCORD_TOKEN)