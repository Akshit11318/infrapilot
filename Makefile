.PHONY: install fmt lint type test check run up down lab-up lab-down k8s-up k8s-down eval demo-up demo-down

LAB_COMPOSE := -p infrapilot-lab -f src/infrapilot/evals/lab/docker-compose.lab.yml
DEMO_COMPOSE := -p infrapilot-incidents -f docker-compose.demo.yml
K8S_DIR := src/infrapilot/evals/lab/k8s
K3D_CLUSTER := infrapilot-demo

demo-up:
	docker compose $(DEMO_COMPOSE) up -d
	@echo "Demo incidents up: payments-api, cache-worker, report-generator, auth-service, gateway."

demo-down:
	docker compose $(DEMO_COMPOSE) down

install:
	uv sync --all-extras

fmt:
	uv run ruff format .

lint:
	uv run ruff check .

type:
	uv run mypy src

test:
	uv run pytest -q

check: lint type test

run:
	uv run chainlit run src/infrapilot/ui/chainlit_app.py --host 0.0.0.0 --port 8501

up:
	docker compose up -d --build
	@echo "InfraPilot is starting. Open http://localhost:8080 (Portainer + InfraPilot copilot bubble)."

down:
	docker compose down

lab-up:
	docker compose $(LAB_COMPOSE) up -d
	@echo "Docker fault lab up (project infrapilot-lab). Inspect: docker compose $(LAB_COMPOSE) ps"

lab-down:
	docker compose $(LAB_COMPOSE) down

k8s-up:
	k3d cluster create $(K3D_CLUSTER) --wait
	kubectl apply -f $(K8S_DIR)/
	@echo "Kubernetes fault lab up in namespace infrapilot-lab (cluster $(K3D_CLUSTER))."

k8s-down:
	-kubectl delete -f $(K8S_DIR)/ --ignore-not-found
	-k3d cluster delete $(K3D_CLUSTER)

eval:
	INFRAPILOT_RUN_EVALS=1 uv run python -m infrapilot.evals.report
