# Web Phase 01A acceptance record

## Scope and baseline

Phase 01A specified the eight versioned API operations, request and response
shapes, metric units and aggregation, query budgets, synthetic fixture
strategy, dependency candidates, frontend components and implementation gates.
The proposal was prepared against
`f0524cbf8deb303708274cf66338080f588496a9`.
[Phase 01A proposal](https://chatgpt.com/space/page_c975700585f081918a19b063bffda53d)

## Acceptance criteria and dispositions

- Preserve the accepted architectural boundaries and the eight-operation v1
  contract. Keep the query layer independently testable.
- Describe timestamp and duplicate handling, exact integers, gap boundaries,
  rate calculation and provisional resource limits.
- Require synthetic fixtures, an isolated web dependency environment,
  explicit acceptance gates and a separate operational deployment decision.
- Record React, TypeScript, Vite and FastAPI as approved directions. Keep
  exact dependency pins, chart prototype evaluation and ingress selection
  open.

The maintainer accepted the proposal subject to Phase 01B refinements.
Those refinements required indexed timestamp validation, explicit provenance
limits, interval and gap tests, deadline and admission enforcement, and
separate query-result and future HTTP response byte bounds. The accepted
contract and metric catalogue are tracked in
[OpenAPI v1](../../web/contracts/openapi-v1.yaml) and
[metrics v1](../../web/contracts/metrics-v1.json).

## Evidence and approval

The proposal records read-only inspection and local runtime metadata. It
reports no database access, package installations or application tests.
Candidate versions were planning inputs. No standalone independent Phase 01A
sign-off was available in the reviewed evidence.

**Maintainer status:** Accepted with the stated refinements. The authorization
was for the Phase 01B standard-library reader only. Exact package versions,
wheel provenance and runtime compatibility remain Phase 01C-A decisions.
ECharts awaits a prototype. Nginx remains proposed.
[Phase 01B acceptance](WEB-PHASE-01B.md) · [Current status](../PROJECT-STATUS.md)
