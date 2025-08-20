import yaml
from dotenv import load_dotenv, find_dotenv
import os
import random
import time
import requests
from sseclient import SSEClient
import json
from datetime import datetime
from traceback import print_exc

# Отключаем SSL предупреждения
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


# Токены размышления
THINK_TOKEN_START = "<think>"
THINK_TOKEN_END = "</think>"
NO_REASON = "no-reason-is-present"
TEST_THEME = "Очень простые вопросы"


def load_config(config_path: str):
    """Подгружаем настройки из файла конфигурации и читаем токен из .env"""
    load_dotenv(find_dotenv())

    with open("config/test-config.yaml", "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    token = os.getenv("LLM_TOKEN")
    if not token:
        raise ValueError("LLM_TOKEN не найден в .env")
    config["model_config"]["token"] = token

    return config


def get_random_question(config, test_mode:bool=False):

    questions = config["questions"]["free_dialogue"]

    # Pick random theme
    if test_mode:
        theme = TEST_THEME
    else:
        theme = random.choice(list(questions.keys()))

    # Pick random question from theme
    question = random.choice(questions[theme])

    return theme, question


def is_think_present_fn(response: str) -> bool:
    # проверка того, что модель работает в режиме рассуждения
    return bool(response.count(THINK_TOKEN_START))


def is_think_active_fn(response: str) -> bool:
    # проверка того, что текущий ответ модели находится в состоянии активного рассуждения
    # т.е. токен THINK_TOKEN_START есть в ответе, но еще не пришел токен THINK_TOKEN_END
    return is_think_present_fn(response) and (not response.count(THINK_TOKEN_END))


def process_streaming_response(
    chunk: dict, response_content: str
) -> tuple[str, bool, bool]:
    """Выполняет парсинг чанка стримингового ответа LLM

    Args:
        chunk (dict): словать с чанком ответа (см. примеры ниже)
        response_content (str): накопленный до сего момента ответ

        пример ответа для qwen
        {'id': 'chatcmpl-393', 'object': 'chat.completion.chunk', 'created': 1755020322, 'model': 'qwen3:32b', 'system_fingerprint': 'fp_ollama',
        'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': 'х'}, 'finish_reason': None}]}

        прмер ответа для gpt-oss
        {"id":"chatcmpl-601","object":"chat.completion.chunk","created":1755684327,"model":"gpt-oss:20b","system_fingerprint":"fp_ollama",
        "choices":[{"index":0,"delta":{"role":"assistant","content":"","reasoning":"."},"finish_reason":null}]}

        {"id":"chatcmpl-601","object":"chat.completion.chunk","created":1755684329,"model":"gpt-oss:20b","system_fingerprint":"fp_ollama",
        "choices":[{"index":0,"delta":{"role":"assistant","content":"The"},"finish_reason":null}]}

        {"id":"chatcmpl-601","object":"chat.completion.chunk","created":1755684329,"model":"gpt-oss:20b","system_fingerprint":"fp_ollama",
        "choices":[{"index":0,"delta":{"role":"assistant","content":" capital"},"finish_reason":null}]}
    Returns:
        tuple[str,bool,bool]: текст чанка ответа, отвечает ли модель с рассуждением, активно ли рассуждение в настоящий момент
    """
    is_think_present: bool = False
    is_think_active: bool = False
    content_key = "content" # ключ по которому забираем содержимое ответа

    model: str = chunk.get("model", "other")

    choices = chunk.get("choices", [])
    if not choices:
        return "", False, False

    delta = choices[0].get("delta", {})

    if "gpt-oss" in model.lower():
        is_think_present = True
        is_think_active = True if delta.get("reasoning", NO_REASON) != NO_REASON else False
        if is_think_active:
            content_key = "reasoning" # у gpt-oss, когда идет размышление ключ content - пустой
    elif "qwen3" in model.lower():
        is_think_present = is_think_present_fn(response_content+delta.get(content_key,""))
        is_think_active = is_think_active_fn(response_content+delta.get(content_key,""))
    
    return delta.get(content_key,""), is_think_present, is_think_active


def run_one_streaming_request(config: dict, silent=True, test_mode=False) -> tuple[dict, str]:
    """Запускает SSE запрос к vLLM и парсит ответ, собирая метрики производительности

    Args:
        config (dict): словарь с конфигом тестов - загружается из config/test-config.yaml
                       и к нему добавляется llm_token из энвы
        silent (bool): выводить на печать результаты или нет

    Returns:
        tuple[dict, str]: словарь с метриками и текст ответа
    """

    # Словарь метрик
    metrics_dict = {
        "total_request_time": {"name": "Общее время запроса", "value": 0},
        "time_to_first_token": {"name": "Время до первого токена", "value": 0},
        "time_to_first_content_token": {
            "name": "Время до первого контентного токена",
            "value": 0,
        },
        "content_tokens_per_second": {
            "name": "Контентных токенов в секунду",
            "value": 0,
        },
        "total_tokens_per_second": {"name": "Всего токенов в секунду", "value": 0},
        "total_tokens": {"name": "Общее количество токенов", "value": 0},
        "content_tokens": {"name": "Контентные токены (исключая <think>)", "value": 0},
        "response_length_chars": {"name": "Длина ответа в символах", "value": 0},
        "think_tokens": {"name": "Токены размышлений", "value": 0},
        "chars_in_token": {"name": "Число символов в токене", "value": 0},
        "request_start_time": {"name": "Время начала запроса", "value": time.time()},
        "request_end_time": {"name": "Время окончания запроса", "value": time.time()},
    }

    if not silent:
        print("Тестируем vLLM в режиме стриминга токенов\n" + "=" * 70)

    if not silent:
        print("Выбираем случайный вопрос...")
    theme, question = get_random_question(config, test_mode)
    if not silent:
        print(f"   Тема: {theme}")
        print(f"   Вопрос: {question[:100]}...")

    #  Готовим запрос
    model_config = config["model_config"]

    payload = {
        "model": model_config["model_name"],
        "messages": [
            {"role": "system", "content": model_config["system_message"]},
            {"role": "user", "content": question},
        ],
        "max_tokens": model_config["max_tokens"],
        "temperature": model_config["temperature"],
        "stream": True,
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {model_config['token']}",
    }

    if not silent:
        print(f"\n Направляем стриминговый запрос в {model_config['endpoint_url']}")

    # отметка времени старта запроса
    request_start_time = time.time()

    try:
        response = requests.post(
            model_config["endpoint_url"],
            headers=headers,
            json=payload,
            stream=True,
            timeout=60,
            verify=False,
        )

        response.raise_for_status()
        response.encoding = "utf-8"

        if not silent:
            print(f"   Response status: {response.status_code}")
            print(f"   Content-Type: {response.headers.get('content-type', 'unknown')}")

        # Объявляем метрики
        first_token_time = None
        first_content_token_time = None  # Исключаем <think> токен
        total_tokens = 0
        content_tokens = 0  # Исключаем <think> токен
        response_content = ""

        client = SSEClient(response)

        for event in client.events():

            if event.data == "[DONE]":
                if not silent:
                    print("\n\n   Завершили прием ответа маркером [DONE]\n\n")
                break

            # Разбираем ответ
            try:
                chunk = json.loads(event.data)
            except json.JSONDecodeError:
                print("Не смогли разобрать кусочек стримингового ответа")
                continue

            content, is_think_present, is_think_active = process_streaming_response(
                chunk, response_content
            )

            # если ответ пустой - игнорируем и берем следующий чанк
            if not content:
                continue

            if content:  # Непустой content - это чанк/токен стриминга
                # Записываем время первого токена (любого)
                if first_token_time is None:
                    first_token_time = time.time()
                    time_to_first_token = first_token_time - request_start_time
                    if not silent:
                        print(
                            f"   Получили первый токен. Время: {time_to_first_token:.3f}s"
                        )

                total_tokens += 1
                response_content += content

                # ловим время первого токена с СОДЕРЖИМЫМ (когда уже завершилось размышление)
                # Если у нас нету времени первого токена с содержимым
                if not first_content_token_time:
                    # если модель без рассуждения - тогда время первого токена и токена с содержимым равны
                    if not is_think_present:
                        first_content_token_time = first_token_time
                        content_tokens = 1
                    # Если рассуждение присутствует и оно завершилось
                    elif is_think_present and (not is_think_active):
                        first_content_token_time = time.time()
                    else:
                        pass
                else:
                    content_tokens += 1

                if not silent:
                    if total_tokens <= 5:
                        print(f"   Токен #{total_tokens}: {content}")
                    elif total_tokens == 6:
                        print("   ... (продолжаем генерацию)")
                        print(content, end="")
                    else:
                        print(content, end="")

        # Финальные метрики
        request_end_time = time.time()
        # если до генерации ответа не дошло и были только рассуждения
        # то положим в ноль скорость генерации токенов содержания
        if not first_content_token_time:
            content_tokens = 0
            first_content_token_time = request_end_time - 0.0001

        metrics_dict["total_request_time"]["value"] = (
            request_end_time - request_start_time
        )
        metrics_dict["request_start_time"]["value"] = datetime.fromtimestamp(
            request_start_time
        )
        metrics_dict["request_end_time"]["value"] = datetime.fromtimestamp(
            request_end_time
        )
        metrics_dict["time_to_first_token"]["value"] = (
            first_token_time - request_start_time
        )
        metrics_dict["time_to_first_content_token"]["value"] = (
            first_content_token_time - request_start_time
        )
        try:
            metrics_dict["content_tokens_per_second"]["value"] = content_tokens / (
                request_end_time - first_content_token_time
            )
        except (ZeroDivisionError, TypeError, ValueError):
            metrics_dict["content_tokens_per_second"]["value"] = 0
        try:
            metrics_dict["total_tokens_per_second"]["value"] = total_tokens / (
                request_end_time - first_token_time
            )
        except (ZeroDivisionError, TypeError, ValueError):
            metrics_dict["total_tokens_per_second"]["value"] = 0

        metrics_dict["total_tokens"]["value"] = total_tokens
        metrics_dict["content_tokens"]["value"] = content_tokens
        metrics_dict["think_tokens"]["value"] = total_tokens - content_tokens
        metrics_dict["response_length_chars"]["value"] = len(response_content)
        metrics_dict["chars_in_token"]["value"] = round(
            len(response_content) / total_tokens, 1
        )

    except requests.RequestException as e:
        print(f" Сбой выполнения запроса с исключением: {e}")
        return False
    except Exception as e:
        print(f" Что-то пошло не так: {e}")
        print_exc()
        return False

    return metrics_dict, response_content
