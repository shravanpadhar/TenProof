# Notebook 02: load the filings

Run cell A first, in the same notebook.

```python
# Cell B: create tables and load filings (run cell A first)
REPO = "https://github.com/shravanpadhar/TenProof.git"
!rm -rf /kaggle/working/tenproof && git clone -q {REPO} /kaggle/working/tenproof
!pip -q install lxml
with psycopg.connect(os.environ["DATABASE_URL"]) as db:
    db.execute(open("/kaggle/working/tenproof/db/schema.sql").read())
!python /kaggle/working/tenproof/pipeline/ingest.py
```

If it says the daily quota is used up, run cells A and B again the next day. No log line may say `MISSING`. Then run `db/roles.sql` in the Neon SQL editor with a long random password, run the check queries from Phase 2, and read five random chunks.
