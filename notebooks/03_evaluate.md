# Notebook 03: evaluate and save the examples

Before this, put the expected passage of each text question in `evals/golden.jsonl` yourself: read the filing and copy one sentence into `expected_passage`. Do not let a model write it. Then push, run cell A, and run this cell.

```python
# Cell C: evaluate and create the example answers (run cell A first)
REPO = "https://github.com/shravanpadhar/TenProof.git"
!rm -rf /kaggle/working/tenproof && git clone -q {REPO} /kaggle/working/tenproof
!pip -q install -r /kaggle/working/tenproof/backend/requirements.txt
os.environ["PYTHONPATH"] = "/kaggle/working/tenproof/backend:/kaggle/working/tenproof"
os.environ.update(GEMINI_MODEL="gemini-3.5-flash-lite", GROQ_MODEL="openai/gpt-oss-120b",
                  EMBED_MODEL="gemini-embedding-2")
%cd /kaggle/working/tenproof
!python -m evals.mutation
!python -m evals.run
!python -m evals.make_examples
```

The run can resume: if it stops at a limit, run the cell again later in the same session.
