# Repo-Migration-Agent

[![CI Checks](https://github.com/rma10000/repo-migration-agent/actions/workflows/evals.yml/badge.svg)](https://github.com/rma10000/repo-migration-agent/actions/workflows/evals.yml)

A local tool that upgrades outdated Python dependencies, checks fixes against pytest, and writes a plain-text report before you approve the Pull Request

## Why I Built This

Migrating a live service from Pydantic v1 to v2 is tedious, and blind find-and-replace edits break production code fast. Most coding assistants make this worse by suggesting outdated syntax instead of checking the actual release notes.
This tool turns dependency upgrades into a reliable, step-by-step workflow:
* Reads real release notes first: Parses Python functions with tree-sitter and indexes local Markdown runbooks in SQLite (sqlite-vec and FTS5) so edits follow documented upgrade rules
* Tests every change safely: Applies patches strictly inside .sandbox/ and runs pytest. If tests fail, it reads the traceback and retries up to 3 times, reverting the workspace automatically if it cannot get a green build
* Audit and compliance ready: In FCA-regulated FinTech and enterprise teams (aligned with DORA and SOC 2 change-management controls), automated code changes cannot ship unchecked. Every run checks SHA-256 file hashes, writes a plain-text audit report (reports/*.txt), and pauses for explicit engineer approval in a TypeScript PR review screen

## Before and After (What it solves)
* Before: examples/legacy_service/models.py uses deprecated Pydantic v1 @validator decorators and .dict(by_alias=True), causing deprecation failures and schema drift under Pydantic v2.
* After: Attempt 1 introduces a deliberate invalid_flag=True argument that fails pytest with a TypeError. Attempt 2 reads the traceback, applies the documented model_dump(by_alias=True, mode='json') fix, passes pytest, and produces a clean PR diff ready for sign-off.

## System Design
![System Design](docs/reposytemdesign.svg)


## Quick Start (One Command Zero API Key Required)

First Time Setup and Launch

Mac / Linux:
```bash
git clone https://github.com/rma10000/repo-migration-agent.git && cd repo-migration-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m backend.evals && python run_demo.py
```

Windows (PowerShell 7+/New):
```powershell
git clone https://github.com/rma10000/repo-migration-agent.git && cd repo-migration-agent
python -m venv .venv && .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.evals && python run_demo.py 
```

Windows (PowerShell 5.1/Built-in)
```
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
git clone https://github.com/rma10000/repo-migration-agent.git; cd repo-migration-agent
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.evals; python run_demo.py
```

## Rerunning Later 
Dependencies only need to be installed once. On future runs, activate your virtual environment and run run_demo.py:
```.\.venv\Scripts\Activate.ps1; python run_demo.py ```   

Mac/Linux: 
``` source .venv/bin/activate && python run_demo.py ```

Once running, open http://localhost:5173 to inspect the code diff, review the .txt verification report, and click Approve & Commit PR or Reject & Revert. (Add a free GROQ_API_KEY in .env if you want to run live inference instead of the offline demo)

# Results 
![PR Review Screen](docs/pr_review.png)
