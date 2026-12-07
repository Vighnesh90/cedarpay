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

CedarGuard now recommends and configures GPT-6.2 Sol High: it ranks first at 65.345166 under the agreed 90/5/5 score, with accuracy weighted 80/20 toward manipulation detection. High detected one more manipulation than Medium (30/50 versus 29/50), but falsely flagged two more genuine receipts (13/50 versus 11/50). P50/P90 rise from 3.0355/5.0009 to 6.223/10.8425 seconds; estimated cost per evaluation receipt rises from $0.00596188 to $0.00762218. The 0.13145-point lead is marginal. This provisional prototype selection prioritizes manipulation detection; it does not establish statistically significant superiority or production fraud performance. Independent validation on representative business registration documents remains required. These receipt-benchmark costs are not measured business-verification workflow costs. Earlier reports retain their original methodology and decisions. No fresh independent holdout is represented as passed. The legacy developer workspace remains at `kyb/app.py`; the [earlier refund prototype](REFUND_DEMO.md) is separate from this submission.
