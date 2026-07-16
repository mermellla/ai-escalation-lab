FROM python:3.11-slim
WORKDIR /workspace
COPY vendor/agents-support-ops /workspace/agents-support-ops
COPY backend /workspace/backend
COPY evals /workspace/evals
RUN pip install --no-cache-dir /workspace/agents-support-ops /workspace/backend
ENV ESCALATION_LAB_CORPUS=/workspace/evals/cases.json
EXPOSE 8000
CMD ["uvicorn", "escalation_lab.api:app", "--host", "0.0.0.0", "--port", "8000"]
