import json
import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv

load_dotenv()


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

RETRY_PERIOD = 600
ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}

HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


logger = logging.getLogger(__name__)


class BotError(Exception):
    """Базовое исключение для ошибок работы бота."""


class MissingTokensError(BotError):
    """Отсутствуют обязательные переменные окружения."""


class APIResponseError(BotError):
    """Ответ API отличается от ожидаемого."""


def check_tokens():
    """Проверяет, что доступны все обязательные переменные окружения."""
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID,
    }
    missing = [name for name, value in tokens.items() if not value]
    if missing:
        raise MissingTokensError(
            f'Отсутствуют обязательные переменные окружения: '
            f'{", ".join(missing)}'
        )


def send_message(vk, message):
    """Отправляет сообщение в VK-чат. Возвращает True при успехе."""
    try:
        vk.messages.send(
            user_id=int(VK_USER_ID),
            message=message,
            random_id=random.randint(0, 100000),
        )
    except (vk_api.exceptions.ApiError, requests.RequestException) as error:
        logger.error(f'Сбой при отправке сообщения в VK: {error}')
        return False
    logger.debug(f'Бот отправил сообщение "{message}"')
    return True


def get_api_answer(timestamp):
    """Делает запрос к API и возвращает ответ, приведённый к типам Python."""
    payload = {'from_date': timestamp}
    safe_headers = {'Authorization': f'OAuth {PRACTICUM_TOKEN[:4]}***'}
    logger.debug(
        f'Запрос к API: адрес {ENDPOINT}, заголовки {safe_headers}, '
        f'параметры {payload}'
    )
    try:
        response = requests.get(ENDPOINT, headers=HEADERS, params=payload)
    except requests.RequestException as error:
        raise ConnectionError(
            f'Ошибка при запросе к эндпоинту {ENDPOINT}: {error}'
        )
    if response.status_code != HTTPStatus.OK:
        raise APIResponseError(
            f'{ENDPOINT} ответил со статус-кодом {response.status_code}, '
            f'ожидался {HTTPStatus.OK}'
        )
    try:
        return response.json()
    except json.JSONDecodeError:
        raise APIResponseError(
            'Ответ API не удалось привести к типам данных Python'
        )


def check_response(response):
    """Проверяет соответствие ответу API ожидаемой структуре."""
    if not isinstance(response, dict):
        raise TypeError(
            f'В ответе API ожидался словарь, получен {type(response).__name__}'
        )
    homeworks = response.get('homeworks')
    if homeworks is None:
        raise KeyError('В ответе API отсутствует ключ "homeworks"')
    if not isinstance(homeworks, list):
        raise TypeError(
            f'В ответе API "homeworks" должен быть списком, '
            f'получен {type(homeworks).__name__}'
        )
    if 'current_date' not in response:
        raise KeyError('В ответе API отсутствует ключ "current_date"')
    return homeworks


def parse_status(homework):
    """Извлекает статус работы и формирует сообщение для отправки."""
    if not isinstance(homework, dict):
        raise TypeError(
            f'Элемент списка "homeworks" должен быть словарём, '
            f'получен {type(homework).__name__}'
        )
    try:
        homework_name = homework['homework_name']
        status = homework['status']
    except KeyError as error:
        raise KeyError(f'В информации о работе нет ожидаемого ключа: {error}')
    if status not in HOMEWORK_VERDICTS:
        raise ValueError(f'Неожиданный статус домашней работы: {status}')
    verdict = HOMEWORK_VERDICTS[status]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    try:
        check_tokens()
    except MissingTokensError as error:
        logger.critical(f'Программа принудительно остановлена: {error}')
        sys.exit(1)

    logger.debug('Бот запущен')
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    last_error = ''

    while True:
        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)
            if not homeworks:
                logger.debug('В ответе отсутствуют новые статусы')
                timestamp = response['current_date']
            else:
                all_sent = True
                for homework in homeworks:
                    message = parse_status(homework)
                    if not send_message(vk, message):
                        all_sent = False
                if all_sent:
                    timestamp = response['current_date']
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logger.exception(message)
            if message != last_error:
                send_message(vk, message)
                last_error = message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s [%(levelname)s] %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    main()
# Тут сначала прописал через try main() с последующим принудительным
# завершением программы, если отсутствует какая-то переменная, но автотесты не
# проходили. Пришлось перености перехват внутрь main()
