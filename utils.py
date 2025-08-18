import yaml
from dotenv import load_dotenv
import os
import random

# Токены размышления
THINK_TOKEN_START = '<think>'
THINK_TOKEN_END = '</think>'

def load_config(config_path: str):
    """Подгружаем настройки из файла конфигурации и читаем токен из .env"""
    load_dotenv()
    
    with open('config/test-config.yaml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    token = os.getenv('LLM_TOKEN')
    if not token:
        raise ValueError("LLM_TOKEN не найден в .env")
    
    return config, token

def get_random_question(config):
    
    questions = config['questions']['free_dialogue']
    
    # Pick random theme
    theme = random.choice(list(questions.keys()))
    
    # Pick random question from theme
    question = random.choice(questions[theme])
    
    return theme, question

def is_think_present(response: str) -> bool:
    # проверка того, что модель работает в режиме рассуждения
    return response.count(THINK_TOKEN_START)

def is_think_active(response: str) -> bool:
    # проверка того, что текущий ответ модели находится в состоянии активного рассуждения
    # т.е. токен THINK_TOKEN_START есть в ответе, но еще не пришел токен THINK_TOKEN_END
    return is_think_present(response) and (not response.count(THINK_TOKEN_END))