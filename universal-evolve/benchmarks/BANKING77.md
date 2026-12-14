# Banking77 twelve-intent subset

- Source: [PolyAI-LDN/task-specific-datasets](https://github.com/PolyAI-LDN/task-specific-datasets),
  commit `57ec275d8078af65b7731c2a98be812d844a6d6b`.
- License: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Attribution: Casanueva, Temcinas, Gerz, Henderson and Vulić (2020),
  [Efficient Intent Detection with Dual Sentence Encoders](https://arxiv.org/abs/2003.04807).
- Intents (`prompt-classification-12`, plan revision 7): `card_arrival`,
  `card_delivery_estimate`, `card_not_working`, `card_payment_not_recognised`,
  `declined_card_payment`, `cash_withdrawal_charge`, `cash_withdrawal_not_recognised`,
  `pending_cash_withdrawal`, `declined_cash_withdrawal`, `pending_transfer`,
  `transfer_not_received_by_recipient`, `balance_not_updated_after_bank_transfer`.
- Modifications: deterministic SHA-256 text ordering, 20 development and 17 final
  examples per intent. Final uses test texts followed by unused training texts;
  exact texts are deduplicated across both sets. Both sets are then ordered by
  example id (a text hash), not by label. This is a custom disjoint split, not the
  original Banking77 evaluation split.
- Totals: 240 development, 204 disjoint final. Labels remain unchanged.
- Dataset version: `banking77-57ec275d8078-twelve-intents-v3`. Version 2 had 10
  development examples per intent, and both versions before 3 kept the inputs in
  label order.

`scripts/prepare-phase3.py` records the source-file SHA-256 digests and selected
example IDs. Data is downloaded separately, not redistributed in this repository.
The final evaluator has its own directory and dataset version. No final model
evaluation was authorized for the development campaigns.

The evaluator (`universal_evolve.classification`) sends the candidate prompt, the
declared labels and the inputs with their ids (never the gold labels) to the pinned
model, `github-copilot/gpt-6-luna`, through Headless and the OpenCode no-tools
wrapper. `model.json` pins the model, the Headless and wrapper SHA-256s and the
prompt template's SHA-256, so it and the data are in the evaluation identity. The
model answers with a `labels` object keyed by input id, for all inputs in one call
unless `model.json` sets `batch`. The first complete JSON object in the answer counts,
whatever follows it. An input without a declared label counts as wrong (the
`unanswered` metric); an answer without a `labels` object is `valid: false` with
feedback; infrastructure failures are evaluator errors.
Re-preparing with a changed template or timeout keeps the same data and
`dataset_version` only while no final evaluation has run.

The revision-6 task, `prompt-classification`, used four intents (`card_arrival`,
`card_not_working`, `cash_withdrawal_charge`, `cash_withdrawal_not_recognised`; 30
development and 50 final examples each) with `github-copilot/gpt-6.1-sol#high` as the
classifier. Its seed prompt already scored accuracy 1 on the development set. Its
120 inputs reached the classifier in four label blocks of 30, so the classifier could
read each label off the neighbouring messages. That may have contributed; it was not
measured.
