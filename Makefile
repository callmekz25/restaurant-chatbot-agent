.PHONY: help eval build-frontend setup-ssh setup-server sync-server start-containers check-health show-status deploy

EVAL_MODE ?= offline
PYTHON    ?= python3
SSH_KEY   ?= $(HOME)/.ssh/id_rsa
SSH_OPTS  := -i $(SSH_KEY) -o StrictHostKeyChecking=yes
REMOTE    := $(SSH_USER)@$(SSH_HOST)

APP_DIR    := /var/www/ai-l3
DATA_DIR   := /var/lib/ai-l3
ENV_DIR    := /etc/ai-l3
HEALTH_URL ?= http://127.0.0.1:8081/health

help:
	@echo "Targets:"
	@echo "  make eval [EVAL_MODE=offline|online]  Run eval suite (evals/run_all.py)"
	@echo "  make build-frontend                   Install frontend deps & build"
	@echo "  make setup-ssh                        Write SSH key & known_hosts"
	@echo "  make setup-server                     Install rsync/Docker & create dirs on VM"
	@echo "  make sync-server                      Rsync code & upload backend.env to VM"
	@echo "  make start-containers                 Build images & start Docker Compose"
	@echo "  make check-health                     Poll /health & prune dangling images"
	@echo "  make show-status                      List running ai-l3-* containers"
	@echo "  make deploy                           Run full VM deploy flow"

eval:
	$(PYTHON) evals/run_all.py --mode "$(EVAL_MODE)"

build-frontend:
	cd apps/frontend && npm ci && npm run build

setup-ssh:
	@mkdir -p "$(HOME)/.ssh"
	@printf '%s\n' "$$SSH_PRIVATE_KEY" > "$(SSH_KEY)"
	@chmod 600 "$(SSH_KEY)"
	@ssh-keyscan -H "$(SSH_HOST)" >> "$(HOME)/.ssh/known_hosts" 2>/dev/null

setup-server:
	ssh $(SSH_OPTS) "$(REMOTE)" 'set -e; \
		command -v rsync >/dev/null 2>&1 || (sudo apt-get update -qq && sudo apt-get install -y -qq rsync); \
		if ! command -v docker >/dev/null 2>&1; then \
			if [ ! -f /etc/apt/sources.list.d/docker.list ]; then \
				sudo apt-get update -qq && sudo apt-get install -y -qq ca-certificates curl; \
				sudo install -m 0755 -d /etc/apt/keyrings; \
				sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc; \
				sudo chmod a+r /etc/apt/keyrings/docker.asc; \
				echo "deb [arch=$$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $$(. /etc/os-release && echo $$VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null; \
			fi; \
			sudo apt-get update -qq; \
			sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin; \
			sudo usermod -aG docker "$$USER"; \
		fi; \
		sudo mkdir -p $(APP_DIR) $(DATA_DIR) $(ENV_DIR); \
		sudo chown -R "$$USER:$$USER" $(APP_DIR) $(ENV_DIR); \
		sudo chown -R 1000:1000 $(DATA_DIR)'

sync-server:
	@umask 077 && printf '%s\n' \
		"LLM_BASE_URL=$${LLM_BASE_URL:-https://api.nhubcode.io.vn/v1}" \
		"LLM_MODEL=$${LLM_MODEL:-deepseek-v4.1-flash-1214}" \
		"LLM_API_KEY=$${LLM_API_KEY}" \
		"GEMINI_API_KEY=$${GEMINI_API_KEY}" \
		"GEMINI_EMBEDDING_MODEL=$${GEMINI_EMBEDDING_MODEL:-gemini-embedding-001}" \
		"LLM_PRICE_PER_1M_INPUT_USD=$${LLM_PRICE_PER_1M_INPUT_USD:-0.27}" \
		"LLM_PRICE_PER_1M_OUTPUT_USD=$${LLM_PRICE_PER_1M_OUTPUT_USD:-1.10}" \
		"AGENT_KILL_SWITCH=$${AGENT_KILL_SWITCH:-false}" \
		> /tmp/ai-l3-backend.env
	rsync -az --delete \
		-e "ssh $(SSH_OPTS)" \
		--relative \
		--exclude '__pycache__/' \
		--exclude '*.pyc' \
		--exclude 'apps/frontend/node_modules/' \
		--exclude 'apps/frontend/dist/' \
		--exclude 'apps/backend/data/*.db*' \
		docker-compose.yml .dockerignore \
		agents instructions mcp_server policy skills templates \
		apps/backend apps/frontend \
		"$(REMOTE):$(APP_DIR)/"
	scp $(SSH_OPTS) /tmp/ai-l3-backend.env "$(REMOTE):$(ENV_DIR)/backend.env"
	@rm -f /tmp/ai-l3-backend.env

start-containers:
	ssh $(SSH_OPTS) "$(REMOTE)" 'set -e; \
		chmod 600 $(ENV_DIR)/backend.env; \
		cd $(APP_DIR) && sudo docker compose build && sudo docker compose up -d --remove-orphans'

check-health:
	ssh $(SSH_OPTS) "$(REMOTE)" 'set -e; \
		for i in $$(seq 1 30); do \
			if curl -sfS $(HEALTH_URL); then \
				echo; \
				sudo docker image prune -f >/dev/null 2>&1 || true; \
				exit 0; \
			fi; \
			sleep 2; \
		done; \
		echo "ERROR: Health check failed" >&2; \
		cd $(APP_DIR) && sudo docker compose logs --tail=50 >&2 || true; \
		exit 1'

show-status:
	ssh $(SSH_OPTS) "$(REMOTE)" 'sudo docker ps --filter "name=ai-l3-" --format "{{.Names}} | {{.Status}}"' 2>/dev/null || true

deploy: setup-server sync-server start-containers check-health
