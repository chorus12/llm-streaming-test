#!/usr/bin/env python3
"""
Locust нагрузочное тестирование vLLM с SSE стримингом
Основан на коде test_streaming_v4.py
"""

import requests
import json
import time
import yaml
from dotenv import load_dotenv
import os
import random
from sseclient import SSEClient
from locust import HttpUser, task, events, tag
from datetime import datetime
from utils import (
    THINK_TOKEN_START,
    THINK_TOKEN_END,
    load_config,
    get_random_question,
    is_think_present,
    is_think_active,
)

# Отключаем SSL предупреждения
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class VLLMUser(HttpUser):
    """Пользователь для тестирования vLLM API через SSE"""
    
    # Фиктивный host для Locust (реальный URL берется из config.yaml)
    host = "https://dummy-host"

    def on_start(self):
        """Инициализация пользователя - загрузка конфигурации"""
        self.config, self.token = load_config("config/test-config.yaml")
        self.model_config = self.config["model_config"]

    @task
    @tag("vllm_streaming")
    def vllm_streaming_request(self):
        """
        Основная таска - SSE стриминговый запрос к vLLM
        """
        # Выбираем случайный вопрос
        theme, question = get_random_question(self.config)

        # Готовим запрос
        payload = {
            "model": self.model_config["model_name"],
            "messages": [
                {"role": "system", "content": self.model_config["system_message"]},
                {"role": "user", "content": question},
            ],
            "max_tokens": self.model_config["max_tokens"],
            "temperature": self.model_config["temperature"],
            "stream": True,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }

        # Отметка времени старта запроса
        request_start_time = time.time()

        try:
            # Делаем запрос напрямую через requests (не через self.client)
            # так как SSEClient требует stream=True
            response = requests.post(
                self.model_config["endpoint_url"],
                headers=headers,
                json=payload,
                stream=True,
                timeout=180,  # Увеличиваем с 60 до 180 секунд
                verify=False,  # Игнорируем SSL сертификаты
            )

            response.raise_for_status()
            response.encoding = "utf-8"

            # Объявляем метрики
            first_token_time = None
            first_content_token_time = None
            total_tokens = 0
            content_tokens = 0
            response_content = ""

            # Обрабатываем ответ через SSEClient
            client = SSEClient(response)

            for event in client.events():
                if event.data == "[DONE]":
                    break

                # Разбираем ответ
                try:
                    chunk = json.loads(event.data)
                except json.JSONDecodeError:
                    continue

                # Забираем содержимое ответа
                choices = chunk.get("choices", [])
                if not choices:
                    continue

                delta = choices[0].get("delta", {})
                content = delta.get("content", "")

                if content:  # Непустой content - это чанк/токен стриминга
                    # Записываем время первого токена (любого)
                    if first_token_time is None:
                        first_token_time = time.time()

                    total_tokens += 1
                    response_content += content

                    # Логика для контентных токенов (исключая размышления)
                    if not is_think_present(response_content):
                        if first_content_token_time is None:
                            first_content_token_time = time.time()
                        content_tokens += 1
                    elif is_think_active(response_content):
                        pass  # Находимся в режиме размышления
                    elif THINK_TOKEN_END in content:
                        pass  # Процесс размышления только завершился
                    elif not first_content_token_time:
                        # Получили первый токен ответа (не размышления)
                        first_content_token_time = time.time()
                        content_tokens += 1
                    else:
                        # Получили второй+ регулярный токен
                        content_tokens += 1

            # Финальные метрики
            request_end_time = time.time()
            total_request_time = request_end_time - request_start_time

            # Рассчитываем метрики
            time_to_first_token = (
                first_token_time - request_start_time if first_token_time else 0
            )
            time_to_first_content_token = (
                first_content_token_time - request_start_time
                if first_content_token_time
                else 0
            )

            try:
                content_tokens_per_second = (
                    content_tokens / (request_end_time - first_content_token_time)
                    if first_content_token_time
                    else 0
                )
            except (ZeroDivisionError, TypeError):
                content_tokens_per_second = 0

            try:
                total_tokens_per_second = (
                    total_tokens / (request_end_time - first_token_time)
                    if first_token_time
                    else 0
                )
            except (ZeroDivisionError, TypeError):
                total_tokens_per_second = 0

            think_tokens = total_tokens - content_tokens
            response_length_chars = len(response_content)

            # Отправляем основную метрику в Locust
            events.request.fire(
                request_type="SSE",
                name="vllm_streaming",
                response_time=total_request_time * 1000,  # в миллисекундах
                response_length=response_length_chars,
                response=None,
                context={},
                exception=None,
                start_time=request_start_time,
                url=self.model_config["endpoint_url"],
            )

            # Отправляем кастомные метрики
            events.request.fire(
                request_type="METRIC",
                name="time_to_first_token",
                response_time=time_to_first_token * 1000,
                response_length=0,
                response=None,
                context={},
                exception=None,
                start_time=request_start_time,
                url="time_to_first_token",
            )

            events.request.fire(
                request_type="METRIC",
                name="time_to_first_content_token",
                response_time=time_to_first_content_token * 1000,
                response_length=0,
                response=None,
                context={},
                exception=None,
                start_time=request_start_time,
                url="time_to_first_content_token",
            )

            events.request.fire(
                request_type="METRIC",
                name="content_tokens_per_second",
                response_time=content_tokens_per_second,
                response_length=content_tokens,
                response=None,
                context={},
                exception=None,
                start_time=request_start_time,
                url="content_tokens_per_second",
            )

            events.request.fire(
                request_type="METRIC",
                name="total_tokens_per_second",
                response_time=total_tokens_per_second,
                response_length=total_tokens,
                response=None,
                context={},
                exception=None,
                start_time=request_start_time,
                url="total_tokens_per_second",
            )

        except requests.RequestException as e:
            # Отправляем ошибку в Locust
            events.request.fire(
                request_type="SSE",
                name="vllm_streaming",
                response_time=(time.time() - request_start_time) * 1000,
                response_length=0,
                response=None,
                context={},
                exception=e,
                start_time=request_start_time,
                url=self.model_config["endpoint_url"],
            )
        except Exception as e:
            # Отправляем любую другую ошибку в Locust
            events.request.fire(
                request_type="SSE",
                name="vllm_streaming",
                response_time=(time.time() - request_start_time) * 1000,
                response_length=0,
                response=None,
                context={},
                exception=e,
                start_time=request_start_time,
                url=self.model_config["endpoint_url"],
            )
