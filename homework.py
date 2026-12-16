import json
import logging
import os
import random
import sys
import time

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


logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def check_tokens():
    """Проверяет, что доступны все обязательные переменные окружения."""
    tokens = {
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID,
    }
    missing = [name for name, value in tokens.items() if not value]
    for name in missing:
        logger.critical(
            f'Отсутствует обязательная переменная окружения: {name}'
        )
    return not missing


def send_message(vk, message):
    """Отправляет сообщение в VK-чат пользователя."""
    try:
        vk.messages.send(
            user_id=int(VK_USER_ID),
            message=message,
            random_id=random.randint(0, 100000),
        )
    except vk_api.exceptions.ApiError as error:
        logger.error(f'Сбой при отправке сообщения в VK: {error}')
    else:
        logger.debug(f'Бот отправил сообщение "{message}"')


def get_api_answer(timestamp):
    """Делает запрос к API и возвращает ответ, приведённый к типам Python."""
    payload = {'from_date': timestamp}
    try:
        response = requests.get(ENDPOINT, headers=HEADERS, params=payload)
    except requests.RequestException as error:
        raise ConnectionError(
            f'Ошибка при запросе к эндпоинту {ENDPOINT}: {error}'
        )
    if response.status_code != 200:
        raise ConnectionError(
            f'Эндпоинт {ENDPOINT} недоступен. '
            f'Код ответа API: {response.status_code}'
        )
    try:
        return response.json()
    except json.JSONDecodeError:
        raise ValueError('Ответ API не удалось привести к типам данных Python')


def check_response(response):
    """Проверяет соответствие ответа API ожидаемой структуре."""
    if not isinstance(response, dict):
        raise TypeError('Ответ API должен быть словарём')
    homeworks = response.get('homeworks')
    if homeworks is None:
        raise KeyError('В ответе API отсутствует ключ "homeworks"')
    if not isinstance(homeworks, list):
        raise TypeError('В ответе API homeworks должен быть списком')
    return homeworks


def parse_status(homework):
    """Извлекает статус работы и формирует сообщение для отправки."""
    if not isinstance(homework, dict):
        raise TypeError('Элемент списка homeworks не является словарём')
    try:
        homework_name = homework['homework_name']
        status = homework['status']
    except KeyError as error:
        raise KeyError(f'В информации о работе нет ожидаемого ключа: {error}')
    if status not in HOMEWORK_VERDICTS:
        logger.error(f'Неожиданный статус домашней работы: {status}')
        raise ValueError(f'Неожиданный статус домашней работы: {status}')
    verdict = HOMEWORK_VERDICTS[status]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    if not check_tokens():
        logger.critical('Программа принудительно остановлена.')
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
            if homeworks:
                for homework in homeworks:
                    message = parse_status(homework)
                    send_message(vk, message)
            else:
                logger.debug('В ответе отсутствуют новые статусы')
            timestamp = response.get('current_date', timestamp)
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logger.exception(message)
            if message != last_error:
                send_message(vk, message)
                last_error = message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
