# CedarPay — Refund Investigation Copilot

A local, read-only workspace for merchant support specialists investigating fictional refunds. It uses the OpenAI Responses API with hosted File Search and has no connection to a payment system or messaging service.

**KYB submission** opens with `streamlit run kyb/app.py`. [Setup and verified status](kyb/docs/READINESS.md)

## Run locally

Use Python 3.11 or later. Copy `.env.example` to `.env` and enter an API project key locally, or supply `OPENAI_API_KEY` through your environment. The project needs API billing/quota and access to the configured model. Keep the key out of recordings and messages.

```bash
cd cedarpay
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_policy_store.py
```

Save the printed `OPENAI_VECTOR_STORE_ID=vs_…` line in the local `.env`. The setup script uploads only the fictional rules, one document per policy, and waits for indexing. With a configured, up-to-date store it verifies and reuses the index. If the policies change, run `python setup_policy_store.py --create` and update the configured ID.

```bash
python -m streamlit run app.py --server.address 127.0.0.1 --server.headless true
```

Open [localhost:8501](http://localhost:8501). Start with **RF-1002** (192 hours, still pending, escalate), then **RF-1006** (conflicting terminal events, outcome unknown, escalate for reconciliation). Both require a fresh live model response on each submission. Open the evidence, request context and technical details. **RF-1007** stops at lookup. **RF-1008** is exactly 120 hours and stays within the fictional processing window.

## Architecture and decisions

`Streamlit → local refund facts → Responses API with hosted File Search → Structured Outputs → validation and specialist review`

- **Responses API** connects authoritative transaction evidence to a purpose-built support interface and enables predictable rendering with Structured Outputs. [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses)
- **Deterministic lookup** uses a known ID. Python sorts the complete timeline, formats amounts from integer cents, and calculates elapsed hours against a fixed UTC snapshot. The recorded ledger status is one fact the model can compare with the events.
- **One Responses API call** supplies refund facts and the File Search tool. The model supplies the search query and chooses policies from the returned passages. It independently classifies the case, decides whether escalation is required, selects citations, explains uncertainty, recommends a step, and drafts a reply.
- **Hosted retrieval** avoids embedding the entire policy library in the input and exposes the passages actually retrieved. For five short rules, direct context was simpler. The trade-off is vector store maintenance, retrieval misses, added latency, and per-call fees. [File Search](https://developers.openai.com/api/docs/guides/tools-file-search)
- **Validation and human review** check schema, cited IDs, required fields, and detectable contradictions or unsupported claims. Any issues appear separately from the model's original output. The specialist checks the explanation and draft against the cited evidence before sharing it. Citation membership and deterministic wording checks cover only part of that review.

## Evaluation and telemetry

```bash
python evals.py --offline
python evals.py
```

The first command checks fixture integrity without an API call. The second exercises all eight cases using a fixed snapshot of 1 December 2026 at 12:00 UTC. Seven records reach the model and RF-1007 exercises the local lookup miss. The grader reads the expected decisions, citations and prohibited claims from `data/eval_cases.json` and compares them with results after inference. That rubric stays outside the API request.

The report measures expected policy retrieval recall, exact policy selection, classification, escalation, evidence validity, uncertainty, and detectable claim or safety issues. Expected policy IDs live with the other grading labels. The lookup check is reported separately. Review the synthetic outputs for claims and recommendations the automatic checks may miss.

The app displays the generated reports `runs/eval_live.json` and `runs/eval_offline.json`. These files are generated locally by the evaluation commands. `runs/investigations.jsonl` records timestamps, synthetic IDs, model, request IDs when available, tokens, latency, outcome and escalation. Logs omit prompts, model drafts, exception payloads and credentials. Live eval reports intentionally contain synthetic draft text for human review.

The paired transparency panels show the serialized request, SDK arguments, selected provider response fields, original model text, parsed output, and application validation. Retrieval results and model-selected policies are shown separately. Authentication headers are excluded. The request uses `store=False` to disable storage of the response for later API retrieval. This setting does not govern the separately hosted policy files or vector store.

Use a live report with mode `file_search_model` for the current design. The evaluation compares matched successful requests and returned model versions with the saved direct-context run, where available. The comparison is between two small runs and does not isolate tool execution time.

## Inference cost and capacity

The app uses the returned model ID and token counts. For GPT-5.4 mini, it multiplies uncached input, cached input, and output tokens by US$0.75, US$0.075, and US$4.50 per million respectively, then adds US$0.0025 for each reported File Search call. Cached tokens are subtracted from total input before applying the standard input rate. When cached usage is absent, all input is estimated at the standard rate. The SDK has zero automatic retries. A manual rerun is a separate billable attempt. [OpenAI API pricing](https://developers.openai.com/api/docs/pricing) · [GPT-5.4 mini rates](https://developers.openai.com/api/docs/models/gpt-5.4-mini)

At 2,000 monthly inquiries and 60% eligibility, 1,200 cases save eight illustrative minutes each (12 minutes manual, four AI-assisted including human review). That frees **160 hours per month**, equivalent to **S$6,400 in gross labor capacity** at S$40/hour. Monthly API cost projects the selected investigation's measured usage over the 1,200 eligible cases. The default illustrative conversion is USD 1 = SGD 1.35, configurable with `CEDARPAY_USD_TO_SGD`. The difference subtracts only model and tool charges from labor capacity. Hosting, vector storage, implementation, maintenance, and monitoring are excluded. Realized cash savings depend on staffing and redeployment decisions.

## Production and adoption

Engineering owns authenticated read-only integration, reliability, versioned operational policy ingestion, observability and failure handling. Security owns user and merchant access controls, privacy and retention approval, and audit requirements. Support Operations owns workflow adoption, case review, training and outcomes. The Applied AI Architect supports design, evaluations, deployment planning and technical enablement.

Build a representative human-reviewed set from approved, minimized real-world cases. Stratify normal and rare failures, policy boundaries, processor variants and stale or conflicting records. Have reviewers adjudicate expected actions, uncertainty and claim-level evidence. Pilot with 10–20 specialists and keep human approval on merchant communication. Measure handling time, decision accuracy, escalation quality, adoption, cost per successful investigation, support satisfaction and customer outcomes. Agree on quality and value thresholds with CedarPay before expanding, and monitor regressions after policy or model changes. Eight synthetic cases exercise the prototype paths and provide no production-readiness estimate.
