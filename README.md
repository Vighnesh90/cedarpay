# CedarPay KYB Intelligence

Primary submission: a merchant verification workflow and Risk Operations workspace using the OpenAI API. Start with the product demo below; Evaluation Lab is available through the presenter navigation.

## Launch

Use Python 3.11. From this repository's root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r kyb/requirements.txt
python -m streamlit run kyb/demo_app.py --server.address 127.0.0.1 --server.port 8512
```

Open http://localhost:8512. Recorded Execution is the default and needs no API key, network lookup, external snapshots or policy-store setup. Select Complete submission (Spanish document), Altered document, or Missing street address; compare Before and After agent implementation using identical sample evidence. The Reordered street address example remains available. Records and payments are simulated and session-local.

For billable live requests, set `OPENAI_API_KEY` and `CEDARPAY_DEMO_LIVE=1` in the server environment before starting. Select Live Execution in Demo Settings. The monitor is optional and does not control execution. Live requests use the configured model routes; availability and quota depend on the API project. Do not share credentials or use confidential documents in this local prototype.

```sh
python -m unittest discover -s kyb/tests -v
python -m unittest discover -s tests -v
python -m kyb.submission_validation
python -m kyb.cedarlocate_eval prepare-holdout
```

These commands are offline. One source-snapshot test skips when the original publisher files are absent. Historical model sweeps require external, hash-pinned [CedarLens sources](kyb/data/phase1/README.md) and [CedarGuard images](kyb/data/phase2/README.md); they are not needed to launch or inspect archived results. See the [final integration audit](kyb/docs/FINAL_INTEGRATION_AUDIT.md) for exact validation and limitations.

## Review guide

- [Architecture, policies, impact assumptions and adoption](kyb/README.md)
- [Demo walkthrough](kyb/docs/DEMO_EXPERIENCE.md)
- [CedarGuard 90/5/5 scoring and model trade-offs](kyb/docs/CEDARGUARD_BUSINESS_RISK_REGRADING.md)
- [Independent holdout readiness and blockers](kyb/docs/INDEPENDENT_HOLDOUT_READINESS.md)
- [Presentation outline](kyb/docs/SLIDES.md)

The latest Guard regrade favors Sol High by 0.13145 points on historical development receipts; Sol Medium remains configured pending independent paired validation. Earlier reports retain their original methodology and decisions. No fresh independent holdout is represented as passed. The legacy developer workspace remains at `kyb/app.py`; the [earlier refund prototype](REFUND_DEMO.md) is separate from this submission.
