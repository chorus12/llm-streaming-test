# Простое нагрузочное тестирование для openAI-совместимых endpoint-ов со стримингом
Данный репозиторий дает простой инструмент для тестирования llm-сервинга в режиме стриминга при помощи SSE и locust.  

## Настройка
1. Создайте файл `.env` и запишите в него значение вашего токена
```
LLM_TOKEN=<your token here>
```
Не используйте ка вычки вокруг значения - как-то так:  
`LLM_TOKEN=esecret_1234567`

2. Настройте пути до модели и саму модель в файле `config/test-config.yaml`:
В конфиге ниже используется локальный сервинг при помощи `ollama`.  
Обратите внимание, что при локальном сервинге и запуске в докере надо менять localhost на host.docker.internal для мака.  
```yaml
model_config:
  # endpoint_url: http://localhost:11434/v1/chat/completions
  # если запускатете через докер с локальной моделью, то вместо localhost -> host.docker.internal
  # на маке работает из коробки, на винде что-то надо делать, наверное
  endpoint_url: http://host.docker.internal:11434/v1/chat/completions
  model_name: qwen3:4b
  # model_name: gpt-oss:20b
  max_tokens: 512
  temperature: 0
  system_message: "You are a helpful AI assistant /no_think"
```
Можно указать системный промпт и через него задавать режим think/no_think для моделей QWEN3.
Работает с моделями семейства `QWEN3` и `GPT-OSS`. Для QWEN-ов, если не указывать в промпте `/no_think` модель будет работать в режиме рассуждения. 

## Запуск 
Сначала лучше проверить, что базово все соединяется и работает через команду:
`docker run --env-file .env -v "${PWD}/config/test-config.yaml:/app/config/test-config.yaml" bodbe/vllm-load-test:latest python src/test_streaming.py --test`  
Запустится одиночный запрос в режиме стриминга и выведет статистику - если все норм, то можно запускать тест:  
`make uphub`  
Это запустит базовый тест на 100 пользаков на 5 минут.  
Если хотете более щадящую нагрузку - есть конфиг `locust-light.conf` - просто подмонтируйте его.  
Для удобства базовые команды вынесены в [Makefile](./Makefile)


## Метрики
![метрики](SCR-20250819-oaaa.png)
