# Project Context: cart-ai-product-worker

## 1. Definition and Purpose
**`cart-ai-product-worker`** is an asynchronous ingestion worker designed to structure unstructured catalogs (PDFs, brochures, websites) for the **Cart•AI** ecosystem.
It provides a REST entrypoint (FastAPI) to receive physical files, but the orchestration of AI model calls (LLMs/VLMs) is strictly performed in the background using Kafka as a persistent queue, emitting the processed results to an event bus (Kafka).

## 2. Strict Technology Stack
* **Core:** Python 3.12+ (strict typing mandatory).
* **Environment Management:** Poetry.
* **REST API:** FastAPI + Uvicorn (with `python-multipart` for file uploads).
* **Concurrency:** Native `asyncio` for all I/O operations.
* **AI & Orchestration:** 
  * LiteLLM (Unified agnostic Gateway).
  * LangGraph (State machine for retries/map-reduce).
  * Instructor (Layer to enforce Pydantic structured extraction on LLMs).
* **Vision/Pre-processing:** Surya (layout segmentation).
* **Messaging:** Apache Kafka (`aiokafka`).
* **Storage:** MinIO / S3 (`aioboto3`).
* **Domain Validation:** Pydantic v2.

## 3. Architecture: Hexagonal (Ports & Adapters)
The project implements an adapted Hexagonal Architecture.
* **Forbidden:** Deep inheritance and heavy OOP patterns.
* **Mandatory:** Use of `typing.Protocol` to define "Ports".

### Directory Structure
```text
cart-ai-product-worker/
├── pyproject.toml
├── src/
│   ├── domain/           # Entities (Pydantic) and Ports (typing.Protocol).
│   ├── application/      # Use Cases (Business Logic).
│   ├── infrastructure/   # Adapters (FastAPI Controllers, LiteLLM, Kafka, S3).
│   ├── config.py         # Pydantic Settings.
│   └── main.py           # Composition Root and FastAPI initialization.
└── tests/
```

## 4. Dependency Injection Pattern
Manual Composition Root in `src/main.py`. Everything is instantiated there and injected via constructors or passed down to the FastAPI routers. No magic DI containers are allowed.

## 5. Flow Topology (REST Async to Kafka)
The worker never blocks the HTTP client:
1. **Entry (Driving Adapter):** REST endpoint in FastAPI. It receives the file, uploads it directly to MinIO/S3, and emits an event to Kafka (`catalog.raw`) with the S3 URI. It immediately returns `202 Accepted`.
2. **Asynchronous Processing (Background):** A Kafka Consumer listens to `catalog.raw`, downloads the file from S3 using the Storage Port, and delegates to the Use Case. The Use Case orchestrates the AI extraction (LiteLLM + Instructor).
3. **Exit (Driven Adapter):** Event Publisher Port emits the final JSON towards the `catalog.ready` topic in Kafka (or `catalog.dlq` if a critical failure occurs).

## 6. Code Quality Rules
* **Linter/Formatter:** `ruff`.
* **Type Checking:** `mypy --strict`.
* Technical exceptions must not leak into the domain layer.
* **English Only:** All code (variables, docstrings, comments), application logs, markdown documentation (including this AGENTS.md file), and any context provided for agents MUST be written exclusively in English.

## 7. Git Flow & Agent Behavior
* **STRICT RULE (Git):** Do not execute `git commit` or push changes without the user's direct and explicit instruction.
* **STRICT RULE (Linear):** Every git commit message MUST be prefixed with the relevant Linear ticket ID (e.g., `[CAR-21] feat: ...`).
* **STRICT RULE (Ruff):** You MUST execute `poetry run ruff check --fix .` and `poetry run ruff format .` IMMEDIATAMENTE AFTER creating or modifying any file. This ensures the user reviews clean code. Always run it before creating a commit.
* **STRICT RULE (Review Pace):** NEVER rush the user to review code or move to the next task. Provide explanations and wait patiently for their manual verification.
