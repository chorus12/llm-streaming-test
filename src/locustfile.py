#!/usr/bin/env python3
"""
Locust нагрузочное тестирование vLLM с SSE-стримингом
"""

import requests
import time
from locust import HttpUser, task, events, tag
from utils import run_one_streaming_request, load_config


class VLLMUser(HttpUser):
    """Пользователь для тестирования vLLM API через SSE"""
    
    # Фиктивный host для Locust (реальный URL берется из config.yaml)
    host = "https://dummy-host"

    def on_start(self):
        """Инициализация пользователя - загрузка конфигурации"""
        self.config = load_config("config/test-config.yaml")
        self.model_config = self.config.get('model_config')

    @task
    @tag("vllm_streaming")
    def vllm_streaming_request(self):
        """
        Основная таска - SSE стриминговый запрос к vLLM
        """

        try:
            request_start_time = time.time()
            metrics_dict, _ = run_one_streaming_request(self.config)

            # Отправляем основную метрику в Locust
            events.request.fire(
                request_type="SSE",
                name="vllm_streaming",
                response_time=metrics_dict["total_request_time"]["value"] * 1000,  # в миллисекундах
                response_length=metrics_dict["response_length_chars"]["value"],
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url=self.model_config["endpoint_url"],
            )

            # Отправляем кастомные метрики
            events.request.fire(
                request_type="METRIC",
                name="time_to_first_token",
                response_time=metrics_dict["time_to_first_token"]["value"] * 1000,
                response_length=0,
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url="time_to_first_token",
            )

            events.request.fire(
                request_type="METRIC",
                name="time_to_first_content_token",
                response_time=metrics_dict["time_to_first_content_token"]["value"] * 1000,
                response_length=0,
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url="time_to_first_content_token",
            )

            events.request.fire(
                request_type="METRIC",
                name="content_tokens_per_second",
                response_time=metrics_dict["content_tokens_per_second"]["value"],
                response_length=metrics_dict["content_tokens"]["value"],
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url="content_tokens_per_second",
            )

            events.request.fire(
                request_type="METRIC",
                name="total_tokens_per_second",
                response_time=metrics_dict["total_tokens_per_second"]["value"],
                response_length=metrics_dict["total_tokens"]["value"],
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url="total_tokens_per_second",
            )

            events.request.fire(
                request_type="METRIC",
                name="chars_in_token",
                response_time=metrics_dict["chars_in_token"]["value"],
                response_length=0,
                response=None,
                context={},
                exception=None,
                start_time=metrics_dict["request_start_time"]["value"],
                url="chars_in_token",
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
