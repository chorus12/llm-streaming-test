.PHONY: build up uphub buildhub

build:
	docker build -t vllm-load-test .

up:
	docker run -p 8089:8089 -v "${PWD}/.env:/app/.env" -v "${PWD}/config/test-config.yaml:/app/config/test-config.yaml" vllm-load-test

uphub:
	docker run -p 8089:8089 -v "${PWD}/.env:/app/.env" -v "${PWD}/config/test-config.yaml:/app/config/test-config.yaml" bodbe/vllm-load-test:latest

buildhub:
	docker buildx build --platform linux/amd64,linux/arm64 -t bodbe/vllm-load-test:latest --push .