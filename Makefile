.PHONY: build up uphub buildhub runlocal

build:
	docker build -t vllm-load-test .

up:
	docker run -p 8089:8089 --env-file .env -v "${PWD}/config/test-config.yaml:/app/config/test-config.yaml" vllm-load-test

uphub:
	docker run -p 8089:8089 --env-file .env -v "${PWD}/config/test-config.yaml:/app/config/test-config.yaml" bodbe/vllm-load-test:latest

buildhub:
	docker buildx build --platform linux/amd64,linux/arm64 -t bodbe/vllm-load-test:latest --push .

runlocal:
	locust --locustfile src/locustfile.py --config config/locust.conf
