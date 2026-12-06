# ADR-001: Modular Monolith with Ports-and-Adapters Boundaries

- Status: Proposed
- Date: 2026-12-05
- Decision owner: Project owner

## Context
The product combines API workflows, document processing, OCR, ML inference, retrieval, and a browser interface. Initial team size and deployment footprint are small. Model and infrastructure providers must be replaceable without an early distributed-systems burden.

## Decision
Use a modular-monolith backend with explicit module boundaries and ports-and-adapters interfaces. Keep React as a separate client. Start with persisted processing jobs; introduce dedicated workers and a broker when measured workload requires them.

## Alternatives
1. Layered monolith: simple, but domain logic can become coupled to infrastructure.
2. Microservices: independent scaling, but adds deployment, networking, observability, and consistency costs too early.
3. Distributed event-driven system: useful for large asynchronous workflows, but unnecessary for the first release.

## Consequences
Benefits: straightforward local development, replaceable providers, testable pipeline stages, and a future path to worker extraction.
Trade-offs: shared deployment initially; module boundaries require discipline; heavy inference may later need isolated workers.

## Revisit when
Throughput, reliability isolation, independent scaling, or team ownership demonstrates a concrete need to split components.
