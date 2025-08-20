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

import argparse
from datetime import datetime
from utils import run_one_streaming_request, load_config

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="config/test-config.yaml",
        type=str,
        help="Путь до файла конфигурации",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Запуск в тестовом режиме с самыми простыми вопросами",
    )
    args = parser.parse_args()
    args = vars(args)
    config = load_config(args["config"])

    metrics_dict, response_content = run_one_streaming_request(
        config, silent=False, test_mode = args["test"]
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
