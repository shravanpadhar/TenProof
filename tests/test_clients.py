import sys, pathlib, threading, time

import pytest
import uvicorn

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "clients"))
import cli
import dev_server
import main


@pytest.fixture
def site(monkeypatch):
    """The demo API on a free local port."""
    for k in ("DATABASE_URL", "IP_HASH_SECRET", "GROQ_API_KEY"):
        monkeypatch.setenv(k, "demo")
    monkeypatch.setattr(main, "connect", dev_server.db.connect)
    monkeypatch.setattr(main, "make_llm", lambda cfg, groq_only=False: dev_server.DemoLLM(delay=0))
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    monkeypatch.setattr(cli, "BASE", f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}")
    yield
    server.should_exit = True
    thread.join(5)


def test_cli(site):
    steps = []
    a = cli.ask("Apple revenue from the terminal", steps.append)
    assert steps == ["plan", "find", "write", "check"]
    text = cli.format_answer(a)
    assert "[verified] Apple's revenue rose 15.1%" in text and "pct_change of F1, F2" in text
    assert cli.get_answer(a["id"])["claims"] == a["claims"]
    with pytest.raises(cli.TenProofError, match="does not exist"): cli.get_answer("nope")
    with pytest.raises(cli.TenProofError): cli.get_answer("../health")
    with pytest.raises(cli.TenProofError, match="3 to 300"): cli.ask("a")


def test_mcp_server(site):
    pytest.importorskip("mcp")
    import asyncio
    import mcp_server
    assert {t.name for t in asyncio.run(mcp_server.server.list_tools())} == {"ask_filings", "get_answer"}
    assert "$478.83 billion" in asyncio.run(mcp_server.ask_filings("Apple revenue over MCP"))
