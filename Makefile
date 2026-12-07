.PHONY: up
up:
	docker compose up --build -d --wait --wait-timeout 180
