"""Ask TenProof from a terminal. Uses only the public API and the Python standard library.

python clients/cli.py "What was Apple's revenue in fiscal 2026?"
TENPROOF_URL changes the address.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.getenv("TENPROOF_URL", "https://tenproof.vercel.app").rstrip("/")


class TenProofError(Exception):
    pass


def _open(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, headers={"Content-Type": "application/json",
                                                                      "User-Agent": "tenproof-cli"})
    try:
        return urllib.request.urlopen(request, timeout=100)
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read())["message"]
        except (ValueError, KeyError, TypeError):
            message = f"HTTP {e.code}"
        raise TenProofError(message)
    except OSError as e:
        raise TenProofError(f"Cannot reach {BASE}: {e}")


def get_answer(answer_id):
    if not answer_id.replace("-", "").replace("_", "").isalnum():
        raise TenProofError("That is not an answer id.")
    with _open(f"/api/answers/{answer_id}") as r:
        return json.load(r)


def ask(question, on_step=lambda name: None):
    event = None
    with _open("/api/ask", {"question": question}) as r:
        for raw in r:
            line = raw.decode("utf-8").rstrip("\r\n")
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
                if event == "answer":
                    return data
                if event == "error":
                    raise TenProofError(data["message"])
                on_step(data["name"])
    raise TenProofError("The connection closed before an answer arrived.")


def format_answer(a):
    lines = [a["question"], ""]
    if a.get("refusal"):
        lines.append(a["refusal"]["message"])
    for c in a["claims"]:
        lines.append(f"[verified] {c['text']}  ({', '.join(c['evidence'])})")
    if a["dropped"]:
        lines.append(f"{a['dropped']} claim(s) removed because they did not match the evidence.")
    lines += [f"Not available: {m}" for m in a["missing"]]
    if a["evidence"]:
        lines += ["", "Evidence"]
    for i, e in a["evidence"].items():
        if e["kind"] == "chunk":
            quotes = [q["text"] for c in a["claims"] for q in c["quotes"] if q["chunk"] == i]
            lines.append(f"  {i}  {e['label']}: " + " / ".join(f'"{q}"' for q in quotes))
        else:
            source = f" [{e['concept']}]" if e.get("concept") else f" [{e['op']} of {', '.join(e['inputs'])}]"
            lines.append(f"  {i}  {e['label']} = {e['display']}{source}")
        if e.get("url"):
            lines.append(f"      {e['url']}")
    return "\n".join(lines + ["", f"{BASE}/a/{a['id']}", "Not investment advice."])


def main():
    if len(sys.argv) < 2:
        sys.exit('Usage: python cli.py "your question"')
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(format_answer(ask(" ".join(sys.argv[1:]), lambda s: print(f"... {s}", file=sys.stderr))))
    except TenProofError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
