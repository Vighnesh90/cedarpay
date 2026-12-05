"""Index CedarPay's fictional policy documents for hosted File Search."""

import argparse
import hashlib
import os
import sys

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI, OpenAIError

from investigator import ROOT, read_data

STORE_ENV = "OPENAI_VECTOR_STORE_ID"
POLICY_HASH = "cedarpay_policy_sha256"


def policy_documents():
    return {
        policy["id"]: f'# {policy["id"]}\n\n{policy["rule"]}\n'
        for policy in read_data("policies").values()
    }


def ensure_policy_store(client, configured_id=None):
    documents = policy_documents()
    digest = hashlib.sha256("".join(documents[key] for key in sorted(documents)).encode()).hexdigest()

    if configured_id:
        store = client.vector_stores.retrieve(configured_id)
        if (
            (store.metadata or {}).get(POLICY_HASH) == digest
            and store.status == "completed"
            and store.file_counts.completed == store.file_counts.total == len(documents)
        ):
            return store.id
        raise RuntimeError("The configured store is not ready or does not match the current policies. Use --create to index a fresh store.")

    store = client.vector_stores.create(
        name="CedarPay fictional refund policies",
        metadata={POLICY_HASH: digest},
    )
    files = []
    for policy_id, text in documents.items():
        uploaded = client.files.create(
            file=(f"{policy_id}.md", text.encode("utf-8"), "text/markdown"),
            purpose="assistants",
        )
        files.append({"file_id": uploaded.id, "attributes": {"policy_id": policy_id}})
    batch = client.vector_stores.file_batches.create_and_poll(vector_store_id=store.id, files=files)
    if batch.status != "completed" or batch.file_counts.completed != len(documents):
        raise RuntimeError(f"Indexing did not complete for all policy files in {store.id}.")
    return store.id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="Create a fresh vector store even if an ID is configured.")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    if not os.getenv("OPENAI_API_KEY"):
        print("Set OPENAI_API_KEY before indexing policies.", file=sys.stderr)
        return 1
    try:
        with OpenAI(timeout=30.0, max_retries=0) as client:
            store_id = ensure_policy_store(client, None if args.create else os.getenv(STORE_ENV))
    except APIStatusError as exc:
        print(f"OpenAI returned HTTP {exc.status_code} while setting up the policy store.", file=sys.stderr)
        return 1
    except OpenAIError:
        print("Could not complete policy store setup with OpenAI.", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"{STORE_ENV}={store_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
