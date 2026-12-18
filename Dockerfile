FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libimage-exiftool-perl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir phonenumbers dnspython
COPY app/server.py /app/server.py
COPY app/quickdesk_approval.py /app/quickdesk_approval.py
COPY app/integrations.py /app/integrations.py
COPY app/self_management.py /app/self_management.py
COPY app/memory_manager.py /app/memory_manager.py
COPY app/skill_executor.py /app/skill_executor.py
COPY app/sdcp_core.py /app/sdcp_core.py
COPY app/sdcp_queue.py /app/sdcp_queue.py
COPY app/sdcp_policy.py /app/sdcp_policy.py
COPY app/permission_sync.py /app/permission_sync.py
COPY app/device_operations.py /app/device_operations.py
COPY app/task_engine.py /app/task_engine.py
COPY app/vault_store.py /app/vault_store.py
COPY app/privacy_gateway.py /app/privacy_gateway.py
COPY app/inference_router.py /app/inference_router.py
COPY app/wajo_fo_mcp.py /app/wajo_fo_mcp.py
COPY app/web_research.py /app/web_research.py
COPY app/cloud_connectors.py /app/cloud_connectors.py
COPY app/osint_tools.py /app/osint_tools.py
COPY app/simmu_power_suite.py /app/simmu_power_suite.py
COPY app/antigravity_orchestrator.py /app/antigravity_orchestrator.py
COPY app/skill_registry.json /app/skill_registry.json
USER 1000:1000
EXPOSE 8080
CMD ["python", "/app/server.py"]
