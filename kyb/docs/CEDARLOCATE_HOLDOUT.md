# Independent CedarLocate holdout review

The six reserved cases are frozen and await the holdout run. They cover four positive discoveries, one ambiguous branch search and one negative control. The expected outcome and address are the scoring references. The historical source links record how those references were authored. Model requests carry the merchant query only.

## Review the references offline

Export the six merchant queries with opaque IDs and without expected outcomes, expected addresses or prior source links. Give the reviewer only the [blank packet](../data/evaluations/cedarlocate-v1/holdout/reference-review.blank.json).

```sh
python -m kyb.cedarlocate_eval prepare-holdout --review-out runs/cedarlocate-reference-review.json
```

An independent reviewer researches all six queries before seeing model results or the frozen answers. They return the same file with their name, a status for each case, the independently observed address for each `FOUND` case, and a short rationale. Include supporting URLs for `FOUND` and `AMBIGUOUS` conclusions. Use `UNCONFIRMED` when the public evidence is inadequate to determine the outcome. Leave the address null for every other status.

Compare the completed review with the frozen answers.

```sh
python -m kyb.cedarlocate_eval prepare-holdout --reference-review runs/cedarlocate-reference-review.json
```

The check validates the manifest, review IDs, original queries and review completeness. It reports disagreements for adjudication against the frozen dataset. Agreement measures consistency with the returned review. Reviewer independence still has to be established by the person coordinating the evaluation.

## What the holdout can confirm

This set tests discovery under the original standalone search protocol, including when search should abstain. The six queries are name-based. A separate app test needs a document-grounded registration number to demonstrate that the runtime verifies the filing and binds the address to the correct legal entity.

After reference sign-off, the six-case standalone run still needs approval for paid inference. It uses the frozen development winner and saved compatibility check. The existing score command can then generate a separate, model-blinded packet for adjudicating the returned citations. Holdout performance reporting awaits those steps.
