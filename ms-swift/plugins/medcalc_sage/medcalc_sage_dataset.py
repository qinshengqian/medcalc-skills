"""Dataset glue.

Our dataset is a plain JSONL produced by `scripts/medcalc_sage/prepare_dataset.py`.
Each row carries:
  - messages: [{role: user, content: <placeholder>}]   (required by ms-swift's preprocessor)
  - scenario_name: str
  - subtask_files: List[str]                            (absolute paths to subtask JSON files)

ms-swift treats unknown columns as `data_dict` payload (see rollout_mixin.py:1380+).
The scheduler reads scenario_name + subtask_files off `infer_request.data_dict`.

This module is a placeholder so the plugin importer doesn't fail; no registration
needed when consuming `--dataset path/to/file.jsonl` directly.
"""
