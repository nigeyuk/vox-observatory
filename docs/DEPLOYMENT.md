# Deployment

## Current environment

Ubuntu development VM.

Application directory:

    /home/nigel/vox-observatory

## Python environment

Create an isolated virtual environment:

    python3 -m venv .venv

Install the recorded dependencies:

    .venv/bin/python -m pip install -r requirements.txt

## Manual collection

Run from the application directory:

    .venv/bin/python -m collectors.system_metrics

Repository collection requires the external Restic
backup environment to be loaded first.

    .venv/bin/python -m collectors.repository_metrics

## Graphical rendering

    .venv/bin/python -m renderers.dashboard

Reports are generated in the reports directory.

## Current systemd services

- vox-observatory-collect.service
- vox-observatory-collect.timer
- vox-observatory-repository.service
- vox-observatory-repository.timer

System metrics are collected every five minutes.

Repository metrics are collected hourly at minute 20.

## External dependencies

- Restic backup infrastructure.
- Shared backup lock.
- Infrastructure notification engine.
- Local systemd user service configuration.

## Outstanding deployment work

- Version-controlled systemd templates.
- Configurable installation paths.
- Installation validation.
- Dependency provenance review.
- Reproducible deployment testing.

This document records the current deployment.
It is not yet a complete installation procedure.
