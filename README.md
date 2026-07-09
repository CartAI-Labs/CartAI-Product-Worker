# Cart•AI - Product Worker

**Product Worker** es un worker asíncrono (demonio) diseñado para la ingestión autónoma y estructuración de catálogos no estructurados (PDFs, folletos, webs) que alimenta el ecosistema principal de **Cart•AI**.

## 🚀 Arquitectura y Enfoque

Este proyecto no expone ninguna API web. Funciona estrictamente bajo un patrón reactivo (*fire-and-forget*), consumiendo y produciendo eventos a través de Apache Kafka. Internamente, orquesta un pipeline complejo impulsado por modelos fundacionales de IA (LLMs/VLMs) para estructurar datos desorganizados.

Se implementa una **Arquitectura Hexagonal (Ports & Adapters)** adaptada a Python, manteniendo la capa de Dominio totalmente aislada y limpia de dependencias externas.

## 🛠️ Stack Tecnológico Core

- **Lenguaje:** Python 3.12+ (Tipado Estricto).
- **Dependencias:** [Poetry](https://python-poetry.org/)
- **Concurrencia:** `asyncio` nativo (I/O, Kafka, IA).
- **Dominio:** Pydantic v2
- **IA Gateway:** LiteLLM + Instructor
- **Orquestador IA:** LangGraph
- **Visión / OCR:** Surya
- **Mensajería:** Apache Kafka (`aiokafka`)

## 📄 Licencia

Este proyecto está bajo la licencia [GPL-3.0](LICENSE).

---
**Autor:** Roberto Díaz  
**Proyecto:** Cart•AI
