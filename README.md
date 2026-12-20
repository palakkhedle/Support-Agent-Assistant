# Support Agent Assistant

An email-support workspace built with Python and LangGraph. Explore email triage, draft review, and simulated approval through a local web interface, or configure the separate AI workflows for model-generated responses and Gmail integration.

## Preview

![Support Agent Assistant web interface running locally in offline mock mode](notebooks/img/support-workspace-demo.png)

**Offline mock demo:** sample emails, rule-based triage, predefined replies, and human approval. No API key is required, and no real emails are sent.

## Features

- A local web inbox with four sample scenarios: account access, billing, promotional email, and service notices.
- Rule-based routing to respond, ignore, or notify.
- Draft review with approve/reject controls and simulated delivery.
- A terminal version of the offline workflow.
- Separate AI email-agent implementations with human review, memory, and optional Gmail/Calendar integration.

The web frontend currently runs the **mock workflow only**. Adding an API key does not switch it to a live AI assistant. The AI workflows and learning notebooks are separate entry points.

## Installation

Use **Python 3.11, 3.12, or 3.13**. Run commands from the project root.

### Using uv

With `uv` installed:

```shell
uv sync --frozen --extra dev --python 3.13
source .venv/bin/activate
```

This uses the checked-in dependency lockfile without updating it.

### Using pip

```shell
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[dev]'
```

Use `python3.11` or `python3.12` instead if appropriate. The editable installation makes the `email_assistant` package importable by the scripts and notebooks. The pip alternative resolves dependencies from `pyproject.toml` rather than reproducing `uv.lock`.

## Run the Web Demo

```shell
source .venv/bin/activate
python -m email_assistant.demo_web
```

Open **http://127.0.0.1:8080** in your browser:

1. Select a sample email.
2. Click **Run triage**.
3. If a reply is needed, review the predefined draft.
4. Choose **Approve simulation** or **Reject draft**.

Use `python -m email_assistant.demo_web --port 8081` if port 8080 is occupied. Stop the server with `Ctrl+C`.

The demo binds to the local machine, disables workflow tracing, and does not connect to AI providers or Gmail. Pending reviews are held in memory for up to one hour, subject to a 256-session limit, and are cleared when the server stops. Browser progress resets when the page reloads. This is a development demo, not a production deployment.

The screenshot is a preview; a localhost link only works after starting the server on your own computer.

## Run the Terminal Demo

```shell
python -m email_assistant.demo
```

Or select a scenario without interactive prompts:

```shell
python -m email_assistant.demo --sample support --decision approve
python -m email_assistant.demo --sample billing --decision reject
python -m email_assistant.demo --sample spam
python -m email_assistant.demo --sample notice
```

## Optional AI Workflows

The offline demos do not need a `.env` file. For AI workflows, create one from `.env.example` only if you do not already have a local `.env`, then configure:

```dotenv
OPENAI_API_KEY=your_openai_api_key
LANGSMITH_TRACING=false
LANGSMITH_PROJECT=support-agent-assistant
```

- **OpenAI:** required for AI triage and generated responses. The agent implementations use GPT-4.1; evaluation also uses GPT-4o. OpenAI API usage is billed separately from ChatGPT subscriptions.
- **LangSmith:** configure `LANGSMITH_API_KEY` for tracing or the LangSmith evaluation workflow. Set `LANGSMITH_TRACING=true` only when tracing is wanted.
- **Google OAuth:** required for real Gmail and Google Calendar operations. Follow the [Gmail integration setup](src/email_assistant/tools/gmail/README.md).

Keep API keys, OAuth credentials, and tokens out of Git. The offline demos do not read `.env` or use those credentials.

With the required credentials configured, start the LangGraph development server:

```shell
langgraph dev --no-browser --host 127.0.0.1 --port 2024
```

Graphs are configured in [langgraph.json](langgraph.json). The basic implementations use mock email/calendar tools; the Gmail implementation can perform real account actions when configured.

## Tests

Run the credential-free mock workflow and web API tests:

```shell
python -m pytest tests/test_demo.py tests/test_demo_web.py -q
```

The mock workflow tests block socket connections. Web API tests run against a temporary loopback server. These tests do not call AI providers or Gmail.

Additional checks:

```shell
python -m compileall -q src tests
uv pip check
```

AI evaluation and notebook execution require the appropriate credentials and may incur API charges:

```shell
python tests/run_all_tests.py --all
python tests/test_notebooks.py
```

The evaluation runner currently tests the basic `email_assistant` implementation, not every graph.

## Project Layout

| Path | Purpose |
| --- | --- |
| [src/email_assistant/demo.py](src/email_assistant/demo.py) | Offline LangGraph workflow and terminal demo |
| [src/email_assistant/demo_web.py](src/email_assistant/demo_web.py) | Local web server and mock API |
| [src/email_assistant/web/](src/email_assistant/web/) | HTML, CSS, and JavaScript frontend |
| [src/email_assistant/](src/email_assistant/) | AI agents, prompts, schemas, tools, and evaluation data |
| [notebooks/](notebooks/) | Agent development, evaluation, human review, and memory notebooks |
| [tests/](tests/) | Offline tests, API tests, and credential-dependent evaluations |
| [langgraph.json](langgraph.json) | LangGraph development-server configuration |
