.PHONY build up uphub

build:
	docker build -t vllm-load-test .

up:
	docker run -p 8089:8089 --env-file .env -v $(pwd)/config/test-config.yaml:/app/config/test-config.yaml vllm-load-test

uphub:
	docker run -p 8089:8089 --env-file .env -v $(pwd)/config/test-config.yaml:/app/config/test-config.yaml bodbe/vllm-load-test