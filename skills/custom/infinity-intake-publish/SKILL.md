---
name: infinity-intake-publish
description: Register an Infinity intent only after its scoped files are committed, pushed, and proven identical to origin/main. Use for nontrivial Infinity research, planning, generation, comparison, or implementation intake.
---

# Infinity intake publish gate

**목차** · [Required gate](#required-gate) · [Failure handling](#failure-handling) · [Boundaries](#boundaries)

Use this skill before returning an Infinity intent ID or saying that an Infinity task has been accepted.

This skill owns the registration commands and evidence checks. Routing, approval, duplicate reuse, and follow-up policy belong to [Infinity operating rules](/home/ubuntu/workspace/knowledge-lab/source/openclaw-system/docs/INFINITY_OPERATING_RULES.md#routing-and-ownership). Git preservation and publication follow [LLM §5](../../../LLM.md#5-운영-기록과-완료-판정). Read only the relevant sections; later execution and Archive use the [Infinity runbooks](/home/ubuntu/workspace/infinity/README.md#작업별-읽을-문서).

## Required gate

1. Before reading or writing an Intent, fetch the canonical Infinity checkout at `/home/ubuntu/workspace/infinity` from `origin main`. If it is clean and can fast-forward, run `git pull --ff-only origin main`; otherwise preserve it and use step 3. Confirm the prepared checkout's `HEAD` equals fetched `origin/main`.
2. Search the remote YAML open lanes and `archive.files` monthly records, then apply the operating rules' duplicate/follow-up policy. Resolve an existing match before creating a new ID.
3. If the canonical checkout is dirty or diverged, use LLM §5 to preserve and isolate unrelated changes and prepare against current `origin/main`. Unrelated dirty files alone are not a blocker. Never include another task's unpublished commits or register from stale state; report only an unresolved conflict or actual preparation failure.
4. Build the `infinity` Context Pack with `python3 /home/ubuntu/workspace/knowledge-lab/scripts/build_context_pack.py --route infinity --request "<user request>" --output <prepared-checkout>/intents/context/<intent-id>.json`. Read the required sections, selected Wiki locator windows, and matched operational-log sections under the [document search procedure](/home/ubuntu/workspace/knowledge-lab/source/openclaw-system/docs/DOCUMENT_SEARCH_PIPELINE.md). Record `context_pack`, `context_documents_checked`, and `context_searches`; preserve actual execution reads as exact `wiki_pages` paths. Empty search results are not a failed preflight; unavailable/broken search tooling is.
   - Before registration, use `python3 scripts/record_intent_trace.py intake` and `python3 scripts/validate_intent_trace.py data/traces/{intent-id}.json` under the [trace contract](/home/ubuntu/workspace/infinity/docs/intent-trace-contract.md). Keep the raw request, normalized query, Context Pack, YAML evidence, and next decision. A missing or invalid Context Map trace blocks registration; search candidates are not proof of reading.
5. Write the canonical `INTENTS.yaml` Inbox/Active registry block. Individual `intents/{lane}/{intent-id}.md` files are optional and never replace the YAML read by the dashboard and dispatcher.
   - Use `id`, matching Korean `title`/`task_name`, lane-matching `status`, and stable `target_agent: genie` (Pio). Describe the subject, action, and output in the title. Preserve the operating rules' four user-intent fields and the original notification channel/target/thread or reply metadata; never infer a missing destination.
   - Nontrivial output work records `metric_question`, `metric_signal`, and `metric_decision_rule`. Preserve a previous role target as `delegated_role`; source-agent handoffs additionally follow [AGENT_COLLABORATION.md](/home/ubuntu/workspace/infinity/AGENT_COLLABORATION.md#인계-필드).
6. Before commit, verify the intent ID appears exactly once in the canonical `INTENTS.yaml` open lane and run the repository's intent consistency/parser check when available. A missing registry entry or parser failure blocks acceptance; unrelated pre-existing warnings must be reported separately.
   - The canonical `lanes.inbox`/`lanes.active` entry in `INTENTS.yaml` must parse with its `status` matching the lane.
   - Capture `python3 scripts/prepare_dispatch_cycle.py --repo . --intents INTENTS.yaml --json` output in a shell variable. Confirm the new ID appears and has no `invalid_state` error, even when the command exits 0. Check `counts` and the expected `promote_candidates`/`handoff_candidates`; distinguish slot/dependency waiting from malformed intake. Confirm the project against `data/project-executors.yaml`, without inventing an executor. Do not leave a generated dispatch-check file in the worktree.
7. Create only the scoped intake files: the Context Pack, `data/traces/{intent-id}.json`, canonical `INTENTS.yaml` entry, optional `intents/inbox/{intent-id}.md` entry, and any required task-plan artifacts.
8. Inspect the scoped diff and stage those paths explicitly. Do not stage unrelated worktree changes.
9. Commit the scoped intake change in the prepared checkout from step 3.
10. Push the prepared commit to `origin main` with `git push origin HEAD:main`.
11. Run exactly:

   ```
   /home/ubuntu/workspace/knowledge-lab/source/openclaw-system/scripts/runtime/verify_git_publish.sh <prepared-checkout> main -- <all scoped intake paths>
   ```

12. After the script exits `0`, recheck the remote YAML entry and the dispatcher result against the verified revision. Return the accepted intent ID only after these checks pass; preserve the local and remote SHA in the intake record. A pushed record that the dispatcher cannot parse is not accepted.

## Failure handling

- A nonzero result means the intake is not registered. Do not claim acceptance, Active, Waiting, or dispatch readiness.
- Report the specific failing boundary: local changes, Context Map trace, commit/push failure, fetch failure, or SHA mismatch.
- Do not bypass the gate by leaving an untracked Context Pack, Context Map trace, or `INTENTS.yaml` change.
- Once the gate passes, later research artifacts and terminal/archive changes each require their own scoped commit/push/verification.

## Boundaries

- This gate proves remote persistence only; it does not authorize public sends, payments, permission changes, deployments, secrets, or destructive actions.
- Keep existing unrelated changes untouched.
