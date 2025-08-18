#!/usr/bin/env python3
"""
Тестирование vLLM на производительность через SSE

from sseclient import SSEClient

response = requests.post(url, json=payload, stream=True)
for event in SSEClient(response).events():
    if event.data == '[DONE]':
        break
    data = json.loads(event.data)
"""

import requests
import json
import time
from dotenv import load_dotenv
from sseclient import SSEClient
import argparse
from traceback import print_exc
from datetime import datetime
from utils import (
    THINK_TOKEN_START,
    THINK_TOKEN_END,
    load_config,
    get_random_question,
    is_think_present,
    is_think_active,
)


# Словарь метрик
metrics_dict = {
    "total_request_time": {"name": "Общее время запроса", "value": 0},
    "time_to_first_token": {"name": "Время до первого токена", "value": 0},
    "time_to_first_content_token": {
        "name": "Время до первого контентного токена",
        "value": 0,
    },
    "content_tokens_per_second": {"name": "Контентных токенов в секунду", "value": 0},
    "total_tokens_per_second": {"name": "Всего токенов в секунду", "value": 0},
    "total_tokens": {"name": "Общее количество токенов", "value": 0},
    "content_tokens": {"name": "Контентные токены (исключая <think>)", "value": 0},
    "response_length_chars": {"name": "Длина ответа в символах", "value": 0},
    "think_tokens": {"name": "Токены размышлений", "value": 0},
    "request_start_time": {"name": "Время начала запроса", "value": time.time()},
    "request_end_time": {"name": "Время окончания запроса", "value": time.time()},
}


def test_streaming_response(
    config_path: str, metrics_dict: dict
) -> tuple[dict, str]:
    """
    Проверка связи с vllm endpoing при помощи SSEClient
    Возвращает словарь с метриками и ответ LLM
    """
    def get_first_token_time(request_start_time):
        # получить время до генерации первого токена
        first_content_token_time = time.time()
        time_to_first_content = first_content_token_time - request_start_time
        print(f"   Получили первый выходной токен. Время: {time_to_first_content:.3f}s")
        return first_content_token_time

    print("Тестируем vLLM в режиме стриминга токенов")
    print("=" * 70)

    print("Загружаем конфигурацию ...")
    config, token = load_config(config_path)

    print("Выбираем случайный вопрос...")
    theme, question = get_random_question(config)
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

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}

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
            verify=False
        )

        response.raise_for_status()
        response.encoding = "utf-8"

        print(f"   Response status: {response.status_code}")
        print(f"   Content-Type: {response.headers.get('content-type', 'unknown')}")

        # Объявляем метрики
        first_token_time = None
        first_content_token_time = None  # Исключаем <think> токен
        total_tokens = 0
        content_tokens = 0  # Исключаем <think> токен
        response_content = ""

        print("\n  Разбираем ответ через SSEClient...")

        client = SSEClient(response)

        for event in client.events():

            if event.data == "[DONE]":
                print("\n\n   Завершили прием ответа маркером [DONE]\n\n")
                break

            # Разбираем ответ
            try:
                # пример ответа
                # {'id': 'chatcmpl-393', 'object': 'chat.completion.chunk', 'created': 1755020322, 'model': 'qwen3:32b', 'system_fingerprint': 'fp_ollama',
                # 'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': 'х'}, 'finish_reason': None}]}
                chunk = json.loads(event.data)
            except json.JSONDecodeError:
                print("Не смогли разобрать кусочек стримингового ответа")
                continue

            # Забираем содержимое ответа
            choices = chunk.get("choices", [])
            if not choices:
                print("В ответе нет содержимого")
                continue

            delta = choices[0].get("delta", {})
            content = delta.get("content", "")

            if content:  # Непустой content - это чанк/токен стриминга
                # Записываем время первого токена (любого)
                if first_token_time is None:
                    first_token_time = time.time()
                    time_to_first_token = first_token_time - request_start_time
                    print(
                        f"   Получили первый токен. Время: {time_to_first_token:.3f}s"
                    )

                total_tokens += 1
                response_content += content

                # Если модель без размышлений, то ловим время первого токена
                if not is_think_present(response_content):
                    first_content_token_time = get_first_token_time(request_start_time)
                # Если модель размышляет, то смотрим активен ли процесс размышления
                elif is_think_active(response_content):
                    pass
                # если процесс размышления только завершился, т.е. текущий токен == THINK_TOKEN_END
                elif THINK_TOKEN_END in content:
                    pass
                # получили первый токент ответа (не размышления)
                elif not first_content_token_time:
                    first_content_token_time = get_first_token_time(request_start_time)
                    content_tokens += 1
                # получили второй+ регулярный токен
                else:
                    content_tokens += 1

                if total_tokens <= 5:
                    print(f"   Токен #{total_tokens}: {content}")
                elif total_tokens == 6:
                    print("   ... (продолжаем генерацию)")
                    print(content, end="")
                else:
                    print(content, end="")

        # Финальные метрики
        request_end_time = time.time()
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
        except ValueError:
            metrics_dict["content_tokens_per_second"]["value"] = None
        try:
            metrics_dict["total_tokens_per_second"]["value"] = total_tokens / (
                request_end_time - first_token_time
            )
        except ValueError:
            metrics_dict["total_tokens_per_second"]["value"] = None
        metrics_dict["total_tokens"]["value"] = total_tokens
        metrics_dict["content_tokens"]["value"] = content_tokens
        metrics_dict["think_tokens"]["value"] = total_tokens - content_tokens
        metrics_dict["response_length_chars"]["value"] = len(response_content)

    except requests.RequestException as e:
        print(f" Сбой выполнения запроса с исключением: {e}")
        return False
    except Exception as e:
        print(f" Что-то пошло не так: {e}")
        print_exc()
        return False

    return metrics_dict, response_content


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="config/test-config.yaml",
        type=str,
        help="Путь до файла конфигурации",
    )
    args = parser.parse_args()
    args = vars(args)

    metrics_dict, response_content = test_streaming_response(
        args["config"], metrics_dict
    )

    def format_value(value):
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(value, float):
            return f"{value:.3f}"
        else:
            return str(value)

    #  печатаем статистику по метрикам
    max_len = max(len(item["name"]) for item in metrics_dict.values())
    print(
        *[
            f"{data['name'].ljust(max_len)}: {format_value(data['value'])}"
            for data in metrics_dict.values()
        ],
        sep="\n",
    )
